"""Student-owned vocabulary and saved posts. Callers authenticate the owner and hold the write transaction."""
import json

from studio_board import scrap_snapshot
from studio_items import StudioActionError, decode_item, studio_save, studio_text


NOTEBOOK_ACTIONS = ('scrap_add', 'daily_scrap_add', 'scrap_delete', 'vocab_add', 'vocab_update', 'vocab_delete')


def notebook_items(db, owner):
    """The teacher view shows vocabulary first, with the newest item first in each section."""
    rows = db.execute("""SELECT id,kind,owner,created,payload FROM studio_items
                         WHERE owner=? AND kind IN ('vocab','scrap') ORDER BY kind DESC,created DESC""", (owner,))
    return [decode_item(row) for row in rows]


def add_expression(db, owner, data, restricted):
    expression = studio_text(data, 'expression', 200)
    meaning = studio_text(data, 'meaning', 1000, required=False)
    normalized = ' '.join(expression.casefold().split())
    count = 0
    # Keep Python Unicode case folding for older Korean and English entries.
    # Stream just the comparison fields, even if a legacy entry carries other large fields.
    for previous, definition in db.execute("""SELECT json_extract(payload,'$.expression'), json_extract(payload,'$.meaning')
                                              FROM studio_items WHERE kind='vocab' AND owner=?""", (owner,)):
        count += 1
        if normalized == ' '.join((previous or '').casefold().split()) and (not meaning or (definition or '') == meaning):
            return True
    if count >= 300:
        raise ValueError('최대 300개까지 저장할 수 있습니다.')
    payload = dict(expression=expression, meaning=meaning)
    if data.get('material_id'):
        if restricted:
            raise StudioActionError('Member sign-in required.', 403)
        material = studio_text(data, 'material_id', 100)
        if not db.execute("SELECT 1 FROM studio_items WHERE kind='lesson_material' AND id=? AND owner=?", (material,owner)).fetchone():
            raise StudioActionError('Material not found.', 404)
        payload['material_id'] = material
    studio_save(db, 'vocab', owner, payload)
    return False


def add_scrap(db, owner, post_id, daily):
    snapshot = scrap_snapshot(db, post_id, daily)
    if snapshot is None:
        raise StudioActionError('Post not found.', 404)
    count, saved = db.execute("""SELECT COUNT(*), MAX(CASE WHEN json_valid(payload)
                                 THEN json_extract(payload,'$.post_id')=? END) FROM studio_items
                                 WHERE kind='scrap' AND owner=?""", (snapshot['post_id'], owner)).fetchone()
    if saved:
        return True
    if count >= 300:
        raise ValueError('최대 300개까지 스크랩할 수 있습니다.')
    studio_save(db, 'scrap', owner, snapshot)
    return False


def update_notebook(db, owner, action, data, *, restricted, review_scope):
    if action == 'vocab_add':
        return add_expression(db, owner, data, restricted)
    if action == 'vocab_update':
        ident = studio_text(data, 'id', 100)
        row = db.execute("SELECT payload FROM studio_items WHERE kind='vocab' AND id=? AND owner=?", (ident,owner)).fetchone()
        if not row:
            raise StudioActionError('Expression not found.', 404)
        payload = json.loads(row['payload'])
        payload['meaning'] = studio_text(data, 'meaning', 1000, required=False)
        studio_save(db, 'vocab', owner, payload, ident)
    elif action == 'vocab_delete':
        db.execute("DELETE FROM studio_items WHERE kind='vocab' AND id=? AND owner=?", (studio_text(data,'id',100),owner))
    elif restricted:
        raise StudioActionError('Member sign-in required.', 403)
    elif action == 'scrap_delete':
        db.execute("DELETE FROM studio_items WHERE kind='scrap' AND id=? AND owner=?", (studio_text(data,'id',100),owner))
    elif action in ('scrap_add', 'daily_scrap_add'):
        if review_scope:
            if action == 'daily_scrap_add':
                raise StudioActionError('Member sign-in required.', 403)
            raise StudioActionError('Post not found.', 404)
        return add_scrap(db, owner, studio_text(data, 'post_id', 100), action == 'daily_scrap_add')
    else:
        raise ValueError('Invalid notebook action.')
    return False
