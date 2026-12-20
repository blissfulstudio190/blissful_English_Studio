"""Speaking planner persistence. No Flask, host identity or checklist dependencies."""
from datetime import date
import secrets


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_dates(
        owner TEXT REFERENCES students(id) ON DELETE CASCADE, exam TEXT, day TEXT NOT NULL,
        PRIMARY KEY(owner,exam))""")
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_stars(
        owner TEXT, attempt TEXT, position INTEGER,
        PRIMARY KEY(owner,attempt,position),
        FOREIGN KEY(owner,attempt) REFERENCES speaking_results(owner,attempt) ON DELETE CASCADE)""")
    # Older SQLite connections may have foreign-key enforcement disabled.
    db.execute("""CREATE TRIGGER IF NOT EXISTS retire_speaking_stars AFTER DELETE ON speaking_results
        BEGIN DELETE FROM speaking_stars WHERE owner=OLD.owner AND attempt=OLD.attempt; END""")
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_homework(
        id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        instructor TEXT NOT NULL, exam TEXT NOT NULL, task TEXT NOT NULL, text TEXT NOT NULL,
        due TEXT, created INTEGER NOT NULL, accepted INTEGER)""")


def snapshot(db, owner, instructor=None):
    dates = dict(db.execute('SELECT exam,day FROM speaking_dates WHERE owner=?', (owner,)))
    # Instructors only see their own assignments and never the learner's private bookmarks.
    assignments = db.execute("""SELECT id,exam,task,text,due,accepted FROM speaking_homework
        WHERE owner=? AND (? IS NULL OR instructor=?) ORDER BY created DESC,rowid DESC""",
                             (owner, instructor, instructor))
    result = dict(dates=dates, homework=[
        dict(id=key, exam=exam, task=task, text=text, due=due, accepted=accepted is not None)
        for key, exam, task, text, due, accepted in assignments])
    if instructor is None:
        result['stars'] = [dict(attempt=a, position=p) for a, p in db.execute(
            'SELECT attempt,position FROM speaking_stars WHERE owner=? ORDER BY rowid DESC', (owner,))]
    return result


def day(value):
    if not value:
        return ''
    if not isinstance(value, str) or len(value) != 10 or date.fromisoformat(value).isoformat() != value:
        raise ValueError('Invalid date')
    return value


def favorite(db, owner, data):
    pos = data.get('position')
    key = (owner, data.get('attempt'), pos)
    if type(pos) is not int or type(data.get('selected')) is not bool or not isinstance(key[1], str):
        raise ValueError('Invalid selection')
    if not data['selected']:
        db.execute('DELETE FROM speaking_stars WHERE owner=? AND attempt=? AND position=?', key)
        return
    # Use the stored recording as proof of ownership. Never copy its payload into a bookmark.
    found = db.execute("""SELECT 1 FROM speaking_answers WHERE owner=? AND attempt=?
                          AND position=? AND mime IS NOT NULL""", key).fetchone()
    if not found:
        raise ValueError('Unknown answer')
    db.execute('INSERT OR IGNORE INTO speaking_stars VALUES(?,?,?)', key)


def assign(db, owner, instructor, data, now):
    text = data.get('text')
    due = day(data.get('due'))
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 300 or (due and due < now.date().isoformat()):
        raise ValueError('Invalid homework')
    # Two submissions of the same pending recommendation produce one invitation.
    args = (owner, instructor, data['exam'], data['task'], text.strip(), due)
    db.execute("""INSERT INTO speaking_homework(id,owner,instructor,exam,task,text,due,created)
        SELECT ?,?,?,?,?,?,?,? WHERE NOT EXISTS (
        SELECT 1 FROM speaking_homework WHERE owner=? AND instructor=? AND exam=? AND task=?
        AND text=? AND due=? AND accepted IS NULL)""",
               (secrets.token_hex(16), *args, int(now.timestamp()), *args))


def accept(db, owner, key, now, add_task):
    # Claim and task creation run in the same write transaction. A full checklist
    # rolls back the claim, so the student can free a slot and try again.
    row = db.execute("""SELECT text,due,accepted FROM speaking_homework WHERE owner=? AND id=?""",
                     (owner, key)).fetchone()
    if not row:
        raise ValueError('Unknown invitation')
    if row[2] is not None:
        return
    add_task(db, owner, row[0], row[1])
    db.execute('UPDATE speaking_homework SET accepted=? WHERE owner=? AND id=?',
               (int(now.timestamp()), owner, key))
