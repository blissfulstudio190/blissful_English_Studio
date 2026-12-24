"""Teacher time blocks: rows in bookings with status='blocked'.

Every block lives in the bookings table, which also decides the slots students
can book. The list, the teacher calendar and availability therefore always agree,
and anything that closes a time can be released from the admin screen.
"""
import secrets
from datetime import timedelta

from flask import jsonify

import studio_request_context as context
from studio_request_context import body, error, parse_date, teacher_required
from studio_schedule import hm, mins

MAX_WEEKS = 13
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


def requested_range(data):
    day, start, end = parse_date(data.get('date', '')), data.get('start', ''), data.get('end', '')
    if mins(start) >= mins(end):
        raise ValueError('End time must follow start time.')
    return day, start, end


def add_blocks(c, day, start, end, reason, weeks):
    """Insert one block per week. The caller rolls back when any week is taken."""
    series = secrets.token_hex(16) if weeks > 1 else ''
    for week in range(weeks):
        date = str(day + timedelta(weeks=week))
        if context.overlaps(c, date, start, end):
            return date
        c.execute("""INSERT INTO bookings(id,date,start,end,reason,status,created,block_source,block_series)
                     VALUES(?,?,?,?,?,'blocked',?,?,?)""",
                  (secrets.token_hex(16), date, start, end, reason, context.now().timestamp(),
                   'weekly' if series else 'manual', series))
    return None


def release_range(c, day, start, end):
    """Open this range only: trim or split the blocks around it and never touch bookings."""
    rows = c.execute("SELECT * FROM bookings WHERE date=? AND status='blocked' AND start<? AND end>?",
                     (str(day), end, start)).fetchall()
    for row in rows:
        c.execute("DELETE FROM bookings WHERE id=? AND status='blocked'", (row['id'],))
        for left, right in ((row['start'], start), (end, row['end'])):
            if left < right:
                c.execute("""INSERT INTO bookings(id,date,start,end,reason,status,created,block_source,block_series)
                             VALUES(?,?,?,?,?,'blocked',?,?,?)""",
                          (secrets.token_hex(16), row['date'], left, right, row['reason'], row['created'],
                           row['block_source'], row['block_series']))
    return len(rows)


def release_series(c, series):
    """Open the remaining weeks of one repeated block."""
    return c.execute("DELETE FROM bookings WHERE block_series=? AND status='blocked' AND date>=?",
                     (series, str(context.now().date()))).rowcount


def register_routes(app):
    @app.post('/api/admin/block')
    @teacher_required('Incorrect admin key.', status=401)
    def block():
        try:
            x = body()
            day, start, end = requested_range(x)
            weeks = int(x.get('weeks') or 1)
            if not 1 <= weeks <= MAX_WEEKS:
                raise ValueError('Choose 1 to 13 weeks.')
            parse_date(str(day + timedelta(weeks=weeks - 1)))
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                context.expire(c)
                taken = add_blocks(c, day, start, end, str(x.get('reason') or '')[:100], weeks)
                if taken:
                    c.rollback()
                    return error(('' if weeks == 1 else taken + ': ')
                                 + 'This overlaps an existing booking or block.', 409)
                c.commit()
            return jsonify(ok=True)
        except (ValueError, TypeError) as exc:
            return error(str(exc))

    @app.post('/api/admin/unblock')
    @teacher_required('Incorrect admin key.', status=401)
    def unblock():
        try:
            x = body()
            series = x.get('series')
            if series is not None and (not isinstance(series, str) or not series):
                raise ValueError('Invalid block.')
            target = None if series else requested_range(x)
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                released = release_series(c, series) if series else release_range(c, *target)
                c.commit()
            if not released:
                return error('No blocked time to release.', 409)
            return jsonify(ok=True, released=released)
        except (ValueError, TypeError) as exc:
            return error(str(exc))
