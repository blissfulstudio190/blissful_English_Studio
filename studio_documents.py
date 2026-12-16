"""Bounded document reading shared with PDF study via a common render lock."""
import re, threading, hashlib, json, secrets
from io import BytesIO
from contextlib import closing
from xml.etree import ElementTree as ET

PDF_RENDER_LOCK=threading.Lock()
READER_FILE_MAX=2*1024*1024
READER_STUDENT_LIMIT=30
READER_TEACHER_LIMIT=200

def teacher_reader_document(raw, extension, scan_page=None):
    """Extract bounded private document text; no document is persisted."""
    if not raw or len(raw)>READER_FILE_MAX: raise ValueError('Choose a file of at most 2 MB.')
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


# Private document library. Original files and extracted text share one owner-scoped row.
READER_RETENTION_SECONDS=180*86400
READER_WARNING_SECONDS=7*86400
def reader_library_init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS reader_library(
        id TEXT PRIMARY KEY,owner TEXT NOT NULL,name TEXT NOT NULL,filename TEXT NOT NULL,
        digest TEXT NOT NULL,raw BLOB NOT NULL,pages TEXT NOT NULL,created REAL NOT NULL,
        accessed REAL NOT NULL,expires REAL,position_page INTEGER NOT NULL DEFAULT 0,
        position_offset INTEGER NOT NULL DEFAULT 0,favorite INTEGER NOT NULL DEFAULT 0,
        UNIQUE(owner,digest))""")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_expiry ON reader_library(expires)")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_owner_expiry ON reader_library(owner,expires)")
    c.execute("CREATE TABLE IF NOT EXISTS reader_library_policy(id INTEGER PRIMARY KEY CHECK(id=1),student_limit INTEGER NOT NULL,teacher_limit INTEGER NOT NULL)")
    c.execute("INSERT OR IGNORE INTO reader_library_policy VALUES(1,?,?)",(READER_STUDENT_LIMIT,READER_TEACHER_LIMIT))
    c.execute("""CREATE TRIGGER IF NOT EXISTS reader_library_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM reader_library WHERE owner=OLD.id; END""")

def reader_library_policy(c):
    row=c.execute("SELECT student_limit,teacher_limit FROM reader_library_policy WHERE id=1").fetchone()
    return dict(student_limit=row[0],teacher_limit=row[1])

def reader_library_limit(owner,c=None):
    if c is None: return READER_TEACHER_LIMIT if owner=='teacher' else READER_STUDENT_LIMIT
    return reader_library_policy(c)['teacher_limit' if owner=='teacher' else 'student_limit']

def reader_library_expiring(c,owner,stamp):
    return [dict(r) for r in c.execute("SELECT id,name,expires FROM reader_library WHERE owner=? AND expires>? AND expires<=? ORDER BY expires",(owner,stamp,stamp+READER_WARNING_SECONDS))]

def reader_library_prune(c,stamp):
    c.execute("DELETE FROM reader_library WHERE expires IS NOT NULL AND expires<=?",(stamp,))

def reader_library_meta(row):
    return {k:row[k] for k in ('id','name','filename','created','accessed','expires','position_page','position_offset','favorite','size')}

def reader_library_list(c,owner):
    return [reader_library_meta(r) for r in c.execute(
        "SELECT id,name,filename,created,accessed,expires,position_page,position_offset,favorite,length(raw) size FROM reader_library WHERE owner=? ORDER BY favorite DESC,accessed DESC",(owner,))]

def reader_library_has_capacity(c,owner,incoming_bytes):
    count,size=c.execute("SELECT COUNT(*),COALESCE(SUM(length(raw)),0) FROM reader_library WHERE owner=?",(owner,)).fetchone()
    limit=reader_library_limit(owner,c)
    return 0<incoming_bytes<=READER_FILE_MAX and count<limit and size+incoming_bytes<=limit*READER_FILE_MAX

def reader_library_store(c,owner,name,raw,pages,stamp):
    digest=hashlib.sha256(raw).hexdigest()
    old=c.execute("SELECT id FROM reader_library WHERE owner=? AND digest=?",(owner,digest)).fetchone()
    if old: return old['id']
    if not reader_library_has_capacity(c,owner,len(raw)):
        raise ValueError('Saved documents limit reached. Delete an old document first.')
    ident=secrets.token_hex(16)
    c.execute("INSERT INTO reader_library(id,owner,name,filename,digest,raw,pages,created,accessed,expires) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (ident,owner,name,name,digest,raw,json.dumps(pages,ensure_ascii=False),stamp,stamp,None if owner=='teacher' else stamp+READER_RETENTION_SECONDS))
    return ident
