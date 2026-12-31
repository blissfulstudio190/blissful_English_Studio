"""Paint the pots, their shadow and the small pictures of the background picker.

Every pot is one plain modern form: a straight, softly tapered cylinder with a thin rim and a matt glaze.
Form, soil and position are the same in every cell, so a new design never moves the plant.

    python scripts/paint-greenhouse-pots.py
"""
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / 'static/garden'
LOOK = json.loads((ROOT / 'frontend/shared/greenhouse-look.json').read_text(encoding='utf-8'))
CELL, BIG = 320, 4
# In cell pixels: middle, rim height, rim half width and depth, foot half width and depth, lowest point.
MID, RIM, WIDE, DEEP, FOOT, FLAT, BASE = 161, 64, 110, 23, 84, 13, 241


def rgb(code):
    return np.float32([int(code[i:i + 2], 16) for i in (0, 2, 4)]) / 255


def grain(seed, size):
    n = cv2.GaussianBlur(np.random.default_rng(seed).standard_normal((CELL * BIG, CELL * BIG)).astype(np.float32), (0, 0), size * BIG)
    return n / n.std()


def step(d):
    """1 inside, 0 outside, with a soft edge of about one drawn pixel."""
    return np.clip(d + .5, 0, 1)


def line_leaf(across, down):
    """One stem with leaves, in a single even line."""
    w, h = 1400, 760
    art = np.zeros((h, w), np.uint8)
    at = lambda x, y: (int((x + 1) / 2 * w * 16), int(y * h * 16))
    stem = [(-.10 + .13 * np.sin(t * 2.2), .90 - .74 * t) for t in np.linspace(0, 1, 40)]
    cv2.polylines(art, [np.int32([at(*p) for p in stem])], False, 255, 6, cv2.LINE_AA, 4)
    for i, t in enumerate((.22, .40, .57, .73, .88, 1)):
        x, y = stem[int(t * 39)]
        side, long = (1 if i % 2 else -1), .30 - .13 * t
        turn = np.radians(-90 + side * (50 - 14 * t) if t < 1 else -78)
        u = np.linspace(0, 1, 30)
        half = np.sin(np.pi * u ** .85) * long * .20
        for sign in (1, -1):
            px = x + u * long * np.cos(turn) - sign * half * np.sin(turn)
            py = y + (u * long * np.sin(turn) + sign * half * np.cos(turn)) * w / 2 / h
            cv2.polylines(art, [np.int32([at(*q) for q in zip(px, py)])], False, 255, 6, cv2.LINE_AA, 4)
    return cv2.remap(art.astype(np.float32) / 255, ((across + 1) / 2 * (w - 1)).astype(np.float32), (down * (h - 1)).astype(np.float32),
                     cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT)


def line_flower(across, down):
    """Three quiet flowers on straight stems."""
    w, h = 1400, 760
    art = np.zeros((h, w), np.uint8)
    for x, top, size in ((-.27, .40, 62), (.0, .24, 74), (.26, .46, 54)):
        cx, cy = int((x + 1) / 2 * w), int(top * h)
        cv2.line(art, (cx, cy + size), (cx, int(.90 * h)), 255, 6, cv2.LINE_AA)
        for k in range(6):
            a = np.radians(k * 60 + 30)
            cv2.ellipse(art, (int(cx + np.cos(a) * size * .58), int(cy + np.sin(a) * size * .58)), (int(size * .44), int(size * .25)), k * 60 + 30, 0, 360, 255, 5, cv2.LINE_AA)
        cv2.circle(art, (cx, cy), int(size * .15), 255, -1, cv2.LINE_AA)
    return cv2.remap(art.astype(np.float32) / 255, ((across + 1) / 2 * (w - 1)).astype(np.float32), (down * (h - 1)).astype(np.float32),
                     cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT)


# Glaze, then what makes the design its own.
DESIGNS = {
    'white': ('f1eee8', None), 'concrete': ('b9b7b1', 'speck'), 'charcoal': ('4b4f50', None), 'sand': ('d9c7ae', 'speck'),
    'terracotta': ('c98263', None), 'sage': ('a3b09a', None), 'sky': ('9fb3c1', None), 'pink': ('dcbcb3', None),
    'stripe': ('f1eee8', 'dip'), 'dots': ('ece7dd', 'dots'), 'flowers': ('f1eee8', 'flower'), 'leaves': ('f1eee8', 'leaf'),
}
# Finished plants, in the order the page gives them out.
FINISHED = ('white', 'terracotta', 'concrete', 'sage', 'sand')


def paint(key):
    base, extra = DESIGNS[key]
    y, x = np.mgrid[:CELL * BIG, :CELL * BIG].astype(np.float32) / BIG
    dx = x - MID
    # The wall: a straight taper from the rim to the foot, closed below by the front of the foot.
    end = BASE - FLAT
    t = np.clip((y - RIM) / (end - RIM), 0, 1)
    half = WIDE + (FOOT - WIDE) * t
    front = end + FLAT * np.sqrt(np.clip(1 - (dx / FOOT) ** 2, 0, 1))
    wall = step((half - np.abs(dx)) * BIG) * step((front - y) * BIG) * (y >= RIM)
    oval = lambda rx, ry, cy: step((1 - np.sqrt((dx / rx) ** 2 + ((y - cy) / ry) ** 2)) * min(rx, ry) * BIG)
    rim, hole = oval(WIDE, DEEP, RIM), oval(WIDE - 7, DEEP - 4.6, RIM + .6)
    soil = oval(WIDE - 9, DEEP - 5.5, RIM + 6) * hole
    across = np.clip(dx / half, -1, 1)
    round_ = np.arcsin(across) / (np.pi / 2)
    down = (y - DEEP * (1 - t * .45) * np.sqrt(1 - across ** 2) - RIM) / (end - RIM - 8)
    colour = np.broadcast_to(rgb(base), y.shape + (3,)).copy()

    def lay(mask, code, strength=1.):
        nonlocal colour
        k = np.clip(mask, 0, 1)[..., None] * strength
        colour = colour * (1 - k) + rgb(code) * k
    if extra == 'dip':
        lay(step((down - .60) * 150 * BIG), 'b3a6c6')
    elif extra == 'dots':
        gx, gy = round_ * 4.6, down * 4.2
        row = np.floor(gy)
        gx = gx + (row % 2) * .5
        r = np.hypot((gx - np.round(gx)) * 1.0, (gy - row - .5) * .92)
        lay(step((.135 - r) * 36 * BIG) * (down > .08) * (down < .95), 'a08f7c')
    elif extra == 'speck':
        spots = grain(31, .55)
        lay(step((spots - 2.5) * 3), '6d6a64', .5)
    elif extra == 'leaf':
        lay(line_leaf(round_, down), '40584e', .92)
    elif extra == 'flower':
        lay(line_flower(round_, down), '8a6f79', .92)
    # Matt light from the upper left: no shine, one slow turn into shade, a little light back from the ledge.
    turn = np.sin(round_ * np.pi / 2 + .62)
    light = 1.035 - .30 * np.clip(turn - .42, 0, 1) ** 1.35 / .58 ** 1.35 * .72 - .05 * np.clip(-round_ - .72, 0, 1) / .28
    light = light - .055 * t ** 2
    light = light * (1 + .008 * grain(7, 1.1) + .007 * grain(8, 6))
    cool = np.float32([1, 1.004, 1.022])
    shade = np.clip(1 - light, 0, 1)[..., None]
    body = colour * light[..., None] * (1 - shade + shade * cool)
    lip = rgb(base) * (1.05 - .10 * np.clip(dx / WIDE, -1, 1))[..., None]
    if base == '4b4f50':
        lip = lip * 1.14
    inside = rgb(base) * (.60 + .10 * np.clip(dx / WIDE, -1, 1))[..., None]
    earth = rgb('51413a') * (1 + .10 * grain(12, 1.6) + .07 * grain(13, .7) - .10 * np.clip(-dx / WIDE, -1, 1))[..., None]
    out, alpha = body, wall
    for mask, paint_ in ((rim, lip), (hole, inside), (soil, earth)):
        out = out * (1 - mask[..., None]) + paint_ * mask[..., None]
        alpha = np.maximum(alpha, mask)
    # Reduced with its own coverage, so no dark edge appears.
    small = lambda v: cv2.resize(v, (CELL, CELL), interpolation=cv2.INTER_AREA)
    a = small(alpha)
    flat = small(out.clip(0, 1) * alpha[..., None]) / np.maximum(a, 1e-3)[..., None]
    return np.dstack([flat, a]).clip(0, 1)


def picture_of(cells, name, size=CELL):
    sheet = Image.fromarray((np.concatenate(cells, 1) * 255).round().astype(np.uint8))
    if size != CELL:
        sheet = sheet.resize((size * len(cells), size), Image.LANCZOS)
    sheet.save(ART / name, quality=90, method=6)


def pots():
    picture_of([paint(key) for key, _ in LOOK['pot']], 'greenhouse-pot-designs.webp')
    picture_of([paint(key) for key in FINISHED], 'greenhouse-pots.webp', 240)


# Small pictures: about three times the size they are shown at, cut around one clear subject.
W, H = 240, 160
CROP = {  # left, top and width, as shares of the painting
    'place-sea': (.22, .04, .78), 'place-venice': (.0, .02, .8),
    'dawn-1': (.30, .10, .62), 'dawn-2': (0, .08, .72), 'day-1': (.10, .12, .70), 'day-2': (.1, .1, .7), 'day-3': (.18, .05, .7),
    'day-4': (.0, .12, .75), 'sunset-1': (.25, .10, .72), 'sunset-6': (.30, .12, .68), 'rainbow-1': (.12, .10, .75), 'night-1': (.40, .02, .60),
}


def picture(key, w=W, h=H):
    name = {'dawn-1': 'dawn', 'rain-1': 'rain', 'rainbow-1': 'rainbow'}.get(key, key)
    if key == 'soft':
        t = np.clip(np.linspace(0, 1, h) / .68, 0, 1)[:, None, None]
        flat = rgb('bcd9ed') * (1 - t) + rgb('e6f1f4') * t
        return Image.fromarray((np.broadcast_to(flat, (h, w, 3)) * 255).round().astype(np.uint8))
    art = Image.open(ART / f'greenhouse-sky-{name}.webp').convert('RGB')
    x, y, wide = CROP.get(key, (.08, .06, .8))
    x, y, wide = x * art.width, y * art.height, wide * art.width
    tall = wide * h / w
    y = min(y, art.height - tall)
    return art.crop((round(x), round(y), round(x + wide), round(y + tall))).resize((w, h), Image.LANCZOS)


def stack(front, *behind):
    """One picture with the others looking out behind it: several skies in one choice."""
    out = Image.new('RGB', (W, H), '#eef2ea')
    scale = 3
    cards = [(behind[1], 60, 6, 172), (behind[0], 34, 17, 184), (front, 8, 30, 196)]
    for key, x, y, w in cards:
        h = H - y - 8 if key == front else round(w * .62)
        mask = Image.new('L', (w * scale, h * scale), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), 14 * scale, fill=255)
        mask = mask.resize((w, h), Image.LANCZOS)
        edge = Image.new('RGB', (w + 6, h + 6), '#fffef9')
        rim = Image.new('L', ((w + 6) * scale, (h + 6) * scale), 0)
        ImageDraw.Draw(rim).rounded_rectangle((0, 0, (w + 6) * scale - 1, (h + 6) * scale - 1), 17 * scale, fill=255)
        out.paste(edge, (x - 3, y - 3), rim.resize((w + 6, h + 6), Image.LANCZOS))
        out.paste(picture(key, w, h), (x, y), mask)
    return out


def skies():
    keys = [key for key, _ in LOOK['sky']]
    sheet = Image.new('RGB', (W * len(keys), H))
    for i, key in enumerate(keys):
        sheet.paste(stack('day-1', 'dawn-1', 'night-1') if key == 'auto' else
                    stack('rainbow-1', 'day-2', 'cloudy-3') if key == 'weather' else
                    stack('sunset-5', 'dawn-2', 'night-1') if key == 'writing' else picture(key), (i * W, 0))
    sheet.save(ART / 'greenhouse-pick-sky.webp', quality=80, method=6)


def shadow():
    """The shadow one pot and its plant throw on the bench, with daylight from the upper left.

    The outline of the pot is laid down on the wood away from the light. It is deep and crisp under the
    foot and grows softer, paler and warmer with distance, then ends in the loose shade of leaves.
    The picture is as wide as the plant; the pot's foot is centred at (.505, .42).
    """
    w, h, big = 560, 180, 2
    y, x = np.mgrid[:h * big, :w * big].astype(np.float32) / big
    rng = np.random.default_rng(17)

    def grain(sx, sy, seed):
        n = np.random.default_rng(seed).standard_normal((h * big, w * big)).astype(np.float32)
        n = cv2.GaussianBlur(n, (0, 0), sigmaX=sx * big, sigmaY=sy * big)
        return n / n.std()
    # Edges follow the brush, along the grain of the wood.
    x += grain(16, 5, 1) * 1.6
    y += grain(20, 6, 2) * .8
    left = np.zeros_like(x)  # light still falling on the wood is 1 - left

    def lay(mask, strength, soft):
        nonlocal left
        mask = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigmaX=soft * big, sigmaY=soft * big * .5) * strength
        left = np.maximum(left, mask)

    def oval(cx, cy, rx, ry):
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1
    fx, fy = .505 * w, .42 * h
    # From foot to rim, each slice of the pot lands further along and a little wider.
    for t in np.linspace(1, 0, 26):
        lay(oval(fx + 118 * t, fy + 17 * t, 60 + 40 * t, 12 + 6 * t), .80 - .36 * t, 2.2 + 11 * t)
    # Leaves above it: broken shade with light between.
    leaves = np.zeros_like(x)
    for _ in range(46):
        a, r = rng.uniform(0, 2 * np.pi), rng.uniform(0, 1) ** .6
        cx, cy, long = fx + 176 + np.cos(a) * r * 78, fy + 27 + np.sin(a) * r * 17, rng.uniform(10, 22)
        leaves = np.maximum(leaves, oval(cx, cy, long, long * rng.uniform(.22, .36)).astype(np.float32))
    lay(leaves, .36, 4.5)
    # The dark line where clay meets wood.
    lay(oval(fx + 4, fy + 2, 60, 8.5), .95, 2)
    left = np.clip(left * (1 + .045 * grain(26, 1.3, 3)), 0, .96)
    # Never plain black: warm grey at the edge, cooler in the depth. On a pale ledge it stays light.
    left = left * .72
    deep = np.clip(left / .6, 0, 1)[..., None]
    colour = rgb('6b5648') * (1 - deep) + rgb('3d3236') * deep
    fade = np.clip(np.minimum(np.minimum(x, w - x) / 24, np.minimum(y, h - y) / 10), 0, 1)
    out = np.dstack([colour, left * fade])
    out = cv2.resize(out, (w, h), interpolation=cv2.INTER_AREA).clip(0, 1)
    Image.fromarray((out * 255).round().astype(np.uint8)).save(ART / 'greenhouse-pot-shadow.webp', quality=90, method=6)


if __name__ == '__main__':
    pots()
    shadow()
    skies()
