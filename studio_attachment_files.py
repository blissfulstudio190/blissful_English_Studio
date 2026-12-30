"""Several files on one attachment.

An attachment keeps its first file inline, as it always has: {name, data}. Further files
are {id, name} entries in `more`, and their bytes live in attachment_files. Every place that
reads or copies `attachment` therefore keeps working, and copies share the stored bytes.
Files are immutable. One that nothing refers to any more is removed a day later.
"""
import base64
import json
import re
import secrets
import time

from flask import request

from studio_http import private_json
from studio_items import StudioActionError, studio_attachment
import studio_request_context as context

MAX_FILES = 10
CURRENT = 'current'
UNUSED_SECONDS = 24 * 3600
_next_cleanup = 0


def init_attachment_files(c):
    c.execute("""CREATE TABLE IF NOT EXISTS attachment_files(
        id TEXT PRIMARY KEY, name TEXT NOT NULL, data BLOB NOT NULL, created REAL NOT NULL)""")


def store_file(c, name, raw):
    ident = secrets.token_hex(16)
    c.execute('INSERT INTO attachment_files VALUES(?,?,?,?)', (ident, name, raw, time.time()))
    return ident


def more_files(attachment):
    return [dict(id=f['id'], name=f['name']) for f in (attachment or {}).get('more') or []]


def stored_file(c, ident):
    row = c.execute('SELECT name,data FROM attachment_files WHERE id=?', (ident,)).fetchone()
    if not row:
        raise StudioActionError('첨부 파일을 찾을 수 없어요. 파일을 다시 선택해 주세요.', 400)
    return row


def load_file(c, attachment, ident=''):
    """One file as {name, data}. The caller has already checked access to the attachment."""
    if not ident:
        return attachment
    if not any(f['id'] == ident for f in more_files(attachment)):
        raise LookupError('첨부 파일을 찾을 수 없습니다.')
    row = stored_file(c, ident)
    return dict(name=row['name'], data=base64.b64encode(row['data']).decode('ascii'))


def file_choice(x):
    """The whole ordered list the editor shows, or None when the request does not change it."""
    chosen = x.get('attachment_files')
    if chosen is None:
        return None
    if (not isinstance(chosen, list)
            or any(not isinstance(i, str) or not (i == CURRENT or re.fullmatch('[0-9a-f]{32}', i)) for i in chosen)):
        raise StudioActionError('첨부 파일을 확인해 주세요.', 400)
    chosen = list(dict.fromkeys(chosen))
    if len(chosen) > MAX_FILES:
        raise StudioActionError(f'파일은 {MAX_FILES}개까지 첨부할 수 있어요.', 400)
    # The inline file stays first, so reading positions and annotations keep their file.
    return sorted(chosen, key=lambda i: i != CURRENT)


def chosen_attachment(c, x, prior=None):
    """Apply an editor's file list. Requests from earlier pages replace only the first file."""
    chosen = file_choice(x)
    if chosen is None:
        if x.get('remove_attachment'):
            prior = None
        single = studio_attachment(x)
        if single and more_files(prior):
            single['more'] = more_files(prior)
        return single or prior
    if not chosen:
        return None
    if chosen[0] == CURRENT:
        if not (prior or {}).get('data'):
            raise StudioActionError('첨부 파일을 확인해 주세요.', 400)
        first = dict(name=prior['name'], data=prior['data'])
    else:
        row = stored_file(c, chosen[0])
        first = dict(name=row['name'], data=base64.b64encode(row['data']).decode('ascii'))
    more = [dict(id=i, name=stored_file(c, i)['name']) for i in chosen[1:]]
    return dict(first, more=more) if more else first


def combined_attachment(c, base, added):
    """Add another item's files after the ones already here, skipping identical files."""
    if not base or not added:
        return base or added
    files = more_files(base)

    def raw(attachment, ident=''):
        return base64.b64decode(load_file(c, attachment, ident)['data'])

    kept = [(base['name'], raw(base))] + [(f['name'], raw(base, f['id'])) for f in files]
    for entry in [dict(id='', name=added['name']), *more_files(added)]:
        data = raw(added, entry['id'])
        if (entry['name'], data) in kept:
            continue
        kept.append((entry['name'], data))
        files.append(dict(id=entry['id'] or store_file(c, entry['name'], data), name=entry['name']))
    if len(files) >= MAX_FILES:
        raise StudioActionError(f'파일은 {MAX_FILES}개까지 첨부할 수 있어요.', 400)
    return dict(name=base['name'], data=base['data'], **({'more': files} if files else {}))


def remove_unused(c, stamp):
    """Files outlive an unsaved editor by a day, then go unless a saved item refers to them."""
    c.execute("""DELETE FROM attachment_files WHERE created<? AND id NOT IN (
        SELECT json_extract(f.value,'$.id') FROM studio_items i,
            json_each(CASE WHEN json_valid(i.payload) THEN i.payload ELSE '{}' END,'$.attachment.more') f
            WHERE json_extract(f.value,'$.id') IS NOT NULL
        UNION SELECT json_extract(f.value,'$.id') FROM studio_items i,
            json_each(CASE WHEN json_valid(i.payload) THEN i.payload ELSE '{}' END,'$.slides') f
            WHERE i.kind='daily_marketing' AND json_extract(f.value,'$.id') IS NOT NULL
        UNION SELECT json_extract(f.value,'$.id') FROM studio_items i,
            json_each(CASE WHEN json_valid(i.payload) THEN i.payload ELSE '{}' END,'$.slides') f
            WHERE i.kind='scrap' AND json_extract(f.value,'$.id') IS NOT NULL
        UNION SELECT json_extract(i.payload,'$.slide.id') FROM studio_items i
            WHERE i.kind='scrap' AND json_valid(i.payload) AND json_extract(i.payload,'$.slide.id') IS NOT NULL
        UNION SELECT json_extract(f.value,'$.id') FROM board_posts p,
            json_each(CASE WHEN json_valid(p.attachment) THEN p.attachment ELSE '{}' END,'$.more') f
            WHERE json_extract(f.value,'$.id') IS NOT NULL
        UNION SELECT json_extract(f.value,'$.id') FROM accounting_entries e,
            json_each(CASE WHEN json_valid(e.receipt_more) THEN e.receipt_more ELSE '[]' END) f
            WHERE json_extract(f.value,'$.id') IS NOT NULL)""", (stamp - UNUSED_SECONDS,))


def post_attachment(c, args):
    """A community file, under the same visibility rule as the post itself."""
    teacher = context.auth()
    account = context.student(c)
    member = bool(teacher or (account and not account['guest_trial']))
    if args.get('board_id'):
        row = c.execute('SELECT visibility,attachment FROM board_posts WHERE id=?', (args['board_id'],)).fetchone()
        allowed = row and (teacher or row['visibility'] == 'public' or member and row['visibility'] == 'members')
        attachment = json.loads(row['attachment']) if allowed and row['attachment'] else None
    else:
        row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing'
            AND owner='public_marketing'""", (args.get('daily_id', ''),)).fetchone()
        post = json.loads(row['payload']) if row else {}
        attachment = post.get('attachment') if teacher or post.get('published') is True else None
    if not attachment:
        raise LookupError('첨부 파일을 찾을 수 없습니다.')
    return load_file(c, attachment, args.get('file', ''))


def register_routes(app):
    @app.post('/api/admin/attachment-file')
    @context.teacher_required('Admin access required.')
    def attachment_file_upload():
        """Store one picked file. Saving the form then refers to it by id."""
        global _next_cleanup
        if context.in_review_scope():
            return context.error('Unavailable in review mode.', 403)
        try:
            attachment = studio_attachment(dict(attachment=context.body()))
            if not attachment:
                raise ValueError('Choose a file.')
            raw = base64.b64decode(attachment['data'])
            if not raw:
                raise ValueError('빈 파일은 첨부할 수 없어요.')
        except (ValueError, TypeError) as exc:
            return context.error(str(exc))
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            ident = store_file(c, attachment['name'], raw)
            if time.monotonic() >= _next_cleanup:
                remove_unused(c, time.time())
                _next_cleanup = time.monotonic() + UNUSED_SECONDS
            c.commit()
        return private_json(id=ident, name=attachment['name'])

    @app.get('/api/post-attachment')
    def community_attachment():
        try:
            with context.db() as c:
                return private_json(attachment=post_attachment(c, request.args))
        except LookupError as exc:
            return context.error(str(exc), 404)
        except ValueError as exc:
            return context.error(str(exc))
