"""Private member checklist, stored using the existing owner-scoped item store."""
import json
from flask import jsonify, request
from studio_items import studio_read, studio_save, studio_text

TASK_KIND = 'learning_task'
TASK_LIMIT = 100


def task_priority(item):
    return {key: item.get(key) is True for key in ('urgent', 'important')}


def update_task_priority(item, payload):
    for key in ('urgent', 'important'):
        if key in payload:
            if type(payload[key]) is not bool:
                raise ValueError('Invalid priority.')
            item[key] = payload[key]


def learning_tasks(c, owner):
    return [dict(id=r['id'], text=r['text'], done=r['done'], **task_priority(r))
            for r in studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT)]


def apply_task_change(c, owner, payload):
    action = payload.get('action')
    if action == 'add':
        text = studio_text(payload, 'text', 300)
        count = c.execute('SELECT COUNT(*) FROM studio_items WHERE kind=? AND owner=?',
                          (TASK_KIND, owner)).fetchone()[0]
        if count >= TASK_LIMIT:
            raise ValueError('할 일은 최대 100개까지 저장할 수 있어요.')
        item = dict(text=text, done=False, urgent=False, important=False)
        update_task_priority(item, payload)
        studio_save(c, TASK_KIND, owner, item)
        return
    ident = studio_text(payload, 'id', 100)
    row = c.execute('SELECT payload FROM studio_items WHERE kind=? AND owner=? AND id=?',
                    (TASK_KIND, owner, ident)).fetchone()
    if not row:
        raise LookupError('할 일을 찾을 수 없어요.')
    if action == 'delete':
        c.execute('DELETE FROM studio_items WHERE kind=? AND owner=? AND id=?', (TASK_KIND, owner, ident))
        return
    item = json.loads(row['payload'])
    if action == 'check':
        if type(payload.get('done')) is not bool:
            raise ValueError('Invalid completion state.')
        item['done'] = payload['done']
    elif action == 'edit':
        item['text'] = studio_text(payload, 'text', 300)
        update_task_priority(item, payload)
    elif action == 'priority':
        update_task_priority(item, payload)
    else:
        raise ValueError('Invalid action.')
    studio_save(c, TASK_KIND, owner, item, ident)


def register_learning_task_routes(app, *, db, member_id, body, error):
    @app.route('/api/learning/tasks', methods=['GET', 'POST'])
    def member_learning_tasks():
        owner = member_id()
        if not owner:
            return error('Member sign-in required.', 403)
        try:
            with db() as c:
                if request.method == 'POST':
                    c.execute('BEGIN IMMEDIATE')
                    apply_task_change(c, owner, body())
                response = jsonify(items=learning_tasks(c, owner), limit=TASK_LIMIT)
                c.commit()
                response.headers['Cache-Control'] = 'private, no-store'
                return response
        except LookupError as exc:
            return error(str(exc), 404)
        except (ValueError, TypeError) as exc:
            return error(str(exc), 400)
