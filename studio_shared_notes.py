"""Boards of the vocabulary and mistakes members chose to share.

A notebook is private until its owner opens it. Sharing sends only the learning text: never the
source document, its title, the date of study or the review record.
"""
from studio_support import contact_support
import json
import re

from flask import request

import studio_request_context as context
from studio_friend_directory import PRIVATE_ACCOUNT, SCOPES, member_names
from studio_friend_rules import private_account
from studio_garden_reports import save_report
from studio_http import private_json

PAGE = 20
FIELDS = {'mistake': ('before', 'after', 'explanation'),
          'vocab': ('expression', 'pronunciation', 'meaning', 'example', 'example_translation')}
TEXT_LIMIT = 1000


def schema(c):
    # No row means 나만 보기.
    c.execute("""CREATE TABLE IF NOT EXISTS shared_notes(
        owner TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('mistake','vocab')),
        audience TEXT NOT NULL, PRIMARY KEY(owner,kind))""")
    c.execute("""CREATE TABLE IF NOT EXISTS shared_note_hidden(
        item TEXT PRIMARY KEY NOT NULL, by_teacher INTEGER NOT NULL DEFAULT 0)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_shared_notes AFTER DELETE ON students BEGIN
        DELETE FROM shared_notes WHERE owner=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_shared_note_hidden AFTER DELETE ON studio_items BEGIN
        DELETE FROM shared_note_hidden WHERE item=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_shared_note_community_reports AFTER DELETE ON studio_items BEGIN
        DELETE FROM community_reports WHERE kind='note' AND target=OLD.id;
    END""")


def audiences(c, me):
    saved = dict(tuple(row) for row in c.execute('SELECT kind,audience FROM shared_notes WHERE owner=?', (me,)))
    return {kind: saved.get(kind, 'private') for kind in FIELDS}


def visible_rows(c, me, teacher, kind, after=None, only='', owner=''):
    """The newest shared entries this viewer may read. The owner's own hidden ones stay visible to them alone."""
    created, ident = (float(after[0]), after[1]) if after else (float('inf'), '')
    return c.execute("""SELECT i.id,i.owner,i.created,i.payload,h.item IS NOT NULL AS hidden,h.by_teacher
        FROM shared_notes n JOIN studio_items i ON i.owner=n.owner AND i.kind=n.kind
        JOIN students s ON s.id=n.owner
        LEFT JOIN friend_pairs f ON f.a=MIN(n.owner,:me) AND f.b=MAX(n.owner,:me)
        LEFT JOIN member_follows w ON w.follower=:me AND w.followed=n.owner
        LEFT JOIN shared_note_hidden h ON h.item=i.id
        WHERE n.kind=:kind AND n.audience<>'private' AND s.verified=1
          AND substr(s.id,1,11)<>'trialguest_' AND s.enrollment_status<>'withdrawn'
          AND (n.owner=:me OR h.item IS NULL AND COALESCE(f.state,'')<>'blocked' AND (n.audience='public'
               OR n.audience='members' AND (:me<>'' OR :teacher) OR n.audience='friends' AND w.state='following'))
          AND (:only='' OR i.id=:only) AND (:owner='' OR n.owner=:owner) AND (i.created<:created OR i.created=:created AND i.id<:ident)
        ORDER BY i.created DESC,i.id DESC LIMIT :limit""",
        dict(me=me or '', teacher=bool(teacher), kind=kind, created=created, ident=ident, only=only, owner=owner, limit=PAGE + 1)).fetchall()


def feed(c, me, teacher, kind, after):
    rows = visible_rows(c, me, teacher, kind, after)
    names = member_names(c) if (me or teacher) and rows else {}
    items = []
    for row in rows[:PAGE]:
        payload = json.loads(row['payload'])
        item = {key: str(payload.get(key) or '')[:TEXT_LIMIT] for key in FIELDS[kind]}
        # As with a Greenhouse, a visitor without an account never learns whose it is.
        items.append(dict(item, id=row['id'], name=names.get(row['owner']), mine=row['owner'] == me,
                          hidden=bool(row['hidden']), removed=bool(row['by_teacher'])))
    last = rows[:PAGE][-1] if rows else None
    return private_json(items=items, more=len(rows) > PAGE, after=[repr(last['created']), last['id']] if last else None)


def shared_by(c, me, owner, limit=5):
    """What one member shares, for their profile. The owner's hidden entries stay out."""
    found = {}
    for kind, fields in FIELDS.items():
        rows = [json.loads(r['payload']) for r in visible_rows(c, me, False, kind, owner=owner) if not r['hidden']][:limit]
        found[kind] = [{key: str(row.get(key) or '')[:300] for key in fields} for row in rows]
    return found


def hide(c, me, teacher, data):
    """The owner can keep one entry off the board. What the teacher took down, only the teacher puts back."""
    ident, hidden = data.get('id'), data.get('hidden')
    row = isinstance(ident, str) and c.execute(
        "SELECT owner FROM studio_items WHERE id=? AND kind IN ('mistake','vocab')", (ident,)).fetchone()
    if not row or type(hidden) is not bool or not teacher and row['owner'] != me:
        return context.error('찾을 수 없어요.', 404)
    if hidden:
        c.execute('INSERT OR IGNORE INTO shared_note_hidden VALUES(?,?)', (ident, int(teacher)))
    elif not c.execute('DELETE FROM shared_note_hidden WHERE item=? AND (? OR by_teacher=0)', (ident, bool(teacher))).rowcount:
        return context.error(contact_support('스튜디오에서 내린 항목이에요.'), 403)
    return private_json(hidden=hidden)


def report(c, me, data):
    kind, ident = data.get('kind'), data.get('id')
    row = kind in tuple(FIELDS) and isinstance(ident, str) and ident and next(iter(visible_rows(c, me, False, kind, only=ident)), None)
    if not row:
        return context.error('더 이상 공유되지 않는 항목이에요.', 404)
    payload = json.loads(row['payload'])
    text = '\n'.join(str(payload[key])[:500] for key in FIELDS[kind] if payload.get(key))
    return save_report(c, 'note', ident, me, row['owner'], text, data.get('reason'))


def register_routes(app):
    @app.post('/api/shared-notes')
    def shared_notes():
        data = request.get_json(silent=True)
        action = data.get('action') if isinstance(data, dict) else None
        if action not in ('feed', 'settings', 'audience', 'hide', 'report') or context.review_request():
            return context.error('요청을 확인해 주세요.')
        with context.db() as c:
            c.execute('BEGIN' if action in ('feed', 'settings') else 'BEGIN IMMEDIATE')
            me, teacher = context.learning_member_id(c), context.auth()
            if action == 'feed':
                after = data.get('after')
                if data.get('kind') not in tuple(FIELDS) or after is not None and not (
                        isinstance(after, list) and len(after) == 2 and all(isinstance(v, str) for v in after)
                        and re.fullmatch(r'\d{1,12}(\.\d{1,12})?', after[0]) and len(after[1]) <= 100):
                    return context.error('요청을 확인해 주세요.')
                return feed(c, me, teacher, data['kind'], after)
            if action == 'hide' and (me or teacher):
                result = hide(c, me, teacher, data)
            elif not me:
                return context.error('로그인 후 이용해 주세요.', 403)
            elif action == 'report':
                result = report(c, me, data)
            else:
                if action == 'audience':
                    if data.get('kind') not in tuple(FIELDS) or data.get('audience') not in SCOPES:
                        return context.error('공개 범위를 확인해 주세요.')
                    if data['audience'] in ('members', 'public') and private_account(c, me):
                        return context.error(PRIVATE_ACCOUNT, 409)
                    c.execute("""INSERT INTO shared_notes VALUES(?,?,?)
                        ON CONFLICT(owner,kind) DO UPDATE SET audience=excluded.audience""", (me, data['kind'], data['audience']))
                result = private_json(**audiences(c, me))
            if not isinstance(result, tuple):
                c.commit()
            return result
