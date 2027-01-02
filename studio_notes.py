"""Private student notebooks: folders, rich notes, attachments and optional teacher sharing.

Notes are separate from the teacher's Lesson Notes. Every query is owner scoped;
the teacher reads only the notes a student has chosen to share.
"""
import base64
import binascii
from datetime import datetime
import json
import re
import secrets

from studio_attachment_files import load_file, more_files
from studio_items import StudioActionError
from studio_markup import RichCleaner
from studio_settings import KST
from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED

MAX_NOTES = 500
MAX_FOLDERS = 40
MAX_TITLE = 200
MAX_TEXT = 50_000
MAX_RICH = 1_500_000
MAX_NOTE_FILES = 5
MAX_OWNER_BYTES = 60 * 1024 * 1024
VISIBILITIES = ('private', 'teacher')
FILE_TYPES = frozenset(('pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg', 'xlsx', 'pptx', 'hwp', 'hwpx'))
STARTER_FOLDERS = ('영어 표현', '문법')
# Lesson Notes the student edited appear here, so every account has this folder.
LESSON_FOLDER = dict(id='lessons', name='수업 필기', fixed=True)
NOTE_ID = re.compile(r'[0-9a-f]{32}')


class NoteCleaner(RichCleaner):
    """The shared allowlist plus plain tables. No client CSS or ids."""
    tags = RichCleaner.tags | {'table', 'tbody', 'tr', 'td', 'th'}


def clean_note(value):
    if not isinstance(value, str) or len(value) > MAX_RICH:
        raise ValueError('노트의 사진 용량을 줄여 주세요. (서식 포함 최대 1.5MB)')
    parser = NoteCleaner()
    parser.feed(value)
    return parser.result()


def ensure_notes_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS student_note_folders (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, created TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS student_notes (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, folder TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL, text TEXT NOT NULL, rich TEXT NOT NULL,
        favorite INTEGER NOT NULL DEFAULT 0,
        visibility TEXT NOT NULL DEFAULT 'private' CHECK(visibility IN ('private','teacher')),
        revision INTEGER NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS student_note_files (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, note TEXT NOT NULL,
        name TEXT NOT NULL, data BLOB NOT NULL, created TEXT NOT NULL)""")
    # The starter folders are offered once, so a student can delete them for good.
    c.execute('CREATE TABLE IF NOT EXISTS student_note_setup (owner TEXT PRIMARY KEY)')
    c.execute("""CREATE TABLE IF NOT EXISTS student_note_lookups (
        owner TEXT NOT NULL, hash TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL,
        PRIMARY KEY(owner,hash))""")
    c.execute('CREATE INDEX IF NOT EXISTS student_notes_owner ON student_notes(owner,updated)')
    c.execute('CREATE INDEX IF NOT EXISTS student_note_files_note ON student_note_files(owner,note)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS student_note_deleted
        AFTER DELETE ON student_notes BEGIN
        DELETE FROM student_note_files WHERE note=OLD.id AND owner=OLD.owner; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS student_note_folder_deleted
        AFTER DELETE ON student_note_folders BEGIN
        UPDATE student_notes SET folder='' WHERE folder=OLD.id AND owner=OLD.owner; END""")
    for table in ('student_notes', 'student_note_folders', 'student_note_setup', 'student_note_lookups'):
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_student_deleted
            AFTER DELETE ON students BEGIN DELETE FROM {table} WHERE owner=OLD.id; END""")


def text_field(data, key, limit, *, single=False):
    value = data.get(key, '')
    if not isinstance(value, str) or len(value) > limit or (single and re.search(r'[\r\n]', value)):
        raise ValueError('노트 내용을 확인해 주세요.')
    return value


def note_id(data, key='id'):
    value = data.get(key)
    if not isinstance(value, str) or not NOTE_ID.fullmatch(value):
        raise ValueError('노트를 확인해 주세요.')
    return value


def owned(c, owner, ident):
    row = c.execute('SELECT * FROM student_notes WHERE id=? AND owner=?', (ident, owner)).fetchone()
    if not row:
        raise StudioActionError('노트를 찾을 수 없어요.', 404)
    return row


def owned_folder(c, owner, value):
    if value in ('', None):
        return ''
    if value == LESSON_FOLDER['id']:
        return value
    if not isinstance(value, str) or not c.execute(
            'SELECT 1 FROM student_note_folders WHERE id=? AND owner=?', (value, owner)).fetchone():
        raise StudioActionError('폴더를 찾을 수 없어요.', 404)
    return value


def folders(c, owner):
    return [dict(LESSON_FOLDER)] + [dict(row) for row in c.execute(
        'SELECT id,name FROM student_note_folders WHERE owner=? ORDER BY created,rowid', (owner,))]


def start_folders(c, owner, stamp):
    """Connections autocommit, so the marker and its folders are saved together or not at all."""
    if c.execute('SELECT 1 FROM student_note_setup WHERE owner=?', (owner,)).fetchone():
        return
    c.execute('BEGIN IMMEDIATE')
    try:
        if c.execute('INSERT OR IGNORE INTO student_note_setup VALUES(?)', (owner,)).rowcount:
            c.executemany('INSERT INTO student_note_folders VALUES(?,?,?,?)',
                          [(secrets.token_hex(16), owner, name, stamp) for name in STARTER_FOLDERS])
        c.commit()
    except BaseException:
        c.rollback()
        raise


def note_list(c, owner, query='', *, shared=False):
    """List without formatted bodies, so inline photos are never loaded here."""
    clauses, params = ['owner=?'], [owner]
    if shared:
        clauses.append("visibility='teacher'")
    for term in query.lower().split():
        clauses.append('(instr(lower(title),?)>0 OR instr(lower(text),?)>0)')
        params += [term, term]
    rows = c.execute(f"""SELECT id,folder,title,substr(text,1,240) AS preview,favorite,visibility,
        revision,created,updated,
        (SELECT COUNT(*) FROM student_note_files f WHERE f.note=n.id AND f.owner=n.owner) AS files
        FROM student_notes n WHERE {' AND '.join(clauses)} ORDER BY updated DESC,id""", params)
    return [dict(row, favorite=bool(row['favorite'])) for row in rows]


def lesson_list(c, owner, query=''):
    """The student's own versions of Lesson Notes. The text stays in its single original record."""
    rows = c.execute("""SELECT n.id,COALESCE(json_extract(n.payload,'$.booking'),'') booking,
        COALESCE(b.date,json_extract(n.payload,'$.lesson_date'),'') day,
        COALESCE(json_extract(n.payload,'$.title'),'') title,
        COALESCE(json_extract(e.payload,'$.text'),'') text,
        COALESCE(json_extract(e.payload,'$.hw_today'),'') homework,
        COALESCE(json_extract(e.payload,'$.updated'),e.created) stamp
        FROM studio_items e JOIN studio_items n
          ON n.id=json_extract(e.payload,'$.note_id') AND n.owner=e.owner AND n.kind='note'
        LEFT JOIN bookings b ON b.id=json_extract(n.payload,'$.booking') AND b.student_id=n.owner
        WHERE e.owner=? AND e.kind='student_lesson_note_edit' ORDER BY stamp DESC LIMIT 300""", (owner,))
    terms, items = query.lower().split(), []
    for row in rows:
        content = ' '.join((row['title'], row['day'], row['text'], row['homework'])).lower()
        if all(term in content for term in terms):
            when = datetime.fromtimestamp(row['stamp'], KST).isoformat()
            items.append(dict(id=row['id'], kind='lesson', booking=row['booking'], day=row['day'],
                              folder=LESSON_FOLDER['id'], title=row['title'] or '수업 일지',
                              preview=(row['text'] or row['homework'])[:240], favorite=False, files=0,
                              visibility='private', created=when, updated=when))
    return items


def note_files(c, owner, ident):
    return [dict(row) for row in c.execute("""SELECT id,name,length(data) AS size FROM student_note_files
        WHERE owner=? AND note=? ORDER BY created,rowid""", (owner, ident))]


def note_detail(c, row):
    item = {key: row[key] for key in ('id', 'folder', 'title', 'text', 'rich', 'visibility',
                                      'revision', 'created', 'updated')}
    return dict(item, favorite=bool(row['favorite']), files=note_files(c, row['owner'], row['id']))


def check_space(c, owner, added, replaced=0):
    used = c.execute("""SELECT (SELECT COALESCE(SUM(length(rich)),0) FROM student_notes WHERE owner=?)
        +(SELECT COALESCE(SUM(length(data)),0) FROM student_note_files WHERE owner=?)""", (owner, owner)).fetchone()[0]
    if used - replaced + added > MAX_OWNER_BYTES:
        raise StudioActionError('노트장 저장 공간이 가득 찼어요. 쓰지 않는 사진이나 파일을 지워 주세요.', 409)


def save_note(c, owner, data, stamp):
    """Create or update by a client-made id, so a retried first save cannot duplicate."""
    ident, revision = note_id(data), data.get('revision')
    title = text_field(data, 'title', MAX_TITLE, single=True).strip()
    text = text_field(data, 'text', MAX_TEXT)
    rich = clean_note(data.get('rich', ''))
    if not (title or text.strip() or '<img ' in rich):
        raise ValueError('내용을 입력하면 자동으로 저장돼요.')
    row = c.execute('SELECT * FROM student_notes WHERE id=?', (ident,)).fetchone()
    if row and row['owner'] != owner:
        raise StudioActionError('노트를 찾을 수 없어요.', 404)
    if row and (row['title'], row['text'], row['rich']) == (title, text, rich):
        return row
    if type(revision) is not int or revision != (row['revision'] if row else 0):
        raise StudioActionError('다른 화면에서 이 노트가 변경되었어요.', 409)
    check_space(c, owner, len(rich), len(row['rich']) if row else 0)
    if row:
        c.execute('UPDATE student_notes SET title=?,text=?,rich=?,revision=revision+1,updated=? WHERE id=? AND owner=?',
                  (title, text, rich, stamp, ident, owner))
    else:
        if c.execute('SELECT COUNT(*) FROM student_notes WHERE owner=?', (owner,)).fetchone()[0] >= MAX_NOTES:
            raise StudioActionError(f'노트는 최대 {MAX_NOTES}개까지 만들 수 있어요.', 409)
        c.execute('INSERT INTO student_notes(id,owner,folder,title,text,rich,revision,created,updated) VALUES(?,?,?,?,?,?,1,?,?)',
                  (ident, owner, owned_folder(c, owner, data.get('folder')), title, text, rich, stamp, stamp))
    return owned(c, owner, ident)


def organize_note(c, owner, data):
    """Folder, favorite and sharing do not change the text revision or its date."""
    ident = note_id(data)
    owned(c, owner, ident)
    changes = {}
    if 'folder' in data:
        changes['folder'] = owned_folder(c, owner, data['folder'])
    if 'favorite' in data:
        if type(data['favorite']) is not bool:
            raise ValueError('즐겨찾기를 확인해 주세요.')
        changes['favorite'] = int(data['favorite'])
    if 'visibility' in data:
        if data['visibility'] not in VISIBILITIES:
            raise ValueError('공개 범위를 확인해 주세요.')
        if data['visibility'] == 'teacher' and data.get('share_consent') is not True:
            raise StudioActionError('공유에 동의해 주세요.', 403)
        changes['visibility'] = data['visibility']
    if not changes:
        raise ValueError('변경할 내용을 확인해 주세요.')
    c.execute(f"UPDATE student_notes SET {','.join(key + '=?' for key in changes)} WHERE id=? AND owner=?",
              (*changes.values(), ident, owner))
    return owned(c, owner, ident)


def save_folder(c, owner, data, stamp):
    name = ' '.join(text_field(data, 'name', 40, single=True).split())
    if not name:
        raise ValueError('폴더 이름을 입력해 주세요.')
    ident = data.get('folder')
    if ident == LESSON_FOLDER['id']:
        raise StudioActionError('수업 필기 폴더는 이름을 바꿀 수 없어요.', 409)
    current = folders(c, owner)
    if any(row['name'].casefold() == name.casefold() and row['id'] != ident for row in current):
        raise StudioActionError('같은 이름의 폴더가 있어요.', 409)
    if ident:
        c.execute('UPDATE student_note_folders SET name=? WHERE id=? AND owner=?',
                  (name, owned_folder(c, owner, ident), owner))
        return ident
    if len(current) > MAX_FOLDERS:
        raise StudioActionError(f'폴더는 최대 {MAX_FOLDERS}개까지 만들 수 있어요.', 409)
    ident = secrets.token_hex(16)
    c.execute('INSERT INTO student_note_folders VALUES(?,?,?,?)', (ident, owner, name, stamp))
    return ident


def decode_file(name, encoded):
    extension = name.rsplit('.', 1)[-1].lower() if isinstance(name, str) and '.' in name else ''
    if (extension not in FILE_TYPES or len(name) > 120 or re.search(r'[\x00-\x1f/\\]', name)
            or not isinstance(encoded, str) or len(encoded) > UPLOAD_MAX_ENCODED):
        raise ValueError('PDF, Word, 한글, PPT, Excel, TXT, 사진 파일을 3MB 이하로 첨부해 주세요.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError('파일을 읽지 못했어요.') from exc
    if not raw or len(raw) > UPLOAD_MAX_BYTES:
        raise ValueError('파일은 3MB 이하로 첨부해 주세요.')
    return raw


def add_file(c, owner, data, stamp):
    ident = note_id(data)
    owned(c, owner, ident)
    if data.get('material'):
        # Copy an attachment the student already received. The original stays untouched.
        row = c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='lesson_material'",
                        (data['material'], owner)).fetchone() if isinstance(data['material'], str) else None
        attachment = json.loads(row['payload']).get('attachment') if row else None
        if not attachment:
            raise StudioActionError('첨부할 자료를 찾을 수 없어요.', 404)
        files = [load_file(c, attachment, f['id']) for f in [dict(id=''), *more_files(attachment)]]
    else:
        files = [data]
    for file in files:
        name = file.get('name')
        raw = decode_file(name, file.get('data'))
        if len(note_files(c, owner, ident)) >= MAX_NOTE_FILES:
            raise StudioActionError(f'노트 하나에 파일을 {MAX_NOTE_FILES}개까지 첨부할 수 있어요.', 409)
        check_space(c, owner, len(raw))
        c.execute('INSERT INTO student_note_files VALUES(?,?,?,?,?,?)',
                  (secrets.token_hex(16), owner, ident, name, raw, stamp))


def update_notes(c, owner, action, data, stamp):
    """Apply one change in the caller's transaction and return the response fields."""
    if action == 'save':
        return dict(item=note_detail(c, save_note(c, owner, data, stamp)))
    if action == 'organize':
        return dict(item=note_detail(c, organize_note(c, owner, data)))
    if action == 'delete':
        c.execute('DELETE FROM student_notes WHERE id=? AND owner=?', (note_id(data), owner))
        return dict(ok=True)
    if action == 'folder_save':
        ident = save_folder(c, owner, data, stamp)
        return dict(folder=ident, folders=folders(c, owner))
    if action == 'folder_delete':
        if data.get('folder') == LESSON_FOLDER['id']:
            raise StudioActionError('수업 필기 폴더는 삭제할 수 없어요.', 409)
        c.execute('DELETE FROM student_note_folders WHERE id=? AND owner=?',
                  (owned_folder(c, owner, data.get('folder')), owner))
        return dict(folders=folders(c, owner))
    if action == 'file_add':
        add_file(c, owner, data, stamp)
    elif action == 'file_delete':
        c.execute('DELETE FROM student_note_files WHERE id=? AND note=? AND owner=?',
                  (note_id(data, 'file'), note_id(data), owner))
    else:
        raise ValueError('잘못된 요청입니다.')
    return dict(files=note_files(c, owner, note_id(data)))
