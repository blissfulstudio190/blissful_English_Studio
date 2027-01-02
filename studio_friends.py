"""Community routes: follows, member messages and audience-checked Greenhouses."""
import base64
import re
import time

from flask import Response, request

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, visible_post
from studio_friend_directory import PRIVATE_ACCOUNT, SCOPES, directory, member_names, profile, search
from studio_friend_messages import can_message, change, messages, set_account
from studio_friend_rules import accept_waiting, account_schema, asks_first, follow_schema, follow_state, news_count, unread_count, permitted, person_view, standing
from studio_garden_care import water_schema
from studio_garden_comments import change_comment, comment_list, comment_photo, comment_schema, mark_comment, encouragement_page, save_encouragement
from studio_garden_feed import feed, garden_visit, taggable, waterer_list, plant_history
from studio_garden_water_history import cycle_scope
from studio_garden_messages import message_schema
from studio_garden_writing import open_writing, writing_schema
from studio_garden_reports import decide, report_comment, report_list, report_messages, report_schema
from studio_http import PRIVATE_CACHE, private_json
from studio_post_likers import liker_list


def schema(c):
    water_schema(c)
    message_schema(c)
    writing_schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS friend_profiles(
        owner TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL, audience TEXT NOT NULL DEFAULT 'friends')""")
    # Existing members are never enrolled in name discovery automatically.
    if 'discoverable' not in {r['name'] for r in c.execute('PRAGMA table_info(friend_profiles)')}:
        c.execute('ALTER TABLE friend_profiles ADD COLUMN discoverable INTEGER NOT NULL DEFAULT 0 CHECK(discoverable IN (0,1))')
    # A nickname can be found unless its owner turned that off (owner decision, December 30, 2026).
    # Members still shown under an English name stay hidden until they allow it.
    if 'searchable' not in {r['name'] for r in c.execute('PRAGMA table_info(friend_profiles)')}:
        c.execute('ALTER TABLE friend_profiles ADD COLUMN searchable INTEGER NOT NULL DEFAULT 1 CHECK(searchable IN (0,1))')
    account_schema(c)
    # Older databases keep a garden_name column. Nothing reads it: a member appears under their own name.
    c.execute("""CREATE TABLE IF NOT EXISTS friend_pairs(
        a TEXT, b TEXT, sender TEXT, state TEXT, thread TEXT UNIQUE, changed REAL,
        PRIMARY KEY(a,b))""")
    c.execute("""CREATE TABLE IF NOT EXISTS friend_messages(
        id INTEGER PRIMARY KEY, thread TEXT, sender TEXT, body TEXT, created REAL, seen INTEGER DEFAULT 0,
        reaction TEXT NOT NULL DEFAULT '')""")
    if 'reaction' not in {r['name'] for r in c.execute('PRAGMA table_info(friend_messages)')}:
        c.execute("ALTER TABLE friend_messages ADD COLUMN reaction TEXT NOT NULL DEFAULT ''")
    follow_schema(c)
    comment_schema(c)
    report_schema(c)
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
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_water_news AFTER DELETE ON students BEGIN
        DELETE FROM garden_water_news WHERE owner=OLD.id;
    END""")


def comment_action(c, me, target, action, data, teacher):
    """Comments, tags and reports in a garden the caller may open."""
    other = target['owner']
    if action == 'report':
        return report_comment(c, other, me, data)
    if action == 'tag':
        start = data.get('query').casefold() if isinstance(data.get('query'), str) else ''
        found = sorted((rank, name, row['code']) for row, name, rank in taggable(c, me, other) if name.casefold().startswith(start))
        return private_json(people=[dict(name=name, code=code) for _, name, code in found[:6]])
    if action in ('comments','comment','uncomment','like','pin'):
        codes = data.get('tags') if action == 'comment' and me and isinstance(data.get('tags'), list) else []
        tagged = [(row['owner'], name) for row, name, _ in taggable(c, me, other) if row['code'] in codes] if codes else []
        failure = None if action == 'comments' else mark_comment(c, other, me, data) if action in ('like','pin') else change_comment(c, other, me, data, teacher, tagged)
        return failure or private_json(comments=comment_list(c, other, me, member_names(c), teacher), can_comment=bool(me))


def handle(c, me, data, today):
    action = data.get('action')
    if not isinstance(action,str):
        return context.error('요청을 확인해 주세요.')
    if action not in ('list','count','feed','search','discoverability','account','scope','author','visit','water','encourage','encouragements','comments','comment','uncomment','like','pin','tag','waterers','plant_history','likers','read','line','report','report_messages','reports','decide','request','unfollow','accept','decline','cancel','remove','block','unblock','chat','send','react'):
        return context.error('요청을 확인해 주세요.')
    teacher = context.auth()
    if not me and action not in ('visit','feed') and not (teacher and action in ('read','comments','encouragements','uncomment','reports','decide','likers')):
        return context.error('로그인 후 이용해 주세요.',403)
    if action == 'list':
        return directory(c, me)
    if action == 'count':
        return private_json(count=news_count(c, me), messages=unread_count(c, me))
    if action == 'feed':
        return feed(c, me, data, today)
    if action in ('reports', 'decide'):
        if not teacher:
            return context.error('관리자 로그인이 필요합니다.', 403)
        return report_list(c) if action == 'reports' else decide(c, data)
    if action == 'waterers':
        return waterer_list(c, me)
    if action == 'plant_history':
        offset, water_offset = data.get('offset',0), data.get('water_offset',0)
        if any(type(n) is not int or not 0<=n<=100000 for n in (offset,water_offset)):
            return context.error('요청을 확인해 주세요.')
        return plant_history(c, me, data.get('cycle'), offset, water_offset)
    if action == 'likers':
        return liker_list(c, me, data.get('post'), today, teacher)
    if action == 'search':
        return search(c, me, data.get('query'))
    if action == 'discoverability':
        enabled = data.get('enabled')
        if type(enabled) is not bool:
            return context.error('이름 검색 설정을 확인해 주세요.')
        profile(c, me)
        c.execute('UPDATE friend_profiles SET discoverable=?,searchable=? WHERE owner=?', (int(enabled), int(enabled), me))
        return private_json(discoverable=enabled)
    if action == 'account':
        if type(data.get('private')) is not bool:
            return context.error('계정 공개 설정을 확인해 주세요.')
        profile(c, me)
        return set_account(c, me, data['private'])
    if action == 'scope':
        if data.get('audience') not in SCOPES:
            return context.error('공개 범위를 확인해 주세요.')
        if profile(c,me)['private'] and data['audience'] in ('members','public'):
            # The garden menu asks first, then opens the account together with the garden.
            if data.get('open_account') is not True:
                return context.error(PRIVATE_ACCOUNT,409)
            set_account(c,me,False)
        c.execute('UPDATE friend_profiles SET audience=? WHERE owner=?',(data['audience'],me))
        if not asks_first(profile(c, me)):
            accept_waiting(c, me, time.time())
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
    pair, state = standing(c, me, other)
    if state == 'unavailable':
        return context.error('찾을 수 없어요.',404)
    if action in ('visit','water','encourage','encouragements','read','line','comments','comment','uncomment','like','pin','tag','report'):
        if not permitted(target['audience'],me,other,state):
            return context.error('이 정원은 볼 수 없어요.',403)
        if action in ('encourage','encouragements'):
            offset = data.get('offset', 0)
            if type(offset) is not int or not 0 <= offset <= 100000:
                return context.error('요청을 확인해 주세요.')
            if action == 'encourage':
                failure = save_encouragement(c, other, me, today, data)
                if failure: return failure
            return private_json(**encouragement_page(c, other, me, member_names(c), teacher, offset, cycle_scope(c, other)))
        if action in ('read','line'):
            return open_writing(c, me, other, today, action, data)
        if action not in ('visit','water'):
            return comment_action(c, me, target, action, data, teacher)
        encouragement = None
        if action == 'water' and 'encouragement' in data:
            if me == other:
                return context.error('다른 회원에게만 응원을 보낼 수 있어요.', 403)
            text = data['encouragement']
            if not isinstance(text, str) or len(text.strip()) > 500:
                return context.error('응원은 500자까지 입력해 주세요.')
            encouragement = text.strip()
        return garden_visit(c, me, target, today, water=action == 'water', encouragement=encouragement)
    if me == other:
        return context.error('내 정원이에요.')
    if action == 'author':
        return private_json(**person_view(target, me, state, member_names(c), follow_state(c, other, me)))
    if action == 'report_messages':
        return report_messages(c, me, other, pair, data)
    if action in ('chat','send','react'):
        if not can_message(c, me, target, pair, state):
            return context.error('팔로우한 회원의 메시지만 받는 회원이에요.',403)
        return messages(c,me,other,pair,data)
    return change(c,me,target,state,action)


def register_routes(app):
    @app.get('/api/friends/comment-photo')
    def garden_comment_photo():
        code, ident, photo = request.args.get('garden', ''), request.args.get('comment', ''), None
        with context.db() as c:
            me, teacher = context.learning_member_id(c), context.auth()
            # Profile photos stay with signed-in members, as in the shared journals.
            target = c.execute('SELECT * FROM friend_profiles WHERE code=?', (code,)).fetchone() if (me or teacher) and not context.review_request() else None
            if target and permitted(target['audience'], me, target['owner'], standing(c, me, target['owner'])[1]):
                photo = comment_photo(c, target['owner'], me, ident)
        if not photo:
            return context.error('찾을 수 없어요.', 404)
        return Response(base64.b64decode(photo.partition(',')[2]), mimetype='image/jpeg', headers={
            'Cache-Control': PRIVATE_CACHE, 'X-Content-Type-Options': 'nosniff', 'Cross-Origin-Resource-Policy': 'same-origin'})

    @app.post('/api/friends')
    def friends():
        data = request.get_json(silent=True)
        if not isinstance(data,dict) or context.review_request():
            return context.error('요청을 확인해 주세요.')
        today = context.now().date().isoformat()
        with context.db() as c:
            # Browsing only reads, so visitors never hold the write lock.
            c.execute('BEGIN' if data.get('action') in ('feed','encouragements','waterers','plant_history') else 'BEGIN IMMEDIATE')
            me = context.learning_member_id(c)
            result = handle(c,me,data,today)
            if not isinstance(result,tuple):
                c.commit()
            return result
