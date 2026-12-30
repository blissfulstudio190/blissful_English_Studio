"""Stories: one small card for a day. Nothing here asks for a sentence of one's own, and only its owner learns who looked."""
import json
import time
import uuid

from flask import Response, request

import studio_request_context as context
from studio_daily_question import STUDIO
from studio_diary_community import TEACHER_DIARY_OWNER
from studio_friend_directory import member_names, person
from studio_friend_rules import private_account
from studio_garden_care import art_seed
from studio_garden_reports import save_report
from studio_http import PRIVATE_CACHE, private_json
from studio_journal_stories import journal_payload
from studio_story_cards import CHOICES, build, clean_photo, options

LIFETIME = 86400
DAILY_LIMIT = 10
_ACTIVE = "(s.expires>:now)"
_SEEN = """(s.owner=:me OR s.owner=:studio OR s.audience='members' AND :teacher
    OR :me<>'' AND NOT :teacher AND COALESCE(f.state,'')<>'blocked' AND (s.audience='members' OR w.state='following'))"""


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS stories(
        id TEXT PRIMARY KEY NOT NULL, owner TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
        audience TEXT NOT NULL CHECK(audience IN ('friends','members')), created REAL NOT NULL, expires REAL NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS stories_owner ON stories(owner,created)')
    c.execute('CREATE TABLE IF NOT EXISTS story_photos(story TEXT PRIMARY KEY NOT NULL, image BLOB NOT NULL)')
    c.execute("""CREATE TABLE IF NOT EXISTS story_reactions(
        story TEXT NOT NULL, owner TEXT NOT NULL, emoji TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(story,owner))""")
    c.execute('CREATE TABLE IF NOT EXISTS story_votes(story TEXT NOT NULL, owner TEXT NOT NULL, choice INTEGER NOT NULL, PRIMARY KEY(story,owner))')
    # Who looked, for the story's owner alone. It leaves with the story.
    c.execute('CREATE TABLE IF NOT EXISTS story_views(story TEXT NOT NULL, owner TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(story,owner))')
    c.execute('CREATE TRIGGER IF NOT EXISTS remove_story_views AFTER DELETE ON stories BEGIN DELETE FROM story_views WHERE story=OLD.id; END')
    c.execute('CREATE TRIGGER IF NOT EXISTS remove_member_story_views AFTER DELETE ON students BEGIN DELETE FROM story_views WHERE owner=OLD.id; END')
    # Entries that already had their day as a story, so saving one again never repeats it.
    c.execute('CREATE TABLE IF NOT EXISTS journal_stories(post TEXT PRIMARY KEY NOT NULL, owner TEXT NOT NULL)')
    c.execute('CREATE TRIGGER IF NOT EXISTS remove_member_journal_stories AFTER DELETE ON students BEGIN DELETE FROM journal_stories WHERE owner=OLD.id; END')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_story_parts AFTER DELETE ON stories BEGIN
        DELETE FROM story_photos WHERE story=OLD.id;
        DELETE FROM story_reactions WHERE story=OLD.id;
        DELETE FROM story_votes WHERE story=OLD.id;
        DELETE FROM community_reports WHERE kind='story' AND target=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_member_stories AFTER DELETE ON students BEGIN
        DELETE FROM stories WHERE owner=OLD.id;
        DELETE FROM story_reactions WHERE owner=OLD.id;
        DELETE FROM story_votes WHERE owner=OLD.id;
    END""")


def clear_expired(c):
    """A story ends after a day. One waiting for the teacher's decision stays stored, out of sight, until then."""
    c.execute("""DELETE FROM stories WHERE expires<=? AND NOT EXISTS(SELECT 1 FROM community_reports r
        WHERE r.kind='story' AND r.target=stories.id AND r.resolved IS NULL)""", (time.time(),))


def visible(c, me, teacher, only=''):
    return c.execute(f"""SELECT s.* FROM stories s LEFT JOIN friend_pairs f ON f.a=MIN(s.owner,:me) AND f.b=MAX(s.owner,:me)
        LEFT JOIN member_follows w ON w.follower=:me AND w.followed=s.owner
        WHERE {_ACTIVE} AND {_SEEN} AND (:only='' OR s.id=:only) ORDER BY s.created""",
        dict(now=time.time(), me=STUDIO if teacher else me or '', studio=STUDIO, teacher=bool(teacher), only=only)).fetchall()


def viewers(c, story, names):
    """Everyone who looked, the latest first, with the emoji they sent. A block hides them, as everywhere else."""
    rows = c.execute("""WITH seen(owner,at) AS (SELECT owner,created FROM story_views WHERE story=:id
            UNION ALL SELECT owner,created FROM story_reactions WHERE story=:id)
        SELECT v.owner,MIN(v.at) AS at,r.emoji,p.code FROM seen v
        LEFT JOIN story_reactions r ON r.story=:id AND r.owner=v.owner
        LEFT JOIN friend_profiles p ON p.owner=v.owner
        LEFT JOIN friend_pairs f ON f.a=MIN(v.owner,:me) AND f.b=MAX(v.owner,:me)
        WHERE v.owner<>:me AND COALESCE(f.state,'')<>'blocked' GROUP BY v.owner ORDER BY at DESC,v.owner""",
                     dict(id=story['id'], me=story['owner'])).fetchall()
    return [dict(name='스튜디오' if r['owner'] == STUDIO else names.get(r['owner'], 'Member'), emoji=r['emoji'] or '', code=r['code'] or '')
            for r in rows]


def story_view(c, row, viewer, names):
    mine = row['owner'] == viewer
    payload = journal_payload(c, row, TEACHER_DIARY_OWNER if viewer == STUDIO else viewer, context.now().date().isoformat()) if row['kind'] == 'journal' else json.loads(row['payload'])
    if payload is None:
        return None
    item = dict(id=row['id'], kind=row['kind'], payload=payload, created=row['created'],
                expires=row['expires'], mine=mine, audience=row['audience'])
    if mine:
        item['viewers'] = viewers(c, row, names)
    else:
        sent = c.execute('SELECT emoji FROM story_reactions WHERE story=? AND owner=?', (row['id'], viewer)).fetchone()
        item['reaction'] = sent['emoji'] if sent else ''
    if row['kind'] == 'choice':
        votes = c.execute('SELECT owner,choice FROM story_votes WHERE story=?', (row['id'],)).fetchall()
        item['vote'] = next((r['choice'] for r in votes if r['owner'] == viewer), None)
        if mine or item['vote'] is not None:
            item['votes'] = [sum(r['choice'] == n for r in votes) for n in (0, 1)]
    return item


def shared_profile(c, me, owner):
    row = c.execute('SELECT * FROM friend_profiles WHERE owner=?', (owner,)).fetchone()
    return row and person(c, me, row) or {}


def story_list(c, me, teacher):
    viewer, names, groups = STUDIO if teacher else me, member_names(c), {}
    for row in visible(c, me, teacher):
        view = story_view(c, row, viewer, names)
        if view:
            groups.setdefault(row['owner'], []).append(view)
    items = []
    for owner, stories in groups.items():
        if owner == STUDIO:
            items.append(dict(name='스튜디오', studio=True, mine=teacher and stories[0]['mine'], stories=stories))
            continue
        view = {} if owner == viewer or teacher else shared_profile(c, me, owner)
        items.append(dict(name=names.get(owner, 'Member'), studio=False, mine=owner == viewer, seed=art_seed(owner), stories=stories,
                          code=view.get('code', ''), visit=view.get('visit', False), message=view.get('message', False)))
    items.sort(key=lambda g: (not g['mine'], not g['studio'], -g['stories'][-1]['created']))
    return private_json(groups=items, private=not teacher and private_account(c, me))


def post(c, me, teacher, data, today):
    owner, kind, audience = STUDIO if teacher else me, data.get('kind'), data.get('audience', 'friends')
    if not isinstance(kind, str) or audience not in ('friends', 'members'):
        return context.error('스토리를 확인해 주세요.')
    now = time.time()
    if c.execute('SELECT COUNT(*) FROM stories WHERE owner=? AND created>?', (owner, now - LIFETIME)).fetchone()[0] >= DAILY_LIMIT:
        return context.error(f'스토리는 하루에 {DAILY_LIMIT}개까지 올릴 수 있어요.', 429)
    try:
        payload = build(c, me, teacher, kind, data, today)
        photo = clean_photo(data.get('photo')) if kind == 'photo' else None
    except (ValueError, OSError):
        payload = None
    if not payload:
        return context.error('올릴 내용을 다시 골라 주세요.')
    ident = uuid.uuid4().hex
    c.execute('INSERT INTO stories VALUES(?,?,?,?,?,?,?)', (ident, owner, kind, json.dumps(payload, ensure_ascii=False),
                                                            'members' if teacher else 'friends' if private_account(c, me) else audience, now, now + LIFETIME))
    if photo:
        c.execute('INSERT INTO story_photos VALUES(?,?)', (ident, photo))
    return None


def respond(c, me, teacher, action, data):
    """Mark as seen, react, vote, delete or report. Each needs a story this viewer can still see."""
    viewer, ident = STUDIO if teacher else me, data.get('id')
    row = isinstance(ident, str) and ident and next(iter(visible(c, me, teacher, ident)), None)
    if not row:
        return context.error('이미 사라진 스토리예요.', 404)
    if action == 'seen':
        if row['owner'] != viewer:
            c.execute('INSERT OR IGNORE INTO story_views VALUES(?,?,?)', (ident, viewer, time.time()))
        return private_json(ok=True)
    if action == 'delete':
        if not teacher and row['owner'] != me:
            return context.error('내 스토리만 지울 수 있어요.', 403)
        c.execute('DELETE FROM stories WHERE id=?', (ident,))
    elif action == 'report':
        if row['owner'] == STUDIO or teacher:
            return context.error('신고할 수 없는 스토리예요.')
        payload = json.loads(row['payload'])
        words = ' · '.join(str(payload[k]) for k in ('expression', 'meaning', 'word', 'text', 'weather') if payload.get(k)) or ('일기' if row['kind'] == 'journal' else 'Greenhouse')
        return save_report(c, 'story', ident, me, row['owner'], ('사진 · ' if row['kind'] == 'photo' else '') + words, data.get('reason'))
    elif row['owner'] == viewer:
        return context.error('내 스토리예요.')
    elif action == 'vote':
        if row['kind'] != 'choice' or type(data.get('choice')) is not int or data['choice'] not in (0, 1):
            return context.error('보기를 골라 주세요.')
        c.execute('INSERT OR IGNORE INTO story_votes VALUES(?,?,?)', (ident, viewer, data['choice']))
    elif data.get('emoji') in CHOICES['reactions']:
        c.execute('INSERT OR REPLACE INTO story_reactions VALUES(?,?,?,?)', (ident, viewer, data['emoji'], time.time()))
    elif data.get('emoji') == '':
        c.execute('DELETE FROM story_reactions WHERE story=? AND owner=?', (ident, viewer))
    else:
        return context.error('이모지를 골라 주세요.')
    return None


def notice_rows(c, me, reads):
    rows = c.execute("""SELECT s.id,r.owner,r.emoji,r.created FROM stories s JOIN story_reactions r ON r.story=s.id
        WHERE s.owner=? AND s.expires>? ORDER BY r.created DESC""", (me, time.time())).fetchall()
    names, stories = member_names(c) if rows else {}, {}
    for row in rows:
        stories.setdefault(row['id'], []).append(row)
    for ident, found in stories.items():
        key = f'story_reaction:{ident}:{len(found)}'
        said = ', '.join(('스튜디오' if r['owner'] == STUDIO else names.get(r['owner'], 'Member')) + ' ' + r['emoji'] for r in found[:3])
        yield dict(id=key, title='내 스토리에 반응했어요', detail=said + (f' 외 {len(found) - 3}명' if len(found) > 3 else ''),
                   created=found[0]['created'], read=key in reads, target='stories', note_id='')


def register_routes(app):
    @app.post('/api/stories')
    def stories():
        data = request.get_json(silent=True)
        action = data.get('action') if isinstance(data, dict) else None
        if action not in ('list', 'options', 'post', 'seen', 'react', 'vote', 'delete', 'report') or context.review_request():
            return context.error('요청을 확인해 주세요.')
        today = context.now().date().isoformat()
        with context.db() as c:
            # Reading never waits for, or holds, the write lock. Expired cards are out of sight already and leave with the next write.
            reading = action in ('list', 'options')
            c.execute('BEGIN' if reading else 'BEGIN IMMEDIATE')
            me, teacher = context.learning_member_id(c), context.auth()
            if not me and not teacher or action == 'options' and not me:
                return context.error('로그인 후 이용해 주세요.', 403)
            if not reading:
                clear_expired(c)
            if action == 'options':
                return options(c, me, today)
            result = None
            if action == 'post':
                result = post(c, me, teacher, data, today)
            elif action != 'list':
                result = respond(c, me, teacher, action, data)
            result = result or story_list(c, me, teacher)
            if not isinstance(result, tuple):
                c.commit()
            return result

    @app.get('/api/stories/photo')
    def story_photo():
        ident = request.args.get('id', '')
        with context.db() as c:
            me, teacher = context.learning_member_id(c), context.auth()
            allowed = (me or teacher) and ident and visible(c, me, teacher, ident) or teacher and c.execute(
                "SELECT 1 FROM community_reports WHERE kind='story' AND target=? AND resolved IS NULL", (ident,)).fetchone()
            row = allowed and c.execute('SELECT image FROM story_photos WHERE story=?', (ident,)).fetchone()
        if not row:
            return context.error('이미 사라진 사진이에요.', 404)
        return Response(row['image'], mimetype='image/jpeg', headers={
            'Cache-Control': PRIVATE_CACHE, 'X-Content-Type-Options': 'nosniff', 'Cross-Origin-Resource-Policy': 'same-origin'})
