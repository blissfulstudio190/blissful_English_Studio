"""Shared learning periods and 5R cohorts, all on the Seoul calendar."""
from datetime import datetime, timedelta, timezone
import re


# Studio records normally carry seconds; historical records may use milliseconds.
_SEOUL = timezone(timedelta(hours=9))
REVIEW_DAY_SQL = "strftime('%Y-%m-%d',CASE WHEN i.created>=1000000000000 THEN i.created/1000.0 ELSE i.created END,'unixepoch','+9 hours')"


def period_starts(today):
    """First day of each current period. A week runs from Monday to Sunday."""
    return dict(today=today.isoformat(), this_week=(today-timedelta(days=today.weekday())).isoformat(),
                month=today.replace(day=1).isoformat())


def default_period(today):
    """Open the month on its last day, the week on Sunday, and today otherwise."""
    if (today+timedelta(days=1)).day == 1:
        return 'month'
    return 'this_week' if today.weekday() == 6 else 'today'


def review_day(created):
    try:
        stamp = float(created)
        if stamp >= 1e12:
            stamp /= 1000
        return datetime.fromtimestamp(stamp, _SEOUL).strftime('%Y-%m-%d')
    except (ValueError, TypeError, OverflowError, OSError):
        return ''


def parse_review_period(value):
    if value in ('all', 'today', 'this_week', 'month'):
        return value
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', value) or value.startswith('0000'):
        raise ValueError('학습 기간을 확인해 주세요.')
    return value


def in_review_period(period, saved, reviewed, starts):
    """Current periods hold items saved or reviewed in them; a past month, items saved in it."""
    if period == 'all':
        return True
    if period in starts:
        return max(saved or '', reviewed or '') >= starts[period]
    return saved[:7] == period


def review_cohorts(rows, today):
    """Rows contain (save day, last review day, current 5R stage, count)."""
    starts = period_starts(today)
    result = {key: [0] * 5 for key in ('all', *starts)}
    for saved, reviewed, stage, count in rows:
        for key in ('all', *starts):
            if in_review_period(key, saved, reviewed, starts):
                result[key][stage] += count
        if saved:
            result.setdefault(saved[:7], [0] * 5)[stage] += count
    return result


def review_months(cohorts):
    return sorted((key for key in cohorts if re.fullmatch(r'[0-9]{4}-[0-9]{2}', key)), reverse=True)
