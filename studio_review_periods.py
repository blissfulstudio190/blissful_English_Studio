"""5R cohorts by the original notebook save month (Seoul calendar)."""
from datetime import datetime, timedelta, timezone
import re


# Studio records normally carry seconds; historical records may use milliseconds.
_SEOUL = timezone(timedelta(hours=9))
REVIEW_MONTH_SQL = "strftime('%Y-%m',CASE WHEN i.created>=1000000000000 THEN i.created/1000.0 ELSE i.created END,'unixepoch','+9 hours')"


def review_month(created):
    try:
        stamp = float(created)
        if stamp >= 1e12:
            stamp /= 1000
        return datetime.fromtimestamp(stamp, _SEOUL).strftime('%Y-%m')
    except (ValueError, TypeError, OverflowError, OSError):
        return ''


def parse_review_month(value):
    if value == 'all':
        return value
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', value) or value.startswith('0000'):
        raise ValueError('학습 기간을 확인해 주세요.')
    return value


def review_cohorts(rows):
    """Rows contain (original save month, current 5R stage, count)."""
    result = {'all': [0] * 5}
    for month, stage, count in rows:
        result['all'][stage] += count
        if month:
            result.setdefault(month, [0] * 5)[stage] += count
    return result


def review_months(cohorts):
    return sorted((key for key in cohorts if key != 'all'), reverse=True)
