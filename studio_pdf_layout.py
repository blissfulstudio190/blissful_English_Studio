"""Bounded original PDF pages and selectable word geometry, shared by study surfaces."""
import base64
import ctypes
from io import BytesIO
from contextlib import closing
from studio_documents import PDF_RENDER_LOCK


def bitmap_converter(pdfium, page, bitmap, width, height):
    conversion = bitmap.get_posconv(page) if hasattr(bitmap, 'get_posconv') else None
    if conversion is not None:
        return conversion.to_bitmap

    def point(x, y):
        bx, by = ctypes.c_int(), ctypes.c_int()
        if not pdfium.raw.FPDF_PageToDevice(page.raw, 0, 0, width, height, 0, x, y, ctypes.byref(bx), ctypes.byref(by)):
            raise ValueError('Coordinate conversion failed')
        return bx.value, by.value
    return point


def word_box(letters, boxes, width, height):
    if not letters or not boxes:
        return None
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
    if right <= left or bottom <= top:
        return None
    return dict(text=''.join(letters), x=left/width, y=top/height,
                w=(right-left)/width, h=(bottom-top)/height)


def character_box(text_page, index, point, width, height):
    l, b, r, t = text_page.get_charbox(index)
    corners = [point(l,b),point(r,t)]  # PDF page rotations are orthogonal.
    return (max(0, min(x for x, _ in corners)), max(0, min(y for _, y in corners)),
            min(width, max(x for x, _ in corners)), min(height, max(y for _, y in corners)))


def separate_word(box, previous):
    height = box[3] - box[1]
    return abs(box[1]-previous[1]) > max(8, height*.9) or box[0]-previous[2] > max(5, height*.8)


def indexed_characters(tp,count):
    """Read the text buffer once; use PDFium's actual char-to-text mapping."""
    if count <= 0:
        return
    try:
        import pypdfium2 as pdfium
        translate = pdfium.raw.FPDFText_GetTextIndexFromCharIndex
        bulk = tp.get_text_range(0, count).encode('utf-16-le')
        indices = [translate(tp.raw, i) for i in range(count)]
        origin = next((i for i in indices if i >= 0), 0)
        chars = [bulk[(i-origin)*2:(i-origin+1)*2].decode('utf-16-le', errors='ignore')
                 if origin <= i < origin+len(bulk)//2 else '' for i in indices]
    except (AttributeError, TypeError, ValueError, AssertionError):
        for i in range(count):
            try:
                yield i, tp.get_text_range(i, 1)
            except Exception:
                yield i, ''
        return
    yield from enumerate(chars)


def embedded_words(page, point, width, height):
    """Group bounded PDF characters into selectable words in extraction order."""
    words, letters, boxes = [], [], []

    def flush():
        word = word_box(letters, boxes, width, height)
        if word:
            words.append(word)
        letters.clear()
        boxes.clear()

    with closing(page.get_textpage()) as tp:
        for i,ch in indexed_characters(tp,min(tp.count_chars(),50000)):
            try:
                if not ch or ch.isspace():
                    flush()
                    continue
                box = character_box(tp, i, point, width, height)
            except Exception:
                flush()
                continue
            if boxes and separate_word(box, boxes[-1]):
                flush()
            letters.append(ch)
            boxes.append(box)
        flush()
    return words


def pdf_page_layout(raw, page, *, ocr=True):
    if not PDF_RENDER_LOCK.acquire(timeout=2):
        raise RuntimeError('PDF viewer busy. Retry shortly.')
    try:
        import pypdfium2 as pdfium
        with closing(pdfium.PdfDocument(raw)) as doc:
            count = min(len(doc), 500)
            if not 1 <= page <= count:
                raise LookupError('Page not found.')
            with closing(doc[page-1]) as p:
                w, h = p.get_size()
                if not 0 < w <= 20000 or not 0 < h <= 20000:
                    raise ValueError('Unsupported page dimensions.')
                with closing(p.render(scale=min(2.6, 1800/max(w,h)))) as bm:
                    with bm.to_pil().convert('RGB') as image:
                        width, height = image.size
                        point = bitmap_converter(pdfium, p, bm, width, height)
                        words = embedded_words(p, point, width, height)
                        source = 'embedded' if words else 'scan'
                        # OCR is local; a missing text layer must not disable the original preview.
                        if not words and ocr:
                            from pdf_local_ocr import recognize_words
                            words, source = recognize_words(image)
                        buf = BytesIO()
                        image.save(buf, format='JPEG', quality=88)
                        return dict(page=page, count=count, width=width, height=height,
                                    image=base64.b64encode(buf.getvalue()).decode('ascii'),
                                    words=words[:12000], source=source)
    finally:
        PDF_RENDER_LOCK.release()


def pdf_first_page_thumbnail(raw):
    """Small, non-OCR thumbnail; never build full selectable word geometry."""
    if not PDF_RENDER_LOCK.acquire(timeout=2):
        raise RuntimeError('PDF viewer busy. Retry shortly.')
    try:
        import pypdfium2 as pdfium
        with closing(pdfium.PdfDocument(raw)) as doc:
            if not len(doc):
                raise ValueError('Empty PDF.')
            with closing(doc[0]) as page:
                w,h=page.get_size()
                if not 0<w<=20000 or not 0<h<=20000:
                    raise ValueError('Unsupported page dimensions.')
                with closing(page.render(scale=min(1,220/max(w,h)))) as bitmap:
                    with bitmap.to_pil().convert('RGB') as image:
                        image.thumbnail((220,220))
                        output=BytesIO()
                        image.save(output,format='JPEG',quality=75)
                        return base64.b64encode(output.getvalue()).decode('ascii')
    finally:
        PDF_RENDER_LOCK.release()
