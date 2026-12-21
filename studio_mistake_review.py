import json
from datetime import timedelta

from flask import jsonify, request

from studio_http import private_response
import studio_request_context as context
from studio_diary import diary_entry_key, mistake_candidates
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import body, error
from studio_review_periods import parse_review_month, review_cohorts, review_month, review_months


# Days from each successful review; existing scheduled dates remain unchanged.
MISTAKE_REVIEW_INTERVALS = (1, 7, 21, 30)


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


def mistake_review_cohorts(items):
    return review_cohorts((review_month(item.get('created')), _review_state(item)['review_stage'], 1) for item in items)


def save_mistakes(c,owner,day,candidates,keys=None,*,source_vocab_id=None,source_mistake_id=None):
    source_kind = 'vocab' if source_vocab_id else 'mistake' if source_mistake_id else None
    source_id = source_vocab_id or source_mistake_id
    link_field = f'source_{source_kind}_ids' if source_kind else None
    existing={r['key']:r for r in studio_read(c,'mistake',owner) if r.get('key')}
    chosen=([r for r in candidates if r['priority']][:2] if not keys else [r for r in candidates if r['key'] in keys])
    saved=0
    for r in chosen:
        if r['key'] in existing:
            old = existing[r['key']]
            if source_id and old['id'] != source_id:
                links = list(dict.fromkeys([*(old.get(link_field) or []), source_id]))[-300:]
                payload = {k:v for k,v in old.items() if k not in ('id','kind','owner','created')}
                payload[link_field] = links
                studio_save(c,'mistake',owner,payload,old['id'])
                old[link_field] = links
            continue
        if len(existing)>=300: break
        payload=dict(r,source_day=day[:10],review_stage=0,review_cycle=5,next_review=_next_review(context.now().date(), 0),
                     mastered=False,archived=False)
        if source_id:
            payload.update(source_kind=source_kind)
            payload[link_field] = [source_id]
        ident=studio_save(c,'mistake',owner,payload)
        existing[r['key']]=dict(payload,id=ident);saved+=1
    return saved


def save_important_mistakes(c,owner,day,original,corrected,feedback):
    save_mistakes(c,owner,day,mistake_candidates(original,corrected,feedback))


def register_routes(app):
    @app.route('/api/learning/mistakes',methods=['GET','POST'])
    def learning_mistakes():
        owner=context.learning_member_id()
        if not owner: return error('Member sign-in required.',403)
        try:
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE' if request.method == 'POST' else 'BEGIN')
                if request.method=='GET':
                    day=request.args.get('day','')
                    items=studio_read(c,'mistake',owner)
                    if not day and not request.args.get('entry_id'):
                        today=context.now().date().isoformat()
                        month=parse_review_month(request.args.get('month','all'))
                        months=review_months(mistake_review_cohorts(items))
                        if month!='all':
                            items=[r for r in items if review_month(r.get('created'))==month]
                        response=jsonify(items=[dict(r, **_review_state(r)) for r in items],
                                         limit=300,today=today,progress=mistake_progress(items,today),months=months)
                    else:
                        entry=diary_entry_key(day,request.args.get('entry_id'))
                        if not entry: raise ValueError('Invalid diary entry.')
                        row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,entry)).fetchone()
                        candidates=mistake_candidates(row['original'],row['corrected'],row['feedback']) if row else []
                        saved={r['key'] for r in items}
                        response=jsonify(candidates=[dict(r,saved=r['key'] in saved) for r in candidates])
                else:
                    x=body();action=x.get('action')
                    if action=='save':
                        day=studio_text(x,'day',10); keys=x.get('keys',[])
                        entry=diary_entry_key(day,x.get('entry_id'))
                        if not entry or not isinstance(keys,list) or len(keys)>8 or any(not isinstance(k,str) or len(k)!=64 for k in keys): raise ValueError('Invalid selection.')
                        row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,entry)).fetchone()
                        if not row: return error('Correction not found.',404)
                        candidates=mistake_candidates(row['original'],row['corrected'],row['feedback'])
                        if any(k not in {r['key'] for r in candidates} for k in keys): return error('Correction changed. Reopen it.',409)
                        count=save_mistakes(c,owner,day,candidates,keys); response=jsonify(saved=count)
                    elif action=='review':
                        ident=studio_text(x,'id',100); remembered=x.get('remembered')
                        if type(remembered) is not bool: raise ValueError('Invalid review.')
                        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner)).fetchone()
                        if not row: return error('Review item not found.',404)
                        item=json.loads(row['payload'])
                        today=context.now().date()
                        state=_review_state(item)
                        if state['mastered'] or state['next_review'] > today.isoformat():
                            return error('아직 복습 날짜가 되지 않았어요.',409)
                        stage=state['review_stage'] + 1 if remembered else 0
                        item.update(review_stage=stage, review_cycle=5, mastered=stage == len(MISTAKE_REVIEW_INTERVALS),
                                    archived=state['archived'] or remembered, last_review=today.isoformat(),
                                    next_review=_next_review(today, stage))
                        studio_save(c,'mistake',owner,item,ident);response=jsonify(ok=True)
                    elif action=='delete':
                        ident=studio_text(x,'id',100)
                        c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner));response=jsonify(ok=True)
                    else: raise ValueError('Invalid action.')
                c.commit()
                return private_response(response)
        except (ValueError,TypeError): return error('복습 항목을 확인해 주세요.',400)
