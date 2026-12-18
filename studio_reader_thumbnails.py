"""Bounded process-local previews; document authorization is checked on every fetch."""
import json
from collections import OrderedDict
from threading import Lock


class ReaderThumbnailCache:
    def __init__(self, limit=128, ttl=900):
        self.limit = limit
        self.ttl = ttl
        self.entries = OrderedDict()
        self.lock = Lock()

    def get(self, key, stamp):
        with self.lock:
            entry = self.entries.pop(key, None)
            if entry is not None and entry[0] > stamp:
                self.entries[key] = entry
                return entry[1]
        return None

    def put(self, key, stamp, result):
        with self.lock:
            self.entries[key] = (stamp + self.ttl, result)
            while len(self.entries) > self.limit:
                self.entries.popitem(last=False)

    def preview(self, db, owner, ident, stamp):
        # Even a cache hit needs a current, unexpired document owned by the caller.
        with db() as c:
            row = c.execute(
                'SELECT filename,digest FROM reader_library WHERE owner=? AND id=? '
                'AND (expires IS NULL OR expires>?)', (owner, ident, stamp)).fetchone()
            if not row:
                raise LookupError('Document not found.')
            key = (owner, ident, row['digest'])
            cached = self.get(key, stamp)
            if cached is not None:
                return cached
            field = 'raw' if row['filename'].lower().endswith('.pdf') else 'pages'
            content = c.execute(
                'SELECT '+field+' FROM reader_library WHERE owner=? AND id=? AND digest=? '
                'AND (expires IS NULL OR expires>?)', (owner, ident, row['digest'], stamp)).fetchone()
            if not content:
                raise LookupError('Document not found.')
        result = first_page_preview(field, content)
        self.put(key, stamp, result)
        return result


def first_page_preview(field, content):
    if field == 'raw':
        from studio_pdf_layout import pdf_first_page_thumbnail
        return dict(image=pdf_first_page_thumbnail(content['raw']))
    pages = json.loads(content['pages'])
    return dict(text=pages[0]['text'][:700] if pages else '')
