"""Picture slides on a Toofish post: up to 20 images, read one at a time by swiping.

A slide is an {id, name} entry in the post's `slides`; its bytes live in attachment_files
beside every other attachment, so they are never resized or counted in the post's text.
It may also carry what the picture says, because the site cannot read lettering in an image:
`text`, `meaning` and `words`, which members save to their vocabulary or keep with one cut.
"""
from hashlib import sha256
from io import BytesIO
import json
import re

from flask import Response, request
from PIL import Image

import studio_request_context as context
from studio_slide_delivery import VERSION, display_picture
from studio_attachment_files import stored_file
from studio_items import StudioActionError, studio_save, studio_text

MAX_SLIDES = 20
NOTE_LIMITS = dict(text=600, meaning=600)
MAX_WORDS = 6
MAX_QUESTIONS = 5
LEVELS = ('easy', 'normal', 'hard')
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


def slide_note(note):
    """What one picture says: its English, its Korean and its study words."""
    words = note.get('words', []) if isinstance(note, dict) else None
    if not isinstance(words, list) or len(words) > MAX_WORDS or not all(isinstance(w, dict) for w in words):
        raise ValueError(f'컷별 단어는 {MAX_WORDS}개까지 넣을 수 있어요.')
    saved = {key: studio_text(note, key, limit, required=False) for key, limit in NOTE_LIMITS.items()}
    saved['words'] = [dict(expression=studio_text(w, 'expression', 200), meaning=studio_text(w, 'meaning', 200)) for w in words]
    return {key: value for key, value in saved.items() if value}


def has_note(slide):
    return bool(slide.get('text') or slide.get('words'))


def noted_slides(slides, notes):
    """Attach the editor's notes in picture order. An older form that sends none keeps them."""
    if notes is None:
        return slides
    if not isinstance(notes, list) or len(notes) > len(slides):
        raise ValueError('컷 설명이 이미지보다 많아요. 한 줄에 한 컷씩 적어 주세요.')
    notes = notes + [{}] * (len(slides) - len(notes))
    # `read` says that the pictures were already read once, so a cover without lettering is not paid for again.
    return [dict(id=slide['id'], name=slide['name'], **slide_note(note), **({'read': True} if slide.get('read') else {}))
            for slide, note in zip(slides, notes)]


def quiz_levels(x, slides, old):
    """The teacher's own practice questions, by picture. None keeps them automatic; a removed picture takes its own along."""
    if 'quiz' not in x:
        kept, known = old.get('quiz') if slides else None, {slide['id'] for slide in slides}
        return {level: [q for q in kept.get(level, []) if q['slide'] in known] for level in LEVELS} if kept else None
    # Another PDF has no passages yet, so its questions start automatic again.
    if x['quiz'] is None or not slides:
        return None
    if not isinstance(x['quiz'], dict) or set(x['quiz']) - set(LEVELS):
        raise ValueError('공부하기 문제를 확인해 주세요.')
    return {level: [quiz_question(q, slides) for q in quiz_list(x['quiz'].get(level, []))] for level in LEVELS}


def quiz_list(questions):
    if not isinstance(questions, list) or len(questions) > MAX_QUESTIONS or not all(isinstance(q, dict) for q in questions):
        raise ValueError(f'공부하기 문제는 난이도마다 {MAX_QUESTIONS}개까지 만들 수 있어요.')
    return questions


def quiz_question(q, slides):
    cut, kind, wrong = q.get('cut'), q.get('kind'), q.get('wrong')
    if type(cut) is not int or not 0 <= cut < len(slides) or kind not in ('choice', 'type') or not isinstance(wrong, list) or len(wrong) > 3:
        raise ValueError('공부하기 문제를 확인해 주세요.')
    answer, sentence, hint = studio_text(q, 'answer', 200), studio_text(q, 'sentence', 600, False), studio_text(q, 'hint', 200, False)
    plain = lambda text: text.replace('‘', "'").replace('’', "'").casefold().strip()
    wrong = [text.strip() for text in wrong if isinstance(text, str) and text.strip()]
    if sentence and plain(answer) not in plain(sentence) or not (sentence or hint):
        raise ValueError('공부하기 문제의 문장 안에 정답이 그대로 들어 있어야 해요.')
    if any(len(text) > 200 for text in wrong) or kind == 'choice' and (not wrong or len({plain(t) for t in [answer, *wrong]}) <= len(wrong)):
        raise ValueError('공부하기 문제의 보기를 확인해 주세요.')
    return dict(slide=slides[cut]['id'], kind=kind, sentence=sentence, answer=answer, hint=hint, wrong=wrong)


def attach_quizzes(db, scraps):
    """Give each kept picture the questions its public post has now, so a teacher's correction reaches every member."""
    pictures = {}
    for item in scraps:
        for slide in item.get('slides') or ([item['slide']] if item.get('slide') else item.get('pdf_cuts') or []):
            pictures.setdefault(slide['id'], []).append(item)
    if not pictures:
        return
    for row in db.execute("""SELECT json_extract(payload,'$.quiz') quiz, json_extract(payload,'$.slides') slides,
                json_extract(payload,'$.pdf_study.cuts') cuts FROM studio_items
            WHERE kind='daily_marketing' AND owner='public_marketing' AND json_type(payload,'$.published')='true'
              AND json_type(payload,'$.quiz')='object'"""):
        quiz = json.loads(row['quiz'])
        for slide in json.loads(row['slides'] or '[]') or json.loads(row['cuts'] or '[]'):
            for item in pictures.get(slide['id'], []):
                item['quiz'] = quiz


def attach_whole_posts(db, scraps):
    """Name the public post a kept picture came from, when that post has something to practise.

    Read each time and never stored, so pictures kept earlier have it too, and a hidden post is not offered.
    """
    kept = {}
    for item in scraps:
        if isinstance(item.get('slide'), dict):
            kept.setdefault(item['slide'].get('id'), []).append(item)
    if not kept:
        return
    for row in db.execute("""SELECT id, json_extract(payload,'$.slides') slides, json_extract(payload,'$.quiz') quiz FROM studio_items
            WHERE kind='daily_marketing' AND owner='public_marketing' AND json_type(payload,'$.published')='true'
              AND EXISTS(SELECT 1 FROM json_each(payload,'$.slides') s
                         WHERE json_extract(s.value,'$.id') IN (SELECT value FROM json_each(?)))""", (json.dumps(list(kept)),)):
        slides, quiz = json.loads(row['slides']), json.loads(row['quiz'] or 'null')
        # The teacher's own questions replace the ones made from the words.
        if any(quiz.values()) if quiz else any(slide.get('words') for slide in slides):
            for slide in slides:
                for item in kept.get(slide['id'], []):
                    item['whole_post'] = row['id']


def post_series(x, old):
    """The series a post belongs to and its episode. An older form that sends neither keeps them."""
    if 'series' not in x and 'episode' not in x:
        return dict(series=old.get('series') or '', episode=old.get('episode'))
    series, episode = studio_text(x, 'series', 80, False), x.get('episode')
    if not series and episode in (None, ''):
        return dict(series='', episode=None)
    if not series or type(episode) is not int or not 1 <= episode <= 9999:
        raise ValueError('시리즈 이름과 몇 화인지 숫자로 함께 적어 주세요.')
    return dict(series=series, episode=episode)


def next_episodes(posts):
    """Each post's next one in its own series: by episode, then in the order they were posted."""
    series = {}
    for post in posts:
        if post.get('series') and post.get('episode'):
            series.setdefault(' '.join(post['series'].split()).casefold(), []).append(post)
    following = {}
    for episodes in series.values():
        episodes.sort(key=lambda post: (post['episode'], post['created'], post['id']))
        following.update((post['id'], after) for post, after in zip(episodes, episodes[1:]))
    return following


def saved_slide_ids(db, owner):
    return {row[0] for row in db.execute("""SELECT json_extract(payload,'$.slide.id') FROM studio_items
        WHERE kind='scrap' AND owner=? AND json_valid(payload) AND json_extract(payload,'$.source_type')='slide'""", (owner,))}


def add_slide_scrap(db, owner, data):
    """Keep one picture. The copy survives later edits to the post, like every other scrap."""
    post, ident = studio_text(data, 'post_id', 100), studio_text(data, 'slide_id', 32)
    row = db.execute("""SELECT created,payload FROM studio_items WHERE id=? AND kind='daily_marketing'
        AND owner='public_marketing'""", (post,)).fetchone()
    saved = json.loads(row['payload']) if row else {}
    slides = saved.get('slides') or []
    number = next((n for n, slide in enumerate(slides, 1) if slide['id'] == ident), 0)
    if saved.get('published') is not True or not number:
        raise StudioActionError('Post not found.', 404)
    if ident in saved_slide_ids(db, owner):
        return True
    if db.execute("SELECT COUNT(*) FROM studio_items WHERE kind='scrap' AND owner=?", (owner,)).fetchone()[0] >= 300:
        raise ValueError('최대 300개까지 스크랩할 수 있습니다.')
    slide = slides[number - 1]
    title = f"{saved['title']} · {number} / {len(slides)}"
    text = '\n'.join(filter(None, (slide.get('text'), slide.get('meaning')))) or title
    studio_save(db, 'scrap', owner, dict(title=title, text=text, source_type='slide', source_kind='toofish', source_id=post,
                                         post_created=row['created'], slide=slide))
    return False


def picture_response(raw, *, published=False):
    mime = slide_type(raw)
    display = request.args.get('view') == 'display'
    if published:
        digest = sha256(raw).hexdigest()
        tag = digest + ('-' + VERSION if display else '-original')
        # Authorization and publication checks have already run. Revalidate on
        # every use so a withdrawn post never receives a conditional 304.
        if request.if_none_match.contains_weak(tag):
            response = Response(status=304)
        else:
            body, kind = display_picture(raw, mime, digest) if display else (raw, mime)
            response = Response(body, mimetype=kind)
        response.set_etag(tag, weak=True)
        response.headers['Cache-Control'] = 'private, no-cache, max-age=0, must-revalidate'
        response.vary.add('Cookie')
        response.vary.add('Authorization')
    else:
        body, kind = display_picture(raw, mime) if display else (raw, mime)
        response = Response(body, mimetype=kind)
        response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def register_routes(app):
    @app.get('/api/studio/scrap-slide/<ident>')
    @context.learning_resource
    def scrap_slide(c, teacher, member, ident):
        """The picture kept in a member's own scrap, or in a student's for the teacher."""
        row = c.execute("""SELECT json_extract(payload,'$.slide.id') file,json_extract(payload,'$.slides') files
            FROM studio_items WHERE id=? AND kind='scrap' AND (? OR owner=?)""",
                        (ident, int(bool(teacher)), member['id'] if member else '')).fetchone()
        # A whole kept post names one of its own pictures; a single cut has only one.
        wanted = request.args.get('file')
        kept = [slide['id'] for slide in json.loads(row['files'] or '[]')] if row else []
        file = wanted if wanted in kept else row['file'] if row and not wanted else None
        if not file:
            return context.error('이미지를 찾을 수 없습니다.', 404)
        return picture_response(stored_file(c, file)['data'])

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
        return picture_response(raw, published=public)
