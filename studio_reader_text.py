"""Replace the body of a saved text document and carry its private marks along.

Only TXT documents hold nothing but text, so only they are edited in place. PDF and
DOCX originals stay immutable. Offsets are browser UTF-16 units, as in every mark.
"""
import hashlib
import json
from os.path import commonprefix

from studio_documents import teacher_reader_document

CONTEXT = 20
DISTINCT = 12


def utf16_units(text):
    """One character per UTF-16 unit, so string indexes are browser offsets."""
    raw = text.encode('utf-16-le')
    return ''.join(chr(raw[i] | raw[i + 1] << 8) for i in range(0, len(raw), 2))


def nearest(text, needle, at):
    found = [i for i in (text.find(needle, at), text.rfind(needle, 0, at + len(needle))) if i >= 0]
    return min(found, key=lambda i: abs(i - at)) if found else None


class TextMove:
    """Map offsets of the old text onto the new one around the part that changed."""

    def __init__(self, before, after):
        self.old, self.new = utf16_units(before), utf16_units(after)
        self.head = len(commonprefix((self.old, self.new)))
        limit = min(len(self.old), len(self.new)) - self.head
        tail = len(commonprefix((self.old[len(self.old) - limit:][::-1], self.new[len(self.new) - limit:][::-1])))
        self.tail = len(self.old) - tail
        self.shift = len(self.new) - len(self.old)

    def span(self, start, end):
        """The same words in the new text, or None when they were rewritten or removed."""
        if start >= self.tail:
            return start + self.shift, end + self.shift
        if end <= self.head:
            return start, end
        quote = self.old[start:end]
        before, after = self.old[max(0, start - CONTEXT):start], self.old[end:end + CONTEXT]
        for lead, trail in ((before, after), (before, ''), ('', after), ('', '')):
            # A short word alone could be any other occurrence of it.
            if len(lead + quote + trail) < DISTINCT:
                continue
            at = nearest(self.new, lead + quote + trail, max(0, start - len(lead)))
            if at is not None:
                return at + len(lead), at + len(lead) + len(quote)
        return None

    def point(self, offset):
        """A place always survives: at worst it moves to where the change begins."""
        if offset >= self.tail:
            return offset + self.shift
        if offset <= self.head:
            return offset
        moved = self.span(offset, min(len(self.old), offset + CONTEXT))
        if moved:
            return moved[0]
        split = 0 < self.head < len(self.new) and '\udc00' <= self.new[self.head] <= '\udfff'
        return self.head - split


def move_annotations(annotations, move):
    kept = []
    for item in annotations:
        span = move.span(item['start'], item['end'])
        if span:
            kept.append(dict(item, start=span[0], end=span[1]))
    return kept


def move_bookmarks(bookmarks, move):
    moved = {}
    for item in bookmarks:
        offset = move.point(item['offset'])
        rest = move.new[offset:].encode('utf-16-le', 'surrogatepass').decode('utf-16-le').strip()
        moved.setdefault(offset, dict(item, offset=offset, title=rest[:100] or f"페이지 {item['page']}"))
    return [moved[offset] for offset in sorted(moved)]


def edit_reader_text(c, key, x, stamp):
    """Called inside the library's write transaction. Returns `lost` without saving if marks would go."""
    row = c.execute('SELECT filename,pages,annotations,bookmarks,position_page,position_offset '
                    'FROM reader_library WHERE id=? AND owner=?', key).fetchone()
    if not row or not row['filename'].lower().endswith('.txt'):
        raise LookupError('수정할 수 있는 글을 찾을 수 없어요.')
    text, previous = x.get('text'), x.get('previous')
    if not isinstance(text, str) or not isinstance(previous, str) or not text.strip():
        raise ValueError('본문을 입력해 주세요.')
    raw = text.encode('utf-8')
    pages = teacher_reader_document(raw, '.txt')
    current = json.loads(row['pages'])[0]['text']
    if current == pages[0]['text']:
        return dict(ok=True)  # Also a retry whose first response was lost.
    if current != previous:
        raise ValueError('다른 곳에서 본문이 바뀌었어요. 수정한 내용을 복사해 두고 다시 열어 주세요.')
    digest = hashlib.sha256(raw).hexdigest()
    if c.execute('SELECT 1 FROM reader_library WHERE owner=? AND digest=? AND id<>?', (key[1], digest, key[0])).fetchone():
        raise ValueError('같은 본문의 문서가 이미 있어요.')
    move = TextMove(current, pages[0]['text'])
    annotations = json.loads(row['annotations'])
    kept = move_annotations(annotations, move)
    if len(kept) < len(annotations) and x.get('drop_marks') is not True:
        return dict(ok=False, lost=len(annotations) - len(kept))
    # The Reader opens long text in sections. Only the first one starts at a known offset.
    offset = row['position_offset']
    if row['position_page'] == 0:
        offset = min(6000, move.point(offset)) if offset else 0
    c.execute('UPDATE reader_library SET raw=?,digest=?,pages=?,annotations=?,bookmarks=?,position_offset=?,accessed=? '
              'WHERE id=? AND owner=?',
              (raw, digest, json.dumps(pages, ensure_ascii=False), json.dumps(kept, ensure_ascii=False),
               json.dumps(move_bookmarks(json.loads(row['bookmarks']), move), ensure_ascii=False), offset, stamp, *key))
    return dict(ok=True)
