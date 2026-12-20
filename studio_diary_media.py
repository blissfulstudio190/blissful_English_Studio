"""Safe diary rich text and private presentation metadata."""

from studio_markup import RichCleaner, valid_image
from html import escape
from studio_diary_images import set_image, stored_image_position


JOURNAL_STICKERS = frozenset(('bear', 'rabbit', 'cat', 'flower', 'tea', 'heart',
                              'bounce', 'wave', 'love', 'sparkle', 'dance', 'sleep'))
PHOTO_LAYOUTS = frozenset(('left', 'right', 'wide'))
# Keep each feed page bounded even when all entries have inline photos.
MAX_RICH_SIZE = 480_000
MAX_INLINE_PHOTOS = 3
MAX_STICKERS = 30


class DiaryRichCleaner(RichCleaner):
    def __init__(self, budget):
        super().__init__()
        self.budget = budget

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'img':
            src, layout = attrs.get('src') or '', attrs.get('data-journal-photo')
            if (layout not in PHOTO_LAYOUTS or self.budget['photos'] >= MAX_INLINE_PHOTOS
                    or len(src) > 145_000 or not valid_image(src)):
                return
            self.budget['photos'] += 1
            self.out.append(f'<img src="{escape(src, quote=True)}" alt="일기 사진" data-journal-photo="{layout}">')
            return
        if tag == 'span' and 'data-journal-sticker' in attrs:
            sticker = attrs['data-journal-sticker']
            if sticker in JOURNAL_STICKERS and self.budget['stickers'] < MAX_STICKERS:
                self.budget['stickers'] += 1
                self.out.append(f'<span data-journal-sticker="{sticker}" contenteditable="false">')
                self.stack.append('span')
            return
        super().handle_starttag(tag, list(attrs.items()))

def clean_diary_rich(value):
    if not isinstance(value,list) or len(value)!=2 or any(not isinstance(v,str) for v in value) or sum(map(len,value))>MAX_RICH_SIZE:
        raise ValueError('일기 서식이 너무 길거나 올바르지 않아요.')
    cleaned=[]
    budget={'photos': 0, 'stickers': 0}
    for v in value:
        parser=DiaryRichCleaner(budget)
        parser.feed(v)
        cleaned.append(parser.result())
    return cleaned

def diary_rich(c,owner,day):
    row=c.execute('SELECT before_image,after_image FROM diary_rich_text WHERE owner=? AND day=?',(owner,day)).fetchone()
    return list(row) if row else None


def save_presentation(c, owner, day, picture, position, title, rich, changed):
    position_changed=position is not None and position!=stored_image_position(c,'student',owner,day)
    set_image(c,'student',owner,day,picture,position)
    if title:
        c.execute('INSERT INTO diary_titles(owner,day,title) VALUES(?,?,?) ON CONFLICT(owner,day) DO UPDATE SET title=excluded.title',(owner,day,title))
    else:
        c.execute('DELETE FROM diary_titles WHERE owner=? AND day=?',(owner,day))
    rich_changed = rich is not None and rich != diary_rich(c, owner, day)
    if rich is not None:
        c.execute("""INSERT INTO diary_rich_text VALUES(?,?,?,?)
            ON CONFLICT(owner,day) DO UPDATE SET before_image=excluded.before_image,after_image=excluded.after_image""",(owner,day,*rich))
    elif changed:
        c.execute('DELETE FROM diary_rich_text WHERE owner=? AND day=?',(owner,day))
    return picture is not None or position_changed or rich_changed
