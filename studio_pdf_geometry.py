"""Coordinate and source-text mapping for native PDF annotations.

Visual positions have a top-left origin and are stable when the reader zooms.
PDF user-space positions honor CropBox and page rotation. Text ranges use the
same UTF-16 offsets as the web reader.
"""
import math
from contextlib import closing


def pdf_note_rect(note, aspect):
    """Normalized visual rectangle (top-left origin), including legacy notes."""
    typed = note['kind'] == 'type'
    width = note.get('width', .42 if typed else .035)
    height = note.get('height', min(.5, .026 * aspect * max(1, math.ceil(len(note['text']) / 35))) if typed else .035 * aspect)
    width, height = min(width, 1), min(height, 1)
    return min(note['x'], 1-width), min(note['y'], 1-height), width, height


def visual_page(page):
    box = page.cropbox
    left, bottom, right, top = map(float, (box.left, box.bottom, box.right, box.top))
    w, h = right-left, top-bottom
    rotation = int(page.rotation) % 360
    if not 0 < w <= 20000 or not 0 < h <= 20000 or rotation not in (0,90,180,270):
        raise ValueError('Unsupported PDF page geometry.')
    return left, bottom, w, h, rotation


def visual_point(geometry, x, y):
    left, bottom, w, h, rotation = geometry
    if rotation == 0: return left+x*w, bottom+(1-y)*h
    if rotation == 90: return left+y*w, bottom+x*h
    if rotation == 180: return left+(1-x)*w, bottom+y*h
    return left+(1-y)*w, bottom+(1-x)*h


def visual_rect(geometry, x, y, w, h):
    points = [visual_point(geometry, a, b) for a,b in ((x,y),(x+w,y),(x,y+h),(x+w,y+h))]
    return (min(p[0] for p in points),min(p[1] for p in points),
            max(p[0] for p in points),max(p[1] for p in points))


def visual_size(geometry):
    w,h,rotation = geometry[2:]
    return (h,w) if rotation in (90,270) else (w,h)


def embedded_page_boxes(raw, page_numbers):
    """Get existing selectable geometry without rendering or re-running OCR."""
    import pypdfium2 as pdfium
    from studio_documents import PDF_RENDER_LOCK
    from studio_pdf_text_geometry import bitmap_converter, embedded_words
    if not page_numbers: return {}
    if not PDF_RENDER_LOCK.acquire(timeout=2):
        raise RuntimeError('PDF viewer busy. Retry shortly.')
    try:
        result={}
        with closing(pdfium.PdfDocument(raw)) as doc:
            for n in sorted(page_numbers):
                if not 1<=n<=len(doc): continue
                with closing(doc[n-1]) as page:
                    w,h=page.get_size()
                    if not 0<w<=20000 or not 0<h<=20000: continue
                    scale=1200/max(w,h)
                    bw,bh=max(1,round(w*scale)),max(1,round(h*scale))
                    result[n]=embedded_words(page,bitmap_converter(pdfium,page,None,bw,bh),bw,bh)[:12000]
        return result
    finally:
        PDF_RENDER_LOCK.release()


def matched_words(source, words):
    """Conservatively match the actual extraction order using UTF-16 offsets."""
    cursor=0; offset=0; result=[]
    for word in words:
        text=word['text']
        at=source.find(text,cursor)
        if at<0: continue
        offset+=len(source[cursor:at].encode('utf-16-le'))//2
        end=offset+len(text.encode('utf-16-le'))//2
        result.append((offset,end,word))
        cursor=at+len(text);offset=end
    return result


