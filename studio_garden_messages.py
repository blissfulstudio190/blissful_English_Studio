"""Administrator-authored bilingual additions to the shared watering messages."""
from functools import cache
import json
from pathlib import Path
import re
import secrets
import unicodedata

from studio_items import StudioActionError


MESSAGE_LIMIT = 100
TEXT_LIMIT = 160


def _english_key(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split()).replace('’', "'")


@cache
def _default_keys():
    # The site's inline defaults and this duplicate check use the same source.
    source = Path(__file__).resolve().parent / 'frontend/shared/garden-water-messages.json'
    return frozenset(_english_key(en) for en, _ in json.loads(source.read_text(encoding='utf-8')))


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
    return [dict(row) for row in c.execute('SELECT id,en,ko FROM garden_water_messages ORDER BY rowid DESC')]


def _check_previous(c, ident, previous):
    if not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{32}', ident):
        raise StudioActionError('문구 번호를 확인해 주세요.', 400)
    row = c.execute('SELECT en,ko FROM garden_water_messages WHERE id=?', (ident,)).fetchone()
    if not row:
        raise StudioActionError('이미 삭제된 문구예요.', 404)
    if not isinstance(previous, dict) or any(previous.get(k) != row[k] for k in ('en', 'ko')):
        raise StudioActionError('문구가 변경됐어요. 최신 내용을 다시 확인해 주세요.', 409)


def change_water_message(c, data):
    """The caller holds a write transaction across validation and mutation."""
    action, ident = data.get('action'), data.get('id')
    if action not in ('add', 'update', 'delete'):
        raise StudioActionError('문구 관리 요청을 확인해 주세요.', 400)
    if action != 'add':
        _check_previous(c, ident, data.get('previous'))
        if action == 'delete':
            c.execute('DELETE FROM garden_water_messages WHERE id=?', (ident,))
            return
    en = _line(data.get('en'), '영어', r'[A-Za-z]')
    ko = _line(data.get('ko'), '한국어', r'[가-힣]')
    key = _english_key(en)
    if key in _default_keys() or c.execute(
            'SELECT 1 FROM garden_water_messages WHERE en_key=? AND id<>?',
            (key, ident if action == 'update' else '')).fetchone():
        raise StudioActionError('이미 등록된 영어 문구예요.', 409)
    if action == 'update':
        c.execute('UPDATE garden_water_messages SET en=?,ko=?,en_key=? WHERE id=?', (en, ko, key, ident))
        return
    if c.execute('SELECT COUNT(*) FROM garden_water_messages').fetchone()[0] >= MESSAGE_LIMIT:
        raise StudioActionError(f'직접 추가한 문구는 최대 {MESSAGE_LIMIT}개까지 저장할 수 있어요.', 409)
    c.execute('INSERT INTO garden_water_messages(id,en,ko,en_key) VALUES(?,?,?,?)',
              (secrets.token_hex(16), en, ko, key))
