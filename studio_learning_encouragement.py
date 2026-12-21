"""Owner-written encouragement for My Progress. Nothing is shown until a line is saved."""
import unicodedata

from flask import request

import studio_request_context as context
from studio_http import private_json
from studio_items import StudioActionError
from studio_request_context import error


PERIODS = ('today', 'this_week', 'month')
STATES = ('recorded', 'empty')
TEXT_LIMIT = 160


def encouragement_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS learning_encouragements(
        period TEXT NOT NULL, state TEXT NOT NULL, en TEXT NOT NULL, ko TEXT NOT NULL,
        PRIMARY KEY(period,state))""")


def encouragements(c):
    """Only saved lines, as {period: {state: {en, ko}}}."""
    result = {}
    for row in c.execute('SELECT period,state,en,ko FROM learning_encouragements ORDER BY period,state'):
        result.setdefault(row['period'], {})[row['state']] = dict(en=row['en'], ko=row['ko'])
    return result


def _text(value):
    if not isinstance(value, str) or len(value) > TEXT_LIMIT:
        raise StudioActionError(f'격려 문구는 {TEXT_LIMIT}자까지 입력할 수 있어요.', 400)
    text = ' '.join(unicodedata.normalize('NFC', value).split())
    if any(unicodedata.category(ch) in ('Cc', 'Cs') for ch in text):
        raise StudioActionError('특수 제어 문자는 사용할 수 없어요.', 400)
    return text


def save_encouragements(c, data):
    """Replace every line at once. The caller holds a write transaction."""
    items = data.get('items')
    if not isinstance(items, dict):
        raise StudioActionError('격려 문구를 확인해 주세요.', 400)
    rows = []
    for period in PERIODS:
        for state in STATES:
            pair = (items.get(period) or {}).get(state) if isinstance(items.get(period) or {}, dict) else None
            if not isinstance(pair, dict):
                raise StudioActionError('격려 문구를 확인해 주세요.', 400)
            en, ko = _text(pair.get('en')), _text(pair.get('ko'))
            if en or ko:
                rows.append((period, state, en, ko))
    if data.get('previous') != encouragements(c):
        raise StudioActionError('다른 창에서 문구가 변경됐어요. 작성한 내용을 복사한 후 화면을 새로 열어 주세요.', 409)
    c.execute('DELETE FROM learning_encouragements')
    c.executemany('INSERT INTO learning_encouragements VALUES(?,?,?,?)', rows)


def register_routes(app):
    @app.route('/api/admin/learning/encouragements', methods=['GET', 'POST'])
    @context.teacher_required('관리자 로그인 후 이용해 주세요.')
    def admin_learning_encouragements():
        data = context.optional_post_object()
        if data is None:
            return error('격려 문구를 확인해 주세요.')
        with context.db() as c:
            if request.method == 'POST':
                c.execute('BEGIN IMMEDIATE')
                try:
                    save_encouragements(c, data)
                except StudioActionError as exc:
                    return error(str(exc), exc.status)
            items = encouragements(c)
            c.commit()
            return private_json(ok=True, items=items)
