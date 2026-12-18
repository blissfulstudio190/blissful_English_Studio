"""Private member checklist, stored using the existing owner-scoped item store."""
import json
from datetime import date
from flask import jsonify, request
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import now
from studio_homework_tasks import accept_homework

TASK_KIND = 'learning_task'
TASK_LIMIT = 100
TASK_CATEGORIES = ('', 'read', 'listen', 'shadow', 'write')



def task_priority(item):
    return {key: item.get(key) is True for key in ('urgent', 'important')}


def update_task_priority(item, payload):
    for key in ('urgent', 'important'):
        if key in payload:
            if type(payload[key]) is not bool:
                raise ValueError('Invalid priority.')
            item[key] = payload[key]


def update_task_deadline(item, payload):
    if 'deadline' not in payload:
        return
    value = payload['deadline']
    if value is not None and value != '':
        if not isinstance(value, str) or len(value) != 10 or date.fromisoformat(value).isoformat() != value:
            raise ValueError('마감일은 올바른 날짜로 선택해 주세요.')
    value = value or None
    if value != item.get('deadline'):
        item.pop('auto_completion_hold', None)
        item['expired'] = False
    item['deadline'] = value


def update_task_settings(c, owner, item, payload, ident=None):
    """Recurrence and automatic completion are opt-in; never infer from the text."""
    category = payload.get('category', item.get('category', ''))
    if not isinstance(category, str) or category not in TASK_CATEGORIES:
        raise ValueError('학습 유형을 확인해 주세요.')
    repeat = payload.get('repeat_daily', item.get('repeat_daily', False))
    automatic = payload.get('auto_activity', item.get('auto_activity', False))
    if type(repeat) is not bool or type(automatic) is not bool:
        raise ValueError('반복 및 자동 완료 설정을 확인해 주세요.')
    if item.get('note_id') and (repeat or automatic):
        raise ValueError('숙제는 제출 또는 직접 완료할 수 있습니다.')
    if repeat and item.get('deadline'):
        raise ValueError('매일 반복과 마감일은 함께 설정할 수 없습니다.')
    if automatic and (not repeat or not category):
        raise ValueError('자동 완료는 학습 유형을 선택한 매일 반복 할 일에만 설정할 수 있습니다.')
    if automatic and c.execute("""SELECT 1 FROM studio_items WHERE owner=? AND kind=? AND id<>?
            AND json_extract(payload,'$.auto_activity')=1 AND json_extract(payload,'$.category')=?""",
            (owner, TASK_KIND, ident or '', category)).fetchone():
        raise ValueError('같은 학습 유형의 자동 완료 할 일이 이미 있습니다.')
    if repeat != item.get('repeat_daily', False) or automatic != item.get('auto_activity', False) or (repeat and category != item.get('category', '')):
        item.pop('completion_day', None)
        item['done'] = False
    item.update(category=category, repeat_daily=repeat, auto_activity=automatic)
    if repeat:
        item['expired'] = False


def activity_types_today(c, owner, day):
    """A daily automatic task follows only an activity recorded for this owner."""
    found = {r[0] for r in c.execute('SELECT DISTINCT activity FROM learning_garden WHERE owner=? AND day=?', (owner, day))}
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_diary'").fetchone():
        if c.execute("SELECT 1 FROM private_diary WHERE owner=? AND substr(day,1,10)=? AND TRIM(original)<>'' LIMIT 1", (owner, day)).fetchone():
            found.add('write')
    return found


def effective_task_done(item, day, activities):
    if not item.get('repeat_daily'):
        return bool(item.get('done'))
    if item.get('completion_day') == day:
        return bool(item.get('done'))
    return bool(item.get('auto_activity') and item.get('category') in activities)


def normalize_legacy_expiry(c, owner):
    # Earlier writers represented expiry as an automatic completion. Convert only
    # the requesting owner's legacy records without changing manual completions.
    if not c.execute("""SELECT 1 FROM studio_items WHERE kind=? AND owner=?
        AND json_extract(payload,'$.auto_completed')=1 LIMIT 1""", (TASK_KIND, owner)).fetchone():
        return
    c.execute("""UPDATE studio_items
        SET payload=json_remove(json_set(payload,'$.done',json('false'),
                '$.expired',json(CASE WHEN json_extract(payload,'$.urgent')=1 OR json_extract(payload,'$.important')=1
                    THEN 'false' ELSE 'true' END)),'$.auto_completed')
        WHERE kind=? AND owner=? AND json_extract(payload,'$.auto_completed')=1
        """, (TASK_KIND, owner))


def archive_expired_tasks(c, owner, day):
    """Persist expiry independently from completion; priority tasks stay active."""
    normalize_legacy_expiry(c, owner)
    criteria = """
        kind=? AND owner=? AND COALESCE(json_extract(payload,'$.repeat_daily'),0)=0
        AND COALESCE(json_extract(payload,'$.done'),0)=0
        AND COALESCE(json_extract(payload,'$.expired'),0)=0
        AND COALESCE(json_extract(payload,'$.urgent'),0)=0
        AND COALESCE(json_extract(payload,'$.important'),0)=0
        AND json_extract(payload,'$.deadline') < ?
        AND length(json_extract(payload,'$.deadline'))=10
        AND COALESCE(json_extract(payload,'$.auto_completion_hold'),'') != json_extract(payload,'$.deadline')
    """
    args = (TASK_KIND, owner, day)
    if c.execute('SELECT 1 FROM studio_items WHERE ' + criteria + ' LIMIT 1', args).fetchone():
        c.execute("UPDATE studio_items SET payload=json_set(payload,'$.expired',json('true')) WHERE " + criteria, args)


def learning_tasks(c, owner, day=None):
    day = day or now().date().isoformat()
    archive_expired_tasks(c, owner, day)
    rows = studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT)
    activities = activity_types_today(c, owner, day) if any(r.get('auto_activity') for r in rows) else set()
    return [dict(id=r['id'], text=r['text'], done=effective_task_done(r, day, activities), deadline=r.get('deadline'),
                 expired=r.get('expired') is True, note_id=r.get('note_id'), goal=r.get('goal'), category=r.get('category', ''),
                 repeat_daily=r.get('repeat_daily') is True, auto_activity=r.get('auto_activity') is True,
                 **task_priority(r)) for r in rows]


def apply_task_change(c, owner, payload, day=None):
    day = day or now().date().isoformat()
    action = payload.get('action')
    if action == 'accept_homework':
        return accept_homework(c, owner, payload, TASK_LIMIT, update_task_deadline)
    if action == 'add':
        text = studio_text(payload, 'text', 300)
        count = c.execute('SELECT COUNT(*) FROM studio_items WHERE kind=? AND owner=?',
                          (TASK_KIND, owner)).fetchone()[0]
        if count >= TASK_LIMIT:
            raise ValueError('할 일은 최대 100개까지 저장할 수 있어요.')
        item = dict(text=text, done=False, expired=False, urgent=False, important=False)
        update_task_priority(item, payload)
        update_task_deadline(item, payload)
        update_task_settings(c, owner, item, payload)
        studio_save(c, TASK_KIND, owner, item)
        return
    ident = studio_text(payload, 'id', 100)
    normalize_legacy_expiry(c, owner)
    row = c.execute('SELECT payload FROM studio_items WHERE kind=? AND owner=? AND id=?',
                    (TASK_KIND, owner, ident)).fetchone()
    if not row:
        raise LookupError('할 일을 찾을 수 없어요.')
    if action == 'delete':
        c.execute('DELETE FROM studio_items WHERE kind=? AND owner=? AND id=?', (TASK_KIND, owner, ident))
        return
    item = json.loads(row['payload'])
    if action in ('check', 'reopen'):
        if action == 'check' and type(payload.get('done')) is not bool:
            raise ValueError('Invalid completion state.')
        item['done'] = action == 'check' and payload['done']
        item['expired'] = False
        if item.get('repeat_daily'):
            item['completion_day'] = day
        item.pop('auto_completed', None)
        # A deliberate reopen must remain reversible.
        if not item['done'] and item.get('deadline') and item['deadline'] < day:
            item['auto_completion_hold'] = item['deadline']
        elif item['done']:
            item.pop('auto_completion_hold', None)
    elif action == 'edit':
        item['text'] = studio_text(payload, 'text', 300)
        update_task_priority(item, payload)
        update_task_deadline(item, payload)
        update_task_settings(c, owner, item, payload, ident)
    elif action == 'settings':
        update_task_deadline(item, payload)
        update_task_settings(c, owner, item, payload, ident)
    elif action == 'deadline':
        if 'deadline' not in payload:
            raise ValueError('마감일을 선택해 주세요.')
        update_task_deadline(item, payload)
        update_task_settings(c, owner, item, payload, ident)
    elif action == 'priority':
        update_task_priority(item, payload)
    else:
        raise ValueError('Invalid action.')
    if item.get('urgent') or item.get('important'):
        item['expired'] = False
    studio_save(c, TASK_KIND, owner, item, ident)


def register_learning_task_routes(app, *, db, member_id, body, error):
    @app.route('/api/learning/tasks', methods=['GET', 'POST'])
    def member_learning_tasks():
        owner = member_id()
        if not owner:
            return error('Member sign-in required.', 403)
        try:
            with db() as c:
                day = now().date().isoformat()
                if request.method == 'POST':
                    c.execute('BEGIN IMMEDIATE')
                    apply_task_change(c, owner, body(), day)
                response = jsonify(items=learning_tasks(c, owner, day), limit=TASK_LIMIT)
                c.commit()
                response.headers['Cache-Control'] = 'private, no-store'
                return response
        except LookupError as exc:
            return error(str(exc), 404)
        except (ValueError, TypeError) as exc:
            return error(str(exc), 400)
