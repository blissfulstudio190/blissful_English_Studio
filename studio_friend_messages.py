"""Following another member, and messages between two members."""
import secrets
import time

import studio_request_context as context
from studio_conversations import REACTIONS, REACTIONS_IN_FIVE_MINUTES
from studio_friend_directory import profile
from studio_friend_rules import follow_state, narrow, open_to_messages
from studio_http import private_json

# Before the other member answers, someone they do not follow can send this many messages.
FIRST_MESSAGES = 3


def set_account(c, me, private):
    """Closing an account narrows what was wider. Opening it lets in everyone who was waiting; the audiences stay as they are."""
    c.execute('UPDATE friend_profiles SET private=? WHERE owner=?', (int(private), me))
    if private:
        narrow(c, me)
    else:
        c.execute("UPDATE member_follows SET state='following',created=? WHERE followed=? AND state='requested'", (time.time(), me))
    mine = profile(c, me)
    return private_json(private=bool(mine['private']), audience=mine['audience'])


def change(c, me, target, state, action):
    other, now = target['owner'], time.time()
    follower = follow_state(c, other, me)
    if action == 'request' and state == 'none':
        instant = not target['private']
        if not instant and c.execute("SELECT COUNT(*) FROM member_follows WHERE follower=? AND state='requested'",
                                     (me,)).fetchone()[0] >= 30:
            return context.error('보낸 요청은 30개까지 보관할 수 있어요.', 429)
        state = 'following' if instant else 'requested'
        c.execute('INSERT INTO member_follows VALUES(?,?,?,?,?)', (me, other, state, now, int(instant)))
    elif (action, state) in {('unfollow', 'following'), ('cancel', 'requested')}:
        state = 'none'
        c.execute('DELETE FROM member_follows WHERE follower=? AND followed=?', (me, other))
    elif action == 'accept' and follower == 'requested':
        c.execute("UPDATE member_follows SET state='following',created=? WHERE follower=? AND followed=?", (now, other, me))
    elif (action, follower) in {('decline', 'requested'), ('remove', 'following')}:
        c.execute('DELETE FROM member_follows WHERE follower=? AND followed=?', (other, me))
    elif action == 'block' or (action, state) == ('unblock', 'blocked'):
        # Neither side follows the other any longer. The conversation stays, out of reach while the block lasts.
        a, b = sorted((me, other))
        state = 'blocked' if action == 'block' else 'none'
        c.execute("""INSERT INTO friend_pairs VALUES(?,?,?,?,?,?)
                     ON CONFLICT(a,b) DO UPDATE SET state=excluded.state,sender=excluded.sender,
                        changed=excluded.changed""",
                  (a, b, me, 'blocked' if action == 'block' else 'inactive', secrets.token_hex(16), now))
        c.execute('DELETE FROM member_follows WHERE (follower=?1 AND followed=?2) OR (follower=?2 AND followed=?1)', (me, other))
    else:
        return context.error('팔로우 상태가 변경됐어요. 목록을 다시 확인해 주세요.', 409)
    return private_json(ok=True, state=state)


def can_message(c, me, target, pair, state):
    """Any member can write to one who is open to others. A closed account hears from its followers and those it follows.

    An answer is always possible, and a block ends the conversation for both.
    """
    if state in ('blocked', 'unavailable'):
        return False
    return open_to_messages(target, me, state, follow_state(c, target['owner'], me)) or bool(
        pair and c.execute('SELECT 1 FROM friend_messages WHERE thread=? AND sender=?', (pair['thread'], target['owner'])).fetchone())


def react(c, other, pair, data):
    """One reaction per message, from the member who received it. It sends no notice."""
    ident, reaction = data.get('id'), data.get('reaction')
    if reaction not in REACTIONS or type(ident) is not int or not 0 < ident < 2**63:
        return context.error('요청을 확인해 주세요.')
    if context.throttled('message_reaction', REACTIONS_IN_FIVE_MINUTES):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    if not pair or c.execute('UPDATE friend_messages SET reaction=? WHERE id=? AND thread=? AND sender=?',
                             (reaction, ident, pair['thread'], other)).rowcount != 1:
        return context.error('메시지를 찾을 수 없어요.', 404)
    return private_json(ok=True)


def messages(c, me, other, pair, data):
    if data['action'] == 'react':
        return react(c, other, pair, data)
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
        if follow_state(c, other, me) != 'following' and c.execute('''SELECT COUNT(*)>=? AND TOTAL(sender<>?)=0 FROM friend_messages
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
    rows = c.execute("""SELECT id,sender,body,created,reaction FROM friend_messages
        WHERE thread=? AND id<? ORDER BY id DESC LIMIT 51""", (thread,before)).fetchall()
    if rows:
        c.execute('UPDATE friend_messages SET seen=1 WHERE thread=? AND sender<>? AND id>=? AND id<?',
                  (thread,me,rows[min(49,len(rows)-1)]['id'],before))
    return private_json(more=len(rows)>50, items=[dict(id=r['id'],mine=r['sender']==me,
                   text=r['body'],created=r['created'],reaction=r['reaction']) for r in reversed(rows[:50])])
