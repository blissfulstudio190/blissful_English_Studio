"""Owner-scoped homework responses attached to the teacher's existing lesson note."""
import hashlib

from studio_garden_routes import award_garden_activity
from studio_items import studio_read, studio_save, studio_text
from studio_homework_tasks import complete_accepted_homework


def homework_record(c, owner, note_id):
    rows = studio_read(c, 'student_homework', owner, limit=1,
                       payload_match=('$.note_id', note_id))
    return rows[0] if rows else None


def homework_status(record):
    record = record or {}
    if record.get('completed_at'):
        return 'completed'
    return 'in_progress' if record.get('text', '').strip() else 'not_started'


def attach_homework_status(c, owner, notes):
    """Let the student's lesson list name the next step without exposing the response text."""
    assigned = [note for note in notes if (note.get('hw_today') or '').strip()]
    if not assigned:
        return
    records = {}
    for record in studio_read(c, 'student_homework', owner):
        records.setdefault(record.get('note_id'), record)
    for note in assigned:
        note['homework_status'] = homework_status(records.get(note['id']))


def public_response(record, *, teacher=False):
    record = record or {}
    submitted = record.get('submitted_text', record.get('text', '') if record.get('completed_at') else '')
    return dict(text=submitted if teacher else record.get('text', ''), completed=bool(record.get('completed_at')),
                status=homework_status(record), submitted_text=submitted,
                completed_at=record.get('completed_at'), updated=record.get('updated'))


def award_homework(c, owner, note_id, day):
    digest = hashlib.sha256(('homework:' + note_id).encode()).hexdigest()
    return award_garden_activity(c, owner, day, 'homework', digest, once=True)


class HomeworkConflict(ValueError):
    """The submitted draft revision is no longer current."""


def assigned_note(c, note_id):
    return c.execute("""SELECT owner,json_extract(payload,'$.hw_today') assignment
                       FROM studio_items WHERE id=? AND kind='note'""", (note_id,)).fetchone()


def save_homework(c, owner, note_id, prior, data, now):
    """Persist a draft or explicit submission inside the caller's write transaction."""
    prior = prior or {}
    action = data.get('action')
    if action not in ('save', 'complete'):
        raise ValueError('Invalid homework action.')
    if 'expected_updated' in data and data['expected_updated'] != prior.get('updated'):
        raise HomeworkConflict('다른 창에서 숙제가 수정되었습니다. 다시 열어 주세요.')

    completed_at = prior.get('completed_at')
    text = studio_text(data, 'text', 12000, required=action == 'complete')
    first_completion = action == 'complete' and not completed_at
    submitted = text if action == 'complete' else public_response(prior)['submitted_text']
    timestamp = now.isoformat()
    payload = dict(note_id=note_id, text=text, submitted_text=submitted, updated=timestamp,
                   completed_at=timestamp if first_completion else completed_at)
    studio_save(c, 'student_homework', owner, payload, prior.get('id'))
    if action == 'complete':
        complete_accepted_homework(c, owner, note_id, timestamp)
    awarded = award_homework(c, owner, note_id, now.date().isoformat()) if first_completion else False
    return dict(public_response(payload), awarded=awarded)
