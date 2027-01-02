"""Find a saved lesson file by reference, so opening it never sends the file back and forth."""
import json

from flask import request

import studio_request_context as context
from studio_attachment_files import load_file, more_files, post_attachment
from studio_http import private_json

# Reference field on a deferred attachment -> stored item kind.
KINDS = {'note_id': 'note', 'material_id': 'lesson_material', 'library_id': 'teacher_material_template',
         'scrap_id': 'scrap'}


def deferred_request():
    return request.headers.get('X-Studio-Attachments') == 'deferred'


def deferred_attachment(attachment, field, ident):
    """Keep the names and a reference. A file itself loads only when it is needed."""
    if not attachment:
        return attachment
    more = more_files(attachment)
    return {'name': attachment.get('name', ''), field: ident, **({'more': more} if more else {})}


def stored_attachment(c, reference, *, teacher, member_id=''):
    """Return the file under the same access rule as the page that lists it."""
    if not isinstance(reference, dict):
        raise ValueError('Invalid attachment.')
    # `file` names one of the further files. Without it, the first file is meant.
    reference = dict(reference)
    extra = reference.pop('file', '')
    if len(reference) != 1 or not isinstance(extra, str):
        raise ValueError('Invalid attachment.')
    field, ident = next(iter(reference.items()))
    if not isinstance(ident, str) or not 1 <= len(ident) <= 100:
        raise ValueError('Invalid attachment.')
    # Apply the community post's existing publication/member rules for Reader references, too.
    if field in ('daily_id', 'board_id'):
        return post_attachment(c, {field: ident, 'file': extra})
    if field not in KINDS:
        raise ValueError('Invalid attachment.')
    if field == 'library_id' and not teacher:
        raise LookupError('첨부 파일을 찾을 수 없습니다.')
    row = c.execute("""SELECT json_extract(payload,'$.attachment') attachment FROM studio_items
                       WHERE kind=? AND id=? AND (? OR owner=?)""",
                    (KINDS[field], ident, int(bool(teacher)), member_id)).fetchone()
    attachment = json.loads(row['attachment']) if row and row['attachment'] else None
    if not attachment or not attachment.get('data'):
        raise LookupError('첨부 파일을 찾을 수 없습니다.')
    return load_file(c, attachment, extra)


def register_routes(app):
    @app.get('/api/studio/attachment')
    @context.learning_resource
    def studio_saved_attachment(c, teacher, member):
        try:
            return private_json(attachment=stored_attachment(
                c, request.args.to_dict(), teacher=teacher, member_id=member['id'] if member else ''))
        except LookupError as exc:
            return context.error(str(exc), 404)
        except ValueError as exc:
            return context.error(str(exc))
