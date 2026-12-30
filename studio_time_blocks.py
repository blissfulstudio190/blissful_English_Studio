"""The teacher's week view: open or close time for one date or every week.

Closing one date adds a row with status='blocked' to bookings, the table that also
decides student slots. Opening one date removes those rows and, outside the regular
hours, extends that date. "Every week" edits the regular hours. Lessons and unsettled
payments are never changed here. Each change can be undone until the next one.
"""
import hashlib
import json
import secrets
from collections import defaultdict
from datetime import timedelta

from flask import jsonify

import studio_request_context as context
from studio_request_context import body, error, parse_date, teacher_required
from studio_schedule import LOCATIONS, PAUSED_LOCATIONS, SCHEDULE, hm, mins, open_ranges, weekday_groups, weekly_ranges

HORIZON_DAYS = 90
LESSONS = "status IN ('pending','processing','paid','demo','review')"
# Formerly fixed in frontend/schedule.json, where nothing could list or release it.
FORMER_FIXED_BLOCKS = (('2027-01-05', 1140, 1320),)


def init_time_blocks(c):
    """Add the block source and series, and import the former fixed blocks once."""
    columns = {r['name'] for r in c.execute('PRAGMA table_info(bookings)')}
    if 'block_series' not in columns:
        c.execute("ALTER TABLE bookings ADD COLUMN block_series TEXT NOT NULL DEFAULT ''")
    if 'block_source' in columns:
        return
    # The new column marks the import as done, so a released block never returns.
    c.execute("ALTER TABLE bookings ADD COLUMN block_source TEXT NOT NULL DEFAULT ''")
    for day, start, end in FORMER_FIXED_BLOCKS:
        c.execute("""INSERT OR IGNORE INTO bookings(id,date,start,end,reason,status,created,block_source)
                     VALUES(?,?,?,?,'','blocked',?,'fixed')""",
                  (f'block_fixed_{day}_{start}', day, hm(start), hm(end), context.now().timestamp()))


def add_range(ranges, start, end):
    merged = []
    for a, b in sorted([*ranges, [start, end]]):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return merged


def cut_range(ranges, start, end):
    return [[a, b] for x, y in ranges for a, b in ((x, min(y, start)), (max(x, end), y)) if a < b]


def client_schedule(c):
    """Current hours in the shape of frontend/schedule.json. No booking or block details."""
    today = str(context.now().date())
    return dict(weekly=weekly_ranges(c),
                days={r['date']: dict(ranges=json.loads(r['ranges']) if r['ranges'] else None, location=r['location'])
                      for r in c.execute('SELECT * FROM schedule_days WHERE date>=? ORDER BY date', (today,))},
                holidays=SCHEDULE['holidays'], holidayYears=SCHEDULE['holidayYears'],
                pausedLocations=PAUSED_LOCATIONS)


def clock_label(minutes):
    hour, minute = divmod(minutes, 60)
    part = '오전' if hour < 12 else '낮' if hour == 12 else '오후' if hour < 21 else '밤'
    return f"{part} {hour % 12 or 12}시{f' {minute}분' if minute else ''}"


def hours_guide(schedule, today):
    """The regular hours shown above the public calendar."""
    names = '월화수목금토일'
    # While consecutive dates have their own hours, say when the regular ones begin.
    start = today
    while (schedule['days'].get(str(start)) or {}).get('ranges') is not None:
        start += timedelta(days=1)
    begins = '' if (start - today).days < 2 else (
        f'{start.year}년 {start.month}월부터 · ' if start.day == 1 else f'{start.month}월 {start.day}일부터 · ')
    parts = [f'<span class="home-hours-effective">{begins}KST</span>']
    for days, ranges in weekday_groups(schedule['weekly']):
        run = len(days) > 1 and days[-1] - days[0] == len(days) - 1
        label = names[days[0]] + '–' + names[days[-1]] if run else '·'.join(names[day] for day in days)
        parts.append(f"<span>{label} {', '.join(clock_label(a) + ' – ' + clock_label(b) for a, b in ranges)}</span>")
    return ''.join(parts)


def embed_schedule(page):
    """Put the current hours into the cached page: its data and the visible guide."""
    marker = '<script type="application/json" id="studioSchedule">'
    head, found, rest = page.partition(marker)
    if not found:
        return page
    with context.db() as c:
        schedule = client_schedule(c)
    data = json.dumps(schedule, ensure_ascii=False, separators=(',', ':'))
    page = head + marker + data + rest[rest.index('</script>'):]
    guide = '<div class="home-hours-guide" aria-label="수업 운영시간">'
    return page.replace(guide, guide + hours_guide(schedule, context.now().date()), 1)


def release_range(c, day, start, end, source=None):
    """Trim or split the blocks around this range. Never touches a lesson."""
    rows = c.execute("SELECT * FROM bookings WHERE date=? AND status='blocked' AND start<? AND end>? AND (? IS NULL OR block_source=?)",
                     (str(day), end, start, source, source)).fetchall()
    for row in rows:
        c.execute("DELETE FROM bookings WHERE id=? AND status='blocked'", (row['id'],))
        for left, right in ((row['start'], start), (end, row['end'])):
            if left < right:
                insert_block(c, row['date'], left, right, row['reason'], row['block_source'], row['block_series'])


def insert_block(c, day, start, end, reason, source='manual', series=''):
    c.execute("""INSERT INTO bookings(id,date,start,end,reason,status,created,block_source,block_series)
                 VALUES(?,?,?,?,?,'blocked',?,?,?)""",
              (secrets.token_hex(16), str(day), start, end, reason, context.now().timestamp(), source, series))


def set_day(c, day, ranges):
    c.execute("""INSERT INTO schedule_days(date,ranges) VALUES(?,?)
                 ON CONFLICT(date) DO UPDATE SET ranges=excluded.ranges""", (str(day), json.dumps(ranges)))


def open_day(c, day, start, end):
    release_range(c, day, hm(start), hm(end))
    ranges = open_ranges(c, day)
    extended = add_range(ranges, start, end)
    if extended != ranges:
        set_day(c, day, extended)


def close_day(c, day, start, end, reason):
    release_range(c, day, hm(start), hm(end))
    for a, b in open_ranges(c, day):
        if max(a, start) < min(b, end):
            insert_block(c, day, hm(max(a, start)), hm(min(b, end)), reason)


def change_week(c, day, start, end, opening):
    """Edit the regular hours and this date. Other dates with their own hours keep them."""
    weekday = day.weekday()
    ranges = json.loads(c.execute('SELECT ranges FROM schedule_weekly WHERE weekday=?', (weekday,)).fetchone()[0])
    ranges = add_range(ranges, start, end) if opening else cut_range(ranges, start, end)
    c.execute('UPDATE schedule_weekly SET ranges=? WHERE weekday=?', (json.dumps(ranges), weekday))
    own = c.execute('SELECT ranges FROM schedule_days WHERE date=?', (str(day),)).fetchone()
    if own and own['ranges']:
        own = json.loads(own['ranges'])
        set_day(c, day, add_range(own, start, end) if opening else cut_range(own, start, end))
    # Closed regular hours need no block on this date; opened ones must not leave one.
    release_range(c, day, hm(start), hm(end))
    if opening:
        for date in same_weekday(day):
            release_range(c, date, hm(start), hm(end), 'weekly')


def same_weekday(day):
    today = context.now().date()
    first = today + timedelta(days=(day.weekday() - today.weekday()) % 7)
    return [date for date in (first + timedelta(weeks=n) for n in range(HORIZON_DAYS // 7 + 1))
            if date <= today + timedelta(days=HORIZON_DAYS)]


def exceptions(c, day, start, end, opening):
    """Other dates of this weekday that still differ from the new regular hours."""
    kept = []
    for date in same_weekday(day):
        ranges = open_ranges(c, date)
        if opening:
            blocked = c.execute("SELECT 1 FROM bookings WHERE date=? AND status='blocked' AND start<? AND end>?",
                                (str(date), hm(end), hm(start))).fetchone()
            differs = blocked or not any(a <= start and end <= b for a, b in ranges)
        else:
            differs = any(a < end and b > start for a, b in ranges)
        if differs:
            kept.append(str(date))
    return kept


def snapshot(c):
    today = str(context.now().date())
    return dict(weekly=[list(r) for r in c.execute('SELECT weekday,ranges FROM schedule_weekly ORDER BY weekday')],
                days=[list(r) for r in c.execute('SELECT date,ranges,location FROM schedule_days WHERE date>=? ORDER BY date', (today,))],
                blocks=[list(r) for r in c.execute("""SELECT id,date,start,end,reason,created,block_source,block_series
                                                      FROM bookings WHERE status='blocked' AND date>=? ORDER BY id""", (today,))])


def fingerprint(state):
    return hashlib.sha256(json.dumps(state, ensure_ascii=False).encode()).hexdigest()


def restore(c, state):
    today = str(context.now().date())
    c.execute('DELETE FROM schedule_weekly')
    c.executemany('INSERT INTO schedule_weekly VALUES(?,?)', state['weekly'])
    c.execute('DELETE FROM schedule_days WHERE date>=?', (today,))
    c.executemany('INSERT OR REPLACE INTO schedule_days VALUES(?,?,?)', state['days'])
    c.execute("DELETE FROM bookings WHERE status='blocked' AND date>=?", (today,))
    c.executemany("""INSERT INTO bookings(id,date,start,end,reason,created,block_source,block_series,status)
                     VALUES(?,?,?,?,?,?,?,?,'blocked')""", state['blocks'])


def requested_times(data):
    times = data.get('times')
    if not isinstance(times, list) or not 1 <= len(times) <= 200:
        raise ValueError('Choose a time.')
    by_day = defaultdict(list)
    for x in times:
        if not isinstance(x, dict):
            raise ValueError('Choose a time.')
        day, start, end = parse_date(x.get('date', '')), mins(x.get('start', '')), mins(x.get('end', ''))
        if start >= end or start % 30 or end % 30:
            raise ValueError('Choose a time.')
        by_day[day].append([start, end])
    out = []
    for day, ranges in sorted(by_day.items()):
        merged = []
        for start, end in ranges:
            merged = add_range(merged, start, end)
        out += [(day, start, end) for start, end in merged]
    return out


def apply_change(c, times, opening, weekly, reason):
    """Return the lessons outside the new regular hours and the dates kept as exceptions."""
    lessons, kept = {}, set()
    for day, start, end in times:
        if not weekly:
            if c.execute(f'SELECT 1 FROM bookings WHERE date=? AND start<? AND end>? AND {LESSONS}',
                         (str(day), hm(end), hm(start))).fetchone():
                raise LookupError
            open_day(c, day, start, end) if opening else close_day(c, day, start, end, reason)
            continue
        change_week(c, day, start, end, opening)
        kept.update(exceptions(c, day, start, end, opening))
        if not opening:
            for date in same_weekday(day):
                for row in c.execute(f"""SELECT id,date,start,end FROM bookings WHERE date=? AND start<? AND end>?
                                         AND {LESSONS} ORDER BY start""", (str(date), hm(end), hm(start))):
                    lessons[row['id']] = dict(row)
    return dict(lessons=sorted(lessons.values(), key=lambda r: (r['date'], r['start'])), kept=sorted(kept))


def save(change):
    """Run one change in a transaction and keep the state before it for undo."""
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        context.expire(c)
        before = snapshot(c)
        result = change(c) or {}
        token = fingerprint(snapshot(c))
        c.execute('INSERT OR REPLACE INTO schedule_undo VALUES(1,?,?)', (token, json.dumps(before, ensure_ascii=False)))
        result.update(schedule=client_schedule(c), undo=token)
        c.commit()
    return jsonify(result)


def register_routes(app):
    @app.get('/api/admin/availability')
    @teacher_required('Admin login required.', status=401)
    def availability():
        with context.db() as c:
            return jsonify(client_schedule(c))

    @app.post('/api/admin/availability')
    @teacher_required('Admin login required.', status=401)
    def change_availability():
        try:
            x = body()
            times, opening, scope = requested_times(x), x.get('open'), x.get('scope')
            if not isinstance(opening, bool) or scope not in ('date', 'week'):
                raise ValueError('Invalid change.')
            reason = str(x.get('reason') or '')[:100]
            return save(lambda c: apply_change(c, times, opening, scope == 'week', reason))
        except LookupError:
            return error('이미 예약된 시간이 있어요.', 409)
        except (ValueError, TypeError) as exc:
            return error(str(exc))

    @app.post('/api/admin/availability/location')
    @teacher_required('Admin login required.', status=401)
    def change_location():
        try:
            x = body()
            day, location = parse_date(x.get('date', '')), x.get('location')
            if location is not None and location not in LOCATIONS:
                raise ValueError('수업 장소를 확인해 주세요.')
            if location in PAUSED_LOCATIONS:
                raise ValueError(f'{LOCATIONS[location]} 대면 수업은 현재 예약을 받지 않습니다.')

            def change(c):
                c.execute("""INSERT INTO schedule_days(date,location) VALUES(?,?)
                             ON CONFLICT(date) DO UPDATE SET location=excluded.location""", (str(day), location))
                rows = c.execute(f"""SELECT id,date,start,end FROM bookings WHERE date=? AND lesson_mode='in_person'
                                     AND ? IS NOT NULL AND lesson_location<>? AND {LESSONS} ORDER BY start""",
                                 (str(day), location, location))
                return dict(lessons=[dict(r) for r in rows], kept=[])
            return save(change)
        except (ValueError, TypeError) as exc:
            return error(str(exc))

    @app.post('/api/admin/availability/undo')
    @teacher_required('Admin login required.', status=401)
    def undo():
        try:
            token = body().get('undo')
        except ValueError as exc:
            return error(str(exc))
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            saved = c.execute('SELECT * FROM schedule_undo').fetchone()
            # A later change from another device must not be lost.
            if not saved or saved['token'] != token or fingerprint(snapshot(c)) != token:
                c.rollback()
                return error('이후에 변경된 내용이 있어 되돌릴 수 없어요.', 409)
            restore(c, json.loads(saved['state']))
            c.execute('DELETE FROM schedule_undo')
            c.commit()
            return jsonify(schedule=client_schedule(c))
