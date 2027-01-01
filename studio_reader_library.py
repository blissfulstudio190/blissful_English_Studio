"""Owner-scoped reader document storage, retention, metadata and capacity."""
import hashlib
import json
import secrets
from unicodedata import normalize
from studio_pro import keep_documents, pro_status
from studio_upload_limits import READER_FILE_MAX, UPLOAD_MAX_BYTES, STANDARD_READER_CHARS

READER_STUDENT_LIMIT=50
READER_PRO_LIMIT=100
READER_TEACHER_LIMIT=200

# Private document library. Original files and extracted text share one owner-scoped row.
READER_RETENTION_SECONDS=90*86400  # Free accounts, from the last time a document was opened.
READER_WARNING_SECONDS=7*86400
def reader_library_init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS reader_library(
        id TEXT PRIMARY KEY,owner TEXT NOT NULL,name TEXT NOT NULL,filename TEXT NOT NULL,
        digest TEXT NOT NULL,raw BLOB NOT NULL,pages TEXT NOT NULL,created REAL NOT NULL,
        accessed REAL NOT NULL,expires REAL,position_page INTEGER NOT NULL DEFAULT 0,
        position_offset INTEGER NOT NULL DEFAULT 0,favorite INTEGER NOT NULL DEFAULT 0,
        UNIQUE(owner,digest))""")
    columns = {r[1] for r in c.execute('PRAGMA table_info(reader_library)')}
    defaults = dict(annotations='[]', bookmarks='[]', folder='', tags='[]',
                    page_notes='[]', reading_areas='{}', edit_receipts='[]', edit_rich='')
    # Fixed, internal column names and defaults; no user-supplied SQL.
    for column, default in defaults.items():
        if column not in columns:
            c.execute(f"ALTER TABLE reader_library ADD COLUMN {column} TEXT NOT NULL DEFAULT '{default}'")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_expiry ON reader_library(expires)")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_owner_expiry ON reader_library(owner,expires)")
    c.execute("CREATE INDEX IF NOT EXISTS reader_library_owner_order ON reader_library(owner,favorite DESC,accessed DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS reader_library_policy(id INTEGER PRIMARY KEY CHECK(id=1),student_limit INTEGER NOT NULL,teacher_limit INTEGER NOT NULL)")
    c.execute("INSERT OR IGNORE INTO reader_library_policy(id,student_limit,teacher_limit) VALUES(1,?,?)",(READER_STUDENT_LIMIT,READER_TEACHER_LIMIT))
    # Raise the former default of 30 once. A limit the teacher chose, then or later, is kept.
    if 'revised' not in {r[1] for r in c.execute('PRAGMA table_info(reader_library_policy)')}:
        c.execute('ALTER TABLE reader_library_policy ADD COLUMN revised INTEGER NOT NULL DEFAULT 1')
        c.execute('UPDATE reader_library_policy SET student_limit=? WHERE student_limit=30',(READER_STUDENT_LIMIT,))
    c.execute("""CREATE TRIGGER IF NOT EXISTS reader_library_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM reader_library WHERE owner=OLD.id; END""")
    # Keep empty folders independently of the documents' retention period.
    c.execute("""CREATE TABLE IF NOT EXISTS reader_library_folders(
        owner TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(owner,name))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS reader_library_folders_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM reader_library_folders WHERE owner=OLD.id; END""")

def reader_library_policy(c):
    row=c.execute("SELECT student_limit,teacher_limit FROM reader_library_policy WHERE id=1").fetchone()
    return dict(student_limit=row[0],teacher_limit=row[1])

def reader_upload_limits(owner, pro):
    """File bytes and optional extracted character limit, from verified access only."""
    if owner == 'teacher' or pro:
        return READER_FILE_MAX, None
    return UPLOAD_MAX_BYTES, STANDARD_READER_CHARS

def reader_library_limits(owner, c):
    """Resolve the document count and per-file limit under the same membership."""
    pro = bool(pro_status(c, owner))
    limit = reader_library_policy(c)['teacher_limit' if owner == 'teacher' else 'student_limit']
    if pro:
        limit = max(limit, READER_PRO_LIMIT)
    return limit, reader_upload_limits(owner, pro)[0], pro

def reader_library_limit(owner,c=None):
    if c is None: return READER_TEACHER_LIMIT if owner=='teacher' else READER_STUDENT_LIMIT
    return reader_library_limits(owner, c)[0]

def reader_library_expiring(c,owner,stamp):
    if pro_status(c,owner,stamp): return []
    return [dict(r) for r in c.execute("""SELECT id,name,expires FROM (
        SELECT id,name,MAX(expires,accessed+?) expires FROM reader_library WHERE owner=? AND expires IS NOT NULL)
        WHERE expires>? AND expires<=? ORDER BY expires""",(READER_RETENTION_SECONDS,owner,stamp,stamp+READER_WARNING_SECONDS))]

def reader_library_prune(c,stamp):
    keep_documents(c,stamp,READER_RETENTION_SECONDS)
    c.execute("DELETE FROM reader_library WHERE expires IS NOT NULL AND expires<=?",(stamp,))

def reader_library_meta(row):
    return dict({k:row[k] for k in ('id','name','filename','created','accessed','expires','position_page','position_offset','favorite','size','folder')},tags=json.loads(row['tags']))

def reader_progress(pages, index, offset):
    """Share of the document read. Each physical page counts equally, as in the Reader's own progress bar."""
    if not pages:
        return None
    index = min(max(0, index), len(pages)-1)
    sizes = [max(1, len(page['text'])) for page in pages]
    totals = {}
    for page, size in zip(pages, sizes):
        totals[page['page']] = totals.get(page['page'], 0) + size
    done = sum(size / totals[page['page']] for page, size in zip(pages[:index], sizes))
    done += min(max(0, offset), len(pages[index]['text'])) / totals[pages[index]['page']]
    return round(min(1, done / len(totals)), 4)

def reader_library_list(c,owner):
    # Page text is read only for documents that have been started.
    rows = c.execute("""SELECT id,name,filename,created,accessed,expires,position_page,position_offset,favorite,
        folder,tags,length(raw) size,CASE WHEN position_page>0 OR position_offset>0 THEN pages END started
        FROM reader_library WHERE owner=? ORDER BY favorite DESC,accessed DESC""", (owner,))
    return [dict(reader_library_meta(r), progress=reader_progress(
        json.loads(r['started']), r['position_page'], r['position_offset']) if r['started'] else None) for r in rows]

def reader_library_has_capacity(c,owner,incoming_bytes):
    count,size=c.execute("SELECT COUNT(*),COALESCE(SUM(length(raw)),0) FROM reader_library WHERE owner=?",(owner,)).fetchone()
    limit, file_limit, _ = reader_library_limits(owner, c)
    return 0<incoming_bytes<=file_limit and count<limit and size+incoming_bytes<=limit*file_limit

def reader_document_title(value):
    """Display titles may contain punctuation or slashes and are never file paths."""
    if not isinstance(value, str) or not value.strip() or len(value) > 255:
        raise ValueError('문서 제목은 1~255자로 입력해 주세요.')
    return value.strip()

def check_reader_upload_folder(c, owner, folder):
    if folder != '' and (not isinstance(folder, str) or len(folder) > 64 or
                         not folder.isprintable() or folder not in reader_library_folders(c, owner)):
        raise ValueError('선택한 폴더를 찾을 수 없어요. 문서함에서 폴더를 다시 선택해 주세요.')

def reader_library_store(c,owner,name,raw,pages,stamp,*,title=None,folder=''):
    digest=hashlib.sha256(raw).hexdigest()
    old=c.execute("SELECT id FROM reader_library WHERE owner=? AND digest=?",(owner,digest)).fetchone()
    if old: return old['id']
    check_reader_upload_folder(c,owner,folder)
    if not reader_library_has_capacity(c,owner,len(raw)):
        raise ValueError('문서함이 가득 찼어요. 필요 없는 문서를 삭제해 주세요.')
    ident=secrets.token_hex(16)
    c.execute("INSERT INTO reader_library(id,owner,name,filename,digest,raw,pages,created,accessed,expires,folder) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (ident,owner,title or name,name,digest,raw,json.dumps(pages,ensure_ascii=False),stamp,stamp,None if owner=='teacher' or pro_status(c,owner,stamp) else stamp+READER_RETENTION_SECONDS,folder))
    return ident

def reader_library_folders(c, owner):
    """Include legacy folder labels without rewriting any existing document rows."""
    return [r[0] for r in c.execute("""
        SELECT name FROM reader_library_folders WHERE owner=?
        UNION SELECT folder FROM reader_library WHERE owner=? AND folder<>''
        ORDER BY 1""", (owner, owner))]

def new_folder_name(value, folders, replacing=None):
    name = value.strip() if isinstance(value, str) else ''
    if not name or len(name) > 64 or not name.isprintable():
        raise ValueError('폴더 이름은 1~64자로 입력해 주세요.')
    folded = normalize('NFC', name).casefold()
    if any(normalize('NFC', other).casefold() == folded for other in folders if other != replacing):
        raise ValueError('이미 같은 이름의 폴더가 있어요.')
    return name

def create_reader_folder(c, owner, value):
    name = new_folder_name(value, reader_library_folders(c, owner))
    if owner != 'teacher' and not c.execute('SELECT 1 FROM students WHERE id=?', (owner,)).fetchone():
        raise LookupError('Account not found.')
    count = c.execute('SELECT COUNT(*) FROM reader_library_folders WHERE owner=?', (owner,)).fetchone()[0]
    limit = reader_library_limit(owner, c)
    if count >= limit:
        raise ValueError(f'폴더는 최대 {limit}개까지 만들 수 있어요.')
    c.execute('INSERT INTO reader_library_folders(owner,name) VALUES(?,?)', (owner, name))

def change_reader_folder(c, owner, x):
    """Called inside the library's write transaction. Never delete a document."""
    action, folder = x['action'], x.get('folder')
    if action == 'create_folder':
        create_reader_folder(c, owner, folder)
        return
    folders = reader_library_folders(c, owner)
    if folder not in folders:
        raise LookupError('폴더를 찾을 수 없어요. 문서함을 새로 열어 주세요.')
    if action == 'rename_folder':
        target = new_folder_name(x.get('name'), folders, replacing=folder)
        c.execute('UPDATE reader_library_folders SET name=? WHERE owner=? AND name=?', (target, owner, folder))
    elif action == 'delete_folder':
        target = ''
        c.execute('DELETE FROM reader_library_folders WHERE owner=? AND name=?', (owner, folder))
    else:
        raise ValueError('Invalid folder action.')
    c.execute('UPDATE reader_library SET folder=? WHERE owner=? AND folder=?', (target, owner, folder))

def move_reader_documents(c, owner, x):
    """Move documents together inside the library's write transaction: all of them or none."""
    items = x.get('items')
    if not isinstance(items, list) or not 0 < len(items) <= READER_TEACHER_LIMIT:
        raise ValueError('이동할 문서를 선택해 주세요.')
    for item in items:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in ('id', 'folder', 'previous_folder')):
            raise ValueError('이동할 문서를 선택해 주세요.')
        folder = item['folder']
        if folder and folder not in reader_library_folders(c, owner):
            if x.get('create_folder') is not True:
                raise LookupError('폴더를 찾을 수 없어요. 문서함을 새로 열어 주세요.')
            create_reader_folder(c, owner, folder)
        moved = c.execute('UPDATE reader_library SET folder=? WHERE id=? AND owner=? AND folder=?',
                          (folder, item['id'], owner, item['previous_folder']))
        if moved.rowcount != 1:
            raise LookupError('문서 위치가 변경됐어요. 문서함을 새로 열어 주세요.')

def organize_reader_document(c,key,folder,tags):
    """Validate small owner-scoped organizational metadata without loading attachments."""
    if not isinstance(folder,str) or len(folder)>64 or not isinstance(tags,list) or len(tags)>8:
        raise ValueError('폴더는 64자, 태그는 최대 8개까지 입력해 주세요.')
    if any(not isinstance(tag,str) or not tag.strip() or len(tag)>32 for tag in tags):
        raise ValueError('태그는 1–32자로 입력해 주세요.')
    if not folder.strip().isprintable():
        raise ValueError('폴더 이름을 확인해 주세요.')
    cleaned=list(dict.fromkeys(tag.strip() for tag in tags))
    c.execute("UPDATE reader_library SET folder=?,tags=? WHERE id=? AND owner=?",
              (folder.strip(),json.dumps(cleaned,ensure_ascii=False),*key))
