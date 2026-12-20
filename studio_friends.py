"""Mutual friendships, private threads and audience-checked garden visits."""
import re
import secrets
import time

from flask import request
from studio_http import private_json

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, diary_display_names, visible_post
from studio_garden_care import appearance, art_seed, care, garden_order, water_schema
from studio_garden_progress import garden_level_progress

SCOPES = ('private', 'friends', 'members', 'public')


def schema(c):
    water_schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS friend_profiles(
        owner TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL, audience TEXT NOT NULL DEFAULT 'friends')""")
    c.execute("""CREATE TABLE IF NOT EXISTS friend_pairs(
        a TEXT, b TEXT, sender TEXT, state TEXT, thread TEXT UNIQUE, changed REAL,
        PRIMARY KEY(a,b))""")
    c.execute("""CREATE TABLE IF NOT EXISTS friend_messages(
        id INTEGER PRIMARY KEY, thread TEXT, sender TEXT, body TEXT, created REAL, seen INTEGER DEFAULT 0)""")
    c.execute('CREATE INDEX IF NOT EXISTS friend_history ON friend_messages(thread,id)')
    c.execute('CREATE INDEX IF NOT EXISTS friend_rate ON friend_messages(sender,created)')
    c.execute('CREATE INDEX IF NOT EXISTS friend_recipient ON friend_pairs(b)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_friend_data AFTER DELETE ON students BEGIN
        DELETE FROM friend_messages WHERE thread IN
          (SELECT thread FROM friend_pairs WHERE a=OLD.id OR b=OLD.id);
        DELETE FROM friend_pairs WHERE a=OLD.id OR b=OLD.id;
        DELETE FROM friend_profiles WHERE owner=OLD.id;
        DELETE FROM garden_water WHERE visitor=OLD.id OR owner=OLD.id;
    END""")


def profile(c, owner):
    current = c.execute('SELECT * FROM friend_profiles WHERE owner=?',(owner,)).fetchone()
    if current:
        return current
    c.execute('INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,?)',
              (owner, secrets.token_hex(8), 'friends'))
    return c.execute('SELECT * FROM friend_profiles WHERE owner=?', (owner,)).fetchone()


def relation(pair, me):
    if not pair or pair['state'] == 'inactive':
        return 'none'
    if pair['state'] == 'pending':
        return 'sent' if pair['sender'] == me else 'received'
    if pair['state'] == 'blocked' and pair['sender'] != me:
        return 'unavailable'
    return pair['state']


def permitted(scope, me, owner, state):
    if state in ('blocked', 'unavailable'):
        return False
    return (me == owner or scope == 'public' or (scope == 'members' and bool(me))
            or (scope == 'friends' and state == 'friends'))


def directory(c, me, labels):
    mine = profile(c, me)
    people = []
    for row in c.execute("""SELECT f.*,p.code,p.owner,p.audience,
          (SELECT COUNT(*) FROM friend_messages m WHERE m.thread=f.thread
             AND m.sender<>? AND m.seen=0) AS unread
        FROM friend_pairs f JOIN friend_profiles p ON p.owner=CASE WHEN f.a=? THEN f.b ELSE f.a END
        WHERE f.a=? OR f.b=? ORDER BY unread DESC,changed DESC""", (me, me, me, me)):
        state = relation(row, me)
        if state not in ('unavailable','none'):
            people.append(dict(code=row['code'], name=labels.get(row['owner'], '회원'), state=state,
                               unread=row['unread'] if state == 'friends' else 0, visit=permitted(row['audience'],me,row['owner'],state)))
    return private_json(code=mine['code'], audience=mine['audience'], people=people)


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
        return context.error('친구 상태가 변경됐어요. 목록을 다시 확인해 주세요.',409)
    return private_json(ok=True)


def messages(c, me, pair, data):
    thread = pair['thread']
    if data['action'] == 'send':
        text = data.get('text')
        if not isinstance(text,str) or not 1 <= len(text.strip()) <= 2000:
            return context.error('메시지는 1~2,000자로 입력해 주세요.')
        now = time.time()
        if c.execute('SELECT COUNT(*) FROM friend_messages WHERE sender=? AND created>?',
                     (me,now-60)).fetchone()[0] >= 30:
            return context.error('잠시 후 다시 보내 주세요.',429)
        c.execute('INSERT INTO friend_messages(thread,sender,body,created) VALUES(?,?,?,?)',
                  (thread,me,text.strip(),now))
        c.execute('UPDATE friend_pairs SET changed=? WHERE thread=?',(now,thread))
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


def handle(c, me, data, today):
    action = data.get('action')
    if not isinstance(action,str):
        return context.error('요청을 확인해 주세요.')
    if not me and action != 'visit':
        return context.error('로그인 후 이용해 주세요.',403)
    labels = (diary_display_names(c, lambda _: '', TEACHER_DIARY_OWNER)
              if action in ('list','scope','visit','water','author','find') else {})
    if action == 'list':
        return directory(c,me,labels)
    if action == 'scope':
        if data.get('audience') not in SCOPES:
            return context.error('공개 범위를 확인해 주세요.')
        profile(c,me)
        c.execute('UPDATE friend_profiles SET audience=? WHERE owner=?',(data['audience'],me))
        return directory(c,me,labels)
    target = None
    if action == 'author' and isinstance(data.get('post'),str):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='diary_sharing'").fetchone():
            return context.error('찾을 수 없어요.',404)
        post = visible_post(c,data['post'],today,TEACHER_DIARY_OWNER,viewer=me)
        if post and post['owner'] != TEACHER_DIARY_OWNER:
            target = profile(c,post['owner'])
    elif isinstance(data.get('code'),str) and re.fullmatch('[a-f0-9]{16}',data['code']):
        target = c.execute('SELECT * FROM friend_profiles WHERE code=?',(data['code'],)).fetchone()
    if not target:
        return context.error('찾을 수 없어요.',404)
    other = target['owner']
    if action in ('request','block'):
        profile(c,me)
    pair = c.execute('SELECT * FROM friend_pairs WHERE a=? AND b=?',
                     tuple(sorted((me,other)))).fetchone() if me else None
    state = relation(pair,me)
    if state == 'unavailable':
        return context.error('찾을 수 없어요.',404)
    visit = permitted(target['audience'],me,other,state)
    name = labels.get(other,'회원')
    if action in ('visit','water'):
        if not visit:
            return context.error('이 정원은 볼 수 없어요.',403)
        if action == 'water':
            c.execute('DELETE FROM garden_water WHERE owner=? AND day<?',(other,today))
            c.execute('INSERT OR IGNORE INTO garden_water VALUES(?,?,?)',(other,today,me))
        return private_json(name=name,seed=art_seed(other),mine=me==other,can_water=bool(me),
                       **appearance(garden_level_progress(c,other,persist=False),garden_order(c,other)),
                       **care(c,other,today,me))
    if me == other:
        return context.error('내 친구 코드예요.')
    if action in ('author','find'):
        return private_json(name=name,code=target['code'],state=state,visit=visit)
    if action in ('chat','send'):
        if state != 'friends':
            return context.error('친구끼리만 대화할 수 있어요.',403)
        return messages(c,me,pair,data)
    return change(c,me,other,pair,state,action)


def register_routes(app):
    @app.post('/api/friends')
    def friends():
        data = request.get_json(silent=True)
        if not isinstance(data,dict) or context.review_request():
            return context.error('요청을 확인해 주세요.')
        today = context.now().date().isoformat()
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            me = context.learning_member_id(c)
            result = handle(c,me,data,today)
            if not isinstance(result,tuple):
                c.commit()
            return result
