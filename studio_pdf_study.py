"""A PDF on a Toofish post: its page as a picture, and study cuts chosen from what it says.

A post with a PDF and no picture slides keeps `pdf_study`: {file, cuts}. Each cut is a short passage with an
{id, page, text, meaning, words}, the shape of a picture slide's note, so vocabulary, scraps and the practice
levels treat both alike. Claude writes the cuts once a post is public (studio_slide_captions.py) and the
teacher can change them. Another PDF starts again.
"""
import base64
from contextlib import closing
import hashlib
from io import BytesIO
import json
import secrets

from studio_attachment_files import CURRENT, stored_file
from studio_documents import PDF_RENDER_LOCK, pdf_page_text
from studio_items import studio_save, studio_text
from studio_post_slides import slide_note

MAX_CUTS = 6
MAX_EDITED = 20
# The first 100 pages (owner request, December 31, 2026), with a fixed most that one document can cost.
# A scan is read from pictures, which cost far more, so 20 pages spread over the same 100 stand for it.
TEXT_PAGES, TEXT_LIMIT, SCAN_PAGES = 100, 300000, 20
PAGE_EDGE = 1400


def _pdf_entry(post):
    """The first PDF of the attachment: its stored id, or '' for the inline file."""
    attachment = post.get('attachment') or {}
    for ident, name in [('', attachment.get('name')), *((f['id'], f['name']) for f in attachment.get('more') or [])]:
        if str(name or '').lower().endswith('.pdf'):
            return ident
    return None


def pdf_key(post):
    """Names the file, so its cuts are never kept for a different one."""
    ident = _pdf_entry(post)
    return hashlib.sha256(post['attachment'].get('data', '').encode()).hexdigest()[:32] if ident == '' else ident


def pdf_bytes(c, post):
    ident = _pdf_entry(post)
    if ident is None:
        return None
    return stored_file(c, ident)['data'] if ident else base64.b64decode(post['attachment']['data'])


def _open(raw, work):
    import pypdfium2 as pdfium
    if not raw.startswith(b'%PDF-'):
        raise ValueError('Invalid PDF.')
    if not PDF_RENDER_LOCK.acquire(timeout=8):
        raise TimeoutError('PDF reader is busy.')
    try:
        with closing(pdfium.PdfDocument(raw)) as doc:
            return work(doc)
    except pdfium.PdfiumError as exc:
        raise ValueError('Invalid PDF.') from exc
    finally:
        PDF_RENDER_LOCK.release()


def _render(doc, number, edge):
    if not 1 <= number <= len(doc):
        raise ValueError('Page not found.')
    with closing(doc[number - 1]) as page:
        width, height = page.get_size()
        if not 0 < width <= 20000 or not 0 < height <= 20000:
            raise ValueError('Unsupported PDF page dimensions.')
        with closing(page.render(scale=min(4, edge / max(width, height)))) as bitmap:
            return bitmap.to_pil().convert('RGB')


def page_picture(raw, number=1, edge=PAGE_EDGE):
    return _open(raw, lambda doc: _render(doc, number, edge))


def trimmed_page(image):
    """The page without its empty margins, so its words are as large as the screen allows.

    A page number alone at the top or bottom goes with them. A page with a colour or picture
    to its edges has no margin and stays whole.
    """
    width, height = image.size
    ink = image.convert('L').point(lambda value: 255 if value < 235 else 0)
    bands = []
    for y in range(height):
        row = ink.crop((0, y, width, y + 1)).getbbox()
        if not row:
            continue
        # Lines closer than a wide gap belong together.
        if bands and y - bands[-1][3] < height * .025:
            left, top, right, _ = bands[-1]
            bands[-1] = (min(left, row[0]), top, max(right, row[2]), y + 1)
        else:
            bands.append((row[0], y, row[2], y + 1))
    number = lambda band: band[2] - band[0] < width * .08 and band[3] - band[1] < height * .03
    for end in (-1, 0):
        if len(bands) > 1 and number(bands[end]):
            bands.pop(end)
    if not bands:
        return image
    left, right = min(b[0] for b in bands), max(b[2] for b in bands)
    # A few words in the middle of a page are not blown up to its full width.
    spare = max(0, width * .4 - (right - left)) / 2
    pad = width * .015
    return image.crop((max(0, round(left - spare - pad)), max(0, round(bands[0][1] - pad)),
                       min(width, round(right + spare + pad)), min(height, round(bands[-1][3] + pad))))


def page_jpeg(image):
    out = BytesIO()
    image.save(out, 'JPEG', quality=88)
    return out.getvalue()


def document_parts(raw):
    """(pages, texts, pictures): the words of the first pages, or pictures of some of them when it is a scan."""
    def read(doc):
        texts, used = [], 0
        for index in range(min(len(doc), TEXT_PAGES)):
            with closing(doc[index]) as page:
                text = pdf_page_text(page, False)[0].replace('\x00', '')[:TEXT_LIMIT - used]
            if text.strip():
                texts.append((index + 1, text))
                used += len(text)
            if used >= TEXT_LIMIT:
                break
        return len(doc), texts if used >= 200 else []
    pages, texts = _open(raw, read)
    if texts:
        return pages, texts, []
    known = min(pages, TEXT_PAGES)
    chosen = [1 + n * known // SCAN_PAGES for n in range(SCAN_PAGES)] if known > SCAN_PAGES else range(1, known + 1)
    # One page at a time, so a member's reader is not kept waiting for all of them.
    return pages, [], [(n, page_jpeg(page_picture(raw, n))) for n in chosen]


def post_cuts(post):
    """What can be studied: the pictures, or the passages of the PDF."""
    return post.get('slides') or (post.get('pdf_study') or {}).get('cuts') or []


def saved_study(x, post, old):
    """The PDF's cuts after a save. None leaves them to Claude."""
    key = None if post['slides'] else pdf_key(post)
    if not key:
        return None
    kept = old.get('pdf_study') or {}
    if kept.get('file') != key:
        kept = {}
    notes = x.get('slide_notes')
    if notes is None or not notes and not kept:
        return kept or None
    if not isinstance(notes, list) or len(notes) > MAX_EDITED:
        raise ValueError(f'PDF의 공부 카드는 {MAX_EDITED}개까지 넣을 수 있어요.')
    before = kept.get('cuts') or []
    if notes and all(isinstance(note, dict) and 'page' in note for note in notes):
        return dict(file=key, cuts=built_cuts(notes, {cut['id'] for cut in before}))
    places = [(cut['id'], cut['page']) for cut in before] + [(secrets.token_hex(16), 1) for _ in notes[len(before):]]
    return dict(file=key, cuts=[dict(id=ident, page=page, **slide_note(note)) for (ident, page), note in zip(places, notes)])


def built_cuts(notes, known):
    """The passages of the lesson builder, in the teacher's order. A passage kept from before keeps its id, so its questions stay."""
    cuts, known = [], set(known)
    for note in notes:
        saved = slide_note(note)
        page, activity, tip = note.get('page', 1), note.get('activity', 'blanks'), studio_text(note, 'tip', 600, False)
        if type(page) is not int or not 1 <= page <= 5000 or activity not in ('blanks', 'read'):
            raise ValueError('공부 문단을 확인해 주세요.')
        if not saved.get('text') and not saved.get('words'):
            raise ValueError('빈 문단이 있어요. 영어 문장을 적거나 문단을 지워 주세요.')
        ident = note.get('id')
        if isinstance(ident, str) and ident in known:
            known.discard(ident)
        else:
            ident = secrets.token_hex(16)
        cuts.append(dict(id=ident, page=page, **saved, **({'tip': tip} if tip else {}),
                         **({'activity': activity} if activity == 'read' else {})))
    return cuts


def lesson_page(c, data):
    """One page for the lesson builder: its picture and the words that can be taken from it."""
    number, ident = data.get('page'), studio_text(data, 'file', 32)
    if type(number) is not int:
        raise ValueError('Page not found.')
    if ident == CURRENT:
        row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
            AND owner='public_marketing'""", (studio_text(data, 'post', 100),)).fetchone()
        attachment = (json.loads(row['payload']) if row else {}).get('attachment') or {}
        raw = base64.b64decode(attachment.get('data') or '')
    else:
        raw = stored_file(c, ident)['data']

    def read(doc):
        picture = trimmed_page(_render(doc, number, 2200))
        with closing(doc[number - 1]) as page:
            return len(doc), pdf_page_text(page, False)[0].replace('\x00', '')[:20000], picture
    pages, text, picture = _open(raw, read)
    source = 'text'
    if not text.strip():
        # A scan is read on this server, at no cost and without sending it anywhere.
        from pdf_local_ocr import recognize_words
        words, source = recognize_words(picture)
        text = scanned_text(words)
    picture.thumbnail((PAGE_EDGE, PAGE_EDGE))
    return dict(page=number, pages=pages, text=text, source=source,
                image='data:image/jpeg;base64,' + base64.b64encode(page_jpeg(picture)).decode())


def scanned_text(words):
    """The words of a scan as lines, with an empty line where the page leaves a wider gap."""
    lines = []
    for word in words:
        middle = word['y'] + word['h'] / 2
        if lines and lines[-1]['top'] <= middle <= lines[-1]['bottom'] and word['x'] >= lines[-1]['right'] - .01:
            line = lines[-1]
            line['words'].append(word['text'])
            line.update(top=min(line['top'], word['y']), bottom=max(line['bottom'], word['y'] + word['h']), right=word['x'] + word['w'])
        else:
            lines.append(dict(words=[word['text']], top=word['y'], bottom=word['y'] + word['h'], right=word['x'] + word['w']))
    # Compared by where lines start, since the height of a line changes with its letters.
    steps = sorted(b['bottom'] - a['bottom'] for a, b in zip(lines, lines[1:]) if b['bottom'] > a['bottom'])
    usual = steps[len(steps) // 4] if steps else 0
    out = ''
    for before, line in zip([None, *lines], lines):
        if before:
            step = line['bottom'] - before['bottom']
            out += '\n\n' if step < 0 or step > usual * 1.5 else '\n'
        out += ' '.join(line['words'])
    return out[:20000]


def waiting(post):
    return bool(post.get('published') is True and not post.get('slides') and not post.get('pdf_study') and pdf_key(post))


def next_document(c):
    """The newest public post whose PDF nobody has read. A post is marked once read, so it is not loaded again."""
    for row in c.execute("""SELECT id,payload FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'
            AND json_type(payload,'$.published')='true' AND COALESCE(json_array_length(payload,'$.slides'),0)=0
            AND COALESCE(json_type(payload,'$.pdf_study'),'null')='null'
            AND (json_extract(payload,'$.attachment.name') LIKE '%.pdf' OR EXISTS(
                SELECT 1 FROM json_each(payload,'$.attachment.more') WHERE json_extract(value,'$.name') LIKE '%.pdf'))
            ORDER BY created DESC"""):
        post = json.loads(row['payload'])
        if waiting(post):
            return row['id'], post
    return None, None


def keep_cuts(c, ident, key, cuts):
    """Write the cuts, unless the PDF was replaced or the teacher wrote some meanwhile."""
    row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
        AND owner='public_marketing'""", (ident,)).fetchone()
    post = json.loads(row['payload']) if row else {}
    if post and not post.get('slides') and not post.get('pdf_study') and pdf_key(post) == key:
        post['pdf_study'] = dict(file=key, cuts=[dict(cut, id=secrets.token_hex(16)) for cut in cuts])
        studio_save(c, 'daily_marketing', 'public_marketing', post, ident)
