"""Account-scoped speaking exercise rotation. No recording or text storage."""
import json
import re


# Accept only the key shapes emitted by the two builders, including the
# legacy difficulty bands and the new common comparison and opinion pools.
HISTORY_KEY = re.compile(
    r'(?:opic:(?:topic:[a-z]{1,24}:|(?:comparison|opinion):(?:shared|[012]):|role:|related:)'
    r'[0-9]{1,3}|toss:(?:(?:read|info|response|opinion):[0-9]{1,3}|picture:[a-z0-9-]{1,32}))'
)


def valid_history(exam, *groups):
    for group in groups:
        if not isinstance(group, list) or len(group) > 1024:
            return False
        for key in group:
            if not isinstance(key, str) or not key.startswith(exam + ':') or not HISTORY_KEY.fullmatch(key):
                return False
    return True


def merge_history(c, student_id, exam, seed, pending):
    """Merge a device snapshot and new exposures under one SQLite write lock."""
    c.execute("""CREATE TABLE IF NOT EXISTS speaking_question_history (
        student_id TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        exam TEXT NOT NULL, entries TEXT NOT NULL,
        PRIMARY KEY(student_id, exam))""")
    # The app connection uses autocommit. Lock before reading the last snapshot
    # so submissions from a phone and a desktop cannot overwrite each other.
    c.execute('BEGIN IMMEDIATE')
    row = c.execute('SELECT entries FROM speaking_question_history WHERE student_id=? AND exam=?',
                    (student_id, exam)).fetchone()
    previous = json.loads(row[0]) if row else []
    # Browser history fills gaps without moving older entries ahead of server records.
    recent = list(dict.fromkeys(reversed(seed + previous + pending)))[:1024][::-1]
    # Opening an exam with no pending changes should not rewrite the row.
    if recent != previous:
        c.execute("""INSERT INTO speaking_question_history(student_id,exam,entries)
                     VALUES(?,?,?) ON CONFLICT(student_id,exam)
                     DO UPDATE SET entries=excluded.entries""",
                  (student_id, exam, json.dumps(recent)))
    c.commit()
    return recent
