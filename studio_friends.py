"""Mutual friendships, private threads and audience-checked garden visits."""
import hashlib
import re
import secrets
import time

from flask import request
from studio_http import private_json

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, visible_post, diary_display_names
from studio_friend_rules import news_count, permitted, person_view, relation
from studio_garden_care import appearance, art_seed, care, garden_order, greenhouse, water_schema
from studio_garden_messages import message_schema, next_water_message
from studio_garden_progress import garden_level_progress
from studio_nicknames import name_key

SCOPES = ('private', 'friends', 'members', 'public')
FEED_PAGE = 12


def schema(c):
    water_schema(c)
    message_schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS friend_profiles(
        owner TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL, audience TEXT NOT NULL DEFAULT 'friends')""")
    # Existing members are never enrolled in name discovery automatically.
    if 'discoverable' not in {r['name'] for r in c.execute('PRAGMA table_info(friend_profiles)')}:
        c.execute('ALTER TABLE friend_profiles ADD COLUMN discoverable INTEGER NOT NULL DEFAULT 0 CHECK(discoverable IN (0,1))')
    # Older databases keep a garden_name column. Nothing reads it: a member appears under their own name.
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


def profile(c, owner, audience='public'):
    # A new Greenhouse is 전체 공개 (owner decision, December 26, 2026). A saved audience is never changed here.
    # Opaque stable token is internal only: existing links and in-flight actions survive renames.
    c.execute("INSERT OR IGNORE INTO friend_profiles(owner,code,audience) VALUES(?,?,?)",
              (owner, secrets.token_hex(8), audience))
    return c.execute('SELECT * FROM friend_profiles WHERE owner=?', (owner,)).fetchone()


def member_names(c):
    """The same names shared journals show: an English first name, never a Korean or full family name."""
    names = diary_display_names(c, lambda _: 'Blissful', TEACHER_DIARY_OWNER)
    return {r['id']: names.get(r['id'], 'Member') for r in c.execute('SELECT id FROM students')}


def directory(c, me):
    mine = profile(c, me)
    people, names = [], member_names(c)
    for row in c.execute("""SELECT f.*,p.code,p.owner,p.audience,
          (SELECT COUNT(*) FROM friend_messages m WHERE m.thread=f.thread
             AND m.sender<>? AND m.seen=0) AS unread
        FROM friend_pairs f JOIN friend_profiles p ON p.owner=CASE WHEN f.a=? THEN f.b ELSE f.a END
        WHERE f.a=? OR f.b=? ORDER BY unread DESC,changed DESC""", (me, me, me, me)):
        state = relation(row, me)
        if state not in ('unavailable','none'):
            people.append(dict(**person_view(row, me, state, names),
                               unread=row['unread'] if state == 'friends' else 0))
    return private_json(code=mine['code'], audience=mine['audience'], people=people,
                        discoverable=bool(mine['discoverable']))


def person(c, me, target):
    other = target['owner']
    pair = c.execute('SELECT * FROM friend_pairs WHERE a=? AND b=?',
                     tuple(sorted((me, other)))).fetchone()
    state = relation(pair, me)
    if me == other or state in ('blocked', 'unavailable'):
        return None
    return person_view(target, me, state, member_names(c))


def search(c, me, query):
    """Members who allow it, found by the exact name shared journals show, or by first name alone.

    A member with a nickname is found by that nickname only, so an English name never reveals who uses it.
    """
    key = ' '.join(query.split()).casefold() if isinstance(query, str) and len(query) <= 64 else ''
    if len(key) < 2:
        return context.error('이름을 두 글자 이상 입력해 주세요.')
    names = member_names(c)
    found = []
    for target in c.execute("""SELECT p.*,s.nickname_key,s.english_first_name AS first FROM friend_profiles p JOIN students s ON s.id=p.owner
        WHERE p.discoverable=1 AND p.owner<>? AND s.verified=1
          AND substr(s.id,1,11)<>'trialguest_' AND s.email NOT LIKE '%@invite.blissful.invalid'
          AND s.enrollment_status<>'withdrawn' ORDER BY p.owner""", (me,)).fetchall():
        if target['nickname_key']:
            match = name_key(key) == target['nickname_key']
        else:
            match = key in (names[target['owner']].casefold(), (target['first'] or '').strip().casefold())
        if match:
            result = person(c, me, target)
            if result:
                found.append(result)
    return private_json(people=found[:20], more=len(found) > 20)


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


def garden_view(c, me, target, today, names=None):
    """The one garden projection an authorized visitor sees, in a visit or in the feed."""
    other = target['owner']
    mine = me == other
    growth = garden_level_progress(c, other, persist=False)
    order = garden_order(c, other, growth)
    # Members see whose garden it is. Visitors without an account get no name at all.
    names = (names or member_names(c)) if me else {}
    return dict(name=names.get(other), seed=art_seed(other), mine=mine, can_water=bool(me),
                **appearance(growth, order, own=mine), **greenhouse(c, other, growth, order),
                **care(c, other, today, me))


def feed(c, me, data, today):
    """Gardens whose owners opened them to this viewer, shuffled once per opening of the feed.

    The audience each member chose is the only way in: 전체 공개 for anyone, 회원 전체 for
    signed-in members, 이웃만 for accepted neighbors. A block hides both sides.
    """
    seed, after = data.get('seed'), data.get('after', '')
    if type(seed) is not int or not 0 <= seed < 2**32 or not isinstance(after, str) \
            or not re.fullmatch(r'(?:[01][a-f0-9]{16})?', after):
        return context.error('요청을 확인해 주세요.')
    ranked = []
    for row in c.execute("""SELECT p.*,f.state,f.sender,
          EXISTS(SELECT 1 FROM learning_garden g WHERE g.owner=p.owner) AS planted
        FROM friend_profiles p JOIN students s ON s.id=p.owner
        LEFT JOIN friend_pairs f ON f.a=MIN(p.owner,?1) AND f.b=MAX(p.owner,?1)
        WHERE p.audience<>'private' AND p.owner<>?1 AND s.verified=1
          AND substr(s.id,1,11)<>'trialguest_' AND s.email NOT LIKE '%@invite.blissful.invalid'
          AND s.enrollment_status<>'withdrawn'""", (me or '',)):
        state = relation(row if row['state'] else None, me)
        if permitted(row['audience'], me, row['owner'], state):
            # Gardens that are still bare come after the growing ones.
            order = hashlib.sha256(f"{seed}:{row['code']}".encode()).hexdigest()[:16]
            ranked.append((f"{int(not row['planted'])}{order}", state, row))
    ranked.sort(key=lambda entry: entry[0])
    rest = [entry for entry in ranked if entry[0] > after]
    page = rest[:FEED_PAGE]
    names = member_names(c) if me and page else None
    return private_json(more=len(rest) > FEED_PAGE, after=page[-1][0] if page else after,
                        items=[dict(code=row['code'], state=state, **garden_view(c, me, row, today, names))
                               for _, state, row in page])


def _garden_visit(c, me, target, today, water):
    """Render an authorized visit, including the next message only after a new watering."""
    other = target['owner']
    result = {}
    if water:
        c.execute('DELETE FROM garden_water WHERE owner=? AND day<?', (other, today))
        # A stale tab may have missed a successful watering earlier today.
        result['water_added'] = c.execute(
            'INSERT OR IGNORE INTO garden_water VALUES(?,?,?)', (other, today, me)).rowcount == 1
        if result['water_added']:
            result['water_message'] = next_water_message(c, me)
    return private_json(**result, **garden_view(c, me, target, today))


def handle(c, me, data, today):
    action = data.get('action')
    if not isinstance(action,str):
        return context.error('요청을 확인해 주세요.')
    if action not in ('list','count','feed','search','discoverability','scope','author','visit','water','request','accept','decline','cancel','remove','block','unblock','chat','send'):
        return context.error('요청을 확인해 주세요.')
    if not me and action not in ('visit','feed'):
        return context.error('로그인 후 이용해 주세요.',403)
    if action == 'list':
        return directory(c, me)
    if action == 'count':
        return private_json(count=news_count(c, me))
    if action == 'feed':
        return feed(c, me, data, today)
    if action == 'search':
        return search(c, me, data.get('query'))
    if action == 'discoverability':
        enabled = data.get('enabled')
        if type(enabled) is not bool:
            return context.error('이름 검색 설정을 확인해 주세요.')
        profile(c, me)
        c.execute('UPDATE friend_profiles SET discoverable=? WHERE owner=?', (int(enabled), me))
        return private_json(discoverable=enabled)
    if action == 'scope':
        if data.get('audience') not in SCOPES:
            return context.error('공개 범위를 확인해 주세요.')
        profile(c,me)
        c.execute('UPDATE friend_profiles SET audience=? WHERE owner=?',(data['audience'],me))
        return directory(c,me)
    target = None
    if action == 'author' and isinstance(data.get('post'),str):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='diary_sharing'").fetchone():
            return context.error('찾을 수 없어요.',404)
        post = visible_post(c,data['post'],today,TEACHER_DIARY_OWNER,viewer=me)
        if post and post['owner'] != TEACHER_DIARY_OWNER:
            # Another member's tap never opens a Greenhouse its owner has not seen yet.
            target = profile(c,post['owner'],'friends')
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
    if action in ('visit','water'):
        if not permitted(target['audience'],me,other,state):
            return context.error('이 Greenhouse는 볼 수 없어요.',403)
        return _garden_visit(c, me, target, today, water=action == 'water')
    if me == other:
        return context.error('내 Greenhouse예요.')
    if action == 'author':
        return private_json(**person_view(target, me, state, member_names(c)))
    if action in ('chat','send'):
        if state != 'friends':
            return context.error('이웃끼리만 대화할 수 있어요.',403)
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
            # Browsing only reads, so visitors never hold the write lock.
            c.execute('BEGIN' if data.get('action') == 'feed' else 'BEGIN IMMEDIATE')
            me = context.learning_member_id(c)
            result = handle(c,me,data,today)
            if not isinstance(result,tuple):
                c.commit()
            return result
