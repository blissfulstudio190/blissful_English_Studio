"""Store booked and historical lesson notes, including separate teacher-only notes."""
import secrets
from datetime import date
from studio_attachment_files import chosen_attachment
from studio_items import studio_save, studio_text
from studio_lesson_note_store import (PRIVATE_LESSON, attach_note_metadata, private_lesson, remove_private_lesson, saved_note,
                                      save_private_note, teacher_note_allowed)
from studio_learning_rules import default_lesson_note_title
from studio_markup import clean_rich
from studio_schedule import mins
from studio_lesson_note_options import homework_options, apply_library_attachment, library_selection


def lesson_note_materials(data, prior):
    """Preserve earlier clients' values when the optional field is not supplied."""
    if 'teaching_materials' in data:
        return studio_text(data,'teaching_materials',500,required=False)
    return (prior or {}).get('teaching_materials','')


def note_payload(db, data, prior, booking, name, day, *, historical=False):
    title = studio_text(data, 'title', 160, required=False)
    if not title and not historical:
        title = prior.get('title')
    payload = dict(booking=booking, student_name=name, lesson_date=day, title=title or default_lesson_note_title(name, day),
                   text=studio_text(data, 'text', 8000, required=False), rich=clean_rich(data.get('rich')),
                   attachment=chosen_attachment(db, data, prior.get('attachment')),
                   teaching_materials=lesson_note_materials(data, prior))
    for field in ('hw_previous', 'hw_today'):
        payload[field] = (studio_text(data, field, 4000, required=False)
                          if historical or field in data else prior.get(field, ''))
    payload.update(homework_options(data, prior))
    payload['library_material_id'] = library_selection(data, prior)
    return payload


def save_historical_note(db, owner, name, data):
    if not isinstance(data.get('lesson_date'), str):
        raise ValueError('Choose a lesson date.')
    day = date.fromisoformat(data['lesson_date'])
    if day.isoformat() != data['lesson_date'] or day.year < 1900:
        raise ValueError('Choose a valid lesson date.')
    start = studio_text(data, 'lesson_start', 5, required=False)
    if start:
        mins(start)
    booking = studio_text(data, 'booking', 100, required=False)
    prior, waiting = {}, {}
    if booking:
        prior = saved_note(db, owner, booking, historical=True)
        waiting = {} if prior else private_lesson(db, owner, booking)
        if not prior and not waiting:
            raise ValueError('Historical lesson not found.')
    else:
        booking = 'historical_' + secrets.token_hex(16)
    if data.get('private_only') is True:
        if prior:
            raise ValueError('This lesson note is already shared with the student.')
        return save_private_lesson(db, owner, name, booking, day.isoformat(), start, waiting, data), booking
    payload = note_payload(db, data, prior, booking, name, day.isoformat(), historical=True)
    apply_library_attachment(db, payload, prior, data)
    if not any(payload[key] for key in ('text','hw_previous','hw_today','teaching_materials','attachment')):
        raise ValueError('Enter lesson content or homework.')
    payload.update(historical=True, lesson_start=start)
    note_id = studio_save(db, 'note', owner, payload, prior.get('id'))
    if waiting:
        remove_private_lesson(db, owner, booking)
    if 'teacher_private' in data:
        save_private_note(db, owner, booking, studio_text(data, 'teacher_private', 8000, required=False))
    return note_id, booking


def save_private_lesson(db, owner, name, booking, day, start, waiting, data):
    """Keep a dated memo without publishing a lesson note."""
    memo = studio_text(data, 'teacher_private', 8000, required=False)
    if not memo and (not waiting or 'teacher_private' in data):
        raise ValueError('Enter a private note.')
    title = studio_text(data, 'title', 160, required=False) or default_lesson_note_title(name, day)
    ident = studio_save(db, PRIVATE_LESSON, owner, dict(booking=booking, student_name=name, lesson_date=day,
                        lesson_start=start, title=title, historical=True), waiting.get('id'))
    if memo:
        save_private_note(db, owner, booking, memo)
    return ident


def save_booked_note(db, owner, name, data):
    booking = studio_text(data, 'booking', 100)
    row = db.execute('SELECT date,status FROM bookings WHERE id=? AND student_id=?', (booking, owner)).fetchone()
    prior = saved_note(db, owner, booking)
    if not row or (row['status'] not in ('paid','demo') and not prior):
        raise ValueError('Choose a valid lesson.')
    payload = note_payload(db, data, prior, booking, name, row['date'])
    apply_library_attachment(db, payload, prior, data)
    note_id = studio_save(db, 'note', owner, payload, prior.get('id'))
    if 'teacher_private' in data:
        save_private_note(db, owner, booking, studio_text(data, 'teacher_private', 8000, required=False))
    db.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?', (owner, booking))
    return note_id, not prior
