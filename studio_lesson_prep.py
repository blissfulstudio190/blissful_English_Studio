"""A short, read-only brief for the teacher before one lesson.

Uses only records the teacher can already open: lesson notes, submitted homework
and saved expressions, plus how recently the learner practiced. Diary text, saved
sentence corrections, recordings and personal notes are never read here, and no
AI provider is called.
"""
from datetime import timedelta
import json

from flask import request

from studio_http import private_json
from studio_learning_insights import short_text
import studio_request_context as context
from studio_request_context import error, teacher_required
from studio_student_homework import homework_record, public_response

EXPRESSION_LIMIT = 4
# Diary writing and sentence correction are private, so their days are not counted.
PRACTICE_ACTIVITIES = ('read', 'listen', 'shadow', 'homework', 'recall')


def earlier_note(c, lesson, *, homework=False):
    predicate = " AND TRIM(COALESCE(json_extract(i.payload,'$.hw_today'),''))<>''" if homework else ''
    return c.execute("""SELECT i.id,json_extract(i.payload,'$.booking') booking,
        COALESCE(json_extract(i.payload,'$.title'),'') title,json_extract(i.payload,'$.hw_today') homework,
        COALESCE(b.date,json_extract(i.payload,'$.lesson_date'),'') date
        FROM studio_items i LEFT JOIN bookings b ON b.id=json_extract(i.payload,'$.booking') AND b.student_id=i.owner
        WHERE i.owner=? AND i.kind='note' AND COALESCE(json_extract(i.payload,'$.booking'),'')<>?
        AND COALESCE(b.date||' '||b.start,json_extract(i.payload,'$.lesson_date'),'')<=?""" + predicate +
        " ORDER BY COALESCE(b.date||' '||b.start,json_extract(i.payload,'$.lesson_date'),'') DESC,i.created DESC LIMIT 1",
        (lesson['student_id'], lesson['id'], lesson['date'] + ' ' + lesson['start'])).fetchone()


def expressions_to_revisit(c, owner):
    """Missed at the latest review first, then saved but never reviewed."""
    rows = c.execute("""SELECT i.payload,v.last_review FROM studio_items i
        LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
        WHERE i.owner=? AND i.kind='vocab' AND COALESCE(v.stage,0)=0
        ORDER BY v.last_review IS NULL,v.last_review DESC,i.created DESC,i.id LIMIT ?""", (owner, EXPRESSION_LIMIT))
    result = []
    for row in rows:
        value = json.loads(row['payload'])
        result.append(dict(expression=short_text(value.get('expression'), 120), meaning=short_text(value.get('meaning'), 120),
                           missed=row['last_review'] is not None))
    return [row for row in result if row['expression']]


def practice_days(c, owner, today):
    marks = ','.join('?' * len(PRACTICE_ACTIVITIES))
    return c.execute(f'SELECT COUNT(DISTINCT day) FROM learning_garden WHERE owner=? AND day BETWEEN ? AND ? AND activity IN ({marks})',
                     (owner, (today - timedelta(days=6)).isoformat(), today.isoformat(), *PRACTICE_ACTIVITIES)).fetchone()[0]


def opening_idea(homework, expressions, note):
    status = homework['status'] if homework else None
    if status == 'completed':
        return 'Start with the finished homework. Ask which part was hard.'
    if status == 'in_progress':
        return 'The homework is started but not finished. Finish it together.'
    if expressions and expressions[0]['missed']:
        return f"Warm up with “{expressions[0]['expression']}”. It was missed at the last review."
    if status == 'not_started':
        return 'The homework is not started. Try the first part together.'
    if expressions:
        return f"Warm up with “{expressions[0]['expression']}”, a saved expression not reviewed yet."
    if note:
        return 'Pick up where the last lesson ended.'
    return 'No earlier records yet. Start with an easy conversation.'


def lesson_prep(c, lesson, current):
    owner = lesson['student_id']
    note = earlier_note(c, lesson)
    assigned = earlier_note(c, lesson, homework=True)
    homework = None
    if assigned:
        response = public_response(homework_record(c, owner, assigned['id']), teacher=True)
        homework = dict(booking=assigned['booking'], date=assigned['date'], text=short_text(assigned['homework'], 240),
                        status=response['status'], answer=short_text(response['submitted_text'], 240))
    expressions = expressions_to_revisit(c, owner)
    return dict(booking=lesson['id'], start=opening_idea(homework, expressions, note),
                practice_days=practice_days(c, owner, current.date()), homework=homework, expressions=expressions,
                last_note=dict(booking=note['booking'], date=note['date'], title=short_text(note['title'], 120)) if note else None)


def register_routes(app):
    @app.get('/api/admin/lesson-prep')
    @teacher_required('Admin access required.')
    def admin_lesson_prep():
        with context.db() as c:
            lesson = c.execute("""SELECT id,student_id,date,start FROM bookings
                WHERE id=? AND status IN ('paid','demo')""", (request.args.get('booking', ''),)).fetchone()
            if not lesson or not c.execute('SELECT 1 FROM students WHERE id=?', (lesson['student_id'],)).fetchone():
                return error('Lesson not found.', 404)
            return private_json(lesson_prep(c, lesson, context.now()))
