"""Private practice notebook: saved passages, progress and completion, one list per account.

A passage keeps its own text. Its source is only a label and a link, so a renamed,
edited or deleted original never changes what is practised. No audio is stored.
"""
import hashlib
import json
import re
import unicodedata
from datetime import timedelta

from studio_items import StudioActionError, studio_read, studio_save, studio_text
from studio_review_periods import in_review_period, parse_review_period, period_starts, review_cohorts, review_day

KIND = 'shadow_practice'
LIMIT = 300
TEXT_LIMIT = 6000
# The same schedule as the correction notes: days from each review to the next.
REVIEW_INTERVALS = (1, 7, 21, 30)
_QUOTES = str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"'})


def text_key(text):
    """One passage is saved once, wherever it was selected and however it was spaced."""
    plain = ' '.join(unicodedata.normalize('NFKC', text).translate(_QUOTES).casefold().split())
    return hashlib.sha256(plain.encode()).hexdigest()


def practice_items(db, owner, period='all', today=None):
    if not owner:
        raise StudioActionError('Sign in first.', 403)
    rows = studio_read(db, KIND, owner)
    if period == 'all':
        return rows
    starts = period_starts(today)
    return [r for r in rows if in_review_period(period, review_day(r['created']), r.get('last_review'), starts)]


def practice_review_cohorts(items, today):
    return review_cohorts(((review_day(r['created']), r.get('last_review'), r.get('review_stage', 0), 1)
                           for r in items), today)


def _add(db, owner, data, now, origin):
    text = studio_text(data, 'text', TEXT_LIMIT)
    if not re.search(r'[A-Za-z]', text):
        raise ValueError('영어 연습 문장을 선택해 주세요.')
    key = text_key(text)
    row = db.execute("""SELECT count(*), max(CASE WHEN json_extract(payload,'$.text_key')=? THEN id END)
        FROM studio_items WHERE owner=? AND kind=?""", (key, owner, KIND)).fetchone()
    if row[1]:
        return dict(id=row[1], saved=True)
    if row[0] >= LIMIT:
        raise StudioActionError(f'연습장은 최대 {LIMIT}개까지 저장할 수 있어요.', 409)
    source = origin(db, owner, data, restricted=False) or dict(source_kind='manual')
    source_title = studio_text(data, 'source_title', 255, required=False)
    item = dict(text=text, text_key=key, title='', **source, source_title=source_title,
                offset=0, status='new', touched=0, review_stage=0, last_review='',
                next_review=(now.date() + timedelta(days=REVIEW_INTERVALS[0])).isoformat())
    return dict(id=studio_save(db, KIND, owner, item), saved=False)


def _advance_review(item, now):
    """A day's practice moves the passage one step, and only once its review day has come."""
    stage, today = item['review_stage'], now.date()
    item['last_review'] = today.isoformat()
    if stage >= len(REVIEW_INTERVALS) or item['next_review'] > today.isoformat():
        return
    stage += 1
    item['review_stage'] = stage
    item['next_review'] = ((today + timedelta(days=REVIEW_INTERVALS[stage])).isoformat()
                           if stage < len(REVIEW_INTERVALS) else '')


def _change(item, data, now):
    action = data.get('action')
    if action == 'rename':
        item['title'] = studio_text(data, 'title', 255, required=False)
        return
    if action == 'status':
        if data.get('status') not in ('active', 'done'):
            raise ValueError('Invalid status.')
        item['status'] = data['status']
        if item['status'] == 'done':
            item['offset'] = 0
    elif action == 'progress':
        offset, practiced = data.get('offset', item['offset']), data.get('practiced', False)
        if type(offset) is not int or not 0 <= offset < len(item['text'].encode('utf-16-le')) // 2 or type(practiced) is not bool:
            raise ValueError('Invalid position.')
        item['offset'] = offset
        # A late position from another device never reopens a finished passage.
        if item['status'] == 'new' and (offset or practiced):
            item['status'] = 'active'
        if practiced:
            _advance_review(item, now)
    else:
        raise ValueError('Invalid action.')
    item['touched'] = now.timestamp()


def update_practice(db, owner, data, now, origin):
    """Caller authenticates owner, holds the write transaction and supplies the shared source check."""
    if not owner or data.get('account') != ('teacher' if owner == 'teacher' else 'student:' + owner):
        raise StudioActionError('로그인을 다시 확인해 주세요.', 403)
    if data.get('action') == 'add':
        return _add(db, owner, data, now, origin)
    ident = studio_text(data, 'id', 32)
    row = db.execute('SELECT payload FROM studio_items WHERE id=? AND kind=? AND owner=?',
                     (ident, KIND, owner)).fetchone()
    if not row:
        raise StudioActionError('연습 문장을 찾을 수 없어요.', 404)
    if data.get('action') == 'delete':
        db.execute('DELETE FROM studio_items WHERE id=? AND kind=? AND owner=?', (ident, KIND, owner))
        return dict(ok=True)
    item = json.loads(row[0])
    _change(item, data, now)
    studio_save(db, KIND, owner, item, ident)
    return dict(item=dict(item, id=ident))


def register_shadow_practice(app, *, db, body, error, reader_library_owner, now):
    from flask import request
    from studio_http import private_json
    from studio_notebook import notebook_origin

    @app.route('/api/studio/shadow-practice', methods=['GET', 'POST'])
    def shadow_practice():
        owner = reader_library_owner()
        if not owner:
            return error('Sign in first.', 403)
        try:
            with db() as c:
                if request.method == 'GET':
                    period = parse_review_period(request.args.get('period', 'all'))
                    return private_json(items=practice_items(c, owner, period, now().date()))
                data = body()
                c.execute('BEGIN IMMEDIATE')
                result = update_practice(c, owner, data, now(), notebook_origin)
                c.commit()
                return private_json(**result)
        except StudioActionError as exc:
            return error(str(exc), exc.status)
        except ValueError as exc:
            return error(str(exc))
