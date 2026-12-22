"""Bilingual watering messages: one editable list, one display rule, one turn per visitor."""
import json
from pathlib import Path
import re
import secrets
import unicodedata

from studio_items import StudioActionError


MESSAGE_LIMIT = 120
TEXT_LIMIT = 160
ORDERS = ('random', 'sequence')
FREQUENCIES = (1, 2, 3)
# The administrator's preview has its own turn, so it never advances a member's.
PREVIEW_VISITOR = 'admin:preview'


def _english_key(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split()).replace('’', "'")


def message_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_messages(
        id TEXT PRIMARY KEY NOT NULL, en TEXT NOT NULL, ko TEXT NOT NULL, en_key TEXT NOT NULL UNIQUE)""")
    columns = {row[1] for row in c.execute('PRAGMA table_info(garden_water_messages)')}
    for name, definition in (('enabled', 'INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))'),
                             ('frequency', 'INTEGER NOT NULL DEFAULT 1 CHECK(frequency IN (1,2,3))'),
                             ('position', 'INTEGER NOT NULL DEFAULT 0')):
        if name not in columns:
            c.execute(f'ALTER TABLE garden_water_messages ADD COLUMN {name} {definition}')
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_settings(
        id INTEGER PRIMARY KEY CHECK(id=1), message_order TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_turns(
        visitor TEXT PRIMARY KEY NOT NULL, seen TEXT NOT NULL, last TEXT NOT NULL)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_water_turn AFTER DELETE ON students BEGIN
        DELETE FROM garden_water_turns WHERE visitor=OLD.id;
    END""")
    _seed_defaults(c)


def _seed_defaults(c):
    """Copy the original messages once. A default deleted later must stay deleted."""
    c.execute('SAVEPOINT garden_messages')
    try:
        if c.execute("INSERT OR IGNORE INTO garden_water_settings VALUES(1,'random')").rowcount == 1:
            source = Path(__file__).resolve().parent / 'frontend/shared/garden-water-messages.json'
            defaults = json.loads(source.read_text(encoding='utf-8'))
            # Messages written before this change follow the originals, oldest first.
            c.execute('UPDATE garden_water_messages SET position=rowid+?', (len(defaults),))
            c.executemany("""INSERT OR IGNORE INTO garden_water_messages(id,en,ko,en_key,position)
                             VALUES(?,?,?,?,?)""",
                          [(secrets.token_hex(16), en, ko, _english_key(en), place)
                           for place, (en, ko) in enumerate(defaults)])
    except BaseException:
        c.execute('ROLLBACK TO garden_messages')
        raise
    finally:
        c.execute('RELEASE garden_messages')


def _line(value, language, pattern):
    if not isinstance(value, str) or len(value) > TEXT_LIMIT:
        raise StudioActionError(f'{language} 문구를 1~{TEXT_LIMIT}자로 입력해 주세요.', 400)
    text = ' '.join(unicodedata.normalize('NFC', value).split())
    if not re.search(pattern, text):
        raise StudioActionError(f'{language} 문구를 입력해 주세요.', 400)
    if any(ch in '<>' or unicodedata.category(ch) in ('Cc', 'Cf', 'Cs') for ch in text):
        raise StudioActionError('특수 제어 문자와 HTML 태그는 사용할 수 없어요.', 400)
    return text


def water_messages(c):
    return [dict(row, enabled=bool(row['enabled'])) for row in c.execute(
        'SELECT id,en,ko,enabled,frequency FROM garden_water_messages ORDER BY position,rowid')]


def message_order(c):
    return c.execute('SELECT message_order FROM garden_water_settings').fetchone()[0]


def choose_message(items, order, seen, last):
    """Return the next message and the updated round.

    Every enabled message appears once before any repeats. Messages with a higher
    frequency then return in the same round. Neighbouring turns differ whenever
    more than one message is enabled.
    """
    enabled = [item for item in items if item['enabled']]
    # Keep a disabled message's turn: switching it back on must not repeat it early.
    seen = {item['id']: seen[item['id']] for item in items if item['id'] in seen}
    waiting = [item for item in enabled if not seen.get(item['id'])]
    if not waiting:
        # Start with the most remaining turns, so a frequent message is not left to follow itself.
        left = {item['id']: item['frequency'] - seen[item['id']] for item in enabled if item['id'] != last}
        most = max(left.values(), default=0)
        waiting = [item for item in enabled if most > 0 and left.get(item['id']) == most]
    if not waiting:
        seen = {}
        waiting = [item for item in enabled if item['id'] != last] or enabled
    item = waiting[0] if order == 'sequence' else secrets.choice(waiting)
    seen[item['id']] = seen.get(item['id'], 0) + 1
    return item, seen


def next_water_message(c, visitor):
    """Advance one visitor's turn. The caller holds a write transaction."""
    turn = c.execute('SELECT seen,last FROM garden_water_turns WHERE visitor=?', (visitor,)).fetchone()
    item, seen = choose_message(water_messages(c), message_order(c),
                                json.loads(turn['seen']) if turn else {}, turn['last'] if turn else '')
    c.execute("""INSERT INTO garden_water_turns(visitor,seen,last) VALUES(?,?,?)
        ON CONFLICT(visitor) DO UPDATE SET seen=excluded.seen,last=excluded.last""",
              (visitor, json.dumps(seen, separators=(',', ':')), item['id']))
    return [item['en'], item['ko']]


def _message(c, ident):
    if not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{32}', ident):
        raise StudioActionError('문구 번호를 확인해 주세요.', 400)
    row = c.execute('SELECT * FROM garden_water_messages WHERE id=?', (ident,)).fetchone()
    if not row:
        raise StudioActionError('이미 삭제된 문구예요.', 404)
    return row


def _check_previous(row, previous):
    if not isinstance(previous, dict) or any(previous.get(k) != row[k] for k in ('en', 'ko')):
        raise StudioActionError('문구가 변경됐어요. 최신 내용을 다시 확인해 주세요.', 409)


def _keep_one_enabled(c, row):
    if row['enabled'] and not c.execute(
            'SELECT 1 FROM garden_water_messages WHERE enabled=1 AND id<>?', (row['id'],)).fetchone():
        raise StudioActionError('물주기에 나올 문구를 하나 이상 켜 두세요.', 409)


def _texts(c, data, ident=''):
    en = _line(data.get('en'), '영어', r'[A-Za-z]')
    ko = _line(data.get('ko'), '한국어', r'[가-힣]')
    key = _english_key(en)
    if c.execute('SELECT 1 FROM garden_water_messages WHERE en_key=? AND id<>?', (key, ident)).fetchone():
        raise StudioActionError('이미 등록된 영어 문구예요.', 409)
    return en, ko, key


def _add(c, data):
    texts = _texts(c, data)
    count, last = c.execute('SELECT COUNT(*),MAX(position) FROM garden_water_messages').fetchone()
    if count >= MESSAGE_LIMIT:
        raise StudioActionError(f'문구는 최대 {MESSAGE_LIMIT}개까지 저장할 수 있어요.', 409)
    c.execute('INSERT INTO garden_water_messages(id,en,ko,en_key,position) VALUES(?,?,?,?,?)',
              (secrets.token_hex(16), *texts, last + 1))


def _update(c, data):
    row = _message(c, data.get('id'))
    _check_previous(row, data.get('previous'))
    c.execute('UPDATE garden_water_messages SET en=?,ko=?,en_key=? WHERE id=?',
              (*_texts(c, data, row['id']), row['id']))


def _delete(c, data):
    row = _message(c, data.get('id'))
    _check_previous(row, data.get('previous'))
    _keep_one_enabled(c, row)
    c.execute('DELETE FROM garden_water_messages WHERE id=?', (row['id'],))


def _enable(c, data):
    row, enabled = _message(c, data.get('id')), data.get('enabled')
    if type(enabled) is not bool:
        raise StudioActionError('문구 표시 설정을 확인해 주세요.', 400)
    if not enabled:
        _keep_one_enabled(c, row)
    c.execute('UPDATE garden_water_messages SET enabled=? WHERE id=?', (int(enabled), row['id']))


def _frequency(c, data):
    row, frequency = _message(c, data.get('id')), data.get('frequency')
    if type(frequency) is not int or frequency not in FREQUENCIES:
        raise StudioActionError('문구 표시 빈도를 확인해 주세요.', 400)
    c.execute('UPDATE garden_water_messages SET frequency=? WHERE id=?', (frequency, row['id']))


def _move(c, data):
    row, direction = _message(c, data.get('id')), data.get('direction')
    if direction not in ('up', 'down'):
        raise StudioActionError('문구를 옮길 방향을 확인해 주세요.', 400)
    ids = [item['id'] for item in water_messages(c)]
    old = ids.index(row['id'])
    new = max(0, min(len(ids) - 1, old + (1 if direction == 'down' else -1)))
    ids[old], ids[new] = ids[new], ids[old]
    c.executemany('UPDATE garden_water_messages SET position=? WHERE id=?', list(enumerate(ids)))


def _order(c, data):
    if data.get('order') not in ORDERS:
        raise StudioActionError('문구 표시 순서를 확인해 주세요.', 400)
    c.execute('UPDATE garden_water_settings SET message_order=?', (data['order'],))


ACTIONS = dict(add=_add, update=_update, delete=_delete, enable=_enable,
               frequency=_frequency, move=_move, order=_order)


def manage_water_messages(c, data):
    """Apply one administrator action. The caller holds a write transaction."""
    action = data.get('action')
    if action == 'preview':
        return dict(message=next_water_message(c, PREVIEW_VISITOR))
    if not isinstance(action, str) or action not in ACTIONS:
        raise StudioActionError('문구 관리 요청을 확인해 주세요.', 400)
    ACTIONS[action](c, data)
    return {}
