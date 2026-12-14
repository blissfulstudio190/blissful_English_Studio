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

def lesson_location(d,mode):
    if mode=='online': return 'online'
    day=date.fromisoformat(str(d))
    override=SCHEDULE['overrides'].get(day.isoformat())
    return override['location'] if override else SCHEDULE['locations'][day.weekday()]
