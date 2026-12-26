"""Optional public nickname. It replaces the English name wherever other members can see it.

The registered name stays on the account and is shown only to the teacher.
"""
import re
import unicodedata

NICKNAME_MIN, NICKNAME_MAX = 2, 30
# Instagram's username rules, with Hangul: letters, numbers, periods and underscores.
ALLOWED = re.compile(r'[a-z0-9가-힣._]+')
# Staff-like names mislead readers wherever they appear in the nickname.
RESERVED = ('teacher', 'admin', 'moderator', 'blissful', '블리스풀', '선생님', '원장', '관리자', '운영자')
# Korean and unmistakable English words are refused inside a longer nickname.
# Short English words are refused only on their own, so Ashita, Cassie or Essex still work.
ABUSIVE_KOREAN = ('시발', '씨발', '씨팔', '시팔', '쓰발', '씨바', '씹', '병신', '븅신', '빙신', '지랄', '염병', '좆', '졷', '존나', '졸라',
                  '개새', '개색', '개쉐', '개놈', '개년', '미친놈', '미친년', '쌍놈', '쌍년', '썅', '엿먹', '니미', '니애미', '니에미', '느금',
                  '애미뒤', '뒈져', '뒤져라', '호로새', '후레자식', '새끼', '보지', '자지', '섹스', '섹파', '야동', '창녀', '창년', '걸레년',
                  '딸딸이', '자위', '강간', '김치녀', '한남충', '맘충', '급식충', '틀딱', '짱깨', '쪽바리', '깜둥이')
ABUSIVE_ENGLISH = ('fuck', 'bitch', 'cunt', 'nigger', 'nigga', 'faggot', 'whore', 'slut', 'pussy', 'dildo', 'asshole', 'bullshit',
                   'shithead', 'dickhead', 'motherf', 'bastard', 'porn', 'hitler', 'ssibal', 'sibal', 'byungsin', 'jiral')
ABUSIVE_WORDS = {'ass', 'arse', 'shit', 'shitty', 'dick', 'cock', 'cum', 'tit', 'tits', 'boobs', 'penis', 'vagina', 'sex', 'sexy',
                 'rape', 'rapist', 'nazi', 'fag', 'retard', 'fck', 'fuk', 'wtf', 'stfu', 'kkk'}
LOOK_ALIKES = str.maketrans('013457', 'oieast')
ABUSIVE = '욕설이나 불쾌할 수 있는 말은 닉네임에 사용할 수 없어요.'
REMOVED = '스튜디오에서 사용할 수 없게 한 닉네임이에요. 다른 닉네임을 입력해 주세요.'
TAKEN = '이미 사용 중인 이름이에요. 다른 닉네임을 입력해 주세요.'


def nickname_column(c):
    """Add the nullable columns once. Existing members keep their current public name."""
    columns = {r[1] for r in c.execute('PRAGMA table_info(students)')}
    for name in ('nickname', 'nickname_key'):
        if name not in columns:
            c.execute(f'ALTER TABLE students ADD COLUMN {name} TEXT')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS student_nickname ON students(nickname_key)')
    # Nicknames the teacher removed. No member can choose one again, and no member is recorded here.
    c.execute('CREATE TABLE IF NOT EXISTS removed_nicknames(nickname_key TEXT PRIMARY KEY, removed REAL NOT NULL)')


def name_key(value):
    """Spacing, case, hyphens, periods and underscores never make a look-alike name available."""
    return re.sub(r'[\s._-]', '', unicodedata.normalize('NFKC', str(value or ''))).casefold()


def abusive(name):
    """Catch plain, spaced out, stretched and number-for-letter spellings of a listed word."""
    if any(word in re.sub('[^가-힣]', '', name) for word in ABUSIVE_KOREAN):
        return True
    for text in {name.casefold(), name.casefold().translate(LOOK_ALIKES)}:
        # Stretched letters: fuuuck reads as fuck.
        for spelled in (text, re.sub(r'(.)\1{2,}', r'\1', text), re.sub(r'(.)\1{2,}', r'\1\1', text)):
            joined = re.sub('[^a-z]', '', spelled)
            words = set(re.findall('[a-z]+', spelled))
            # Spaced out letters, such as s e x, are read as one word.
            if all(len(word) == 1 for word in words):
                words.add(joined)
            if words & ABUSIVE_WORDS or any(word in joined for word in ABUSIVE_ENGLISH):
                return True
    return False


def normalize_nickname(value):
    """Return (name, key). An empty value removes the nickname."""
    if value is None:
        value = ''
    if not isinstance(value, str) or len(value) > 200:
        raise ValueError(f'닉네임은 {NICKNAME_MIN}~{NICKNAME_MAX}자로 입력해 주세요.')
    # A space becomes an underscore and capitals become small letters, as on Instagram.
    name = '_'.join(unicodedata.normalize('NFKC', value).split()).lower()
    if not name:
        return None, None
    if not NICKNAME_MIN <= len(name) <= NICKNAME_MAX:
        raise ValueError(f'닉네임은 {NICKNAME_MIN}~{NICKNAME_MAX}자로 입력해 주세요.')
    if not ALLOWED.fullmatch(name) or not re.search('[a-z가-힣]', name):
        raise ValueError('닉네임은 한글이나 영문으로 입력해 주세요. 숫자, 마침표(.), 밑줄(_)도 함께 쓸 수 있어요.')
    if name.startswith('.') or name.endswith('.') or '..' in name:
        raise ValueError('마침표(.)는 닉네임의 처음이나 끝에 쓰거나 연달아 쓸 수 없어요.')
    key = name_key(name)
    if any(word in key for word in RESERVED):
        raise ValueError('스튜디오나 선생님으로 보일 수 있는 닉네임은 사용할 수 없어요.')
    if abusive(name):
        raise ValueError(ABUSIVE)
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
    """Called inside BEGIN IMMEDIATE. A nickname chosen under earlier rules stays until it is changed."""
    current = c.execute('SELECT nickname FROM students WHERE id=?', (owner,)).fetchone()
    if current and current[0] and value == current[0]:
        return
    name, key = normalize_nickname(value)
    if key and c.execute('SELECT 1 FROM removed_nicknames WHERE nickname_key=?', (key,)).fetchone():
        raise ValueError(REMOVED)
    if key and nickname_taken(c, owner, key):
        raise ValueError(TAKEN)
    c.execute('UPDATE students SET nickname=?,nickname_key=? WHERE id=?', (name, key, owner))


def nickname_owners(c):
    """Registered names behind current nicknames. Send these to the teacher only."""
    return {r[0]: r[1] for r in c.execute('SELECT id,name FROM students WHERE nickname IS NOT NULL')}


def remove_nickname(c, owner, expected, removed):
    """Teacher only, inside BEGIN IMMEDIATE. Return False if the nickname already changed."""
    row = c.execute('SELECT nickname,nickname_key FROM students WHERE id=?', (owner,)).fetchone()
    if not row or not row['nickname'] or row['nickname'] != expected:
        return False
    c.execute('INSERT OR IGNORE INTO removed_nicknames VALUES(?,?)', (row['nickname_key'], removed))
    c.execute('UPDATE students SET nickname=NULL,nickname_key=NULL WHERE id=?', (owner,))
    return True
