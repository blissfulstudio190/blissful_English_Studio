"""Make the journal's paper goods: tickets, tags, torn newsprint, washi tapes and clips.

Original, deterministic artwork with printed grain and a soft contact shadow.
Usage: python3 scripts/paint-journal-paper-goods.py [output folder]
"""
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

S = 640                                    # drawn at twice the saved size
SERIF = '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf'
SERIF_BOLD = '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'
INK = (74, 62, 54)
WORDS = ('the morning light came slowly over the quiet street and the baker opened the door with a small bell '
         'a letter waited on the table beside the window and someone was humming an old tune in the garden ').split()


def font(path, size):
    return ImageFont.truetype(path, size)


def noise(rng, h, w, size):
    small = rng.normal(size=(int(h / size) + 4, int(w / size) + 4)).astype(np.float32)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def textured(size, color, rng, fiber=5., stain=5.):
    w, h = size
    base = np.ones((h, w, 3), np.float32) * color
    base += (noise(rng, h, w, 1.5) * fiber * .5 + noise(rng, h, w, 5) * fiber * .35 + noise(rng, h, w, 90) * stain)[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')


def torn(box, rng, rough=7, sides='lrtb', step=9):
    """A rectangle whose named sides are torn by hand."""
    x0, y0, x1, y1 = box
    def side(a, b, name, normal):
        n = max(2, int(math.dist(a, b) / step))
        jitter = np.cumsum(rng.normal(0, rough * .45, n + 1))
        jitter -= np.linspace(jitter[0], jitter[-1], n + 1)
        jitter = np.clip(jitter, -rough * 1.6, rough * 1.6) + rng.uniform(-1.5, 1.5, n + 1) if name in sides else np.zeros(n + 1)
        return [(a[0] + (b[0] - a[0]) * i / n + normal[0] * jitter[i], a[1] + (b[1] - a[1]) * i / n + normal[1] * jitter[i]) for i in range(n)]
    return (side((x0, y0), (x1, y0), 't', (0, 1)) + side((x1, y0), (x1, y1), 'r', (1, 0)) +
            side((x1, y1), (x0, y1), 'b', (0, 1)) + side((x0, y1), (x0, y0), 'l', (1, 0)))


def cut(points, holes=(), size=(S, S)):
    big = Image.new('L', (size[0] * 2, size[1] * 2))
    d = ImageDraw.Draw(big)
    d.polygon([(x * 2, y * 2) for x, y in points], fill=255)
    for x, y, r in holes:
        d.ellipse([(x - r) * 2, (y - r) * 2, (x + r) * 2, (y + r) * 2], fill=0)
    return big.resize(size, Image.LANCZOS)


def lay(paper, mask, alpha=1., shadow=70, rim=None):
    """Cut the paper out, add a thin lit edge and rest it on the page."""
    out = Image.new('RGBA', mask.size)
    soft = mask.filter(ImageFilter.GaussianBlur(7)).point(lambda v: v * shadow // 255)
    dark = Image.new('RGBA', mask.size, (70, 55, 45, 0))
    dark.putalpha(ImageChops.offset(soft, 2, 6))
    out.alpha_composite(dark)
    if rim:                                # the pale core that shows along a tear
        edge = Image.new('RGBA', mask.size, rim + (255,))
        edge.putalpha(mask)
        out.alpha_composite(edge)
        mask = mask.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(1.2))
    sheet = paper.convert('RGBA')
    sheet.putalpha(mask.point(lambda v: int(v * alpha)))
    out.alpha_composite(sheet)
    return out


def body(d, x, y, w, lines, size, seed=0, color=INK, lead=1.45):
    f, i = font(SERIF, size), seed
    for n in range(lines):
        line = ''
        while d.textlength(line + WORDS[i % len(WORDS)], font=f) < w:
            line += WORDS[i % len(WORDS)] + ' '
            i += 1
        d.text((x, y + n * size * lead), line, font=f, fill=color)


def ticket(rng):
    p = textured((S, S), (240, 226, 197), rng, 6, 5)
    d = ImageDraw.Draw(p)
    brick = (163, 84, 70)
    d.rectangle([52, 200, 588, 440], outline=brick, width=4)
    d.rectangle([62, 210, 578, 430], outline=brick, width=1)
    for y in range(204, 438, 13):
        d.line([(462, y), (462, y + 6)], fill=brick, width=3)
    d.text((262, 232), 'ADMIT ONE', font=font(SERIF_BOLD, 38), fill=brick, anchor='mt')
    d.line([(100, 284), (424, 284)], fill=brick, width=2)
    side = Image.new('L', (220, 40))
    ImageDraw.Draw(side).text((110, 20), 'No. 0412', font=font(MONO, 30), fill=255, anchor='mm')
    p.paste(brick, (505, 211), side.rotate(90, expand=True))
    corner = [(x, y, 22) for x in (36, 604) for y in (184, 456)]
    return lay(p, cut([(36, 184), (604, 184), (604, 456), (36, 456)], corner + [(462, 184, 10), (462, 456, 10)]))


def receipt(rng):
    p = textured((S, S), (250, 248, 242), rng, 3, 2)
    d = ImageDraw.Draw(p)
    d.text((320, 58), 'RECEIPT', font=font(MONO, 40), fill=INK, anchor='mt')
    for y in (118, 470):
        d.text((320, y), '- ' * 15, font=font(MONO, 22), fill=INK, anchor='mt')
    x = 168
    while x < 470:
        w = int(rng.choice([3, 3, 5, 8]))
        d.rectangle([x, 508, x + w, 566], fill=INK)
        x += w + int(rng.choice([4, 6, 9]))
    zig = [(130 + i * 380 / 24, 604 + (9 if i % 2 else -5)) for i in range(25)]
    return lay(p, cut([(130, 28), (510, 28)] + zig[::-1]))


def newsprint(rng):
    p = textured((S, S), (229, 217, 192), rng, 9, 9)
    d = ImageDraw.Draw(p)
    d.text((320, 92), 'The Daily Page', font=font(SERIF_BOLD, 58), fill=INK, anchor='mt')
    d.line([(40, 178), (600, 178)], fill=INK, width=3)
    d.line([(40, 185), (600, 185)], fill=INK, width=1)
    for k in range(3):
        body(d, 52 + k * 186, 204, 168, 18, 14, k * 17)
        if k:
            d.line([(44 + k * 186, 204), (44 + k * 186, 590)], fill=(150, 136, 118), width=1)
    return lay(p.rotate(-2, resample=Image.BICUBIC, fillcolor=(229, 217, 192)), cut(torn((42, 62, 598, 578), rng, 8)), rim=(250, 244, 230))


def doily(rng):
    p = textured((S, S), (253, 252, 248), rng, 3, 1)
    big = Image.new('L', (S * 2, S * 2))
    d = ImageDraw.Draw(big)
    def ring(r, n, size, fill, turn=0.):
        for k in range(n):
            a = 2 * math.pi * (k + turn) / n
            x, y = S + math.cos(a) * r, S + math.sin(a) * r
            d.ellipse([x - size, y - size, x + size, y + size], fill=fill)
    d.ellipse([S - 540, S - 540, S + 540, S + 540], fill=255)
    ring(530, 32, 54, 255)
    ring(536, 32, 20, 0)
    ring(470, 32, 15, 0, .5)
    ring(430, 32, 9, 0)
    for k in range(16):
        a = 2 * math.pi * k / 16
        for turn in (-.075, 0, .075):
            pts = []
            for t in np.linspace(0, 2 * math.pi, 22):
                u, v = 372 + 34 * math.cos(t), 11 * math.sin(t)
                b = a + turn * 1.5
                pts.append((S + u * math.cos(b) - v * math.sin(b), S + u * math.sin(b) + v * math.cos(b)))
            d.polygon(pts, fill=0)
    ring(310, 48, 7, 0)
    out = lay(p, big.resize((S, S), Image.LANCZOS), shadow=95)
    e = ImageDraw.Draw(out)
    e.ellipse([S / 2 - 142, S / 2 - 142, S / 2 + 142, S / 2 + 142], outline=(226, 220, 208, 255), width=2)
    return out


def tag(rng):
    p = textured((S, S), (203, 171, 128), rng, 11, 6)
    d = ImageDraw.Draw(p)
    d.ellipse([288, 74, 352, 138], fill=(232, 214, 184))
    out = lay(p, cut([(230, 34), (410, 34), (500, 134), (500, 600), (140, 600), (140, 134)], [(320, 106, 17)]))
    e = ImageDraw.Draw(out)
    e.line([(320, 102), (300, 40), (330, 2)], fill=(240, 232, 214, 255), width=6, joint='curve')
    e.line([(320, 102), (344, 46), (330, 2)], fill=(226, 214, 190, 255), width=6, joint='curve')
    return out


def tracing(rng):
    p = textured((S, S), (244, 243, 238), rng, 5, 4)
    return lay(p, cut(torn((50, 60, 590, 580), rng, 3, 'b')), alpha=.72, shadow=46)


def memo(rng, color, rule, kind):
    p = textured((S, S), color, rng, 4, 1.500)
    d = ImageDraw.Draw(p)
    if kind == 'grid':
        for v in range(62, 600, 38):
            d.line([(v, 0), (v, S)], fill=rule, width=2)
            d.line([(0, v), (S, v)], fill=rule, width=2)
    if kind == 'check':
        d.text((320, 74), 'TO DO', font=font(SERIF, 34), fill=(112, 96, 82), anchor='mt')
        for y in range(152, 560, 70):
            d.rectangle([84, y, 112, y + 28], outline=(140, 122, 104), width=3)
            d.line([(134, y + 34), (560, y + 34)], fill=rule, width=2)
    if kind == 'glue':                     # the pressed strip of a memo pad
        d.rectangle([0, 0, S, 92], fill=tuple(int(c * .95) for c in color))
    return lay(p, cut([(48, 48), (592, 48), (592, 592), (48, 592)]))


def torn_note(rng):
    p = textured((S, S), (238, 224, 198), rng, 8, 7)
    return lay(p, cut(torn((36, 130, 604, 510), rng, 9)), rim=(252, 246, 233))


def index_label(rng):
    p = textured((S, S), (252, 250, 244), rng, 3, 1)
    d = ImageDraw.Draw(p)
    blue = (86, 110, 140)
    d.rounded_rectangle([54, 194, 586, 446], 26, outline=blue, width=8)
    d.rounded_rectangle([72, 212, 568, 428], 16, outline=blue, width=2)
    d.line([(100, 368), (540, 368)], fill=blue, width=2)
    m = Image.new('L', (S, S))
    ImageDraw.Draw(m).rounded_rectangle([34, 174, 606, 466], 40, fill=255)
    return lay(p, m)


def dymo(rng):
    p = textured((S, S), (46, 56, 62), rng, 3, 3)
    d = ImageDraw.Draw(p)
    d.line([(20, 262), (620, 262)], fill=(96, 108, 114), width=3)
    d.line([(20, 377), (620, 377)], fill=(26, 32, 36), width=4)
    return lay(p, cut([(20, 256), (620, 256), (620, 384), (20, 384)]))


def paper_clip(out, path, width, light, dark, shine):
    d = ImageDraw.Draw(out)
    for shift, color, w in ((3, dark, width + 3), (0, light, width), (-2, shine, max(2, width // 4))):
        d.line([(x + shift, y + shift) for x, y in path], fill=color + (255,), width=w, joint='curve')


def arc(cx, cy, r, a, b):
    return [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(a, b, 26)]


def clip(rng):
    out = Image.new('RGBA', (S, S))
    path = ([(396, 210)] + arc(396 - 0, 440, 0, 0, 0) + arc(320, 470, 76, 0, math.pi) + [(244, 150)] + arc(306, 150, 62, math.pi, 2 * math.pi) +
            [(368, 430)] + arc(326, 430, 42, 0, math.pi) + [(284, 230)])
    paper_clip(out, path, 15, (196, 158, 92), (120, 90, 48), (240, 216, 164))
    return out


def binder(rng):
    out = Image.new('RGBA', (S, S))
    for x in (232, 408):
        paper_clip(out, [(x - 34, 330), (x - 34, 190)] + arc(x, 190, 34, math.pi, 2 * math.pi) + [(x + 34, 330)], 11,
                   (188, 190, 192), (112, 114, 118), (236, 238, 240))
    p = textured((S, S), (58, 56, 58), rng, 3, 3)
    d = ImageDraw.Draw(p)
    d.rectangle([150, 318, 490, 340], fill=(92, 90, 92))
    out.alpha_composite(lay(p, cut([(176, 318), (464, 318), (506, 500), (134, 500)])))
    return out


def photo_corner(rng):
    p = textured((S, S), (120, 88, 66), rng, 9, 5)
    d = ImageDraw.Draw(p)
    d.line([(70, 508), (508, 70)], fill=(168, 132, 102), width=4)
    return lay(p, cut([(60, 60), (560, 60), (430, 190), (190, 430), (60, 560)]))


def pin(rng):
    out = Image.new('RGBA', (S, S))
    d = ImageDraw.Draw(out)
    shadow = Image.new('RGBA', (S, S))
    ImageDraw.Draw(shadow).ellipse([250, 300, 500, 480], fill=(60, 48, 40, 90))
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(22)))
    for r, color in ((150, (134, 100, 48)), (146, (190, 150, 82)), (118, (208, 170, 100))):
        d.ellipse([300 - r, 290 - r, 300 + r, 290 + r], fill=color + (255,))
    shine = Image.new('RGBA', (S, S))
    ImageDraw.Draw(shine).ellipse([206, 190, 316, 270], fill=(255, 240, 204, 200))
    out.alpha_composite(shine.filter(ImageFilter.GaussianBlur(13)))
    return out


def seal(rng):
    """Poured wax with an uneven rim and a pressed sprig."""
    y, x = np.mgrid[0:S, 0:S].astype(np.float32) - S / 2
    angle, reach = np.arctan2(y, x), np.hypot(x, y)
    rim = 244 + 15 * np.sin(angle * 3 + .6) + 9 * np.sin(angle * 7 + 2) + 5 * np.sin(angle * 12)
    height = np.clip((rim - reach) / 34, 0, 1) ** .6 * 30
    height -= np.clip((190 - reach) / 9, 0, 1) * 13
    art = Image.new('L', (S, S))
    d = ImageDraw.Draw(art)
    d.line([(320, 456), (320, 196)], fill=255, width=9)
    for k in range(5):
        for s in (-1, 1):
            cx, cy, a = 320 + s * 38, 410 - k * 48, s * -.7
            d.polygon([(cx + 40 * math.cos(t) * math.cos(a) - 14 * math.sin(t) * math.sin(a), cy + 40 * math.cos(t) * math.sin(a) + 14 * math.sin(t) * math.cos(a)) for t in np.linspace(0, 6.28, 24)], fill=255)
    height += np.asarray(art.filter(ImageFilter.GaussianBlur(3)), np.float32) / 255 * 9
    height = cv2.GaussianBlur(height, (0, 0), 2.4) + noise(rng, S, S, 60) * .8
    gy, gx = np.gradient(height)
    light = np.clip(.78 - gx * .16 - gy * .22, .34, 1.5)
    gloss = np.clip(-gx * .5 - gy * .75 - .55, 0, 1)[..., None] * 95
    color = np.clip(np.array([150, 62, 62], np.float32) * light[..., None] + gloss, 0, 255).astype(np.uint8)
    mask = Image.fromarray((np.clip(rim - reach, 0, 1) * 255).astype(np.uint8), 'L')
    return lay(Image.fromarray(color, 'RGB'), mask, shadow=110)


def tape(rng, name):
    """One seamless repeat, drawn at 240 by 96."""
    w, h = 240, 96
    base = {'kraft': (206, 176, 134), 'grid': (250, 248, 242), 'floral': (249, 245, 236), 'sage': (196, 208, 184), 'lavender': (208, 200, 222), 'peach': (238, 212, 192)}[name]
    p = textured((w * 3, h), base, rng, 7 if name == 'kraft' else 4, 0)
    d = ImageDraw.Draw(p, 'RGBA')
    for s in range(3):
        ox = s * w
        if name == 'grid':
            for v in range(0, w, 24):
                d.line([(ox + v, 0), (ox + v, h)], fill=(120, 116, 124, 150), width=2)
            for v in range(0, h, 24):
                d.line([(ox, v), (ox + w, v)], fill=(120, 116, 124, 150), width=2)
        if name == 'sage':
            for v in range(0, w, 20):
                d.line([(ox + v, 0), (ox + v, h)], fill=(255, 255, 252, 140), width=5)
        if name == 'lavender':
            for v in range(0, w, 40):
                for row, y in enumerate((16, 48, 80)):
                    x = ox + v + (20 if row % 2 else 0)
                    d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255, 190))
        if name == 'peach':
            for v in range(0, w, 48):
                d.rectangle([ox + v, 0, ox + v + 23, h], fill=(204, 140, 112, 70))
            for y in range(0, h, 48):
                d.rectangle([ox, y, ox + w - 1, y + 23], fill=(204, 140, 112, 70))
        if name == 'kraft':
            for k, (x, text) in enumerate(((60, 'with love'), (180, 'day by day'))):
                d.text((ox + x, h / 2), text, font=font(SERIF, 21), fill=(92, 68, 46, 210), anchor='mm')
    if name == 'floral':
        art = Path(OUT)
        for s in range(-1, 4):
            for source, x, y, size, turn in (('wc-poppy', 10, -6, 92, 20), ('wc-fern', 82, 6, 84, 70), ('wc-lavender', 140, 2, 88, -25), ('wc-eucalyptus', 190, 12, 80, 40)):
                spray = Image.open(art / f'{source}.webp').convert('RGBA').rotate(turn, resample=Image.BICUBIC).resize((size, size), Image.LANCZOS)
                p.paste(spray, (s * w + x, y), spray)
    tile = p.crop((w, 0, w * 2, h)).convert('RGBA')
    tile.putalpha(228)
    return tile


def news_page(rng):
    """A full sheet of print that shows around a page glued on top."""
    p = textured((S, S), (226, 215, 192), rng, 6, 0)
    d = ImageDraw.Draw(p)
    for k in range(4):
        body(d, 6 + k * 160, 4, 150, 32, 14, k * 23, (120, 106, 92), 1.43)
        d.line([(k * 160, 0), (k * 160, S)], fill=(176, 162, 142), width=1)
    return p


def kraft_page(rng):
    p = np.asarray(textured((S // 2, S // 2), (203, 172, 131), rng, 12, 0))
    p = np.concatenate([p, p[:, ::-1]], 1)
    return Image.fromarray(np.concatenate([p, p[::-1]], 0))


GOODS = {
    'ticket': ticket, 'receipt': receipt, 'newsprint': newsprint, 'doily': doily, 'tag': tag, 'tracing': tracing,
    'memo-yellow': lambda r: memo(r, (247, 235, 194), (214, 194, 140), 'glue'), 'memo-grid': lambda r: memo(r, (252, 250, 245), (214, 218, 222), 'grid'),
    'memo-check': lambda r: memo(r, (246, 240, 228), (206, 194, 176), 'check'), 'torn': torn_note, 'label': index_label, 'dymo': dymo,
    'clip': clip, 'binder': binder, 'corner': photo_corner, 'pin': pin, 'wax': seal,
}
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'static/journal/art')

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for index, (name, make) in enumerate(GOODS.items()):
        make(np.random.default_rng(100 + index)).resize((320, 320), Image.LANCZOS).save(OUT / f'{name}.webp', 'WEBP', quality=84, method=6)
    for index, (name, make) in enumerate((('news', news_page), ('craft', kraft_page))):
        make(np.random.default_rng(300 + index)).save(OUT / f'page-{name}.webp', 'WEBP', quality=62, method=6)
    for index, name in enumerate(('kraft', 'grid', 'floral', 'sage', 'lavender', 'peach')):
        tape(np.random.default_rng(200 + index), name).save(OUT / f'tape-{name}.webp', 'WEBP', quality=84, method=6)
