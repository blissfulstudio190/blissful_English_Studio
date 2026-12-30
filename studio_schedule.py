"""Opening hours, in-person locations and bookable slots.

The teacher edits opening hours in the week view, so the database holds them:
schedule_weekly has the regular week and schedule_days the exceptions. A day row
with null ranges keeps the regular hours. frontend/schedule.json supplies the
first values for a new table, and the display-only Korean public holidays. Update
the holiday dates annually when new official calendars are published.
pausedLocations there lists places closed to new lessons; empty it to reopen them.
"""
from datetime import date, datetime, time, timedelta
import json
import re
from pathlib import Path

SCHEDULE = json.loads((Path(__file__).resolve().parent / 'frontend' / 'schedule.json').read_text(encoding='utf-8'))
LOCATIONS = {'yeongdeungpo': '영등포', 'bangbae': '방배'}
PAUSED_LOCATIONS = SCHEDULE.get('pausedLocations', [])


def init_schedule(c):
    """Create the schedule tables and copy the original hours once."""
    c.execute('BEGIN IMMEDIATE')  # Two workers can start together.
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schedule_weekly'").fetchone():
        c.execute('COMMIT')
        return
    c.execute('CREATE TABLE IF NOT EXISTS schedule_days(date TEXT PRIMARY KEY,ranges TEXT,location TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS schedule_undo(id INTEGER PRIMARY KEY CHECK(id=1),token TEXT NOT NULL,state TEXT NOT NULL)')
    c.executemany('INSERT OR IGNORE INTO schedule_days VALUES(?,?,?)',
                  [(day, json.dumps(x['ranges']) if x['ranges'] is not None else None, x['location'])
                   for day, x in SCHEDULE['days'].items()])
    c.execute('CREATE TABLE schedule_weekly(weekday INTEGER PRIMARY KEY,ranges TEXT NOT NULL)')
    c.executemany('INSERT INTO schedule_weekly VALUES(?,?)',
                  [(weekday, json.dumps(ranges)) for weekday, ranges in enumerate(SCHEDULE['weekly'])])
    c.execute('COMMIT')


def open_ranges(db, day):
    """Opening hours of one date as sorted, separate [start, end] minutes."""
    row = db.execute("""SELECT COALESCE((SELECT ranges FROM schedule_days WHERE date=?),
                                        (SELECT ranges FROM schedule_weekly WHERE weekday=?))""",
                     (str(day), day.weekday())).fetchone()
    return json.loads(row[0])


def weekly_ranges(db):
    return [json.loads(row[0]) for row in db.execute('SELECT ranges FROM schedule_weekly ORDER BY weekday')]


def weekday_groups(weekly):
    """Weekdays (0 is Monday) that share the same opening hours. Closed days are left out."""
    groups = {}
    for weekday, ranges in enumerate(weekly):
        if ranges:
            groups.setdefault(json.dumps(ranges), []).append(weekday)
    return [(days, json.loads(ranges)) for ranges, days in groups.items()]


def within_hours(db, day, start, end):
    return any(a <= start and end <= b for a, b in open_ranges(db, day))


def restricted_location(db, d):
    row = db.execute('SELECT location FROM schedule_days WHERE date=?', (str(d),)).fetchone()
    return row[0] if row else None


def hm(minutes):
    return f'{minutes // 60:02}:{minutes % 60:02}'


def mins(s):
    if not isinstance(s,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',s): raise ValueError('Invalid time.')
    h,m=map(int,s.split(':')); return 60*h+m


def occupied_intervals(db, day, start, end, exclude):
    return db.execute("""SELECT start,end FROM bookings WHERE date=? AND start<? AND end>? AND id<>?
                         AND status IN ('pending','processing','paid','demo','blocked','review')""",
                      (str(day), end, start, exclude))


def available_slots(db, day, duration, exclude, earliest):
    midnight = datetime.combine(day, time.min, tzinfo=earliest.tzinfo)
    candidates = [(hm(t), hm(t + duration)) for opening, closing in open_ranges(db, day)
                  for t in range(opening, closing - duration + 1, 30)
                  if midnight + timedelta(minutes=t) >= earliest]
    if not candidates:
        return []
    busy = list(occupied_intervals(db, day, candidates[0][0], candidates[-1][1], exclude))
    return [start for start, end in candidates
            if not any(start < booked_end and end > booked_start for booked_start, booked_end in busy)]


def lesson_location(db,d,mode,requested=None,kept=None):
    """The place of one lesson. A lesson already booked at a paused place (kept) may stay there."""
    if mode=='online': return 'online'
    restriction=restricted_location(db,date.fromisoformat(str(d)))
    if requested not in (None,'',*LOCATIONS):
        raise ValueError('수업 장소를 확인해 주세요.')
    if restriction:
        if requested and requested!=restriction:
            raise ValueError(f'해당 날짜에는 {LOCATIONS[restriction]} 대면 수업만 가능합니다.')
    place=restriction or requested or 'yeongdeungpo'
    if place in PAUSED_LOCATIONS and place!=kept:
        raise ValueError(f'{LOCATIONS[place]} 대면 수업은 현재 예약을 받지 않습니다. 다른 수업 방식을 선택해 주세요.')
    return place
