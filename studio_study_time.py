"""Owner-scoped active study time, stored as seconds per calendar day and area.

Only the area name and a duration are kept, never the text, document or post.
"""
from flask import request

import studio_request_context as context
from studio_garden_routes import award_reader
from studio_http import private_json

STUDY_AREAS = ('journal', 'community', 'reader', 'speaking', 'notebook', 'materials', 'notes')
# The browser reports about once a minute. Longer claims are cut to this length.
MAX_REPORT_SECONDS = 120
CLOCK_SLACK_SECONDS = 5


def init_study_time(c):
    c.execute("""CREATE TABLE IF NOT EXISTS study_time(
        owner TEXT NOT NULL, day TEXT NOT NULL, area TEXT NOT NULL,
        seconds INTEGER NOT NULL, updated REAL NOT NULL, PRIMARY KEY(owner,day,area))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS study_time_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM study_time WHERE owner=OLD.id; END""")


def record_study_time(c, owner, area, seconds, current):
    """Add time inside the caller's write transaction and return the credited seconds.

    Credit never exceeds the clock time since the previous report, so two open
    tabs or a repeated request cannot count the same minutes twice.
    """
    if area not in STUDY_AREAS or type(seconds) is not int or seconds < 1:
        raise ValueError('학습 시간을 확인해 주세요.')
    stamp = current.timestamp()
    last = c.execute('SELECT MAX(updated) FROM study_time WHERE owner=?', (owner,)).fetchone()[0]
    credit = min(seconds, MAX_REPORT_SECONDS)
    if last is not None:
        credit = min(credit, int(max(0, stamp - last)) + CLOCK_SLACK_SECONDS)
    c.execute("""INSERT INTO study_time(owner,day,area,seconds,updated) VALUES(?,?,?,?,?)
        ON CONFLICT(owner,day,area) DO UPDATE SET seconds=seconds+excluded.seconds,updated=excluded.updated""",
              (owner, current.date().isoformat(), area, credit, stamp))
    return credit


def study_time_rows(c, owner, start, day):
    """Older fixture databases may omit the table; treat it as empty."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_time'").fetchone():
        return []
    return c.execute('SELECT day,area,seconds FROM study_time WHERE owner=? AND day>=? AND day<=?',
                     (owner, start, day)).fetchall()


def register_routes(app):
    @app.post('/api/learning/study-time')
    def study_time():
        with context.db() as c:
            owner = context.learning_member_id(c)
            if not owner:
                return context.error('Member sign-in required.', 403)
            data = context.body()
            try:
                c.execute('BEGIN IMMEDIATE')
                credit = record_study_time(c, owner, data.get('area'), data.get('seconds'), context.now())
                if data.get('area') == 'reader':
                    award_reader(c, owner, context.now().date().isoformat())
                c.commit()
            except ValueError as exc:
                return context.error(str(exc), 400)
            return private_json(credited=credit)
