"""Private, text-only shadowing notebook for the authenticated Reader owner."""
import re

from flask import request

from studio_http import private_json
from studio_items import studio_read, studio_save, studio_text

KIND = 'shadow_practice'
LIMIT = 300


def register_shadow_practice(app, *, db, body, error, reader_library_owner):
    @app.route('/api/studio/shadow-practice', methods=['GET', 'POST'])
    def shadow_practice():
        owner = reader_library_owner()
        if not owner:
            return error('Sign in first.', 403)
        with db() as c:
            if request.method == 'GET':
                return private_json(items=studio_read(c, KIND, owner, limit=LIMIT))
            x = body()
            # An open dialog must not write to a different account after a session change.
            if x.get('account') != ('teacher' if owner == 'teacher' else 'student:' + owner):
                return error('로그인을 다시 확인해 주세요.', 403)
            try:
                c.execute('BEGIN IMMEDIATE')
                if x.get('action') == 'add':
                    text = studio_text(x, 'text', 6000)
                    title = studio_text(x, 'title', 255, required=False)
                    source = studio_text(x, 'source', 100, required=False)
                    if not re.search(r'[A-Za-z]', text):
                        return error('영어 연습 문장을 선택해 주세요.')
                    items = studio_read(c, KIND, owner, limit=LIMIT)
                    existing = next((r for r in items if (r['text'], r['title'], r['source']) == (text, title, source)), None)
                    if existing:
                        return private_json(id=existing['id'], saved=True)
                    if len(items) >= LIMIT:
                        return error('연습장은 최대 300개까지 저장할 수 있어요.', 409)
                    ident = studio_save(c, KIND, owner, dict(text=text, title=title, source=source))
                    c.commit()
                    return private_json(id=ident, saved=False)
                if x.get('action') == 'delete':
                    ident = studio_text(x, 'id', 32)
                    result = c.execute('DELETE FROM studio_items WHERE id=? AND kind=? AND owner=?',
                                       (ident, KIND, owner))
                    if not result.rowcount:
                        return error('연습 문장을 찾을 수 없어요.', 404)
                    c.commit()
                    return private_json(ok=True)
            except ValueError as exc:
                return error(str(exc))
            return error('Invalid action.')
