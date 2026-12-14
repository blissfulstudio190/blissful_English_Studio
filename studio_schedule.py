"""Single source of truth for booking hours and in-person locations.

December 15–31, 2026 is a temporary override. Published Korean public
holidays are display-only, based on the 2026/2027 official calendar
announcements (including the 2026 Labor/Constitution Day changes).
Update holiday dates annually when new official calendars are published.
"""
from datetime import date
import json
from pathlib import Path

SCHEDULE = json.loads((Path(__file__).resolve().parent / 'frontend' / 'schedule.json').read_text(encoding='utf-8'))
WEEKLY_HOURS = tuple(tuple(x) for x in SCHEDULE['weekly'])

def hours(d):
    override = SCHEDULE['overrides'].get(d.isoformat())
    return tuple(override['hours']) if override else WEEKLY_HOURS[d.weekday()]

def restricted_location(d):
    day=str(d)
    override=SCHEDULE['overrides'].get(day)
    if override:
        return override['location']
    return next((r['location'] for r in SCHEDULE['locationRestrictions'] if r['start']<=day<=r['end']),None)

def is_blocked(d,start,end):
    return any(a<end and b>start for a,b in SCHEDULE['blockedTimes'].get(str(d),[]))

def lesson_location(d,mode,requested=None):
    if mode=='online': return 'online'
    day=date.fromisoformat(str(d))
    restriction=restricted_location(day)
    if requested not in (None,'','yeongdeungpo','bangbae'):
        raise ValueError('수업 장소를 확인해 주세요.')
    if restriction:
        if requested and requested!=restriction:
            raise ValueError('해당 날짜에는 영등포 대면 수업만 가능합니다.')
        return restriction
    return requested or 'yeongdeungpo'
