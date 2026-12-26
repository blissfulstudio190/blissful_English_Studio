"""Stories: one small card for a day. Nothing here asks for a sentence of one's own, and nobody sees a view count."""
import base64
from io import BytesIO
import json
from pathlib import Path
import time
import uuid

from flask import Response, request

import studio_request_context as context
from studio_daily_question import STUDIO, question
from studio_friend_directory import member_names, person, profile
from studio_garden_care import art_seed
from studio_garden_feed import garden_view
from studio_garden_reports import save_report
from studio_http import PRIVATE_CACHE, private_json

CHOICES = json.loads((Path(__file__).resolve().parent / 'frontend/shared/stories.json').read_text(encoding='utf-8'))
WEATHER = {row[0] for row in CHOICES['weather']}
LIFETIME = 86400
DAILY_LIMIT = 10
PHOTO_ENCODED = 2_800_000
PHOTO_SIDE = 1280
SENTENCE_LIMIT = 200
_ACTIVE = "(s.expires>:now)"
_SEEN = """(s.owner=:me OR s.owner=:studio OR s.audience='members' AND :teacher
    OR :me<>'' AND NOT :teacher AND COALESCE(f.state,'')<>'blocked' AND (s.audience='members' OR f.state='friends'))"""


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS stories(
        id TEXT PRIMARY KEY NOT NULL, owner TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
        audience TEXT NOT NULL CHECK(audience IN ('friends','members')), created REAL NOT NULL, expires REAL NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS stories_owner ON stories(owner,created)')
    c.execute('CREATE TABLE IF NOT EXISTS story_photos(story TEXT PRIMARY KEY NOT NULL, image BLOB NOT NULL)')
    c.execute("""CREATE TABLE IF NOT EXISTS story_reactions(
        story TEXT NOT NULL, owner TEXT NOT NULL, emoji TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(story,owner))""")
    c.execute('CREATE TABLE IF NOT EXISTS story_votes(story TEXT NOT NULL, owner TEXT NOT NULL, choice INTEGER NOT NULL, PRIMARY KEY(story,owner))')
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
        WHERE {_ACTIVE} AND {_SEEN} AND (:only='' OR s.id=:only) ORDER BY s.created""",
        dict(now=time.time(), me=STUDIO if teacher else me or '', studio=STUDIO, teacher=bool(teacher), only=only)).fetchall()


def story_view(c, row, viewer, names):
    mine = row['owner'] == viewer
    item = dict(id=row['id'], kind=row['kind'], payload=json.loads(row['payload']), created=row['created'],
                expires=row['expires'], mine=mine, audience=row['audience'])
    reactions = c.execute('SELECT owner,emoji FROM story_reactions WHERE story=? ORDER BY created DESC', (row['id'],)).fetchall()
    item['reaction'] = next((r['emoji'] for r in reactions if r['owner'] == viewer), '')
    if mine:
        # Only the owner learns who answered, never how many merely looked.
        item['reactions'] = []
        for r in reactions:
            code = c.execute('SELECT code FROM friend_profiles WHERE owner=?', (r['owner'],)).fetchone()
            item['reactions'].append(dict(name='선생님' if r['owner'] == STUDIO else names.get(r['owner'], 'Member'), emoji=r['emoji'],
                                          code=code['code'] if code else ''))
    if row['kind'] == 'choice':
        votes = c.execute('SELECT owner,choice FROM story_votes WHERE story=?', (row['id'],)).fetchall()
        item['vote'] = next((r['choice'] for r in votes if r['owner'] == viewer), None)
        if mine or item['vote'] is not None:
            item['votes'] = [sum(r['choice'] == n for r in votes) for n in (0, 1)]
    return item


def story_list(c, me, teacher, today):
    viewer, names, groups = STUDIO if teacher else me, member_names(c), {}
    for row in visible(c, me, teacher):
        groups.setdefault(row['owner'], []).append(story_view(c, row, viewer, names))
    items = []
    if STUDIO not in groups:
        # The first circle is never empty: the studio's place holds today's question.
        asked = question(c, today)
        groups[STUDIO] = [dict(id='studio:' + today, kind='question', payload=dict(q=asked['q'], ko=asked['ko']), created=0, expires=0,
                               mine=False, audience='members', reaction='')]
    for owner, stories in groups.items():
        if owner == STUDIO:
            items.append(dict(name='선생님', studio=True, mine=teacher and stories[0]['mine'], stories=stories))
            continue
        view = {} if owner == viewer or teacher else person(c, me, profile(c, owner, 'friends')) or {}
        items.append(dict(name=names.get(owner, 'Member'), studio=False, mine=owner == viewer, seed=art_seed(owner), stories=stories,
                          code=view.get('code', ''), visit=view.get('visit', False), message=view.get('message', False)))
    items.sort(key=lambda g: (not g['mine'], not g['studio'], -g['stories'][-1]['created']))
    return private_json(groups=items)


def options(c, me, today):
    """What a member can share without writing: saved words, short saved sentences, and today's own answer."""
    def saved(kind, fields, limit):
        rows = c.execute(f"""SELECT id,{','.join(f"json_extract(payload,'$.{f}') AS {f}" for f in fields)} FROM studio_items
            WHERE owner=? AND kind=? AND json_valid(payload) ORDER BY created DESC LIMIT ?""", (me, kind, limit))
        return [dict(row) for row in rows]
    sentences = [s for s in saved('scrap', ('text', 'title', 'source_type'), 100)
                 if s['source_type'] == 'excerpt' and s['text'] and len(s['text']) <= SENTENCE_LIMIT][:20]
    row = c.execute("SELECT text FROM daily_answers WHERE owner=? AND day=? AND text<>''", (me, today)).fetchone()
    return private_json(words=[w for w in saved('vocab', ('expression', 'meaning'), 30) if w['expression']],
                        sentences=[dict(id=s['id'], text=s['text'], title=s['title']) for s in sentences], answer=row['text'] if row else '')


def clean_photo(value):
    """Decode, turn upright and encode again, so no location or camera record is kept."""
    from PIL import Image, ImageOps
    prefix = 'data:image/jpeg;base64,'
    if not isinstance(value, str) or not value.startswith(prefix) or len(value) > PHOTO_ENCODED:
        raise ValueError('photo')
    with Image.open(BytesIO(base64.b64decode(value[len(prefix):], validate=True))) as image:
        if image.format != 'JPEG' or max(image.size) > 6000:
            raise ValueError('photo')
        upright = ImageOps.exif_transpose(image).convert('RGB')
        upright.thumbnail((PHOTO_SIDE, PHOTO_SIDE))
        fresh = Image.new('RGB', upright.size)
        fresh.paste(upright)
        output = BytesIO()
        fresh.save(output, format='JPEG', quality=82)
    return output.getvalue()


def _short(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError('text')
    return value.strip()


def _saved(c, me, kind, ident):
    row = isinstance(ident, str) and c.execute('SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind=?', (ident, me, kind)).fetchone()
    if not row:
        raise ValueError('saved')
    return json.loads(row['payload'])


def build(c, me, teacher, kind, data, today):
    """The stored card. Members' words come from what they saved; the server reads them, not the browser."""
    if kind == 'weather' and data.get('weather') in tuple(WEATHER):
        return dict(weather=data['weather'])
    if kind == 'choice' and type(data.get('choice')) is int and 0 <= data['choice'] < len(CHOICES['choice']):
        return dict(options=CHOICES['choice'][data['choice']])
    if kind == 'photo':
        return dict(word=_short(data.get('word'), 40))
    if kind == 'blank' and type(data.get('blank')) is int and 0 <= data['blank'] < len(CHOICES['blank']):
        return dict(text=CHOICES['blank'][data['blank']] + _short(data.get('text'), 120))
    if teacher:
        return dict(text=_short(data.get('text'), 160)) if kind == 'note' else None
    if kind == 'garden':
        view = garden_view(c, me, profile(c, me), today)
        return {key: view[key] for key in ('seed', 'phase', 'variety_offset', 'new_seed', 'wilt', 'growing_place', 'pots', 'look')}
    if kind == 'word':
        item = _saved(c, me, 'vocab', data.get('item'))
        return dict(expression=str(item.get('expression') or '')[:200], meaning=str(item.get('meaning') or '')[:300])
    if kind == 'sentence':
        item = _saved(c, me, 'scrap', data.get('item'))
        return dict(text=_short(item.get('text'), SENTENCE_LIMIT), title=str(item.get('title') or '')[:160])
    if kind == 'answer':
        row = c.execute("SELECT text FROM daily_answers WHERE owner=? AND day=? AND text<>''", (me, today)).fetchone()
        return dict(q=question(c, today)['q'], text=row['text']) if row else None
    return None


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
                                                            'members' if teacher else audience, now, now + LIFETIME))
    if photo:
        c.execute('INSERT INTO story_photos VALUES(?,?)', (ident, photo))
    return None


def respond(c, me, teacher, action, data):
    """React, vote, delete or report. Each needs a story this viewer can still see."""
    viewer, ident = STUDIO if teacher else me, data.get('id')
    row = isinstance(ident, str) and ident and next(iter(visible(c, me, teacher, ident)), None)
    if not row:
        return context.error('이미 사라진 스토리예요.', 404)
    if action == 'delete':
        if not teacher and row['owner'] != me:
            return context.error('내 스토리만 지울 수 있어요.', 403)
        c.execute('DELETE FROM stories WHERE id=?', (ident,))
    elif action == 'report':
        if row['owner'] == STUDIO or teacher:
            return context.error('신고할 수 없는 스토리예요.')
        payload = json.loads(row['payload'])
        words = ' · '.join(str(payload[k]) for k in ('expression', 'meaning', 'word', 'text', 'weather') if payload.get(k)) or 'Greenhouse'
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
        said = ', '.join(('선생님' if r['owner'] == STUDIO else names.get(r['owner'], 'Member')) + ' ' + r['emoji'] for r in found[:3])
        yield dict(id=key, title='내 스토리에 반응했어요', detail=said + (f' 외 {len(found) - 3}명' if len(found) > 3 else ''),
                   created=found[0]['created'], read=key in reads, target='stories', note_id='')


def register_routes(app):
    @app.post('/api/stories')
    def stories():
        data = request.get_json(silent=True)
        action = data.get('action') if isinstance(data, dict) else None
        if action not in ('list', 'options', 'post', 'react', 'vote', 'delete', 'report') or context.review_request():
            return context.error('요청을 확인해 주세요.')
        today = context.now().date().isoformat()
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            me, teacher = context.learning_member_id(c), context.auth()
            if not me and not teacher or action == 'options' and not me:
                return context.error('로그인 후 이용해 주세요.', 403)
            clear_expired(c)
            if action == 'options':
                return options(c, me, today)
            result = None
            if action == 'post':
                result = post(c, me, teacher, data, today)
            elif action != 'list':
                result = respond(c, me, teacher, action, data)
            result = result or story_list(c, me, teacher, today)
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
