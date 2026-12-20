"""One private, completed OPIc background survey per member."""
import json

# Version 1 uses the option order in StudioSpeakingExam.survey. Bump on reorder.
VERSION = 1
OPTION_COUNTS = (4, 4, 4, 6, 5, 5, 5)


def valid_answers(answers):
    if not isinstance(answers, list) or len(answers) != len(OPTION_COUNTS):
        return False
    for index, (row, size) in enumerate(zip(answers, OPTION_COUNTS)):
        if not isinstance(row, list) or not 1 <= len(row) <= size:
            return False
        if any(type(i) is not int or not 0 <= i < size for i in row):
            return False
        # First three sections are radio groups. In later sections "none" is exclusive.
        if len(set(row)) != len(row) or (len(row) > 1 and (index < 3 or size-1 in row)):
            return False
    return True


def survey_snapshot(db, owner, update=None):
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_surveys(
        owner TEXT PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
        version INTEGER NOT NULL, revision INTEGER NOT NULL, answers TEXT NOT NULL)""")
    # The studio also opens SQLite connections with foreign key checks disabled.
    db.execute("""CREATE TRIGGER IF NOT EXISTS clean_speaking_survey AFTER DELETE ON students
        BEGIN DELETE FROM speaking_surveys WHERE owner=OLD.id; END""")
    with db:
        if update is not None:
            db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT revision,version,answers FROM speaking_surveys WHERE owner=?',
                         (owner,)).fetchone()
        revision = row[0] if row else 0
        answers = json.loads(row[2]) if row and row[1] == VERSION else None
        if update is not None:
            if (type(update.get('version')) is not int or update['version'] != VERSION
                    or type(update.get('revision')) is not int
                    or not valid_answers(update.get('answers'))):
                raise ValueError('Invalid survey')
            if revision != update['revision']:
                raise RuntimeError('Survey changed')
            if answers != update['answers']:
                answers = update['answers']
                revision += 1
                db.execute("""INSERT INTO speaking_surveys(owner,version,revision,answers)
                    VALUES(?,?,?,?) ON CONFLICT(owner) DO UPDATE SET version=excluded.version,
                    revision=excluded.revision,answers=excluded.answers""",
                           (owner, VERSION, revision, json.dumps(answers)))
        return dict(account=owner, version=VERSION, revision=revision,
                    answers=answers if valid_answers(answers) else None)
