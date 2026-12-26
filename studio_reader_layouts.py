"""Keep recently drawn document pages in memory. Access is checked on every request."""
import json
from collections import OrderedDict
from threading import Lock

from studio_docx import preview_blocks
from studio_pdf_layout import pdf_page_layout

LAYOUT_CACHE_BYTES = 12 * 1024 * 1024


class ReaderLayoutCache:
    """Bounded by size: one drawn page is about 1 MB on a small instance."""
    def __init__(self, limit=LAYOUT_CACHE_BYTES):
        self.limit, self.size = limit, 0
        self.entries = OrderedDict()
        self.lock = Lock()

    def get(self, key):
        with self.lock:
            entry = self.entries.get(key)
            if entry is None:
                return None
            self.entries.move_to_end(key)
            return entry[1]

    def put(self, key, layout):
        # The image dominates. A word box is roughly 400 bytes as a Python dict.
        size = len(layout['image']) + 400 * len(layout['words'])
        if size > self.limit:
            return
        with self.lock:
            old = self.entries.pop(key, None)
            self.size += size - (old[0] if old else 0)
            self.entries[key] = (size, layout)
            while self.size > self.limit:
                self.size -= self.entries.popitem(last=False)[1][0]

    def layout(self, db, owner, ident, page, stamp, *, quick=False):
        """Draw one page. With `quick`, return None rather than wait for text recognition."""
        access = ' FROM reader_library WHERE owner=? AND id=? AND (expires IS NULL OR expires>?)'
        with db() as c:
            row = c.execute('SELECT filename,digest,pages' + access, (owner, ident, stamp)).fetchone()
            if not row:
                raise LookupError('Document not found.')
            name = row['filename'].lower()
            if not name.endswith(('.pdf', '.docx')):
                raise LookupError('Original layout not available.')
            key = None
            if name.endswith('.pdf'):
                source = next((p for p in json.loads(row['pages']) if p['page'] == page), None)
                if not source:
                    raise LookupError('Page not found.')
                ocr = source.get('source') not in ('scan', 'embedded')
                # The digest identifies the exact file, so classmates share one drawing.
                key = (row['digest'], page, ocr)
                cached = self.get(key)
                if cached is not None:
                    return cached
                if ocr and quick:
                    return None
            stored = c.execute('SELECT raw' + access, (owner, ident, stamp)).fetchone()
            if not stored:
                raise LookupError('Document not found.')
        if key is None:
            return dict(blocks=preview_blocks(stored['raw']))
        result = pdf_page_layout(stored['raw'], page, ocr=ocr)
        if result['source'] != 'ocr_unavailable':  # Busy or failed recognition may work next time.
            self.put(key, result)
        return result


layouts = ReaderLayoutCache()


def opening_layout(db, owner, saved, wanted, stamp):
    """The page a document opens on, sent with it to save one more trip. Optional: the page can always be asked for."""
    pages, ident = saved.get('pages') or [], saved.get('id')
    if not ident or type(wanted) is not int or wanted < 0:
        return None
    index = saved.get('position_page') or 0
    # The Reader splits pages over 6,000 characters, so its saved index then no longer counts pages.
    if not wanted and index and any(len(page['text']) > 6000 for page in pages):
        return None
    if not wanted and index >= len(pages):
        return None
    try:
        return layouts.layout(db, owner, ident, wanted or pages[index]['page'], stamp, quick=True)
    except (LookupError, RuntimeError, ValueError, TypeError):
        return None
