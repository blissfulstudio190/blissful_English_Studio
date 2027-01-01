"""Query lesson notes by owner and booking, keeping teacher-only text in its own item."""
import json
import time

from studio_items import studio_save


# The calendar and the navigation badge share the same owner and end-time checks.
# EXISTS always yields one row per booking. The bare +b.id lets SQLite look the
# pair up in studio_items_note_booking instead of comparing every note.
_BOOKING_NOTES = """
    WITH calendar AS (
        SELECT b.*, CASE
            WHEN b.status IN ('paid','demo') AND b.student_id<>'' THEN
                CASE WHEN EXISTS (SELECT 1 FROM studio_items n WHERE n.kind='note' AND n.owner=b.student_id
                                    AND CASE WHEN json_valid(n.payload) THEN json_extract(n.payload,'$.booking') END=+b.id) THEN 'written'
                     WHEN (b.date,b.end)<=(?,?) THEN 'unwritten' END
            END AS lesson_note_status
        FROM bookings b
    )
"""


def _calendar_query(db, now, query):
    return db.execute(_BOOKING_NOTES + query, (now.date().isoformat(), now.strftime('%H:%M')))


def unwritten_note_count(db, now):
    return _calendar_query(db, now, "SELECT COUNT(*) FROM calendar WHERE lesson_note_status='unwritten'").fetchone()[0]


def teacher_booking_rows(db, *, include_notes_at=None, owner=None):
    """Only the active calendar needs note flags. Never return note contents."""
    fields = ("id,date,start,end,duration,amount,name,email,phone,focus,reason,status,"
              "attendance,pass_order,student_id,lesson_mode,lesson_location,meeting_url,block_source,block_series")
    if owner is not None:
        return db.execute(f'SELECT {fields} FROM bookings WHERE student_id=? ORDER BY date,start', (owner,))
    if include_notes_at is None:
        return db.execute(f'SELECT {fields} FROM bookings ORDER BY date,start')
    return _calendar_query(db, include_notes_at,
                            f'SELECT {fields},lesson_note_status FROM calendar ORDER BY date,start')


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


# A dated lesson that so far holds only the teacher's memo. It keeps its own kind so
# no student query for notes can return it, and becomes a note once content is saved.
PRIVATE_LESSON = 'teacher_private_lesson'


def private_lesson(db, owner, booking):
    row = db.execute("""SELECT id,payload FROM studio_items WHERE owner=? AND kind=?
                        AND json_extract(payload,'$.booking')=? LIMIT 1""",
                     (owner, PRIVATE_LESSON, booking)).fetchone()
    return dict(json.loads(row['payload']), id=row['id']) if row else {}


def remove_private_lesson(db, owner, booking):
    db.execute("DELETE FROM studio_items WHERE owner=? AND kind=? AND json_extract(payload,'$.booking')=?",
               (owner, PRIVATE_LESSON, booking))


def show_private_lessons(items):
    """Teacher screens list these beside the notes, marked as holding only a memo."""
    for item in items:
        if item['kind'] == PRIVATE_LESSON:
            item.update(kind='note', private_only=True)


def teacher_note_allowed(db, owner, booking):
    return db.execute("""
        SELECT 1 FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')
        UNION ALL
        SELECT 1 FROM studio_items WHERE kind='note' AND owner=?
            AND json_type(payload,'$.historical')='true' AND json_extract(payload,'$.booking')=?
        LIMIT 1""", (booking, owner, owner, booking)).fetchone() is not None or bool(private_lesson(db, owner, booking))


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
    if not text:
        remove_private_lesson(db, owner, booking)
