"""Student-owned edits and annotations for authorized lesson notes and materials."""
import time

from studio_items import studio_save, studio_text


class LessonSourceMissing(ValueError):
    """The student's note or material is unavailable to this account."""


def annotation_marks(marks):
    if not isinstance(marks, list) or len(marks) > 200:
        raise ValueError('Invalid annotations.')
    clean = []
    for mark in marks:
        if not isinstance(mark, dict):
            raise ValueError('Invalid annotation.')
        start, end, style = mark.get('start'), mark.get('end'), mark.get('type')
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= 100000:
            raise ValueError('Invalid annotation.')
        if style not in ('highlight', 'underline'):
            raise ValueError('Invalid annotation.')
        clean.append(dict(start=start, end=end, type=style))
    return clean


def save_student_note_changes(db, owner, action, data):
    note_id = studio_text(data, 'note_id', 100)
    row = db.execute("SELECT kind FROM studio_items WHERE id=? AND owner=? AND kind IN ('note','lesson_material')",
                     (note_id, owner)).fetchone()
    if action == 'student_lesson_note_edit':
        if not row or row['kind'] != 'note':
            raise LessonSourceMissing('Lesson note not found.')
        payload = dict(text=studio_text(data,'text',8000,required=False),
                       hw_previous=studio_text(data,'hw_previous',4000,required=False),
                       hw_today=studio_text(data,'hw_today',4000,required=False))
        if not any(payload.values()):
            raise ValueError('편집할 수업 내용 또는 숙제를 입력해 주세요.')
        payload['updated'] = time.time()
    elif action == 'lesson_annotation':
        if not row:
            raise LessonSourceMissing('Lesson note or material not found.')
        revision = studio_text(data, 'revision', 64)
        marks = annotation_marks(data.get('marks'))
        payload = dict(revision=revision, marks=marks) if marks else None
    else:
        raise ValueError('Invalid note action.')
    prior = db.execute("""SELECT id FROM studio_items WHERE kind=? AND owner=?
                          AND json_extract(payload,'$.note_id')=? ORDER BY created DESC LIMIT 1""",
                       (action, owner, note_id)).fetchone()
    if payload is not None:
        payload['note_id'] = note_id
        studio_save(db, action, owner, payload, prior['id'] if prior else None)
    elif prior:
        db.execute('DELETE FROM studio_items WHERE id=? AND owner=? AND kind=?', (prior['id'], owner, action))
