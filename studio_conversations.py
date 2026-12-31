"""Read projections and shared read-receipt logic for private messages.

All callers must resolve the owner and enforce teacher/student access first.
"""
import hashlib
import json

from studio_items import StudioActionError, decode_item, studio_save, studio_text
from studio_student_roster import listed_ids


_LESSON_QUESTIONS = """
    FROM studio_items AS message
    JOIN studio_items AS note ON note.id=json_extract(message.payload,'$.note_id')
                              AND note.owner=message.owner AND note.kind='note'
    WHERE message.kind='note_question'"""


def lesson_question_rows(db, *, owner=None, sender=None, include_text=False):
    """Join each message to its owner's note, returning only fields used by the two inboxes."""
    text_field = ", json_extract(message.payload,'$.text') AS text" if include_text else ""
    sql = f"""
        SELECT message.id, message.owner, message.created, note.id AS note_id,
               json_extract(note.payload,'$.title') AS title,
               json_extract(message.payload,'$.sender') AS sender,
               json_extract(message.payload,'$.teacher_read') AS teacher_read,
               json_extract(message.payload,'$.student_read') AS student_read{text_field}
        {_LESSON_QUESTIONS}"""
    params = []
    if owner is not None:
        sql += ' AND message.owner=?'
        params.append(owner)
    if sender is not None:
        sql += " AND json_extract(message.payload,'$.sender')=?"
        params.append(sender)
    return db.execute(sql + ' ORDER BY message.created DESC, message.id DESC', params)


def question_threads(c, names):
    groups = {}
    for row in lesson_question_rows(c, include_text=True):
        if row['owner'] not in names:
            continue
        group = groups.setdefault(row['note_id'], dict(note_id=row['note_id'],
            title=row['title'] or 'Lesson notes', student_name=names[row['owner']],
            latest=row['created'], preview=(row['text'] or '')[:160], unread=0,
            needs_reply=row['sender'] == 'student'))
        if row['sender'] == 'student' and not row['teacher_read']:
            group['unread'] += 1
    return sorted(groups.values(), key=lambda group: group['latest'], reverse=True)


# A read receipt does not answer a message. Use the same (created, id)
# ordering as each conversation and count one pending reply per thread.
_DIRECT_THREADS = """
    SELECT owner,
           SUM(sender='student' AND NOT COALESCE(seen,0)) AS unread,
           MAX(position=1 AND sender='student') AS needs_reply
    FROM (
        SELECT m.owner, json_extract(m.payload,'$.sender') AS sender,
               json_extract(m.payload,'$.teacher_read') AS seen,
               ROW_NUMBER() OVER (PARTITION BY m.owner ORDER BY m.created DESC,m.id DESC) AS position
        FROM studio_items m WHERE m.kind='direct_message'
    ) GROUP BY owner"""
MAX_RECIPIENTS = 200
_DIRECT_MEMBERS = "s.verified=1 AND s.id NOT LIKE 'trial%'"


def direct_message_students(c, names):
    """Fetch one aggregate instead of reading all message bodies per student."""
    # Keep existing conversations reachable, including those counted in the unread badge.
    listed = listed_ids(c, ('active','inactive'))
    rows = c.execute(f"""SELECT s.id,s.name,s.username,COALESCE(m.unread,0) AS unread,m.needs_reply,
               m.owner IS NOT NULL AS has_thread
        FROM students s LEFT JOIN ({_DIRECT_THREADS}) m ON m.owner=s.id
        WHERE {_DIRECT_MEMBERS} ORDER BY s.name""")
    return [dict(id=r['id'], name=names.get(r['id'],r['name']),
                 username=r['username'] or '', unread=r['unread'],
                 needs_reply=bool(r['needs_reply']))
            for r in rows if r['id'] in listed or r['has_thread']]


def direct_threads(c, names):
    """Every 1:1 conversation with its latest message, for the list beside lesson questions."""
    rows = c.execute(f"""SELECT s.id,s.name,m.unread,m.needs_reply,last.created,
               substr(json_extract(last.payload,'$.text'),1,160) AS preview
        FROM ({_DIRECT_THREADS}) m JOIN students s ON s.id=m.owner
        JOIN studio_items last ON last.id=(SELECT id FROM studio_items
            WHERE kind='direct_message' AND owner=m.owner ORDER BY created DESC,id DESC LIMIT 1)
        WHERE {_DIRECT_MEMBERS} ORDER BY last.created DESC,last.id DESC""")
    return [dict(owner=r['id'], student_name=names.get(r['id'],r['name']), latest=r['created'],
                 preview=r['preview'] or '', unread=r['unread'], needs_reply=bool(r['needs_reply'])) for r in rows]


def teacher_reply_counts(c):
    """Match both inboxes without loading message text, note contents or names."""
    direct = c.execute(f"""SELECT COUNT(*) FROM ({_DIRECT_THREADS}) m
        JOIN students s ON s.id=m.owner WHERE {_DIRECT_MEMBERS} AND m.needs_reply""").fetchone()[0]
    questions = c.execute(f"""SELECT COUNT(*) FROM (
            SELECT message.owner, json_extract(message.payload,'$.sender') AS sender,
                   ROW_NUMBER() OVER (PARTITION BY note.id
                                      ORDER BY message.created DESC,message.id DESC) AS position
            {_LESSON_QUESTIONS}
        ) q JOIN students s ON s.id=q.owner WHERE q.position=1 AND q.sender='student'""").fetchone()[0]
    return direct, questions


def send_direct_messages(c, data, throttled, notify):
    """Copy one teacher message into each selected private conversation, all or none.

    The request ID makes a retry after a lost response safe. Message IDs are derived
    from it, so nothing in a student's conversation reveals the other recipients.
    """
    text = studio_text(data,'text',3000)
    batch = studio_text(data,'request_id',64)
    owners = data.get('owners')
    if (not isinstance(owners,list) or not 1<=len(owners)<=MAX_RECIPIENTS
            or not all(isinstance(i,str) and i for i in owners) or len(set(owners))!=len(owners)):
        raise ValueError('Select the students to message.')
    marks = ','.join('?'*len(owners))
    found = c.execute(f"SELECT COUNT(*) FROM students s WHERE {_DIRECT_MEMBERS} AND s.id IN ({marks})", owners).fetchone()[0]
    if found != len(owners):
        raise StudioActionError('A selected student is no longer available. Reopen this window and try again.',409)
    ids = {owner: hashlib.sha256(f'direct:{batch}:{owner}'.encode()).hexdigest()[:32] for owner in owners}
    sent = {row[0] for row in c.execute(f'SELECT id FROM studio_items WHERE id IN ({marks})', list(ids.values()))}
    if len(sent) == len(owners):
        return
    if c.execute(f"""SELECT 1 FROM studio_items WHERE kind='direct_message' AND owner IN ({marks})
                     GROUP BY owner HAVING COUNT(*)>=2000""", owners).fetchone():
        raise StudioActionError('Conversation limit reached for a selected student.',409)
    if throttled('direct_message'):
        raise StudioActionError('Please try again later.',429)
    for owner, ident in ids.items():
        if ident in sent:
            continue
        studio_save(c,'direct_message',owner,dict(text=text,sender='teacher',teacher_read=True,student_read=False),ident)
        notify(c,'direct_message_notice',ident,owner=owner)


def message_student(c, owner, text, throttled, notify, **about):
    """One teacher message, with the pass change or lesson it is about."""
    if not c.execute(f"SELECT 1 FROM students s WHERE {_DIRECT_MEMBERS} AND s.id=?", (owner,)).fetchone():
        raise StudioActionError('아직 가입하지 않은 학생에게는 메시지를 보낼 수 없습니다.',409)
    if c.execute("SELECT COUNT(*) FROM studio_items WHERE kind='direct_message' AND owner=?", (owner,)).fetchone()[0] >= 2000:
        raise StudioActionError('Conversation limit reached.',409)
    if throttled('direct_message'):
        raise StudioActionError('Please try again later.',429)
    ident = studio_save(c,'direct_message',owner,dict(text=text,sender='teacher',teacher_read=True,student_read=False,**about))
    notify(c,'direct_message_notice',ident,owner=owner)


MAX_PAGE = 200


def direct_message_page(c, owner, teacher, limit, before=''):
    """The newest messages, or those before one already shown, oldest first, and whether more remain.

    The newest page reaches back to the first unread message, so opening a
    conversation still marks every one of them read.
    """
    limit = int(limit)
    if not 1 <= limit <= MAX_PAGE:
        raise ValueError('Invalid page size.')
    where, params = "kind='direct_message' AND owner=?", [owner]
    if before:
        edge = c.execute(f'SELECT created,id FROM studio_items WHERE {where} AND id=?', (owner,before)).fetchone()
        if not edge:
            raise StudioActionError('메시지를 찾을 수 없습니다.',404)
        where += ' AND (created,id)<(?,?)'
        params += edge['created'], edge['id']
    else:
        sender, field = ('student','teacher_read') if teacher else ('teacher','student_read')
        unread = c.execute(f"""SELECT COUNT(*) FROM studio_items WHERE {where} AND created>=(
            SELECT MIN(created) FROM studio_items WHERE {where} AND json_extract(payload,'$.sender')=?
            AND NOT COALESCE(json_extract(payload,?),0))""", (owner,owner,sender,'$.'+field)).fetchone()[0]
        limit = max(limit, unread)
    rows = c.execute(f"""SELECT id,kind,owner,payload,created FROM studio_items WHERE {where}
                         ORDER BY created DESC,id DESC LIMIT ?""", (*params,limit+1)).fetchall()
    return [decode_item(row) for row in reversed(rows[:limit])], len(rows) > limit


def conversation_version(messages, older):
    """Changes with any message, receipt or reaction on the page, so an open chat can ask cheaply."""
    return hashlib.sha256(json.dumps([messages,older],sort_keys=True).encode()).hexdigest()[:32]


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
        save_message(c, kind, owner, message, **{field: True})


def save_message(c, kind, owner, message, **changes):
    payload = {k:v for k,v in message.items() if k not in ('id','kind','owner','created')}
    studio_save(c, kind, owner, {**payload, **changes}, message['id'])


REACTIONS = ('', 'heart', 'like')
REACTIONS_IN_FIVE_MINUTES = 60


def react_to_message(c, owner, messages, teacher, ident, reaction, throttled):
    """One reaction per message, from the side that received it. An empty one takes it back.

    It is kept with the message and sends no notification.
    """
    if reaction not in REACTIONS:
        raise ValueError('Invalid reaction.')
    sender = 'student' if teacher else 'teacher'
    message = next((m for m in messages if m['id'] == ident and m.get('sender') == sender), None)
    if not message:
        raise StudioActionError('메시지를 찾을 수 없습니다.',404)
    if throttled('message_reaction', REACTIONS_IN_FIVE_MINUTES):
        raise StudioActionError('잠시 후 다시 시도해 주세요.',429)
    save_message(c, 'direct_message', owner, message, reaction=reaction)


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
