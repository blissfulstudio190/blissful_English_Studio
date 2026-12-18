"""Validate and apply explicit recurring-task settings; no inference from task text."""

TASK_CATEGORIES = ('', 'read', 'listen', 'shadow', 'write')


def recurrence_changed(item, category, repeat, automatic):
    return (repeat != item.get('repeat_daily', False)
            or automatic != item.get('auto_activity', False)
            or (repeat and category != item.get('category', '')))


def validate_recurrence(item, category, repeat, automatic):
    if type(repeat) is not bool or type(automatic) is not bool:
        raise ValueError('반복 및 자동 완료 설정을 확인해 주세요.')
    if item.get('note_id') and (repeat or automatic):
        raise ValueError('숙제는 제출 또는 직접 완료할 수 있습니다.')
    if repeat and item.get('deadline'):
        raise ValueError('매일 반복과 마감일은 함께 설정할 수 없습니다.')
    if automatic and (not repeat or not category):
        raise ValueError('자동 완료는 학습 유형을 선택한 매일 반복 할 일에만 설정할 수 있습니다.')


def update_task_settings(c, owner, item, payload, ident=None):
    """Recurrence and automatic completion are opt-in; never infer from the text."""
    category = payload.get('category', item.get('category', ''))
    if not isinstance(category, str) or category not in TASK_CATEGORIES:
        raise ValueError('학습 유형을 확인해 주세요.')
    repeat = payload.get('repeat_daily', item.get('repeat_daily', False))
    automatic = payload.get('auto_activity', item.get('auto_activity', False))
    validate_recurrence(item, category, repeat, automatic)
    if automatic and c.execute("""SELECT 1 FROM studio_items WHERE owner=? AND kind=? AND id<>?
            AND json_extract(payload,'$.auto_activity')=1 AND json_extract(payload,'$.category')=?""",
            (owner, 'learning_task', ident or '', category)).fetchone():
        raise ValueError('같은 학습 유형의 자동 완료 할 일이 이미 있습니다.')
    if recurrence_changed(item, category, repeat, automatic):
        item.pop('completion_day', None)
        item['done'] = False
    item.update(category=category, repeat_daily=repeat, auto_activity=automatic)
    if repeat:
        item['expired'] = False
