"""Bounded document reading shared with PDF study via a common render lock."""
import re, threading
from io import BytesIO
from contextlib import closing
from xml.etree import ElementTree as ET

PDF_RENDER_LOCK=threading.Lock()

def teacher_reader_document(raw, extension, scan_page=None):
    """Extract bounded private document text; no document is persisted."""
    if not raw or len(raw)>2*1024*1024: raise ValueError('Choose a file of at most 2 MB.')
    if extension=='.txt':
        text=raw.decode('utf-8-sig')
        if '\x00' in text: raise ValueError('Choose a UTF-8 text file.')
        pages=[{'page':1,'text':text,'source':'text'}]
    elif extension=='.docx':
        from zipfile import ZipFile
        with ZipFile(BytesIO(raw)) as z:
            info=z.getinfo('word/document.xml')
            if info.file_size>5*1024*1024: raise ValueError('Word document is too large.')
            with z.open(info) as reader: xml=reader.read(5*1024*1024+1)
        if len(xml)>5*1024*1024 or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper(): raise ValueError('Unsupported Word document.')
        root=ET.fromstring(xml)
        w='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        paragraphs=[]
        for p in root.iter(w+'p'):
            parts=[]
            for n in p.iter():
                if n.tag==w+'t': parts.append(n.text or '')
                elif n.tag==w+'tab': parts.append('\t')
                elif n.tag in (w+'br',w+'cr'): parts.append('\n')
            paragraphs.append(''.join(parts))
        pages=[{'page':1,'text':'\n\n'.join(paragraphs),'source':'text'}]
    elif extension=='.pdf':
        if not raw.startswith(b'%PDF-'): raise ValueError('Invalid PDF.')
        if not PDF_RENDER_LOCK.acquire(timeout=2): raise RuntimeError('PDF reader is busy. Try again.')
        try:
            import pypdfium2 as pdfium
            pages=[]; used=0
            with closing(pdfium.PdfDocument(raw)) as doc:
                count=len(doc)
                if not 1<=count<=100: raise ValueError('Choose a PDF with 1–100 pages.')
                if scan_page is not None and not 1<=scan_page<=count: raise ValueError('Page not found.')
                for index in ([scan_page-1] if scan_page is not None else range(count)):
                    with closing(doc[index]) as page:
                        with closing(page.get_textpage()) as tp:
                            text=tp.get_text_range(0,min(tp.count_chars(),100001)).replace('\r\n','\n').strip() if tp.count_chars() else ''
                        source='embedded' if text else 'scan'
                        if scan_page is not None and not text:
                            from pdf_local_ocr import recognize_words
                            width,height=page.get_size()
                            if not 0<width<=20000 or not 0<height<=20000: raise ValueError('Unsupported PDF page dimensions.')
                            with closing(page.render(scale=min(2.5,1600/max(width,height)))) as bitmap:
                                image=bitmap.to_pil().convert('RGB')
                                words,source=recognize_words(image)
                            text=' '.join(str(word.get('text','')) for word in words[:12000]).strip()
                            if not text: source='scan'
                        used+=len(text)
                        if used>100000: raise ValueError('Document exceeds 100,000 characters. Split it into smaller files.')
                        pages.append({'page':index+1,'text':text,'source':source})
        finally: PDF_RENDER_LOCK.release()
    else: raise ValueError('Supported files: PDF, DOCX and TXT.')
    if sum(len(p['text']) for p in pages)>100000: raise ValueError('Document exceeds 100,000 characters.')
    for p in pages:
        p['text']=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',p['text'])
    return pages

