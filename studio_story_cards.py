"""What a story card may hold. Members' words come from what they saved; the server reads them, not the browser."""
import base64
from io import BytesIO
import json
from pathlib import Path

from studio_daily_question import question
from studio_friend_directory import profile
from studio_garden_feed import garden_view
from studio_http import private_json
from studio_learning_flow import week_review
import studio_request_context as context

CHOICES = json.loads((Path(__file__).resolve().parent / 'frontend/shared/stories.json').read_text(encoding='utf-8'))
WEATHER = {row[0] for row in CHOICES['weather']}
PHOTO_ENCODED = 2_800_000
PHOTO_SIDE = 1280
SENTENCE_LIMIT = 200
GARDEN_PARTS = ('seed', 'phase', 'variety_offset', 'new_seed', 'wilt', 'growing_place', 'pots', 'look')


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
        return {key: view[key] for key in GARDEN_PARTS}
    if kind == 'week':
        # Numbers and the plant only: which words and which entries stay with the member.
        week, view = week_review(c, me, context.now()), garden_view(c, me, profile(c, me), today)
        return dict({key: week[key] for key in ('start', 'end', 'journals', 'words', 'days')},
                    garden={key: view[key] for key in GARDEN_PARTS}) if week['shown'] and week['days'] else None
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
