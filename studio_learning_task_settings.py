"""Validate and apply explicit recurring-task settings; no inference from task text."""

TASK_CATEGORIES = ('', 'read', 'listen', 'shadow', 'write')


def validate_recurrence(item, repeat):
    if type(repeat) is not bool:
        raise ValueError('반복 설정을 확인해 주세요.')
    if item.get('note_id') and repeat:
        raise ValueError('숙제는 제출 또는 직접 완료할 수 있습니다.')
    if repeat and item.get('deadline'):
        raise ValueError('매일 반복과 마감일은 함께 설정할 수 없습니다.')


def update_task_settings(item, payload):
    """Recurrence is opt-in. Earlier automatic-completion settings are ignored and dropped."""
    category = payload.get('category', item.get('category', ''))
    if not isinstance(category, str) or category not in TASK_CATEGORIES:
        raise ValueError('학습 유형을 확인해 주세요.')
    repeat = payload.get('repeat_daily', item.get('repeat_daily', False))
    validate_recurrence(item, repeat)
    if repeat != item.get('repeat_daily', False) or (repeat and category != item.get('category', '')):
        item.pop('completion_day', None)
        item['done'] = False
    item.pop('auto_activity', None)
    item.update(category=category, repeat_daily=repeat)
    if repeat:
        item['expired'] = False
