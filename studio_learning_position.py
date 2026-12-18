"""Private resumable reading positions for inline journal and lesson material readers."""
import re
from flask import jsonify, request

import studio_request_context as context
from studio_items import studio_read, studio_save, studio_text


def source_exists(c, owner, kind, ident):
    if kind == 'material':
        return c.execute("SELECT 1 FROM studio_items WHERE id=? AND owner=? AND kind='lesson_material'", (ident, owner)).fetchone()
    if kind == 'journal':
        return c.execute("SELECT 1 FROM private_diary WHERE owner=? AND day=?", (owner, ident)).fetchone()
    return False


def latest_reading_position(c, owner, kind):
    for row in c.execute("""SELECT json_extract(payload,'$.source_id') ident
        FROM studio_items WHERE owner=? AND kind='learning_position'
        AND json_extract(payload,'$.source_kind')=? ORDER BY json_extract(payload,'$.updated') DESC LIMIT 30""", (owner, kind)):
        if source_exists(c, owner, kind, row['ident']):
            return row['ident']
    return None


def register_routes(app):
    @app.route('/api/learning/position', methods=['GET', 'POST'])
    def reading_position():
        if context.review_request():
            return context.error('Member sign-in required.', 403)
        with context.db() as c:
            account = context.student(c)
            if not account or account['guest_trial'] or context.auth():
                return context.error('Member sign-in required.', 403)
            owner = account['id']
            try:
                data = context.body() if request.method == 'POST' else request.args
                kind = studio_text(data, 'kind', 16)
                ident = studio_text(data, 'id', 160)
                part = studio_text(data, 'part', 32, required=False)
                if not source_exists(c, owner, kind, ident):
                    return context.error('Reading source not found.', 404)
                if part and not re.fullmatch(r'(text|docx|attachment|original|corrected|pdf:[1-9][0-9]{0,5})', part):
                    raise ValueError('Invalid reading part.')
                key = kind + ':' + ident + ':' + part
                if request.method == 'POST':
                    offset = data.get('offset')
                    fingerprint = studio_text(data, 'fingerprint', 32)
                    if not part or type(offset) is not int or not 0 <= offset <= 2_000_000 or not re.fullmatch(r'[0-9a-f]{8}:[0-9]{1,8}', fingerprint):
                        raise ValueError('Invalid reading position.')
                    c.execute('BEGIN IMMEDIATE')
                    prior = studio_read(c, 'learning_position', owner, limit=1, payload_match=('$.key', key))
                    payload = dict(key=key, source_kind=kind, source_id=ident, part=part, offset=offset,
                                   fingerprint=fingerprint, updated=context.now().isoformat())
                    studio_save(c, 'learning_position', owner, payload, prior[0]['id'] if prior else None)
                    c.commit()
                elif part:
                    rows = studio_read(c, 'learning_position', owner, limit=1, payload_match=('$.key', key))
                    payload = rows[0] if rows else None
                else:
                    row = c.execute("""SELECT payload FROM studio_items WHERE owner=? AND kind='learning_position' 
                        AND json_extract(payload,'$.source_kind')=? AND json_extract(payload,'$.source_id')=?
                        ORDER BY json_extract(payload,'$.updated') DESC LIMIT 1""", (owner, kind, ident)).fetchone()
                    if row:
                        import json
                        payload = json.loads(row['payload'])
                    else:
                        payload = None
                result = jsonify(position={k:payload[k] for k in ('part','offset','fingerprint')} if payload else None)
                result.headers['Cache-Control'] = 'private, no-store'
                return result
            except ValueError as exc:
                return context.error(str(exc), 400)
