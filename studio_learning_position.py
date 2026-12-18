"""Private resumable reading positions for inline journal and lesson material readers."""
import json
import re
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


def position_source(data):
    kind = studio_text(data, 'kind', 16)
    ident = studio_text(data, 'id', 160)
    part = studio_text(data, 'part', 32, required=False)
    return kind, ident, part


def position_key(source):
    return ':'.join(source)


def valid_part(part):
    return not part or bool(re.fullmatch(r'(text|docx|attachment|original|corrected|pdf(?:-view)?:[1-9][0-9]{0,5})', part))


def read_position(c, owner, source):
    kind, ident, part = source
    if part:
        rows = studio_read(c, 'learning_position', owner, limit=1, payload_match=('$.key', position_key(source)))
        return rows[0] if rows else None
    row = c.execute("""SELECT payload FROM studio_items WHERE owner=? AND kind='learning_position'
        AND json_extract(payload,'$.source_kind')=? AND json_extract(payload,'$.source_id')=?
        ORDER BY json_extract(payload,'$.updated') DESC LIMIT 1""", (owner, kind, ident)).fetchone()
    return json.loads(row['payload']) if row else None


def save_position(c, owner, source, data, now):
    """Validate the source coordinate; the caller performs ownership checks."""
    kind, ident, part = source
    offset = data.get('offset')
    fingerprint = studio_text(data, 'fingerprint', 32)
    if not part or type(offset) is not int or not 0 <= offset <= 2_000_000 or not re.fullmatch(r'[0-9a-f]{8}:[0-9]{1,8}', fingerprint):
        raise ValueError('Invalid reading position.')
    if part.startswith('pdf-view:') and (kind != 'material' or offset > 10000):
        raise ValueError('Invalid PDF viewport position.')
    key = position_key(source)
    c.execute('BEGIN IMMEDIATE')
    prior = read_position(c, owner, source)
    payload = dict(key=key, source_kind=kind, source_id=ident, part=part, offset=offset,
                   fingerprint=fingerprint, updated=now.isoformat())
    studio_save(c, 'learning_position', owner, payload, prior['id'] if prior else None)
    c.commit()
    return payload


def public_position(payload):
    return {key:payload[key] for key in ('part', 'offset', 'fingerprint')} if payload else None
