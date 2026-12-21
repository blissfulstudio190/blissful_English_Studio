"""Atomic, owner-scoped annotation edits with bounded retry receipts and undo deltas."""
import json

from studio_pdf_notes import change_page_note, page_note_payload
from studio_reader_annotations import change_reader_annotation, reader_annotation
from studio_reader_receipts import ID, EditReceipt

ANNOTATION_ACTIONS = ('annotate', 'annotate_ranges', 'edit_annotation', 'delete_annotation')
NOTE_ACTIONS = ('page_note', 'delete_page_note')
EDIT_ACTIONS = (*ANNOTATION_ACTIONS, *NOTE_ACTIONS, 'restore_edit')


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


def apply_restored_delta(pages, items, group, change, touched, stamp):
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
        return
    restored = restore_item(pages, after, group)
    if restored['id'] != key:
        raise ValueError('Invalid edit identifier.')
    if group == 'page_notes':
        # Restore a deleted note with its original time, but never change or
        # backfill the timestamp of an existing note through a history edit.
        created = after.get('created')
        if before is not None and created != before.get('created'):
            raise ValueError('Note creation time cannot change.')
        if 'created' in after:
            if type(created) is not int or not 0 < created <= stamp:
                raise ValueError('Invalid note creation time.')
            restored['created'] = created
    items[key] = restored


def restore_edit(row, current, payload, group, stamp):
    changes = payload.get('changes')
    if not isinstance(changes, list) or not 1 <= len(changes) <= 200:
        raise ValueError('Invalid edit history.')
    pages = {p['page']: p['text'] for p in json.loads(row['pages'])}
    items = {item['id']: item for item in current}
    touched = set()
    for change in changes:
        apply_restored_delta(pages, items, group, change, touched, stamp)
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


def apply_reader_edit(c, key, payload, stamp):
    """Existing actions remain compatible; tokenized clients receive exact undo deltas."""
    action = payload['action']
    group = edit_group(action, payload)
    row = c.execute('SELECT filename,pages,' + group + ',edit_receipts FROM reader_library WHERE id=? AND owner=?', key).fetchone()
    if not row or group == 'page_notes' and not row['filename'].lower().endswith('.pdf'):
        raise LookupError('Document not found.')
    before = json.loads(row[group])
    receipt = EditReceipt(row['edit_receipts'], payload)
    existing = receipt.existing_changes()
    if existing is not None:
        return {group: before, 'changes': existing, 'group': group}
    if action == 'restore_edit':
        after = restore_edit(row, before, payload, group, stamp)
    elif group == 'annotations':
        after = change_reader_annotation(row, payload, action)
    else:
        after = change_page_note(row, payload, action, stamp=stamp)
    result = {group: after}
    if receipt.active:
        changes = edit_delta(before, after)
        c.execute('UPDATE reader_library SET edit_receipts=? WHERE id=? AND owner=?',
                  (receipt.remember(changes), *key))
        result.update(changes=changes, group=group)
    c.execute('UPDATE reader_library SET ' + group + '=? WHERE id=? AND owner=?',
              (json.dumps(after, ensure_ascii=False), *key))
    return result
