"""The guest homepage's Content section: the newest public Toofish posts as a picture grid.

Content, Learning and Booking are three sections of one page (owner request, December 30,
2026), for visitors and members alike. They are switched only when there is a post to show; otherwise the page keeps all of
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
import zlib
from urllib.parse import quote

from flask import Response, request
from PIL import Image, ImageOps

import studio_request_context as context
import studio_settings as settings
from studio_attachment_files import stored_file
from studio_post_slides import next_episodes
from studio_home_labels import MORE, SECTIONS, SERVICES
from studio_markup import IMAGE_DATA
from studio_media_budget import WorkBudget

POSTS = 10
SHORT_CATEGORIES = {'Daily English': 'Daily Conversation', 'Movie English': 'Movie Clips',
                    'Book Recommendations (책과 함께 커피한잔)': 'Book Recommendations', 'Studio news': 'Studio News'}

_worker = WorkBudget(1)
_thumbnails = OrderedDict()


def public_posts():
    """Only the few fields a tile needs, so stored pictures are not loaded for the page."""
    with context.db() as c:
        posts = [dict(row) for row in c.execute("""
            SELECT id, length(payload) AS version, json_extract(payload,'$.slides') AS pictures,
                   json_extract(payload,'$.title') AS title, json_extract(payload,'$.expression') AS expression,
                   json_extract(payload,'$.category') AS category, substr(json_extract(payload,'$.content'),1,600) AS content, json_extract(payload,'$.url') AS url,
                   COALESCE(json_array_length(payload,'$.slides'),0) AS slides,
                   COALESCE(json_array_length(payload,'$.cards'),0) AS cards,
                   (instr(COALESCE(json_extract(payload,'$.rich'),''),'data:image/')>0
                    OR lower(COALESCE(json_extract(payload,'$.attachment.name'),'')) GLOB '*.png'
                    OR lower(COALESCE(json_extract(payload,'$.attachment.name'),'')) GLOB '*.jp*g') AS picture
            FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'
              AND json_valid(payload) AND json_extract(payload,'$.published')=1
            ORDER BY created DESC, id LIMIT ?""", (POSTS,))]
    for post in posts:
        # A new picture order keeps the length, so the order itself is part of the version.
        order = ' '.join(slide['id'] for slide in json.loads(post.pop('pictures') or '[]'))
        post['version'] = f"{post['version']}-{zlib.crc32(order.encode()):x}" if order else post['version']
    return posts


def series_order():
    """Every public episode, not only the ten on the page: the next one can be older than all of them."""
    with context.db() as c:
        return next_episodes([dict(row) for row in c.execute("""
            SELECT id, created, json_extract(payload,'$.title') AS title, json_extract(payload,'$.series') AS series,
                   json_extract(payload,'$.episode') AS episode
            FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'
              AND json_valid(payload) AND json_extract(payload,'$.published')=1
              AND json_extract(payload,'$.series')<>'' AND json_extract(payload,'$.episode')>0""")])


def practice(post):
    """The English expression of a post and the Korean its writer explains it with, for the practice card."""
    expression = str(post['expression'] or '').strip()
    if not re.search('[A-Za-z]', expression) or re.search('[가-힣]', expression) or len(expression) > 120:
        return ''
    meaning = next((line.strip() for line in str(post['content'] or '').splitlines() if re.search('[가-힣]', line)), '')
    return ' data-say="' + escape(expression) + '" data-meaning="' + escape((meaning or str(post['title'] or '')).strip()[:120]) + '"'


def tile(post, following=None):
    title, expression = (str(post[key] or '').strip() for key in ('title', 'expression'))
    category = SHORT_CATEGORIES.get(post['category'], post['category'] or '')
    video = re.fullmatch(r'https://www\.youtube\.com/(?:shorts/|watch\?v=)([A-Za-z0-9_-]{11})', post['url'] or '')
    image = large = ''
    if post['slides'] or post['cards'] or post['picture']:
        image = '/api/post-thumbnail/' + quote(post['id'], safe='') + '?v=' + str(post['version'])
        # A phone shows one post per row and the whole picture (owner request, December 30, 2026).
        large = '<source media="(max-width:600px)" srcset="' + escape(image + '&large=1') + '">'
    elif video:
        image = 'https://i.ytimg.com/vi/' + video[1] + '/hqdefault.jpg'
    # The words stay behind the picture, so a picture that fails to load leaves a readable tile.
    face = '<b>' + escape(expression or title) + '</b>'
    if image:
        face += '<picture>' + large + '<img src="' + escape(image) + '" alt="" width="480" height="480" loading="lazy" decoding="async"></picture>'
    pages = max(post['slides'], post['cards'])
    if pages > 1:
        face += '<small>1/' + str(pages) + '</small>'
    turns = ''
    if post['slides'] > 1 and image:
        turns = ' data-slides="' + str(post['slides']) + '"'
        if following:
            turns += ' data-next="' + escape(following['id']) + '" data-next-title="' + escape(str(following['title'] or '')) + '"'
    return ('<li><a href="/?page=daily-beatitudes&amp;post=' + quote(post['id'], safe='') + '"' + turns + practice(post) + '><span class="home-post-face">'
            + face + '</span><span class="home-post-title">' + escape(title or expression)
            + '</span><span class="home-post-category">' + escape(category) + '</span></a></li>')


# What each activity gives the plant: reading content is sunlight, studying is water, a diary is food.
GIFTS = (
    ('sun', '햇빛', '읽기', '<circle cx="12" cy="12" r="4"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M18.4 5.6l-1.8 1.8M7.4 16.6l-1.8 1.8"/>'),
    ('water', '물', '학습', '<path d="M12 3.5c3.5 4.2 5.5 7 5.5 10a5.5 5.5 0 0 1-11 0c0-3 2-5.8 5.5-10Z"/>'),
    ('food', '양분', '일기', '<path d="M12 20v-9M12 11c0-3.5 2.5-6 7-6 0 4.5-2.5 7-7 7M12 14c0-2.8-2-4.8-6-4.8 0 3.6 2 5.6 6 5.6"/>'),
)


def plant_strip():
    gifts = ''.join(
        '<button type="button" data-gift="' + name + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + icon
        + '</svg><span>' + label + '</span><small>' + action + '</small></button>' for name, label, action, icon in GIFTS)
    return ('<div id="plantCare" role="region" aria-label="내 식물" hidden><button type="button" id="plantCarePlant"></button>'
            '<p id="plantCareState" role="status"></p>'
            '<button type="button" class="link" id="plantCareVisit" title="Treedays">물 주러 가기</button>'
            '<div class="plant-care-gifts">' + gifts + '</div>'
            '<p id="plantCareVisitors" hidden></p></div>')


def home_feed(role):
    """The section switch above the pages and the Content section, or two empty strings."""
    try:
        posts = public_posts() if role in ('guest', 'member') else []
        following = series_order() if posts else {}
    except sqlite3.Error:
        posts = []
    if not posts:
        return '', ''
    tabs = ''.join(
        '<button type="button" data-home-open="' + name + '"' + (' aria-current="true"' if name == 'content' else '')
        + '><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + icon + '</svg><span><b lang="en">' + label + '</b><small>' + korean + '</small></span></button>'
        for name, label, korean, icon in SECTIONS)
    member = role == 'member'
    # Where visiting gardens is off, Treedays has no page of its own to open.
    services = ''.join('<option value="' + key + '" data-more="' + ('' if key == 'treedays' and not settings.GARDEN_BROWSING else escape(href))
                       + '">' + label + '</option>' for key, label, href in SERVICES)
    return ('<nav id="homeSections" aria-label="콘텐츠, 학습, 예약" data-section="content" data-for="'
            + ('student' if member else 'guest') + '">' + tabs + '</nav>' + (plant_strip() if member else ''),
            '<section class="card" id="homeFeed" data-home-panel="content" aria-label="콘텐츠">'
            '<div class="home-feed-heading"><img id="homeFeedMark" src="/static/toofish-logo.svg" alt="" width="28" height="28"><select id="homeFeedKind" aria-label="콘텐츠 선택">' + services + '</select>'
            '<a class="link" id="homeFeedMore" href="/?page=daily-beatitudes">' + MORE + '</a></div>'
            '<ul id="homePosts">' + ''.join(tile(post, following.get(post['id'])) for post in posts) + '</ul><ul id="homeOther" hidden></ul><p class="tiny" id="homeOtherStatus" role="status" hidden></p></section>')


def first_picture(c, saved, number=1):
    """The picture a reader sees first when the post opens, or another of its slides."""
    slides = saved.get('slides') or []
    if slides:
        return stored_file(c, slides[number - 1]['id'])['data'] if 1 <= number <= len(slides) else None
    if number != 1:
        return None
    encoded = IMAGE_DATA.search(saved.get('rich') or '')
    if encoded:
        return base64.b64decode(encoded[2])
    attachment = saved.get('attachment') or {}
    if re.search(r'\.(png|jpe?g)$', attachment.get('name') or '', re.I) and attachment.get('data'):
        return base64.b64decode(attachment['data'])
    cards = saved.get('cards') or []
    return base64.b64decode(cards[0]['image']) if cards else None


def thumbnail(raw, large=False):
    """A cropped square for the grid, or the whole picture for a phone's full-width post."""
    key, box = (hashlib.sha256(raw).digest(), large), (1080, 1350) if large else (960, 960)
    if key not in _thumbnails:
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 16000000:
                raise ValueError('Picture is too large.')
            image.draft('RGB', box)
            picture = ImageOps.exif_transpose(image).convert('RGBA')
        picture.thumbnail(box)
        flat = Image.new('RGB', picture.size, 'white')
        flat.paste(picture, mask=picture)
        output = BytesIO()
        small = flat if large else ImageOps.fit(flat, (480, 480), centering=(.5, .35))
        small.save(output, 'WEBP', quality=78)
        _thumbnails[key] = output.getvalue()
        while len(_thumbnails) > 96:
            _thumbnails.popitem(last=False)
    return _thumbnails[key]


def register_routes(app):
    @app.get('/api/post-thumbnail/<post>')
    def post_thumbnail(post):
        """A small picture, only while the post itself is public."""
        with context.db() as c:
            row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
                AND owner='public_marketing'""", (post,)).fetchone()
            saved = json.loads(row['payload']) if row else {}
            raw = None
            if saved.get('published') is True:
                try:
                    raw = first_picture(c, saved, request.args.get('slide', 1, int))
                except (ValueError, KeyError, TypeError):
                    pass
        if not raw:
            return context.error('이미지를 찾을 수 없습니다.', 404)
        with _worker.lease(timeout=10) as acquired:
            if not acquired:
                return context.error('잠시 후 다시 시도해 주세요.', 503)
            try:
                small = thumbnail(raw, request.args.get('large') == '1')
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                return context.error('이미지를 찾을 수 없습니다.', 404)
        # studio_response_policy keeps it out of shared caches.
        return Response(small, mimetype='image/webp')
