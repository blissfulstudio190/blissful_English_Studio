"""Private speaking responses. Shared summary queries never join the payloads."""
import base64
import json

from studio_question_rules import bounded


def install(db):
    # Explicit deletion works even on older connections with foreign keys disabled.
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_answers(
        owner TEXT NOT NULL, attempt TEXT NOT NULL, position INTEGER NOT NULL,
        details TEXT NOT NULL, mime TEXT, recording BLOB,
        PRIMARY KEY(owner,attempt,position),
        FOREIGN KEY(owner,attempt) REFERENCES speaking_results(owner,attempt) ON DELETE CASCADE)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS remove_speaking_answers
        AFTER DELETE ON speaking_results BEGIN
        DELETE FROM speaking_answers WHERE owner=old.owner AND attempt=old.attempt;
        END""")
    # Keep the original take separate from the final answer. No media is
    # materialized by the course dashboard or by summary-only queries.
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_first_takes(
        owner TEXT, attempt TEXT, position INTEGER, mime TEXT, recording BLOB,
        PRIMARY KEY(owner,attempt,position),
        FOREIGN KEY(owner,attempt,position) REFERENCES speaking_answers(owner,attempt,position)
        ON DELETE CASCADE)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS remove_first_take AFTER DELETE ON speaking_answers
        BEGIN DELETE FROM speaking_first_takes WHERE owner=old.owner AND attempt=old.attempt
        AND position=old.position; END""")


def recording(row, expected):
    # Keep the original MediaRecorder bytes. Only allow browser audio containers
    # and serve each with a fixed content type, never a client-supplied filename.
    if not expected:
        return None, None
    mime = row.get('mime', '').split(';')[0].lower()
    data = base64.b64decode(row.get('audio', ''), validate=True)
    supported = {
        'audio/webm': data.startswith(b'\x1aE\xdf\xa3'),
        'audio/mp4': data[4:8] == b'ftyp',
        'audio/ogg': data.startswith(b'OggS'),
        'audio/wav': data[:4] == b'RIFF' and data[8:12] == b'WAVE',
    }
    if not supported.get(mime) or len(data) < 12:
        raise ValueError('Invalid recording')
    return mime, data


def answer_details(row, task):
    if not isinstance(row, dict) or row.get('id') != task.get('id'):
        raise ValueError('Invalid prompt')
    # Snapshot the question so a later editorial change cannot rewrite a result.
    details = {key: bounded(row, key, limit) for key, limit in (
        ('question', 1600), ('context', 4000), ('picture', 120),
        ('transcript', 12000), ('corrected', 16000), ('suggested', 16000),
        ('feedback', 6000), ('pronunciation', 12000))}
    if not details['question']:
        raise ValueError('Missing prompt')
    first = row.get('before')
    if first is not None:
        if not isinstance(first, dict) or not task['recorded']:
            raise ValueError('Unexpected comparison')
        details['before'] = {k: bounded(first, k, 12000) for k in ('transcript', 'pronunciation')}
    return json.dumps(details, ensure_ascii=False)


def answer(row, task):
    details, first = answer_details(row, task), row.get('before')
    return (details, *recording(row, task['recorded']), *recording(first, first is not None))


def prepare(data, summary):
    # Legacy clients may only save a summary. Never infer consent to persist
    # answers from the presence of a transcript on a legacy request.
    if 'answers' not in data:
        return None
    rows = data['answers']
    if data.get('archive') is not True or not isinstance(rows, list) or len(rows) != len(summary['tasks']):
        raise ValueError('Invalid answer count')
    # A finished report repeats the text only. The stored recordings are kept as they are.
    if data.get('keep') is True:
        return [(answer_details(row, task),) for row, task in zip(rows, summary['tasks'])]
    prepared = [answer(row, task) for row, task in zip(rows, summary['tasks'])]
    if sum(len(row[2] or b'') + len(row[4] or b'') for row in prepared) > 48 * 1024 * 1024:
        raise ValueError('Recording limit')
    return prepared


def rewrite(db, owner, attempt, rows, tasks):
    for i, ((details,), task) in enumerate(zip(rows, tasks)):
        changed = db.execute("""UPDATE speaking_answers SET details=? WHERE owner=? AND attempt=?
                                AND position=? AND (mime IS NOT NULL)=?""",
                             (details, owner, attempt, i, task['recorded'])).rowcount
        if changed != 1:
            raise ValueError('Recordings are no longer saved')


def replace(db, owner, attempt, rows, tasks):
    # Called inside the summary transaction. A failed upload leaves the entire
    # earlier exam intact, including its recordings.
    if rows is None:
        return
    if rows and len(rows[0]) == 1:
        return rewrite(db, owner, attempt, rows, tasks)
    db.execute('DELETE FROM speaking_answers WHERE owner=? AND attempt=?', (owner, attempt))
    db.executemany('INSERT INTO speaking_answers VALUES(?,?,?,?,?,?)',
                   [(owner, attempt, i, *row[:3]) for i, row in enumerate(rows)])
    db.executemany('INSERT INTO speaking_first_takes VALUES(?,?,?,?,?)',
                   [(owner, attempt, i, *row[3:]) for i, row in enumerate(rows) if row[4]])


def guest_answer(db, owner, attempt, position):
    """Rebuild one feedback request from the server copy of an exam moved from a guest."""
    if type(position) is not int:
        raise ValueError('Invalid position')
    row = db.execute("""SELECT r.summary,a.details FROM speaking_results r JOIN speaking_answers a
        ON a.owner=r.owner AND a.attempt=r.attempt WHERE r.owner=? AND r.attempt=? AND a.position=?""",
                     (owner, attempt, position)).fetchone()
    if not row:
        raise ValueError('Unknown answer')
    result, details = json.loads(row[0]), json.loads(row[1])
    task = result['tasks'][position]
    if not result.get('guest') or details.get('suggested'):
        raise ValueError('Unavailable answer')
    seconds = 120
    if result['exam'] == 'toss':
        seconds = {'Read aloud': 45, 'Describe a picture': 30, 'Express an opinion': 60}.get(
            task['task'], 30 if task.get('id', '').endswith('#2') else 15)
    return dict(exam=result['exam'], goal=result['goal'], answer_seconds=seconds, question=details['question'],
                task=task['task'], context=details['context'], transcript=details['transcript'])


def add_feedback(db, owner, attempt, position, transcript, feedback):
    """Store feedback only while the analysed answer is still the saved answer."""
    db.execute('BEGIN IMMEDIATE')
    row = db.execute("""SELECT r.summary,a.details FROM speaking_results r JOIN speaking_answers a
        ON a.owner=r.owner AND a.attempt=r.attempt WHERE r.owner=? AND r.attempt=? AND a.position=?""",
                     (owner, attempt, position)).fetchone()
    if not row or json.loads(row[1])['transcript'].strip() != transcript:
        db.rollback()
        raise ValueError('Answer changed')
    result, details = json.loads(row[0]), json.loads(row[1])
    points = feedback['diagnostics']
    details.update(corrected=feedback['corrected_answer'], suggested=feedback['suggested_answer'],
                   feedback='\n'.join((p['before'] + ' → ' + p['after'] + ' · ' if p['before'] else '') + p['note']
                                      for p in points))
    result['tasks'][position].update(assessed=True, issues=sorted({p['category'] for p in points}))
    db.execute('UPDATE speaking_answers SET details=? WHERE owner=? AND attempt=? AND position=?',
               (json.dumps(details, ensure_ascii=False), owner, attempt, position))
    db.execute('UPDATE speaking_results SET summary=? WHERE owner=? AND attempt=?',
               (json.dumps(result, ensure_ascii=False), owner, attempt))
    db.commit()
