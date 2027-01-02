"""Private opt-in linkage between an assigned homework note and a personal task.

Only the student task API creates the linkage. Submission may finish an existing
task; checking or deleting a task cannot change the student's homework response.
"""
from studio_items import studio_save, studio_text

TASK_KIND = 'learning_task'
HOMEWORK_GOALS = ('read', 'listen', 'shadow', 'write')


def accepted_homework(c, owner, note_id):
    return c.execute("""SELECT id FROM studio_items WHERE kind=? AND owner=?
        AND json_extract(payload,'$.note_id')=? LIMIT 1""", (TASK_KIND, owner, note_id)).fetchone()


def accept_homework(c, owner, data, limit, set_deadline, next_lesson_day=None):
    note_id = studio_text(data, 'note_id', 160)
    row = c.execute("""SELECT json_extract(payload,'$.hw_today') assignment,
        json_extract(payload,'$.hw_deadline') deadline, json_extract(payload,'$.hw_goal') goal
        FROM studio_items WHERE kind='note' AND owner=? AND id=?""", (owner, note_id)).fetchone()
    if not row or not (row['assignment'] or '').strip():
        raise LookupError('등록된 숙제가 없습니다.')
    existing = accepted_homework(c, owner, note_id)
    if existing:
        # Re-accepting during the undo window restores the same linked task.
        c.execute("""UPDATE studio_items SET payload=json_remove(payload,'$.delete_until')
            WHERE kind=? AND owner=? AND id=? AND json_extract(payload,'$.delete_until') IS NOT NULL""",
            (TASK_KIND, owner, existing['id']))
        return
    count = c.execute('SELECT COUNT(*) FROM studio_items WHERE kind=? AND owner=?',
                      (TASK_KIND, owner)).fetchone()[0]
    if count >= limit:
        raise ValueError('할 일은 최대 100개까지 저장할 수 있어요.')
    assignment = row['assignment'].strip()
    text = assignment if len(assignment) <= 300 else assignment[:299] + '…'
    completed = c.execute("""SELECT json_extract(payload,'$.completed_at') completed_at FROM studio_items WHERE kind='student_homework'
        AND owner=? AND json_extract(payload,'$.note_id')=? AND json_extract(payload,'$.completed_at') IS NOT NULL""",
        (owner, note_id)).fetchone()
    item = dict(text=text, note_id=note_id, done=bool(completed), expired=False, urgent=False, important=False)
    if completed:
        item['completed_at'] = completed['completed_at']
    if row['goal'] in HOMEWORK_GOALS:
        item['goal'] = row['goal']
    # The teacher's own due date wins over the next booked lesson.
    deadline = row['deadline'] or next_lesson_day
    if deadline:
        set_deadline(item, {'deadline': deadline})
    studio_save(c, TASK_KIND, owner, item)


def complete_accepted_homework(c, owner, note_id, completed_at):
    """Submitting actual homework may finish an accepted task, never create one."""
    c.execute("""UPDATE studio_items SET payload=json_remove(
        json_set(payload,'$.done',json('true'),'$.expired',json('false'),
            '$.completed_at',CASE WHEN json_extract(payload,'$.done')=1 THEN COALESCE(json_extract(payload,'$.completed_at'),?) ELSE ? END),
        '$.auto_completion_hold') WHERE kind=? AND owner=? AND json_extract(payload,'$.note_id')=?""",
        (completed_at, completed_at, TASK_KIND, owner, note_id))
