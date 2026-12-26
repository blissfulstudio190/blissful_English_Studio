"""Neighbor requests, and messages between two members."""
import secrets
import time

import studio_request_context as context
from studio_friend_directory import profile
from studio_friend_rules import permitted
from studio_http import private_json

# Before the other member answers, someone who is not a neighbor can send this many messages.
FIRST_MESSAGES = 3


def change(c, me, other, pair, state, action):
    a,b = sorted((me,other))
    now = time.time()
    if action == 'request' and state == 'none':
        count = c.execute("SELECT COUNT(*) FROM friend_pairs WHERE sender=? AND state='pending'", (me,)).fetchone()[0]
        if count >= 30:
            return context.error('보낸 요청은 30개까지 보관할 수 있어요.',429)
        c.execute("""INSERT INTO friend_pairs VALUES(?,?,?,'pending',?,?)
                     ON CONFLICT(a,b) DO UPDATE SET state='pending',sender=excluded.sender,
                        changed=excluded.changed""",(a,b,me,secrets.token_hex(16),now))
    elif action == 'accept' and state == 'received':
        c.execute("UPDATE friend_pairs SET state='friends',changed=? WHERE a=? AND b=?", (now,a,b))
    elif action == 'block' or (action,state) in {('cancel','sent'), ('decline','received'),
                                                 ('remove','friends'), ('unblock','blocked')}:
        # Keep history inaccessible until both parties accept again.
        state = 'blocked' if action == 'block' else 'inactive'
        c.execute("""INSERT INTO friend_pairs VALUES(?,?,?,?,?,?)
                     ON CONFLICT(a,b) DO UPDATE SET state=excluded.state,sender=excluded.sender,
                        changed=excluded.changed""",(a,b,me,state,secrets.token_hex(16),now))
    else:
        return context.error('이웃 상태가 변경됐어요. 목록을 다시 확인해 주세요.',409)
    return private_json(ok=True)


def can_message(c, me, target, pair, state):
    """Any member can write to one who is open to others. A closed account hears from neighbors only.

    An answer is always possible, and a block ends the conversation for both.
    """
    other = target['owner']
    return (state == 'friends' or state in ('none', 'sent', 'received') and bool(
        target['discoverable'] or permitted(target['audience'], me, other, state)
        or pair and c.execute('SELECT 1 FROM friend_messages WHERE thread=? AND sender=?', (pair['thread'], other)).fetchone()))


def messages(c, me, other, pair, state, data):
    if not pair:
        if data['action'] == 'chat':
            return private_json(more=False, items=[])
        a, b = sorted((me, other))
        profile(c, me)
        c.execute("INSERT INTO friend_pairs VALUES(?,?,?,'inactive',?,?)", (a, b, me, secrets.token_hex(16), time.time()))
        pair = c.execute('SELECT * FROM friend_pairs WHERE a=? AND b=?', (a, b)).fetchone()
    thread = pair['thread']
    if data['action'] == 'send':
        text = data.get('text')
        if not isinstance(text,str) or not 1 <= len(text.strip()) <= 2000:
            return context.error('메시지는 1~2,000자로 입력해 주세요.')
        now = time.time()
        if state != 'friends' and c.execute('''SELECT COUNT(*)>=? AND TOTAL(sender<>?)=0 FROM friend_messages
                WHERE thread=?''', (FIRST_MESSAGES, me, thread)).fetchone()[0]:
            return context.error('답장이 오면 이어서 보낼 수 있어요.', 429)
        if c.execute('SELECT COUNT(*) FROM friend_messages WHERE sender=? AND created>?',
                     (me,now-60)).fetchone()[0] >= 30:
            return context.error('잠시 후 다시 보내 주세요.',429)
        c.execute('INSERT INTO friend_messages(thread,sender,body,created) VALUES(?,?,?,?)',
                  (thread,me,text.strip(),now))
    before = data.get('before', 2**63-1)
    if type(before) is not int or not 0 < before <= 2**63-1:
        return context.error('메시지 범위를 확인해 주세요.')
    rows = c.execute("""SELECT id,sender,body,created FROM friend_messages
        WHERE thread=? AND id<? ORDER BY id DESC LIMIT 51""", (thread,before)).fetchall()
    if rows:
        c.execute('UPDATE friend_messages SET seen=1 WHERE thread=? AND sender<>? AND id>=? AND id<?',
                  (thread,me,rows[min(49,len(rows)-1)]['id'],before))
    return private_json(more=len(rows)>50, items=[dict(id=r['id'],mine=r['sender']==me,
                   text=r['body'],created=r['created']) for r in reversed(rows[:50])])
