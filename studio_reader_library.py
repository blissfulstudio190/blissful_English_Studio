"""Owner-scoped reader document storage, retention, metadata and capacity."""
import hashlib
import json
import secrets

READER_FILE_MAX=2*1024*1024
READER_STUDENT_LIMIT=30
READER_TEACHER_LIMIT=200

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
    if 'annotations' not in {r[1] for r in c.execute('PRAGMA table_info(reader_library)')}:
        c.execute("ALTER TABLE reader_library ADD COLUMN annotations TEXT NOT NULL DEFAULT '[]'")
    if 'bookmarks' not in {r[1] for r in c.execute('PRAGMA table_info(reader_library)')}:
        c.execute("ALTER TABLE reader_library ADD COLUMN bookmarks TEXT NOT NULL DEFAULT '[]'")
    columns={r[1] for r in c.execute('PRAGMA table_info(reader_library)')}
    if 'folder' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN folder TEXT NOT NULL DEFAULT ''")
    if 'tags' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'")
    if 'page_notes' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN page_notes TEXT NOT NULL DEFAULT '[]'")
    if 'reading_areas' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN reading_areas TEXT NOT NULL DEFAULT '{}'")
    if 'edit_receipts' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN edit_receipts TEXT NOT NULL DEFAULT '[]'")
    if 'edit_rich' not in columns:
        c.execute("ALTER TABLE reader_library ADD COLUMN edit_rich TEXT NOT NULL DEFAULT ''")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_expiry ON reader_library(expires)")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_owner_expiry ON reader_library(owner,expires)")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_owner_order ON reader_library(owner,favorite DESC,accessed DESC)")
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
    return dict({k:row[k] for k in ('id','name','filename','created','accessed','expires','position_page','position_offset','favorite','size','folder')},tags=json.loads(row['tags']))

def reader_library_list(c,owner):
    return [reader_library_meta(r) for r in c.execute(
        "SELECT id,name,filename,created,accessed,expires,position_page,position_offset,favorite,folder,tags,length(raw) size FROM reader_library WHERE owner=? ORDER BY favorite DESC,accessed DESC",(owner,))]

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

def organize_reader_document(c,key,folder,tags):
    """Validate small owner-scoped organizational metadata without loading attachments."""
    if not isinstance(folder,str) or len(folder)>64 or not isinstance(tags,list) or len(tags)>8:
        raise ValueError('폴더는 64자, 태그는 최대 8개까지 입력해 주세요.')
    if any(not isinstance(tag,str) or not tag.strip() or len(tag)>32 for tag in tags):
        raise ValueError('태그는 1–32자로 입력해 주세요.')
    cleaned=list(dict.fromkeys(tag.strip() for tag in tags))
    c.execute("UPDATE reader_library SET folder=?,tags=? WHERE id=? AND owner=?",
              (folder.strip(),json.dumps(cleaned,ensure_ascii=False),*key))


def validate_reading_area(value):
    """Read bounds and skip rectangles use normalized original-page coordinates."""
    from studio_pdf_notes import valid_rectangle
    if not isinstance(value,dict):
        raise ValueError('Invalid reading area.')
    bounds=value.get('bounds')
    skips=value.get('skips',[])
    def rectangle(box):
        if not isinstance(box,dict):
            raise ValueError('Invalid reading rectangle.')
        x,y,w,h=(box.get(k) for k in ('x','y','w','h'))
        if not valid_rectangle(x,y,w,h):
            raise ValueError('Invalid reading rectangle.')
        return dict(x=x,y=y,w=w,h=h)
    if not isinstance(skips,list) or len(skips)>20:
        raise ValueError('Up to 20 excluded areas per page.')
    return dict(bounds=rectangle(bounds) if bounds is not None else None,skips=[rectangle(box) for box in skips])


def change_reading_area(row, data):
    """Replace a single page or all pages; per-page entries override the default."""
    areas=json.loads(row['reading_areas'])
    scope=data.get('scope')
    area=validate_reading_area(data.get('area'))
    if scope=='all':
        return {'all':area} if area['bounds'] or area['skips'] else {}
    if scope!='page' or type(data.get('page')) is not int:
        raise ValueError('Invalid reading scope.')
    page=data['page']
    if page not in {p['page'] for p in json.loads(row['pages'])}:
        raise ValueError('Page not found.')
    key=str(page)
    if area['bounds'] or area['skips'] or 'all' in areas:
        areas[key]=area
    else:
        areas.pop(key,None)
    return areas
