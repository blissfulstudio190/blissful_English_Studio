import hashlib
import json
from datetime import timedelta

from flask import jsonify, request

from studio_http import private_response
import studio_request_context as context
from studio_diary import diary_entry_key, mistake_candidates
from studio_diary_correction_store import reviewed_correction
from studio_garden_routes import award_review, garden_gain
from studio_garden_progress import growth_steps
from studio_items import StudioActionError, studio_read, studio_save, studio_text
from studio_notebook import check_notebook_account, notebook_origin
from studio_request_context import body, error
from studio_review_periods import in_review_period, parse_review_period, period_starts, review_cohorts, review_day, review_months


# Days from each successful review; existing scheduled dates remain unchanged.
MISTAKE_REVIEW_INTERVALS = (1, 7, 21, 30)
MISTAKE_LIMIT = 300


def _next_review(today, stage):
    if stage == len(MISTAKE_REVIEW_INTERVALS):
        return ''
    return (today + timedelta(days=MISTAKE_REVIEW_INTERVALS[stage])).isoformat()


def _review_state(item):
    """Keep completed 4R records completed without reopening or rewriting them."""
    final = len(MISTAKE_REVIEW_INTERVALS)
    stored = max(0, int(item.get('review_stage') or 0))
    legacy_complete = item.get('review_cycle') != 5 and stored >= 3
    stage = final if item.get('mastered') or legacy_complete else min(final, stored)
    mastered = stage == final
    return dict(review_stage=stage, mastered=mastered,
                archived=bool(item.get('archived') or stage > 0),
                next_review='' if mastered else item.get('next_review') or item.get('source_day', ''))


def mistake_progress(items, day):
    counts = dict(due=0, waiting=0, completed=0, stages=[0] * (len(MISTAKE_REVIEW_INTERVALS) + 1))
    for item in items:
        state = _review_state(item)
        counts['stages'][state['review_stage']] += 1
        if state['mastered']:
            counts['completed'] += 1
        elif state['next_review'] <= day:
            counts['due'] += 1
        else:
            counts['waiting'] += 1
    return counts


def mistake_review_cohorts(items, today):
    return review_cohorts(((review_day(item.get('created')), item.get('last_review'),
                            _review_state(item)['review_stage'], 1) for item in items), today)


def _new_review(day=None):
    today = context.now().date()
    return dict(source_day=(day or today.isoformat())[:10], review_stage=0, review_cycle=5,
                next_review=_next_review(today, 0), mastered=False, archived=False)


def _mistake(c, owner, ident):
    row = c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",
                    (ident, owner)).fetchone()
    if not row:
        raise StudioActionError('Review item not found.', 404)
    return json.loads(row['payload'])


def _manual_key(item):
    # A retry must still match after the learner fills in a correction. The
    # same answer on two different questions belongs to two separate notes.
    fields = ('source_kind', 'source_id', 'source_page', 'source_exam', 'source_mode', 'source_question')
    identity = [item.get(field) for field in fields] + [' '.join(item['before'].casefold().split())]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def save_manual_mistake(c, owner, data):
    """Save only the learner's explicit note, without fetching a recording or invoking AI."""
    ident = studio_text(data, 'id', 100) if data['action'] == 'update' else None
    if ident:
        item = _mistake(c, owner, ident)
        if not item.get('manual'):
            raise StudioActionError('직접 추가한 오답만 수정할 수 있어요.', 409)
    else:
        origin = notebook_origin(c, owner, data, restricted=False) or dict(source_kind='manual')
        if origin['source_kind'] == 'speaking':
            origin['source_prompt'] = studio_text(data, 'source_prompt', 1600, required=False)
        item = dict(**_new_review(), **origin, manual=True)
    # Retain the source and review schedule even after the original expires.
    for field, limit in (('before', 12000), ('after', 16000), ('explanation', 1000)):
        if not ident or field in data:
            item[field] = studio_text(data, field, limit, required=field == 'before')
    item['key'] = _manual_key(item)
    count, duplicate = c.execute("""SELECT count(*), max(CASE WHEN json_extract(payload,'$.key')=? THEN id END)
        FROM studio_items WHERE owner=? AND kind='mistake'""", (item['key'], owner)).fetchone()
    if duplicate and duplicate != ident:
        if ident:
            raise StudioActionError('이미 저장한 오답이에요.', 409)
        return dict(saved=0, id=duplicate)
    if not ident and count >= MISTAKE_LIMIT:
        raise StudioActionError('오답은 최대 300개까지 저장할 수 있어요.', 409)
    return dict(saved=1, id=studio_save(c, 'mistake', owner, item, ident))


def _selected_mistakes(candidates, keys):
    if keys:
        return [r for r in candidates if r['key'] in keys]
    return [r for r in candidates if r['priority']][:2]


def save_mistakes(c, owner, day, candidates, keys=None, *, source_vocab_id=None, source_mistake_id=None):
    source_kind = 'vocab' if source_vocab_id else 'mistake' if source_mistake_id else None
    source_id = source_vocab_id or source_mistake_id
    link_field = f'source_{source_kind}_ids' if source_kind else None
    rows = studio_read(c, 'mistake', owner)
    existing = {r['key']: r for r in rows if r.get('key')}
    saved = 0
    for r in _selected_mistakes(candidates, keys):
        if r['key'] in existing:
            old = existing[r['key']]
            if source_id and old['id'] != source_id:
                links = list(dict.fromkeys([*(old.get(link_field) or []), source_id]))[-300:]
                payload = {k:v for k,v in old.items() if k not in ('id','kind','owner','created')}
                payload[link_field] = links
                studio_save(c,'mistake',owner,payload,old['id'])
                old[link_field] = links
            continue
        if len(rows) + saved >= MISTAKE_LIMIT: break
        payload = dict(r, **_new_review(day))
        if source_id:
            payload.update(source_kind=source_kind)
            payload[link_field] = [source_id]
        ident=studio_save(c,'mistake',owner,payload)
        existing[r['key']]=dict(payload,id=ident);saved+=1
    return saved


def save_important_mistakes(c,owner,day,original,corrected,feedback):
    save_mistakes(c,owner,day,mistake_candidates(original,corrected,feedback))


def _diary_candidates(c, owner, day, entry_id):
    entry = diary_entry_key(day, entry_id)
    if not entry:
        raise ValueError('Invalid diary entry.')
    row = reviewed_correction(c, owner, entry)
    return mistake_candidates(*row) if row else None


def _save_diary_selection(c, owner, data):
    day = studio_text(data, 'day', 10)
    keys = data.get('keys', [])
    if not isinstance(keys, list) or len(keys) > 8 or any(not isinstance(k, str) or len(k) != 64 for k in keys):
        raise ValueError('Invalid selection.')
    candidates = _diary_candidates(c, owner, day, data.get('entry_id'))
    if candidates is None:
        raise StudioActionError('Correction not found.', 404)
    if set(keys) - {r['key'] for r in candidates}:
        raise StudioActionError('Correction changed. Reopen it.', 409)
    return save_mistakes(c, owner, day, candidates, keys)


def _review_mistake(c, owner, data):
    ident = studio_text(data, 'id', 100)
    remembered = data.get('remembered')
    if type(remembered) is not bool:
        raise ValueError('Invalid review.')
    item = _mistake(c, owner, ident)
    today = context.now().date()
    state = _review_state(item)
    if state['mastered'] or state['next_review'] > today.isoformat():
        raise StudioActionError('아직 복습 날짜가 되지 않았어요.', 409)
    stage = state['review_stage'] + 1 if remembered else 0
    item.update(review_stage=stage, review_cycle=5, mastered=stage == len(MISTAKE_REVIEW_INTERVALS),
                archived=state['archived'] or remembered, last_review=today.isoformat(),
                next_review=_next_review(today, stage))
    studio_save(c, 'mistake', owner, item, ident)


def register_routes(app):
    @app.route('/api/learning/mistakes',methods=['GET','POST'])
    def learning_mistakes():
        try:
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE' if request.method == 'POST' else 'BEGIN')
                owner = context.learning_member_id(c)
                if not owner:
                    return error('Member sign-in required.', 403)
                if request.method=='GET':
                    day=request.args.get('day','')
                    items=studio_read(c,'mistake',owner)
                    if not day and not request.args.get('entry_id'):
                        current=context.now().date()
                        today=current.isoformat()
                        period=parse_review_period(request.args.get('month','all'))
                        months=review_months(mistake_review_cohorts(items,current))
                        starts=period_starts(current)
                        items=[r for r in items if in_review_period(
                            period,review_day(r.get('created')),r.get('last_review'),starts)]
                        response=jsonify(items=[dict(r, **_review_state(r)) for r in items],
                                         limit=MISTAKE_LIMIT,today=today,progress=mistake_progress(items,today),months=months)
                    else:
                        candidates = _diary_candidates(c, owner, day, request.args.get('entry_id')) or []
                        saved={r['key'] for r in items if r.get('key')}
                        response=jsonify(candidates=[dict(r,saved=r['key'] in saved) for r in candidates])
                else:
                    x=body();action=x.get('action')
                    check_notebook_account(owner, x)
                    if action in ('add', 'update'):
                        response = jsonify(save_manual_mistake(c, owner, x))
                    elif action == 'save':
                        response = jsonify(saved=_save_diary_selection(c, owner, x))
                    elif action == 'review':
                        before = growth_steps(c, owner)
                        _review_mistake(c, owner, x)
                        watered = award_review(c, owner, context.now().date().isoformat(), 'correct')
                        response = jsonify(ok=True, gain=garden_gain(c, owner, before, water=watered))
                    elif action=='delete':
                        ident=studio_text(x,'id',100)
                        c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner));response=jsonify(ok=True)
                    else: raise ValueError('Invalid action.')
                c.commit()
                return private_response(response)
        except StudioActionError as exc: return error(str(exc), exc.status)
        except (ValueError,TypeError): return error('복습 항목을 확인해 주세요.',400)
