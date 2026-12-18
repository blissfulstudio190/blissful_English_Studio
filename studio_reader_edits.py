"""Atomic, owner-scoped annotation edits with bounded retry receipts and undo deltas."""
import hashlib
import json
import re

from studio_pdf_notes import change_page_note, page_note_payload
from studio_reader_annotations import change_reader_annotation, reader_annotation

ANNOTATION_ACTIONS = ('annotate', 'annotate_ranges', 'edit_annotation', 'delete_annotation')
NOTE_ACTIONS = ('page_note', 'delete_page_note')
EDIT_ACTIONS = (*ANNOTATION_ACTIONS, *NOTE_ACTIONS, 'restore_edit')
ID = re.compile(r'[0-9a-f]{32}\Z')
MAX_RECEIPTS = 12
MAX_RECEIPT_BYTES = 750_000


def compact(item):
    # Quotes are derived from the source, never trusted on restore.
    if item is None:
        return None
    value = {k: v for k, v in item.items() if k != 'quote'}
    if 'start' in value:
        value.setdefault('note', '')
        value.setdefault('note_color', 'black')
        value.setdefault('color', 'yellow')
    return value


def edit_delta(before, after):
    old = {item['id']: compact(item) for item in before}
    new = {item['id']: compact(item) for item in after}
    return [{'before': old.get(key), 'after': new.get(key)}
            for key in dict.fromkeys([*old, *new]) if old.get(key) != new.get(key)]


def restore_item(pages, item, group):
    if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not ID.fullmatch(item['id']):
        raise ValueError('Invalid edit identifier.')
    if group == 'annotations':
        value = reader_annotation(pages, item)
    else:
        page = item.get('page')
        if type(page) is not int or page not in pages:
            raise ValueError('Page not found.')
        value = dict(page=page, **page_note_payload(item))
    return dict(value, id=item['id'])


def restore_edit(row, current, payload, group):
    changes = payload.get('changes')
    if not isinstance(changes, list) or not 1 <= len(changes) <= 200:
        raise ValueError('Invalid edit history.')
    pages = {p['page']: p['text'] for p in json.loads(row['pages'])}
    items = {item['id']: item for item in current}
    touched = set()
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'before', 'after'}:
            raise ValueError('Invalid edit history.')
        before, after = change['before'], change['after']
        if before is None and after is None:
            raise ValueError('Empty edit.')
        candidate = restore_item(pages, before if before is not None else after, group)
        key = candidate['id']
        if key in touched or compact(items.get(key)) != before:
            raise ValueError('Edits changed in another session. Reopen the document before undoing.')
        touched.add(key)
        if after is None:
            items.pop(key)
        else:
            restored = restore_item(pages, after, group)
            if restored['id'] != key:
                raise ValueError('Invalid edit identifier.')
            items[key] = restored
    if len(items) > 200:
        raise ValueError('Annotation limit reached (200).')
    return list(items.values())


def edit_group(action, payload):
    if action == 'restore_edit':
        group = payload.get('group')
        if group not in ('annotations', 'page_notes'):
            raise ValueError('Invalid edit group.')
        return group
    return 'annotations' if action in ANNOTATION_ACTIONS else 'page_notes'


def apply_reader_edit(c, key, payload):
    """Existing actions remain compatible; tokenized clients receive exact undo deltas."""
    action = payload['action']
    group = edit_group(action, payload)
    row = c.execute('SELECT filename,pages,' + group + ',edit_receipts FROM reader_library WHERE id=? AND owner=?', key).fetchone()
    if not row or group == 'page_notes' and not row['filename'].lower().endswith('.pdf'):
        raise LookupError('Document not found.')
    before = json.loads(row[group])
    token = payload.get('mutation_id')
    receipts = json.loads(row['edit_receipts']) if token is not None else []
    if token is not None:
        if not isinstance(token, str) or not ID.fullmatch(token):
            raise ValueError('Invalid edit token.')
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        existing = next((r for r in receipts if r['id'] == token), None)
        if existing:
            if existing['digest'] != digest:
                raise ValueError('Edit token already used.')
            return {group: before, 'changes': existing['changes'], 'group': group}
    if action == 'restore_edit':
        after = restore_edit(row, before, payload, group)
    elif group == 'annotations':
        after = change_reader_annotation(row, payload, action)
    else:
        after = change_page_note(row, payload, action)
    result = {group: after}
    if token is not None:
        changes = edit_delta(before, after)
        receipts.append(dict(id=token, digest=digest, changes=changes))
        receipts = receipts[-MAX_RECEIPTS:]
        while len(receipts) > 1 and len(json.dumps(receipts, ensure_ascii=True)) > MAX_RECEIPT_BYTES:
            receipts.pop(0)
        c.execute('UPDATE reader_library SET edit_receipts=? WHERE id=? AND owner=?',
                  (json.dumps(receipts, ensure_ascii=False), *key))
        result.update(changes=changes, group=group)
    c.execute('UPDATE reader_library SET ' + group + '=? WHERE id=? AND owner=?',
              (json.dumps(after, ensure_ascii=False), *key))
    return result
