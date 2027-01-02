"""Private member checklist, stored using the existing owner-scoped item store."""
import json
import re
import time
from datetime import date
from flask import request
from studio_http import private_json
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import now
from studio_homework_tasks import accept_homework
from studio_learning_task_settings import update_task_settings, is_recurring, repeat_days, recurrence_start
from studio_learning_insights import next_lesson
from studio_learning_task_groups import task_groups, validate_task_group, change_task_group, task_color

from studio_learning_task_store import TASK_KIND, TASK_LIMIT, reorder_tasks, task_snapshot, task_history_page, place_task_in_group, task_move_undo

DELETE_UNDO_SECONDS = 15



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


def effective_task_done(item, day):
    start = recurrence_start(item, day)
    completed = item.get('completion_day') or ''
    return bool(item.get('done')) and (start is None or start <= completed <= day)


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
        AND COALESCE(json_array_length(json_extract(payload,'$.repeat_days')),0)=0
        AND json_extract(payload,'$.delete_until') IS NULL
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


def purge_deleted_tasks(c, owner):
    criteria = "kind=? AND owner=? AND json_extract(payload,'$.delete_until') <= ?"
    args = (TASK_KIND, owner, time.time())
    if c.execute('SELECT 1 FROM studio_items WHERE ' + criteria + ' LIMIT 1', args).fetchone():
        c.execute('DELETE FROM studio_items WHERE ' + criteria, args)


def learning_tasks(c, owner, day=None):
    day = day or now().date().isoformat()
    purge_deleted_tasks(c, owner)
    archive_expired_tasks(c, owner, day)
    rows = studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT)
    return [dict(id=r['id'], text=r['text'], done=effective_task_done(r, day), deadline=r.get('deadline'),
                 expired=r.get('expired') is True, note_id=r.get('note_id'), goal=r.get('goal'), category=r.get('category', ''), group_id=r.get('group_id'), color=r.get('color'),
                 repeat_daily=r.get('repeat_daily') is True, repeat_days=repeat_days(r), position=r.get('position'),
                 completed_at=(r.get('completed_at') if effective_task_done(r, day) else None),
                 **task_priority(r)) for r in rows if not r.get('delete_until')]


def update_task_completion(item, payload, day):
    action = payload.get('action')
    if action == 'check' and type(payload.get('done')) is not bool:
        raise ValueError('Invalid completion state.')
    was_done = effective_task_done(item, day)
    item['done'] = action == 'check' and payload['done']
    if item['done'] and (not was_done or not item.get('completed_at')):
        item['completed_at'] = now().isoformat()
    elif not item['done']:
        item.pop('completed_at', None)
    item['expired'] = False
    if is_recurring(item):
        item['completion_day'] = day
    item.pop('auto_completed', None)
    # A deliberate reopen must remain reversible.
    if not item['done'] and item.get('deadline') and item['deadline'] < day:
        item['auto_completion_hold'] = item['deadline']
    elif item['done']:
        item.pop('auto_completion_hold', None)


def update_task_group(c, owner, item, group_id):
    new_group = validate_task_group(c, owner, group_id)
    if new_group != item.get('group_id'):
        item['group_id'] = new_group
        item.pop('position', None)


def apply_task_change(c, owner, payload, day=None):
    day = day or now().date().isoformat()
    action = payload.get('action')
    purge_deleted_tasks(c, owner)
    if action in ('group_add', 'group_edit', 'group_delete', 'group_move'):
        return change_task_group(c, owner, payload, TASK_KIND)
    if action == 'accept_homework':
        lesson = next_lesson(c, owner, now())
        return accept_homework(c, owner, payload, TASK_LIMIT, update_task_deadline,
                               lesson['date'] if lesson else None)
    if action == 'add':
        text = studio_text(payload, 'text', 300)
        request_id = payload.get('request_id')
        if request_id is not None:
            if not isinstance(request_id, str) or not re.fullmatch(r'[a-zA-Z0-9-]{16,80}', request_id):
                raise ValueError('저장 요청을 확인해 주세요.')
            if c.execute("""SELECT 1 FROM studio_items WHERE kind=? AND owner=?
                    AND json_extract(payload,'$.request_id')=?""", (TASK_KIND, owner, request_id)).fetchone():
                return
        count = c.execute('SELECT COUNT(*) FROM studio_items WHERE kind=? AND owner=?',
                          (TASK_KIND, owner)).fetchone()[0]
        if count >= TASK_LIMIT:
            raise ValueError('할 일은 최대 100개까지 저장할 수 있어요.')
        item = dict(text=text, done=False, expired=False, urgent=False, important=False)
        update_task_priority(item, payload)
        update_task_deadline(item, payload)
        update_task_settings(item, payload)
        if 'group_id' in payload:
            item['group_id'] = validate_task_group(c, owner, payload['group_id'])
        if 'color' in payload:
            item['color'] = task_color(payload['color'])
        if request_id is not None:
            item['request_id'] = request_id
        studio_save(c, TASK_KIND, owner, item)
        return
    if action == 'reorder':
        reorder_tasks(c, owner, payload.get('ids'))
        return
    ident = studio_text(payload, 'id', 100)
    normalize_legacy_expiry(c, owner)
    row = c.execute('SELECT payload FROM studio_items WHERE kind=? AND owner=? AND id=?',
                    (TASK_KIND, owner, ident)).fetchone()
    if not row:
        raise LookupError('할 일을 찾을 수 없어요.')
    item = json.loads(row['payload'])
    if action == 'restore':
        if not item.get('delete_until') or item['delete_until'] <= time.time():
            raise LookupError('삭제 취소 시간이 지났어요.')
        item.pop('delete_until', None)
        studio_save(c, TASK_KIND, owner, item, ident)
        return
    if item.get('delete_until'):
        raise LookupError('할 일을 찾을 수 없어요.')
    if action == 'delete':
        if payload.get('undoable') is True:
            item['delete_until'] = time.time() + DELETE_UNDO_SECONDS
            studio_save(c, TASK_KIND, owner, item, ident)
        else:
            c.execute('DELETE FROM studio_items WHERE kind=? AND owner=? AND id=?', (TASK_KIND, owner, ident))
        return
    undo = None
    if action in ('edit', 'settings', 'move_group') and ('group_id' in payload or action == 'move_group'):
        source = item.get('group_id') or None
        destination = validate_task_group(c, owner, payload.get('group_id'))
        if 'expected_group_id' in payload and source != validate_task_group(c, owner, payload['expected_group_id']):
            raise LookupError('할 일의 그룹이 변경되었어요. 다시 시도해 주세요.')
        if source != destination or action == 'move_group' and 'placement' in payload:
            undo = task_move_undo(c, owner, ident, source, destination)
    if action in ('check', 'reopen'):
        update_task_completion(item, payload, day)
    elif action == 'edit':
        item['text'] = studio_text(payload, 'text', 300)
        update_task_priority(item, payload)
        update_task_deadline(item, payload)
        update_task_settings(item, payload)
        if 'group_id' in payload:
            update_task_group(c, owner, item, payload['group_id'])
    elif action == 'move_group':
        if 'expected_position' in payload:
            expected = payload['expected_position']
            if expected is not None and type(expected) is not int:
                raise ValueError('이동 위치를 확인해 주세요.')
            if item.get('position') != expected:
                raise LookupError('할 일의 순서가 변경되었어요. 다시 시도해 주세요.')
        update_task_group(c, owner, item, payload.get('group_id'))
    elif action == 'settings':
        if 'color' in payload:
            item['color'] = task_color(payload['color'])
        if 'group_id' in payload:
            update_task_group(c, owner, item, payload['group_id'])
        update_task_deadline(item, payload)
        update_task_settings(item, payload)
    elif action == 'deadline':
        if 'deadline' not in payload:
            raise ValueError('마감일을 선택해 주세요.')
        update_task_deadline(item, payload)
        update_task_settings(item, payload)
    elif action == 'priority':
        update_task_priority(item, payload)
    else:
        raise ValueError('Invalid action.')
    if item.get('urgent') or item.get('important'):
        item['expired'] = False
    studio_save(c, TASK_KIND, owner, item, ident)
    if action == 'move_group' and ('placement' in payload or 'anchor_id' in payload):
        place_task_in_group(c, owner, ident, item.get('group_id') or None,
                            payload.get('placement'), payload.get('anchor_id'))
    if undo:
        undo['expected_position'] = c.execute(
            "SELECT json_extract(payload,'$.position') FROM studio_items WHERE kind=? AND owner=? AND id=?",
            (TASK_KIND, owner, ident)).fetchone()[0]
        return undo


def register_learning_task_routes(app, *, db, member_id, body, error):
    @app.route('/api/learning/tasks', methods=['GET', 'POST'])
    def member_learning_tasks():
        owner = member_id()
        if not owner:
            return error('Member sign-in required.', 403)
        try:
            with db() as c:
                day = now().date().isoformat()
                undo = None
                if request.method == 'POST':
                    c.execute('BEGIN IMMEDIATE')
                    undo = apply_task_change(c, owner, body(), day)
                items, groups = learning_tasks(c, owner, day), task_groups(c, owner)
                if request.method == 'GET' and 'history_group' in request.args:
                    response = private_json(**task_history_page(items, groups, request.args['history_group'],
                                                                request.args.get('after'), request.args.get('version')))
                else:
                    response = private_json(**task_snapshot(items, groups, request.args.get('compact') == '1',
                                                            request.args.get('history_limits')),
                                            **({'move_undo': undo} if undo else {}), limit=TASK_LIMIT)
                c.commit()
                return response
        except LookupError as exc:
            return error(str(exc), 404)
        except (ValueError, TypeError) as exc:
            return error(str(exc), 400)
