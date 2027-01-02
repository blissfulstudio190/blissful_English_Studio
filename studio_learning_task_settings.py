"""Validate explicit recurrence and calculate its period on the Seoul calendar."""
from datetime import date, timedelta

TASK_CATEGORIES = ('', 'read', 'listen', 'shadow', 'write')


def repeat_days(item):
    return item.get('repeat_days') or []


def is_recurring(item):
    return bool(item.get('repeat_daily') or repeat_days(item))


def recurrence_start(item, day):
    if item.get('repeat_daily'):
        return day
    days = repeat_days(item)
    if not days:
        return None
    current = date.fromisoformat(day)
    return (current - timedelta(days=min((current.weekday()-d) % 7 for d in days))).isoformat()


def validate_recurrence(item, repeat, days=None):
    if type(repeat) is not bool:
        raise ValueError('반복 설정을 확인해 주세요.')
    if days is None:
        days = []
    if (not isinstance(days, list) or len(days) > 7
            or any(type(d) is not int or not 0 <= d <= 6 for d in days)
            or len(set(days)) != len(days) or (repeat and days)):
        raise ValueError('반복 요일을 확인해 주세요.')
    if item.get('note_id') and (repeat or days):
        raise ValueError('숙제는 제출 또는 직접 완료할 수 있습니다.')
    if (repeat or days) and item.get('deadline'):
        raise ValueError('반복과 마감일은 함께 설정할 수 없습니다.')


def update_task_settings(item, payload):
    """Opt-in recurrence; retain earlier categories and daily settings for old clients."""
    category = payload.get('category', item.get('category', ''))
    if not isinstance(category, str) or category not in TASK_CATEGORIES:
        raise ValueError('학습 유형을 확인해 주세요.')
    repeat = payload.get('repeat_daily', item.get('repeat_daily', False))
    days = payload.get('repeat_days', [] if payload.get('repeat_daily') is True else repeat_days(item))
    validate_recurrence(item, repeat, days)
    days = sorted(days)
    if (repeat != item.get('repeat_daily', False) or days != repeat_days(item)
            or ((repeat or days) and category != item.get('category', ''))):
        item.pop('completion_day', None)
        item.pop('completed_at', None)
        item['done'] = False
    item.pop('auto_activity', None)
    item.update(category=category, repeat_daily=repeat, repeat_days=days)
    if repeat or days:
        item['expired'] = False
