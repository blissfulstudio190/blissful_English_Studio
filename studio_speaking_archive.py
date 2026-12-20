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


def answer(row, task):
    if not isinstance(row, dict) or row.get('id') != task.get('id'):
        raise ValueError('Invalid prompt')
    # Snapshot the question so a later editorial change cannot rewrite a result.
    details = {key: bounded(row, key, limit) for key, limit in (
        ('question', 1600), ('context', 4000), ('picture', 120),
        ('transcript', 12000), ('corrected', 16000), ('suggested', 16000),
        ('feedback', 6000), ('pronunciation', 12000))}
    if not details['question']:
        raise ValueError('Missing prompt')
    return (json.dumps(details, ensure_ascii=False), *recording(row, task['recorded']))


def prepare(data, summary):
    # Legacy clients may only save a summary. Never infer consent to persist
    # answers from the presence of a transcript on a legacy request.
    if 'answers' not in data:
        return None
    rows = data['answers']
    if data.get('archive') is not True or not isinstance(rows, list) or len(rows) != len(summary['tasks']):
        raise ValueError('Invalid answer count')
    prepared = [answer(row, task) for row, task in zip(rows, summary['tasks'])]
    if sum(len(data or b'') for _, _, data in prepared) > 48 * 1024 * 1024:
        raise ValueError('Recording limit')
    return prepared


def replace(db, owner, attempt, rows):
    # Called inside the summary transaction. A failed upload leaves the entire
    # earlier exam intact, including its recordings.
    if rows is None:
        return
    db.execute('DELETE FROM speaking_answers WHERE owner=? AND attempt=?', (owner, attempt))
    db.executemany('INSERT INTO speaking_answers VALUES(?,?,?,?,?,?)',
                   [(owner, attempt, i, *row) for i, row in enumerate(rows)])
