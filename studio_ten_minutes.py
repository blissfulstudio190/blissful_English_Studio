"""One closing record a day for 오늘의 10분: which kinds of steps were done and whether all were.

No answers, text or streaks are kept. Reviews, homework and recordings stay with their owners.
"""
import studio_request_context as context
from studio_http import private_json

# Step kinds in the order the card lists them, with the largest count each can show.
STEP_LIMITS = dict(words=3, homework=1, mistakes=2, speak=1)


def init_ten_minutes(c):
    c.execute("""CREATE TABLE IF NOT EXISTS ten_minute_days(
        owner TEXT NOT NULL, day TEXT NOT NULL,
        words INTEGER NOT NULL DEFAULT 0, homework INTEGER NOT NULL DEFAULT 0,
        mistakes INTEGER NOT NULL DEFAULT 0, speak INTEGER NOT NULL DEFAULT 0,
        finished INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS ten_minute_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM ten_minute_days WHERE owner=OLD.id; END""")


def ten_minute_day(c, owner, day):
    row = c.execute('SELECT * FROM ten_minute_days WHERE owner=? AND day=?', (owner, day)).fetchone()
    if not row:
        return None
    return dict(finished=bool(row['finished']),
                steps=[dict(kind=kind, count=row[kind]) for kind in STEP_LIMITS if row[kind]])


def reviewed_on(c, owner, day, mistakes, homework_saved):
    """Whether the member reviewed an expression or correction, or completed the latest homework, on this day."""
    return bool(any(item.get('last_review') == day for item in mistakes)
                or str((homework_saved or {}).get('completed_at') or '').startswith(day)
                or c.execute("""SELECT 1 FROM vocab_review_schedule v JOIN studio_items i ON i.id=v.item_id
                    WHERE i.owner=? AND i.kind='vocab' AND v.last_review=? LIMIT 1""", (owner, day)).fetchone())


def record_ten_minutes(c, owner, steps, finished, current):
    """Merge into the day inside the caller's transaction. Repeats change nothing and a finished day stays finished."""
    if type(finished) is not bool or not isinstance(steps, list) or not 1 <= len(steps) <= len(STEP_LIMITS):
        raise ValueError('학습 기록을 확인해 주세요.')
    counts = dict.fromkeys(STEP_LIMITS, 0)
    for step in steps:
        kind, count = (step.get('kind'), step.get('count')) if isinstance(step, dict) else (None, None)
        if not isinstance(kind, str) or kind not in STEP_LIMITS or type(count) is not int or not 1 <= count <= STEP_LIMITS[kind]:
            raise ValueError('학습 기록을 확인해 주세요.')
        counts[kind] = count
    day = current.date().isoformat()
    c.execute("""INSERT INTO ten_minute_days(owner,day,words,homework,mistakes,speak,finished,updated) VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(owner,day) DO UPDATE SET words=MAX(words,excluded.words),homework=MAX(homework,excluded.homework),
        mistakes=MAX(mistakes,excluded.mistakes),speak=MAX(speak,excluded.speak),
        finished=MAX(finished,excluded.finished),updated=excluded.updated""",
              (owner, day, *counts.values(), int(finished), current.timestamp()))
    return ten_minute_day(c, owner, day)


def register_routes(app):
    @app.post('/api/learning/ten-minutes')
    def ten_minutes():
        with context.db() as c:
            owner = context.learning_member_id(c)
            if not owner:
                return context.error('Member sign-in required.', 403)
            data = context.body()
            try:
                c.execute('BEGIN IMMEDIATE')
                record = record_ten_minutes(c, owner, data.get('steps'), data.get('finished'), context.now())
                c.commit()
            except ValueError as exc:
                return context.error(str(exc), 400)
            return private_json(ten_minutes=record)
