"""Journal photos kept beside the writing, so they stay sharp and the entry itself stays light.

An entry names its photo by an id only its writer's session, or a reader of the version that is
shared now, can open. `diary_photo_uses` says which entries need a photo; one that no entry has
needed for a day is removed. The day lets undo bring a photo back.
"""
import base64
import re
import uuid
from datetime import timedelta
from io import BytesIO

from flask import Response, request
from PIL import Image

from studio_http import PRIVATE_CACHE

OWN_PHOTO = '/api/student/diary/photo?id='
OWN_PHOTO_SRC = re.compile(re.escape(OWN_PHOTO) + r'([0-9a-f]{32})')
MAX_PHOTO_BYTES, MAX_PHOTO_SIDE, MAX_UNUSED = 600_000, 2000, 30


def ensure_photo_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS diary_photos (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, image BLOB NOT NULL,
        width INTEGER NOT NULL, height INTEGER NOT NULL, created TEXT NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS diary_photos_owner ON diary_photos(owner,created)')
    c.execute("""CREATE TABLE IF NOT EXISTS diary_photo_uses (
        owner TEXT NOT NULL, day TEXT NOT NULL, id TEXT NOT NULL, PRIMARY KEY(owner,day,id))""")
    c.execute('CREATE INDEX IF NOT EXISTS diary_photo_uses_photo ON diary_photo_uses(id)')
    # A deleted entry takes its photos with it at once, unless another entry shows one too.
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_photos_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_photos WHERE owner=OLD.owner
            AND id IN (SELECT id FROM diary_photo_uses WHERE owner=OLD.owner AND day=OLD.day)
            AND id NOT IN (SELECT id FROM diary_photo_uses WHERE owner=OLD.owner AND day<>OLD.day);
        DELETE FROM diary_photo_uses WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_photos_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_photos WHERE owner=OLD.id;
        DELETE FROM diary_photo_uses WHERE owner=OLD.id;
        END""")


def photo_from_payload(value):
    """The page sends the finished JPEG. It is written out again, so nothing but the picture is kept."""
    try:
        if not isinstance(value, str) or len(value) > MAX_PHOTO_BYTES * 4 // 3 + 4:
            raise ValueError()
        raw = base64.b64decode(value, validate=True)
        with Image.open(BytesIO(raw)) as image:
            if image.format != 'JPEG' or max(image.size) > MAX_PHOTO_SIDE:
                raise ValueError()
            output = BytesIO()
            image.save(output, 'JPEG', quality='keep')
            return output.getvalue(), image.width, image.height
    except (ValueError, OSError, Image.DecompressionBombError, TypeError):
        raise ValueError('사진을 저장하지 못했어요. 다른 사진을 골라 주세요.')


def photo_ids(parts):
    return {found for part in parts or () if isinstance(part, str) for found in OWN_PHOTO_SRC.findall(part)}


def own_photos(c, owner, parts):
    """The photos in the writing that belong to this writer, with their sizes."""
    ids = photo_ids(parts if isinstance(parts, list) else ())
    if not ids or len(ids) > 20:
        return {}
    return {row[0]: (row[1], row[2]) for row in c.execute(
        f"SELECT id,width,height FROM diary_photos WHERE owner=? AND id IN ({','.join('?' * len(ids))})", (owner, *ids))}


def remove_unused(c, owner, now):
    c.execute("""DELETE FROM diary_photos WHERE owner=? AND created<?
        AND id NOT IN (SELECT id FROM diary_photo_uses WHERE owner=?)""",
              (owner, (now() - timedelta(days=1)).isoformat(), owner))


def record_photo_uses(c, owner, day, now):
    """After a save: the writer's own copy and the version readers still see both keep their photos."""
    parts = [part for table in ('diary_rich_text', 'diary_saved_versions') for row in c.execute(
        f'SELECT before_image,after_image FROM {table} WHERE owner=? AND day=?', (owner, day)) for part in row]
    c.execute('DELETE FROM diary_photo_uses WHERE owner=? AND day=?', (owner, day))
    c.executemany('INSERT INTO diary_photo_uses VALUES(?,?,?)', [(owner, day, found) for found in sorted(photo_ids(parts))])
    remove_unused(c, owner, now)


def shared_photo_links(html, post):
    """A reader opens the photo through the shared entry, which is checked every time."""
    return html and html.replace(OWN_PHOTO, f'/api/diary/community/journal-photo?post={post}&amp;id=')


def published_photo(c, owner, day, found):
    """The photo, only while the version shared now shows it with its formatting."""
    row = c.execute("""SELECT CASE WHEN saved.owner IS NOT NULL THEN COALESCE(saved.before_image,'')||COALESCE(saved.after_image,'')
            ELSE COALESCE(rich.before_image,'')||COALESCE(rich.after_image,'') END
        FROM diary_rich_publications rp
        LEFT JOIN diary_saved_versions saved ON saved.owner=rp.owner AND saved.day=rp.day
        LEFT JOIN diary_rich_text rich ON rich.owner=rp.owner AND rich.day=rp.day
        WHERE rp.owner=? AND rp.day=?""", (owner, day)).fetchone()
    return stored_photo(c, owner, found) if row and found in photo_ids([row[0]]) else None


def stored_photo(c, owner, found):
    return c.execute('SELECT image FROM diary_photos WHERE owner=? AND id=?', (owner, found)).fetchone()


def register_diary_photos(app, db, diary_owner, now, reply, schema, shared_post):
    def picture(row):
        if not row:
            return reply(404, error='이미지가 없습니다.')
        return Response(row[0], mimetype='image/jpeg', headers={
            'Cache-Control': PRIVATE_CACHE, 'X-Content-Type-Options': 'nosniff',
            'Cross-Origin-Resource-Policy': 'same-origin'})

    @app.route('/api/student/diary/photo', methods=['GET', 'POST'])
    def diary_photo():
        owner = diary_owner()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')
        if request.method == 'GET':
            with db() as c:
                schema(c)
                return picture(stored_photo(c, owner, request.args.get('id', '')))
        data = request.get_json(silent=True)
        try:
            image, width, height = photo_from_payload(data.get('image') if isinstance(data, dict) else None)
        except ValueError as exc:
            return reply(400, error=str(exc))
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            remove_unused(c, owner, now)
            waiting = c.execute("""SELECT COUNT(*) FROM diary_photos WHERE owner=?
                AND id NOT IN (SELECT id FROM diary_photo_uses WHERE owner=?)""", (owner, owner)).fetchone()[0]
            if waiting >= MAX_UNUSED:
                return reply(429, error='오늘은 사진을 더 올릴 수 없어요.')
            found = uuid.uuid4().hex
            c.execute('INSERT INTO diary_photos VALUES(?,?,?,?,?,?)', (found, owner, image, width, height, now().isoformat()))
            c.commit()
        return reply(src=OWN_PHOTO + found, width=width, height=height)

    @app.get('/api/diary/community/journal-photo')
    def shared_journal_photo():
        key, found = request.args.get('post', ''), request.args.get('id', '')
        if not re.fullmatch(r'[0-9a-f]{64}', key) or not re.fullmatch(r'[0-9a-f]{32}', found):
            return reply(404, error='이미지가 없습니다.')
        viewer = diary_owner()
        with db() as c:
            schema(c)
            c.execute('BEGIN')
            post = shared_post(c, key, viewer)
            return picture(post and published_photo(c, post['owner'], post['day'], found))
