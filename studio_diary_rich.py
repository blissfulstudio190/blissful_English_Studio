"""Allowlisted journal decorations and explicit rich-publication consent."""

import re
from html import escape
from studio_markup import RichCleaner, valid_image
from studio_diary_photos import OWN_PHOTO_SRC

JOURNAL_STICKERS = frozenset((
    'wc-poppy', 'wc-lavender', 'wc-eucalyptus', 'wc-fern', 'wc-moon', 'wc-wash',
    'ticket', 'receipt', 'newsprint', 'doily', 'tag', 'postage',
    'tape-floral', 'tape-kraft', 'tape-grid', 'tape-sage', 'tape-lavender', 'tape-peach',
    'memo-yellow', 'memo-grid', 'memo-check', 'tracing', 'torn', 'label',
    'dymo', 'word-thanks', 'word-goodday', 'word-grateful', 'word-hope', 'word-rest',
    'date', 'postmark', 'wax', 'check', 'doodle', 'star',
    'clip', 'binder', 'corner', 'pin', 'ribbon', 'bookmark',
    'book', 'pencil', 'camera', 'headphones', 'gift', 'letter',
    'leaf', 'tulip', 'daisy', 'sun', 'cloud', 'umbrella',
    'coffee', 'cake', 'toast', 'strawberry', 'icecream', 'cookie',
    'dumbbell', 'sneaker', 'yogamat', 'sportbottle', 'stopwatch', 'medal',
    'sport-freestyle', 'sport-backstroke', 'sport-breaststroke', 'sport-swim-face', 'sport-goggles', 'sport-pullbuoy', 'sport-kickboard', 'sport-fins', 'sport-runner', 'sport-stretch', 'sport-shoes', 'sport-cyclist', 'sport-yoga', 'sport-lift', 'sport-hiker', 'sport-tennis',
    'soccer', 'basketball', 'tennis', 'baseball', 'shuttlecock', 'bowling',
    'goggles', 'swimcap', 'swimring', 'kickboard', 'swimmer', 'towel',
    'shell', 'starfish', 'fish', 'whale', 'palm', 'surf',
    'suitcase', 'plane', 'mappin', 'bicycle', 'tent', 'train',
    'balloon', 'partyhat', 'trophy', 'crown', 'firework', 'candle',
    'bear', 'rabbit', 'cat', 'flower', 'tea', 'heart',
    'bounce', 'wave', 'love', 'sparkle', 'dance', 'sleep'))
# Tapes stretch along one axis. Memos hold a short text of their own.
TAPES = frozenset(('tape-floral', 'tape-kraft', 'tape-grid', 'tape-sage', 'tape-lavender', 'tape-peach'))
MEMOS = frozenset(('memo-yellow', 'memo-grid', 'memo-check', 'tracing', 'torn', 'label',
                   'ticket', 'receipt', 'tag', 'dymo', 'date'))
MAX_MEMO_TEXT = 60
MAX_TAPE_RATIO = 25_000
PHOTO_LAYOUTS = frozenset(('left', 'right', 'wide'))
PHOTO_FRAMES = frozenset(('polaroid', 'tape', 'rounded'))
# Keep each feed page bounded even when all entries have inline photos.
MAX_RICH_SIZE = 480_000
MAX_INLINE_PHOTOS = 3
# Photos in one place, turned sideways. The number is their shared width per mille of the height.
MIN_SET_RATIO, MAX_SET_RATIO = 200, 5000
MAX_STICKERS = 30
MIN_STICKER_PX, MAX_STICKER_PX = 44, 120


def sticker_layout(attrs):
    """Free placement includes its own size. A wrapped sticker keeps a share of the page."""
    sticker = attrs['data-journal-sticker']
    placement = decoration_placement(attrs.get('data-journal-placement'), tape=sticker in TAPES)
    size = attrs.get('data-journal-size') or ''
    if placement:
        # Markers without a value: pulled past 120px, or part of a one-tap decoration set.
        for marker in ('data-journal-big', 'data-journal-set'):
            if marker in attrs:
                placement += f' {marker}=""'
    if placement:
        if 'data-journal-header' in attrs:
            placement += ' data-journal-header=""'
        if attrs.get('data-journal-mode') in ('auto', 'overlay'):
            placement += f' data-journal-mode="{attrs["data-journal-mode"]}"'
        return placement
    flow = re.fullmatch(r'(left|center|right),([0-9]{2,3}),([0-9]{1,3}),([0-9]{1,4})', attrs.get('data-journal-flow') or '')
    if flow:
        side, size, angle, x = flow.groups()
        if 50 <= int(size) <= 900 and int(angle) < 360 and int(x) <= 1000:
            return f' data-journal-flow="{side},{int(size)},{int(angle)},{int(x)}"'
    if 'data-journal-wrap' in attrs and sticker not in TAPES:
        # Beside the writing: empty is the starting size, a number the writer's own per-mille width.
        wrap = attrs['data-journal-wrap'] or ''
        chosen = re.fullmatch(r'[0-9]{2,3}', wrap) and 50 <= int(wrap) <= 900
        return f' data-journal-wrap="{int(wrap) if chosen else ""}"'
    if not re.fullmatch(r'[0-9]{2,3}', size):
        return ''
    if MIN_STICKER_PX <= int(size) <= MAX_STICKER_PX:
        return f' data-journal-size="{int(size)}"'
    return ''


def memo_text(attrs):
    """Plain text drawn on a memo by CSS. It is never part of the entry's own text."""
    if attrs['data-journal-sticker'] not in MEMOS or 'data-journal-note' not in attrs:
        return ''
    text = re.sub(r'[\x00-\x09\x0b-\x1f\x7f]', '', attrs['data-journal-note'] or '')[:MAX_MEMO_TEXT]
    return f' data-journal-note="{escape(text, quote=True)}"'


def decoration_placement(value, photo=False, tape=False):
    """Strict numerical geometry only; never accept client CSS."""
    if not re.fullmatch(r'[0-9]{1,4},[0-9]{1,4},[0-9]{1,4},[0-9]{1,3}(?:,[0-9]{1,5},[0-9]{1,2})?', value or ''):
        return ''
    numbers = list(map(int, value.split(',')))
    x, y, size, angle = numbers[:4]
    if x > 1000 or y > 1000 or angle >= 360:
        return ''
    if len(numbers) == 4:
        if photo or not MIN_STICKER_PX <= size <= MAX_STICKER_PX:
            return ''
    else:
        ratio, layer = numbers[4:]
        if not (50 <= size <= 900 and 1 <= layer <= 33):
            return ''
        if not (200 <= ratio <= 5000 if photo else 1000 <= ratio <= MAX_TAPE_RATIO if tape else ratio == 1000):
            return ''
    geometry = ','.join(map(str, numbers))
    return f' data-journal-placement="{geometry}"'


class DiaryRichCleaner(RichCleaner):
    def __init__(self, budget, photos):
        super().__init__()
        self.budget = budget
        self.photos = photos

    def photo_source(self, src):
        """A picture inside the entry, or a stored one that the caller found to be this writer's."""
        stored = OWN_PHOTO_SRC.fullmatch(src)
        if stored:
            size = self.photos.get(stored[1])
            return size and f'src="{src}" width="{size[0]}" height="{size[1]}"'
        return len(src) <= 145_000 and valid_image(src) and f'src="{escape(src, quote=True)}"'

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'img':
            src, layout = attrs.get('src') or '', attrs.get('data-journal-photo')
            if layout not in PHOTO_LAYOUTS or self.budget['photos'] >= MAX_INLINE_PHOTOS:
                return
            source = self.photo_source(src)
            if not source:
                return
            self.budget['photos'] += 1
            frame = attrs.get('data-journal-frame')
            frame = f' data-journal-frame="{frame}"' if frame in PHOTO_FRAMES else ''
            self.out.append(f'<img {source} alt="일기 사진" data-journal-photo="{layout}"{frame}{decoration_placement(attrs.get("data-journal-placement"), photo=True)}>')
            return
        if tag == 'span' and 'data-journal-photos' in attrs:
            ratio = attrs['data-journal-photos'] or ''
            ratio = int(ratio) if re.fullmatch(r'[0-9]{3,4}', ratio) else 1000
            ratio = max(MIN_SET_RATIO, min(MAX_SET_RATIO, ratio))
            self.out.append(f'<span data-journal-photos="{ratio}" contenteditable="false">')
            self.stack.append('span')
            return
        if tag == 'span' and 'data-journal-sticker' in attrs:
            sticker = attrs['data-journal-sticker']
            if sticker in JOURNAL_STICKERS and self.budget['stickers'] < MAX_STICKERS:
                self.budget['stickers'] += 1
                self.out.append(f'<span data-journal-sticker="{sticker}"{sticker_layout(attrs)}{memo_text(attrs)} contenteditable="false">')
                self.stack.append('span')
                return
            # Invalid or over-budget decoration: retain only ordinary safe text.
            return super().handle_starttag(tag, list(attrs.items()))
        super().handle_starttag(tag, list(attrs.items()))

def clean_diary_rich(value, photos=None):
    """`photos` are the stored photos this writer may show: {id: (width, height)}."""
    if not isinstance(value,list) or len(value)!=2 or any(not isinstance(v,str) for v in value) or sum(map(len,value))>MAX_RICH_SIZE:
        raise ValueError('일기 서식이 너무 길거나 올바르지 않아요.')
    cleaned=[]
    budget={'photos': 0, 'stickers': 0}
    for v in value:
        parser=DiaryRichCleaner(budget, photos or {})
        parser.feed(v)
        cleaned.append(parser.result())
    return cleaned

def ensure_rich_publication_schema(c):
    """Keep a separate opt-in marker; deleting a share or entry revokes it."""
    c.execute("""CREATE TABLE IF NOT EXISTS diary_rich_publications (
        owner TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_rich_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_rich_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_rich_publication_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_rich_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")


def valid_rich_publication(value, is_shared, manual_review):
    return type(value) is bool and (not value or (is_shared and manual_review is True))


def set_rich_publication(c, owner, day, enabled):
    c.execute('DELETE FROM diary_rich_publications WHERE owner=? AND day=?', (owner,day))
    if enabled:
        c.execute('INSERT INTO diary_rich_publications VALUES(?,?)', (owner,day))
