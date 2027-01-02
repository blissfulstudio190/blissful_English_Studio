"""Private, text-only shadowing notebook for the authenticated Reader owner."""
import re
from studio_items import StudioActionError, studio_read, studio_save, studio_text

KIND = 'shadow_practice'
LIMIT = 300


def practice_items(db, owner):
    if not owner:
        raise StudioActionError('Sign in first.', 403)
    return studio_read(db, KIND, owner, limit=LIMIT)


def update_practice(db, owner, data):
    """Caller authenticates owner and holds the write transaction."""
    if not owner or data.get('account') != ('teacher' if owner == 'teacher' else 'student:' + owner):
        raise StudioActionError('로그인을 다시 확인해 주세요.', 403)
    if data.get('action') == 'add':
        text = studio_text(data, 'text', 6000)
        title = studio_text(data, 'title', 255, required=False)
        source = studio_text(data, 'source', 100, required=False)
        if not re.search(r'[A-Za-z]', text):
            raise ValueError('영어 연습 문장을 선택해 주세요.')
        items = practice_items(db, owner)
        existing = next((r for r in items if (r['text'], r['title'], r['source']) == (text, title, source)), None)
        if existing:
            return dict(id=existing['id'], saved=True)
        if len(items) >= LIMIT:
            raise StudioActionError('연습장은 최대 300개까지 저장할 수 있어요.', 409)
        ident = studio_save(db, KIND, owner, dict(text=text, title=title, source=source))
        return dict(id=ident, saved=False)
    if data.get('action') == 'delete':
        ident = studio_text(data, 'id', 32)
        result = db.execute('DELETE FROM studio_items WHERE id=? AND kind=? AND owner=?',
                            (ident, KIND, owner))
        if not result.rowcount:
            raise StudioActionError('연습 문장을 찾을 수 없어요.', 404)
        return dict(ok=True)
    raise ValueError('Invalid action.')


def register_shadow_practice(app, *, db, body, error, reader_library_owner):
    from flask import request
    from studio_http import private_json

    @app.route('/api/studio/shadow-practice', methods=['GET', 'POST'])
    def shadow_practice():
        owner = reader_library_owner()
        if not owner:
            return error('Sign in first.', 403)
        try:
            with db() as c:
                if request.method == 'GET':
                    return private_json(items=practice_items(c, owner))
                c.execute('BEGIN IMMEDIATE')
                result = update_practice(c, owner, body())
                c.commit()
                return private_json(**result)
        except StudioActionError as exc:
            return error(str(exc), exc.status)
        except ValueError as exc:
            return error(str(exc))
