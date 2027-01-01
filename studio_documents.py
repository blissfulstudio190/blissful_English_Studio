"""Bounded document reading shared with PDF study via a common render lock."""
import re, threading
from contextlib import closing
from studio_docx import document_text
from studio_upload_limits import STANDARD_READER_CHARS, check_reader_payload, check_reader_text

from studio_reader_library import (
    READER_FILE_MAX, READER_STUDENT_LIMIT, READER_TEACHER_LIMIT,
    READER_RETENTION_SECONDS, READER_WARNING_SECONDS, reader_library_init,
    reader_library_policy, reader_library_limit, reader_library_expiring,
    reader_library_prune, reader_library_meta, reader_library_list,
    reader_library_has_capacity, reader_library_store,
)

PDF_RENDER_LOCK=threading.Lock()

def pdf_page_text(page, scan_requested):
    with closing(page.get_textpage()) as text_page:
        count = text_page.count_chars()
        check_reader_payload(count)
        embedded = text_page.get_text_range(0, count).replace('\r\n','\n').strip() if count else ''
    if embedded or not scan_requested:
        return embedded, 'embedded' if embedded else 'scan'

    from pdf_local_ocr import recognize_words
    width, height = page.get_size()
    if not 0 < width <= 20000 or not 0 < height <= 20000:
        raise ValueError('Unsupported PDF page dimensions.')
    with closing(page.render(scale=min(2.5,1600/max(width,height)))) as bitmap:
        with bitmap.to_pil().convert('RGB') as image:
            words, source = recognize_words(image)
    text = ' '.join(str(word.get('text','')) for word in words[:12000]).strip()
    return text, source if text else 'scan'


def teacher_reader_document(raw, extension, scan_page=None, char_limit=STANDARD_READER_CHARS):
    """Extract bounded private document text; no document is persisted."""
    if not raw or len(raw)>READER_FILE_MAX: raise ValueError(f'Choose a file of at most {READER_FILE_MAX // 1048576} MB.')
    if extension=='.txt':
        text=raw.decode('utf-8-sig')
        if '\x00' in text: raise ValueError('Choose a UTF-8 text file.')
        pages=[{'page':1,'text':text,'source':'text'}]
    elif extension=='.docx':
        pages=[{'page':1,'text':document_text(raw),'source':'text'}]
    elif extension=='.pdf':
        if not raw.startswith(b'%PDF-'): raise ValueError('Invalid PDF.')
        if not PDF_RENDER_LOCK.acquire(timeout=2): raise RuntimeError('PDF reader is busy. Try again.')
        try:
            import pypdfium2 as pdfium
            pages=[]; used=expanded=0
            with closing(pdfium.PdfDocument(raw)) as doc:
                count=len(doc)
                if not count: raise ValueError('Choose a PDF with at least one page.')
                if scan_page is not None and not 1<=scan_page<=count: raise ValueError('Page not found.')
                for index in ([scan_page-1] if scan_page is not None else range(count)):
                    with closing(doc[index]) as page:
                        text, source = pdf_page_text(page, scan_page is not None)
                        used+=len(text)
                        check_reader_text(used, char_limit)
                        expanded += len(text.encode('utf-8'))
                        check_reader_payload(expanded)
                        pages.append({'page':index+1,'text':text,'source':source})
        finally: PDF_RENDER_LOCK.release()
    else: raise ValueError('Supported files: PDF, DOCX and TXT.')
    if extension != '.pdf':
        check_reader_text(len(pages[0]['text']), char_limit)
        check_reader_payload(len(pages[0]['text'].encode('utf-8')))
    for p in pages:
        p['text']=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',p['text'])
    return pages



def pdf_document_outline(raw):
    """Read only embedded PDF navigation titles and local page destinations."""
    from itertools import islice
    import pypdfium2 as pdfium
    if not PDF_RENDER_LOCK.acquire(timeout=2): raise RuntimeError('PDF reader is busy.')
    try:
        items=[]
        with closing(pdfium.PdfDocument(raw)) as doc:
            count=len(doc)
            for mark in islice(doc.get_toc(max_depth=6),200):
                dest=mark.get_dest()
                if dest is None: continue
                page=dest.get_index()+1
                title=mark.get_title().strip()[:200]
                if title and 1<=page<=count:
                    items.append({'title':title,'page':page,'level':mark.level})
        return items
    except pdfium.PdfiumError as exc:
        raise ValueError('Invalid PDF.') from exc
    finally:
        PDF_RENDER_LOCK.release()
