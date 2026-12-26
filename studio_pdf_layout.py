"""Bounded original PDF pages and selectable word geometry, shared by study surfaces."""
import base64
from io import BytesIO
from contextlib import closing
from studio_documents import PDF_RENDER_LOCK
from studio_pdf_text_geometry import bitmap_converter, embedded_words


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
                        image.save(buf, format='JPEG', quality=82)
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
