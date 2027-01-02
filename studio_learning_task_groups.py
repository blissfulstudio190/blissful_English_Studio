"""Private checklist groups; reuse studio_items and the task write transaction."""
import re

from studio_items import studio_read, studio_save, studio_text

GROUP_KIND = 'learning_task_group'
GROUP_LIMIT = 30


def task_groups(c, owner):
    rows = studio_read(c, GROUP_KIND, owner, limit=GROUP_LIMIT)
    return [dict(id=r['id'], name=r['name'], color=r['color'], position=r['position'])
            for r in sorted(rows, key=lambda r: (r['position'], r['id']))]


def validate_task_group(c, owner, ident):
    if ident is None or ident == '':
        return None
    if not isinstance(ident, str) or len(ident) > 100:
        raise ValueError('그룹을 확인해 주세요.')
    if not c.execute('SELECT 1 FROM studio_items WHERE kind=? AND owner=? AND id=?',
                     (GROUP_KIND, owner, ident)).fetchone():
        raise LookupError('그룹을 찾을 수 없어요.')
    return ident


def task_color(value):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('색상을 확인해 주세요.')
    return value.lower()


def change_task_group(c, owner, payload, task_kind):
    groups = task_groups(c, owner)
    action = payload['action']
    if action == 'group_add':
        if len(groups) >= GROUP_LIMIT:
            raise ValueError('그룹은 최대 30개까지 만들 수 있어요.')
        group = {'position': max((r['position'] for r in groups), default=-1) + 1}
        ident = None
    else:
        ident = validate_task_group(c, owner, studio_text(payload, 'id', 100))
        group = next(r for r in groups if r['id'] == ident)
        if action == 'group_delete':
            # Include pending undo records so restoring a task cannot reference a deleted group.
            c.execute("UPDATE studio_items SET payload=json_remove(payload,'$.group_id') "
                      "WHERE kind=? AND owner=? AND json_extract(payload,'$.group_id')=?",
                      (task_kind, owner, ident))
            c.execute('DELETE FROM studio_items WHERE kind=? AND owner=? AND id=?',
                      (GROUP_KIND, owner, ident))
            return
        if action == 'group_move':
            step = payload.get('step')
            if type(step) is not int or step not in (-1, 1):
                raise ValueError('그룹 순서를 확인해 주세요.')
            index = groups.index(group)
            if 0 <= index + step < len(groups):
                groups[index], groups[index + step] = groups[index + step], groups[index]
                for position, row in enumerate(groups):
                    c.execute("UPDATE studio_items SET payload=json_set(payload,'$.position',?) "
                              "WHERE kind=? AND owner=? AND id=?",
                              (position, GROUP_KIND, owner, row['id']))
            return
    name = studio_text(payload, 'name', 80)
    color = task_color(payload.get('color'))
    if color is None:
        raise ValueError('그룹 색상을 선택해 주세요.')
    studio_save(c, GROUP_KIND, owner, dict(name=name, color=color, position=group['position']), ident)
