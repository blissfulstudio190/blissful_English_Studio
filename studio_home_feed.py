"""The guest homepage's Content section: the newest public Toofish posts as a picture grid.

Content, Learning and Booking are three sections of one page (owner request, December 30,
2026). They are switched only when there is a post to show; otherwise the page keeps all of
its sections open, one below the other.
"""
import base64
from collections import OrderedDict
import hashlib
from html import escape
from io import BytesIO
import json
import re
import sqlite3
from urllib.parse import quote

from flask import Response
from PIL import Image, ImageOps

import studio_request_context as context
from studio_attachment_files import stored_file
from studio_markup import IMAGE_DATA
from studio_media_budget import WorkBudget

POSTS = 9
SECTIONS = (
    ('content', '콘텐츠', '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 10h16M10 10v10"/>'),
    ('learning', '학습', '<path d="M12 6.5C10 5 7 4.5 4 5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5Zm0 0v13"/>'),
    ('booking', '예약', '<rect x="4" y="5.5" width="16" height="14.5" rx="2.5"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>'),
)
HEADING, MORE, NEXT = '오늘의 영어', '전체 보기', '이 표현, 이렇게 익혀요'
# Labels drawn in the page's subset display font. Post text uses installed fonts.
LABELS = HEADING + MORE + NEXT + ''.join(label for _, label, _ in SECTIONS)
SHORT_CATEGORIES = {'Daily English': 'Daily Conversation', 'Movie English': 'Movie Clips',
                    'Book Recommendations (책과 함께 커피한잔)': 'Book Recommendations', 'Studio news': 'Studio News'}

_worker = WorkBudget(1)
_thumbnails = OrderedDict()


def public_posts():
    """Only the few fields a tile needs, so stored pictures are not loaded for the page."""
    with context.db() as c:
        return [dict(row) for row in c.execute("""
            SELECT id, length(payload) AS version,
                   json_extract(payload,'$.title') AS title, json_extract(payload,'$.expression') AS expression,
                   json_extract(payload,'$.category') AS category, json_extract(payload,'$.url') AS url,
                   COALESCE(json_array_length(payload,'$.slides'),0) AS slides,
                   COALESCE(json_array_length(payload,'$.cards'),0) AS cards,
                   (instr(COALESCE(json_extract(payload,'$.rich'),''),'data:image/')>0
                    OR lower(COALESCE(json_extract(payload,'$.attachment.name'),'')) GLOB '*.png'
                    OR lower(COALESCE(json_extract(payload,'$.attachment.name'),'')) GLOB '*.jp*g') AS picture
            FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'
              AND json_valid(payload) AND json_extract(payload,'$.published')=1
            ORDER BY created DESC, id LIMIT ?""", (POSTS,))]


def tile(post):
    title, expression = (str(post[key] or '').strip() for key in ('title', 'expression'))
    category = SHORT_CATEGORIES.get(post['category'], post['category'] or '')
    video = re.fullmatch(r'https://www\.youtube\.com/(?:shorts/|watch\?v=)([A-Za-z0-9_-]{11})', post['url'] or '')
    image = ''
    if post['slides'] or post['cards'] or post['picture']:
        image = '/api/post-thumbnail/' + quote(post['id'], safe='') + '?v=' + str(post['version'])
    elif video:
        image = 'https://i.ytimg.com/vi/' + video[1] + '/hqdefault.jpg'
    # The words stay behind the picture, so a picture that fails to load leaves a readable tile.
    face = '<b>' + escape(expression or title) + '</b>'
    if image:
        face += '<img src="' + escape(image) + '" alt="" width="480" height="480" loading="lazy" decoding="async">'
    pages = max(post['slides'], post['cards'])
    if pages > 1:
        face += '<small>1/' + str(pages) + '</small>'
    return ('<li><a href="/?page=daily-beatitudes&amp;post=' + quote(post['id'], safe='') + '"><span class="home-post-face">'
            + face + '</span><span class="home-post-title">' + escape(title or expression)
            + '</span><span class="home-post-category">' + escape(category) + '</span></a></li>')


def home_feed():
    try:
        posts = public_posts()
    except sqlite3.Error:
        return ''
    if not posts:
        return ''
    tabs = ''.join(
        '<button type="button" data-home-open="' + name + '"' + (' aria-current="true"' if name == 'content' else '')
        + '><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + icon + '</svg><span>' + label + '</span></button>'
        for name, label, icon in SECTIONS)
    return ('<nav id="homeSections" aria-label="홈 화면" data-section="content">' + tabs + '</nav>'
            '<section class="card" id="homeFeed" data-home-panel="content" aria-labelledby="homeFeedTitle">'
            '<div class="home-feed-heading"><h2 id="homeFeedTitle">' + HEADING + '</h2>'
            '<a class="link" href="/?page=daily-beatitudes">' + MORE + '</a></div>'
            '<ul>' + ''.join(map(tile, posts)) + '</ul>'
            '<button type="button" class="secondary home-next" data-home-open="learning">' + NEXT + '</button></section>')


def first_picture(c, saved):
    """The picture a reader sees first when the post opens."""
    slides = saved.get('slides') or []
    if slides:
        return stored_file(c, slides[0]['id'])['data']
    encoded = IMAGE_DATA.search(saved.get('rich') or '')
    if encoded:
        return base64.b64decode(encoded[2])
    attachment = saved.get('attachment') or {}
    if re.search(r'\.(png|jpe?g)$', attachment.get('name') or '', re.I) and attachment.get('data'):
        return base64.b64decode(attachment['data'])
    cards = saved.get('cards') or []
    return base64.b64decode(cards[0]['image']) if cards else None


def thumbnail(raw):
    key = hashlib.sha256(raw).digest()
    if key not in _thumbnails:
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 16000000:
                raise ValueError('Picture is too large.')
            image.draft('RGB', (960, 960))
            picture = ImageOps.exif_transpose(image).convert('RGBA')
        picture.thumbnail((960, 960))
        flat = Image.new('RGB', picture.size, 'white')
        flat.paste(picture, mask=picture)
        output = BytesIO()
        ImageOps.fit(flat, (480, 480), centering=(.5, .35)).save(output, 'WEBP', quality=78)
        _thumbnails[key] = output.getvalue()
        while len(_thumbnails) > 24:
            _thumbnails.popitem(last=False)
    return _thumbnails[key]


def register_routes(app):
    @app.get('/api/post-thumbnail/<post>')
    def post_thumbnail(post):
        """A small square picture, only while the post itself is public."""
        with context.db() as c:
            row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
                AND owner='public_marketing'""", (post,)).fetchone()
            saved = json.loads(row['payload']) if row else {}
            raw = None
            if saved.get('published') is True:
                try:
                    raw = first_picture(c, saved)
                except (ValueError, KeyError, TypeError):
                    pass
        if not raw:
            return context.error('이미지를 찾을 수 없습니다.', 404)
        with _worker.lease(timeout=10) as acquired:
            if not acquired:
                return context.error('잠시 후 다시 시도해 주세요.', 503)
            try:
                small = thumbnail(raw)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                return context.error('이미지를 찾을 수 없습니다.', 404)
        # studio_response_policy keeps it out of shared caches.
        return Response(small, mimetype='image/webp')
