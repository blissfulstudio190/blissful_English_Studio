"""Query lesson notes by owner and booking, keeping teacher-only text in its own item."""
import json
import time

from studio_items import studio_save


def unwritten_note_count(db, now):
    """Match the teacher dashboard, using Seoul time and only saved student-facing notes."""
    # Extract each booking reference once, even for learners with many past lessons.
    return db.execute("""
        WITH written AS (
            SELECT DISTINCT owner, json_extract(payload,'$.booking') AS booking
            FROM studio_items WHERE kind='note'
        )
        SELECT COUNT(*) FROM bookings b
        LEFT JOIN written w ON w.owner=b.student_id AND w.booking=b.id
        WHERE b.status IN ('paid','demo') AND b.student_id<>''
          AND (b.date,b.end)<=(?,?) AND w.booking IS NULL
    """, (now.date().isoformat(), now.strftime('%H:%M'))).fetchone()[0]


def attach_note_metadata(db, notes):
    """Hydrate already-authorized notes without fetching booking or student contact details."""
    if not notes:
        return
    keys = [(note.get('owner'), note.get('booking')) for note in notes]
    rows = db.execute("""
        SELECT request.key, student.name, booking.date
        FROM json_each(?) AS request
        JOIN students AS student ON student.id=json_extract(request.value,'$[0]')
        LEFT JOIN bookings AS booking ON booking.id=json_extract(request.value,'$[1]')
                                      AND booking.student_id=student.id""", (json.dumps(keys),))
    for index, name, day in rows:
        note = notes[index]
        if day is not None:
            note.update(student_name=name, lesson_date=day)
        elif note.get('historical') is True:
            note['student_name'] = name


def teacher_note_allowed(db, owner, booking):
    return db.execute("""
        SELECT 1 FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')
        UNION ALL
        SELECT 1 FROM studio_items WHERE kind='note' AND owner=?
            AND json_type(payload,'$.historical')='true' AND json_extract(payload,'$.booking')=?
        LIMIT 1""", (booking, owner, owner, booking)).fetchone() is not None


def saved_note(db, owner, booking, *, historical=False):
    query = """SELECT id,payload FROM studio_items WHERE owner=? AND kind='note'
               AND json_extract(payload,'$.booking')=?"""
    if historical:
        query += " AND json_type(payload,'$.historical')='true'"
    row = db.execute(query + ' ORDER BY created DESC LIMIT 1', (owner, booking)).fetchone()
    return dict(json.loads(row['payload']), id=row['id']) if row else {}


def save_private_note(db, owner, booking, text):
    row = db.execute("""SELECT id FROM studio_items WHERE owner=? AND kind='teacher_lesson_note'
                        AND json_extract(payload,'$.booking')=? ORDER BY created DESC LIMIT 1""",
                     (owner, booking)).fetchone()
    if text:
        studio_save(db, 'teacher_lesson_note', owner, dict(booking=booking, text=text, updated=time.time()),
                    row['id'] if row else None)
    elif row:
        db.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='teacher_lesson_note'",
                   (row['id'], owner))
