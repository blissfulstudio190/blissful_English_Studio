"""Private reading annotation validation and mutations for the document library."""
import json
import secrets
from operator import itemgetter

# The palette keys are persisted, never CSS or user-supplied style expressions.
PALETTES = {
    'color': ('yellow', 'green', 'pink', 'blue'),
    'note_color': ('black', 'blue', 'green', 'red', 'purple'),
}
annotation_range = itemgetter('page', 'start', 'end')


def reader_color(payload, key):
    """Validate both palettes through one path; legacy notes default to black."""
    choices = PALETTES[key]
    color = payload.get(key, choices[0])
    if color not in choices:
        raise ValueError('Invalid annotation color.')
    return color


def reader_note(payload, default=None):
    """Share the same length and type limits for creating and editing a note."""
    note = payload.get('note', default)
    if not isinstance(note, str) or len(note) > 2000:
        raise ValueError('Note exceeds 2,000 characters.')
    return note.strip()


def reader_quote(pages, page, start, end):
    """Offsets are browser UTF-16 units, including surrogate pairs."""
    if any(type(v) is not int for v in (page, start, end)) or not 0 <= start < end <= start + 6000:
        raise ValueError('Invalid highlight range.')
    raw = pages.get(page, '').encode('utf-16-le')
    if end * 2 > len(raw):
        raise ValueError('Invalid highlight range.')
    quote = raw[start * 2:end * 2].decode('utf-16-le')
    if not quote.strip():
        raise ValueError('Select text to highlight.')
    return quote


def reader_annotation(pages, payload):
    """Validate the selection and retain the original document text unchanged."""
    page, start, end = map(payload.get, ('page', 'start', 'end'))
    return dict(id=secrets.token_hex(16), page=page, start=start, end=end,
                quote=reader_quote(pages, page, start, end), note=reader_note(payload, ''),
                **{key: reader_color(payload, key) for key in PALETTES})


def add_reader_annotation(annotations, new, recolor):
    """Recolor an existing exact range without losing its memo or duplicating it."""
    if recolor:
        selected = annotation_range(new)
        for annotation in annotations:
            if annotation_range(annotation) == selected:
                annotation['color'] = new['color']
                return
    if len(annotations) >= 200:
        raise ValueError('Document highlight limit reached (200).')
    annotations.append(new)


def add_reader_ranges(annotations, pages, payload):
    """Save a full multi-page drag as bounded page-local highlights, atomically."""
    ranges = payload.get('ranges')
    if not isinstance(ranges, list) or not 1 <= len(ranges) <= 200:
        raise ValueError('Invalid highlight ranges.')
    color = reader_color(payload, 'color')
    for span in ranges:
        if not isinstance(span, dict):
            raise ValueError('Invalid highlight range.')
        selection = dict(span, color=color, note='', note_color='black')
        add_reader_annotation(annotations, reader_annotation(pages, selection), True)


def change_reader_annotation(row, payload, action):
    """Return a new collection; the owner transaction persists it atomically."""
    annotations = json.loads(row['annotations'])
    if action in ('annotate', 'annotate_ranges'):
        # Parse the stored text only once, even for a multi-page drag.
        pages = {p['page']: p['text'] for p in json.loads(row['pages'])}
        if action == 'annotate_ranges':
            add_reader_ranges(annotations, pages, payload)
        else:
            add_reader_annotation(annotations, reader_annotation(pages, payload), 'note' not in payload)
        return annotations
    annotation = next((a for a in annotations if a['id'] == payload.get('annotation_id')), None)
    if annotation is None:
        raise LookupError('Highlight not found.')
    if action == 'delete_annotation':
        annotations.remove(annotation)
    else:
        annotation['note'] = reader_note(payload)
        if 'note_color' in payload:
            annotation['note_color'] = reader_color(payload, 'note_color')
    return annotations
