"""Read projections and shared read-receipt logic for private messages.

All callers must resolve the owner and enforce teacher/student access first.
"""
from studio_items import StudioActionError, studio_save, studio_text


def lesson_question_rows(db, *, owner=None, sender=None, include_text=False):
    """Join each message to its owner's note, returning only fields used by the two inboxes."""
    text_field = ", json_extract(message.payload,'$.text') AS text" if include_text else ""
    sql = f"""
        SELECT message.id, message.owner, message.created, note.id AS note_id,
               json_extract(note.payload,'$.title') AS title,
               json_extract(message.payload,'$.sender') AS sender,
               json_extract(message.payload,'$.teacher_read') AS teacher_read,
               json_extract(message.payload,'$.student_read') AS student_read{text_field}
        FROM studio_items AS message
        JOIN studio_items AS note ON note.id=json_extract(message.payload,'$.note_id')
                                  AND note.owner=message.owner AND note.kind='note'
        WHERE message.kind='note_question'"""
    params = []
    if owner is not None:
        sql += ' AND message.owner=?'
        params.append(owner)
    if sender is not None:
        sql += " AND json_extract(message.payload,'$.sender')=?"
        params.append(sender)
    return db.execute(sql + ' ORDER BY message.created DESC', params)


def question_threads(c, names):
    groups = {}
    for row in lesson_question_rows(c, include_text=True):
        if row['owner'] not in names:
            continue
        group = groups.setdefault(row['note_id'], dict(note_id=row['note_id'],
            title=row['title'] or 'Lesson notes', student_name=names[row['owner']],
            latest=row['created'], preview=(row['text'] or '')[:160], unread=0))
        if row['sender'] == 'student' and not row['teacher_read']:
            group['unread'] += 1
    return sorted(groups.values(), key=lambda group: group['latest'], reverse=True)


def direct_message_students(c, names):
    """Fetch one aggregate instead of reading all message bodies per student."""
    rows = c.execute("""SELECT s.id,s.name,s.username,COALESCE(m.unread,0) AS unread
        FROM students s LEFT JOIN (
            SELECT owner,COUNT(*) AS unread FROM studio_items
            WHERE kind='direct_message' AND json_extract(payload,'$.sender')='student'
            AND NOT COALESCE(json_extract(payload,'$.teacher_read'),0)
            GROUP BY owner
        ) m ON m.owner=s.id
        WHERE s.verified=1 AND s.id NOT LIKE 'trial%' ORDER BY s.name""")
    return [dict(id=r['id'], name=names.get(r['id'],r['name']),
                 username=r['username'] or '', unread=r['unread']) for r in rows]


def mark_messages_read(c, kind, owner, messages, teacher, ids, limit):
    """Only mutate messages addressed to this role in this authorized conversation."""
    if not isinstance(ids,list) or len(ids)>limit or not all(isinstance(i,str) for i in ids):
        raise ValueError('Invalid message IDs.')
    ids = set(ids)
    field = 'teacher_read' if teacher else 'student_read'
    sender = 'student' if teacher else 'teacher'
    for message in messages:
        if message['id'] not in ids or message.get('sender') != sender or message.get(field):
            continue
        payload = {k:v for k,v in message.items() if k not in ('id','kind','owner','created')}
        payload[field] = True
        studio_save(c, kind, owner, payload, message['id'])

def send_note_question(c, owner, note_id, messages, teacher, data, throttled, notify):
    text = studio_text(data,'text',3000)
    if teacher and not messages:
        raise StudioActionError('There is no student question yet.',409)
    if len(messages)>=500:
        raise StudioActionError('이 수업 일지의 메시지 한도에 도달했습니다.',409)
    if throttled('lesson_question'):
        raise StudioActionError('Please try again in a few minutes.',429)
    prefs = c.execute('SELECT email,push FROM teacher_question_preferences WHERE id=1').fetchone()
    message_id = studio_save(c,'note_question',owner,dict(
        note_id=note_id,text=text,sender='teacher' if teacher else 'student',
        teacher_read=bool(teacher),student_read=not teacher,
        notify_email=bool(not teacher and prefs['email']),
        notify_push=bool(not teacher and prefs['push'])))
    if teacher:
        notify(c,'lesson_reply_notice',message_id,owner=owner)
