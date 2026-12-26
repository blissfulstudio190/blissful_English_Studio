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

    def layout(self, db, owner, ident, page, stamp):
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
            stored = c.execute('SELECT raw' + access, (owner, ident, stamp)).fetchone()
            if not stored:
                raise LookupError('Document not found.')
        if key is None:
            return dict(blocks=preview_blocks(stored['raw']))
        result = pdf_page_layout(stored['raw'], page, ocr=ocr)
        if result['source'] != 'ocr_unavailable':  # Busy or failed recognition may work next time.
            self.put(key, result)
        return result
