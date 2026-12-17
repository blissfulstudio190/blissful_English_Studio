"""Private reading annotation validation and mutations for the document library."""
import json
import secrets


def reader_annotation(row, payload):
    """Validate an annotation against the stored physical page and UTF-16 offsets."""
    page, start, end = (payload.get(k) for k in ('page', 'start', 'end'))
    note = payload.get('note', '')
    if any(type(v) is not int for v in (page, start, end)) or not 0 <= start < end <= start + 6000:
        raise ValueError('Invalid highlight range.')
    if not isinstance(note, str) or len(note) > 2000:
        raise ValueError('Note exceeds 2,000 characters.')
    source = next((p['text'] for p in json.loads(row['pages']) if p['page'] == page), '')
    raw = source.encode('utf-16-le')
    if end * 2 > len(raw):
        raise ValueError('Invalid highlight range.')
    quote = raw[start * 2:end * 2].decode('utf-16-le')
    if not quote.strip():
        raise ValueError('Select text to highlight.')
    return dict(id=secrets.token_hex(16), page=page, start=start, end=end, quote=quote, note=note.strip())


def change_reader_annotation(row, payload, action):
    """Return a new collection; caller serializes and persists in the owner transaction."""
    annotations = json.loads(row['annotations'])
    if action == 'annotate':
        if len(annotations) >= 200:
            raise ValueError('Document highlight limit reached (200).')
        annotations.append(reader_annotation(row, payload))
        return annotations
    annotation = next((a for a in annotations if a['id'] == payload.get('annotation_id')), None)
    if annotation is None:
        raise LookupError('Highlight not found.')
    if action == 'delete_annotation':
        annotations.remove(annotation)
    else:
        note = payload.get('note')
        if not isinstance(note, str) or len(note) > 2000:
            raise ValueError('Note exceeds 2,000 characters.')
        annotation['note'] = note.strip()
    return annotations
