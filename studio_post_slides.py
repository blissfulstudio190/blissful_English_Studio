"""Picture slides on a Toofish post: up to 20 images, read one at a time by swiping.

A slide is an {id, name} entry in the post's `slides`; its bytes live in attachment_files
beside every other attachment, so they are never resized or counted in the post's text.
"""
from io import BytesIO
import json
import re

from flask import Response
from PIL import Image

import studio_request_context as context
from studio_attachment_files import stored_file

MAX_SLIDES = 20
TYPES = {'JPEG': 'image/jpeg', 'PNG': 'image/png'}


def slide_type(raw):
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format in TYPES and image.width * image.height <= 16000000:
                image.verify()
                return TYPES[image.format]
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    raise ValueError('JPG 또는 PNG 이미지만 넘겨 보는 이미지로 올릴 수 있어요.')


def chosen_slides(c, x, prior=None):
    """The whole ordered list the editor shows, or the saved one when it did not change."""
    chosen = x.get('slides')
    if chosen is None:
        return prior or []
    if (not isinstance(chosen, list) or len(set(map(str, chosen))) != len(chosen)
            or any(not isinstance(i, str) or not re.fullmatch('[0-9a-f]{32}', i) for i in chosen)):
        raise ValueError('이미지 목록을 확인해 주세요.')
    if len(chosen) > MAX_SLIDES:
        raise ValueError(f'이미지는 {MAX_SLIDES}장까지 올릴 수 있어요.')
    kept = {slide['id']: slide for slide in prior or []}
    slides = []
    for ident in chosen:
        if ident not in kept:
            row = stored_file(c, ident)
            slide_type(row['data'])
            kept[ident] = dict(id=ident, name=row['name'])
        slides.append(kept[ident])
    return slides


def register_routes(app):
    @app.get('/api/post-slide/<post>/<ident>')
    def post_slide(post, ident):
        """One slide, under the same visibility rule as the post that lists it."""
        with context.db() as c:
            row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
                AND owner='public_marketing'""", (post,)).fetchone()
            saved = json.loads(row['payload']) if row else {}
            public = saved.get('published') is True
            if not (public or context.auth()) or all(s['id'] != ident for s in saved.get('slides') or []):
                return context.error('이미지를 찾을 수 없습니다.', 404)
            raw = stored_file(c, ident)['data']
        response = Response(raw, mimetype=slide_type(raw))
        # Slide files never change, but a post can be made private again.
        response.headers['Cache-Control'] = 'private, max-age=3600'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response
