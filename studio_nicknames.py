"""Optional public nickname. It replaces the English name wherever other members can see it.

The registered name stays on the account and is shown only to the teacher.
"""
import re
import unicodedata

NICKNAME_MIN, NICKNAME_MAX = 2, 20
ALLOWED = re.compile(r'[A-Za-z0-9가-힣 _-]+')
# Staff-like names mislead readers wherever they appear in the nickname.
RESERVED = ('teacher', 'admin', 'moderator', 'blissful', '블리스풀', '선생님', '원장', '관리자', '운영자')
TAKEN = '이미 사용 중인 이름이에요. 다른 닉네임을 입력해 주세요.'


def nickname_column(c):
    """Add the nullable columns once. Existing members keep their current public name."""
    columns = {r[1] for r in c.execute('PRAGMA table_info(students)')}
    for name in ('nickname', 'nickname_key'):
        if name not in columns:
            c.execute(f'ALTER TABLE students ADD COLUMN {name} TEXT')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS student_nickname ON students(nickname_key)')


def name_key(value):
    """Spacing, case, hyphens and underscores never make a look-alike name available."""
    return re.sub(r'[\s_-]', '', unicodedata.normalize('NFKC', str(value or ''))).casefold()


def normalize_nickname(value):
    """Return (name, key). An empty value removes the nickname."""
    if value is None:
        value = ''
    if not isinstance(value, str) or len(value) > 200:
        raise ValueError(f'닉네임은 {NICKNAME_MIN}~{NICKNAME_MAX}자로 입력해 주세요.')
    name = ' '.join(unicodedata.normalize('NFKC', value).split())
    if not name:
        return None, None
    if not NICKNAME_MIN <= len(name) <= NICKNAME_MAX:
        raise ValueError(f'닉네임은 {NICKNAME_MIN}~{NICKNAME_MAX}자로 입력해 주세요.')
    if not ALLOWED.fullmatch(name) or not re.search('[A-Za-z가-힣]', name):
        raise ValueError('닉네임은 한글이나 영문으로 입력해 주세요. 숫자, 공백, -, _도 함께 쓸 수 있어요.')
    key = name_key(name)
    if any(word in key for word in RESERVED):
        raise ValueError('스튜디오나 선생님으로 보일 수 있는 닉네임은 사용할 수 없어요.')
    return name, key


def nickname_taken(c, owner, key):
    """A nickname cannot repeat another member's nickname or any public form of their English name."""
    teacher = c.execute('SELECT username FROM teacher_identity WHERE id=1').fetchone()
    if teacher and name_key(teacher[0]) == key:
        return True
    for row in c.execute("""SELECT nickname_key,username,english_first_name AS first,english_last_name AS last,
            english_middle_initial AS middle FROM students WHERE id<>?""", (owner,)):
        first, initial = row['first'] or '', (row['last'] or '').strip()[:1]
        shown = {row['nickname_key'], name_key(row['username']), name_key(first),
                 name_key(first + initial), name_key(first + (row['middle'] or '') + initial)}
        if key in shown:
            return True
    return False


def set_nickname(c, owner, value):
    """Called inside BEGIN IMMEDIATE. Return the previous nickname and the new one."""
    name, key = normalize_nickname(value)
    if key and nickname_taken(c, owner, key):
        raise ValueError(TAKEN)
    previous = c.execute('SELECT nickname FROM students WHERE id=?', (owner,)).fetchone()['nickname']
    c.execute('UPDATE students SET nickname=?,nickname_key=? WHERE id=?', (name, key, owner))
    return previous, name


def nickname_owners(c):
    """Registered names behind current nicknames. Send these to the teacher only."""
    return {r[0]: r[1] for r in c.execute('SELECT id,name FROM students WHERE nickname IS NOT NULL')}
