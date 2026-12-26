"""Paint the pot designs a member can choose, their shadow, and the small pictures of the background picker.

Every design starts from the growing pot in growth.webp, so rim, soil, light and position are the
same and a new design never moves the plant. The first cell is that pot unchanged.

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
CELL = 320
# The visible front of the pot, in cell pixels: left, right, rim front and foot.
LEFT, RIGHT, TOP, FOOT = 50, 272, 84, 240


def rgb(code):
    return np.float32([int(code[i:i + 2], 16) for i in (0, 2, 4)]) / 255


def blur(image, size):
    return cv2.GaussianBlur(image, (0, 0), size)


def plain_pot():
    """The growing pot without its band: (colour, opacity, share of glaze at each point)."""
    art = np.asarray(Image.open(ART / 'growth.webp').convert('RGBA').crop((0, 0, CELL, CELL)), np.float32) / 255
    colour, alpha = art[..., :3].copy(), art[..., 3]
    # Outside the pot the file is black; carry the glaze outward so nothing dark bleeds in.
    solid = (alpha > .8).astype(np.float32)
    near = blur(colour * solid[..., None], 7) / np.maximum(blur(solid, 7), 1e-3)[..., None]
    colour = np.where(solid[..., None] > 0, colour, near)
    violet = (colour[..., 2] - colour[..., 1] > .035) & (alpha > .5)
    y, x = np.mgrid[:CELL, :CELL].astype(np.float32)
    band = violet & (y > 118) & (y < 186)
    # In every column the glaze above the band runs into the glaze below it, out to both edges.
    columns = np.where(band.sum(0) > 12)[0]
    upper = np.interp(np.arange(CELL), columns, [np.argmax(band[:, i]) for i in columns]) - 9
    lower = np.interp(np.arange(CELL), columns, [CELL - np.argmax(band[::-1, i]) for i in columns]) + 9
    smooth = blur(colour, 3)
    span = np.clip((y - upper) / (lower - upper), 0, 1)[..., None]
    at = lambda rows: smooth[rows.round().astype(int), np.arange(CELL)][None]
    patch = blur(((y > upper) & (y < lower)).astype(np.float32), 2)[..., None]
    colour = colour * (1 - patch) + (at(upper) * (1 - span) + at(lower) * span) * patch
    # Soil is dark and stays as it is.
    light = colour @ np.float32([.3, .59, .11])
    soil = blur(((light < .62) & (y < 92) & (x > 62) & (x < 262)).astype(np.float32), 1.6)
    return colour, alpha, (1 - np.clip(soil * 1.25, 0, 1)), light


def surface():
    """How far round the pot (-1 left, 1 right) and how far down (0 rim, 1 foot) each point lies."""
    y, x = np.mgrid[:CELL, :CELL].astype(np.float32)
    middle = (LEFT + RIGHT) / 2 + .5
    down = (y - TOP) / (FOOT - TOP)
    half = (RIGHT - LEFT) / 2 * (1 - .40 * np.clip(down, 0, 1) ** 1.9)
    across = np.clip((x - middle) / half, -1, 1)
    # Lines round the pot sag in the middle, because we look slightly down on it.
    down = (y - 15 * np.sqrt(1 - across ** 2) - TOP + 9) / (FOOT - TOP - 8)
    return np.arcsin(across) / (np.pi / 2), down


def stroke_noise(seed, size):
    noise = np.random.default_rng(seed).standard_normal((CELL, CELL)).astype(np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), size * 2.4, sigmaY=size)
    return noise / noise.std()


class Sheet:
    """Flat drawing of the glaze, wrapped round the pot afterwards. x is -1..1 and y is 0..1."""
    W, H = 1100, 620

    def __init__(self):
        self.colour = np.zeros((self.H, self.W, 3), np.float32)
        self.cover = np.zeros((self.H, self.W), np.float32)

    def at(self, x, y):
        return int((x + 1) / 2 * self.W * 16), int(y * self.H * 16)

    def lay(self, mask, colour, strength=1.):
        k = mask.astype(np.float32) / 255 * strength
        self.colour = self.colour * (1 - k[..., None]) + rgb(colour) * k[..., None]
        self.cover = np.maximum(self.cover, k)

    def dot(self, x, y, size, colour, strength=1., tall=1., turn=0):
        mask = np.zeros((self.H, self.W), np.uint8)
        cv2.ellipse(mask, self.at(x, y), (int(size * 16), int(size * tall * 16)), turn, 0, 360, 255, -1, cv2.LINE_AA, 4)
        self.lay(mask, colour, strength)

    def line(self, points, width, colour, strength=1.):
        mask = np.zeros((self.H, self.W), np.uint8)
        cv2.polylines(mask, [np.int32([self.at(*p) for p in points])], False, 255, width, cv2.LINE_AA, 4)
        self.lay(mask, colour, strength)

    def leaf(self, x, y, turn, long, colour, strength=1., width=.36):
        t = np.linspace(0, 1, 24)
        side = np.sin(np.pi * t ** .8) * width * long / 2
        shape = np.concatenate([np.stack([t * long, side], 1), np.stack([t * long, -side], 1)[::-1]])
        a = np.radians(turn)
        shape = shape @ np.float32([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        px, py = self.at(x, y)
        mask = np.zeros((self.H, self.W), np.uint8)
        cv2.fillPoly(mask, [np.int32(shape * 16 + [px, py])], 255, cv2.LINE_AA, 4)
        self.lay(mask, colour, strength)


def dots(s):
    for row in range(4):
        for i in range(-5, 6):
            s.dot((i + row % 2 / 2) * .235, .19 + row * .205, 21, 'fffaf0', .94, .98)


def wildflowers(s):
    rng = np.random.default_rng(4)
    spots = [(-.78, .62), (-.52, .36), (-.27, .66), (.0, .38), (.27, .68), (.52, .38), (.8, .62)]
    petals = ['c98bb0', '8f8ccb', 'e0a35e', 'cf7f8a', '7fa3cf', 'c98bb0', 'e0a35e']
    for (x, y), colour in zip(spots, petals):
        bend = rng.uniform(-.05, .05)
        s.line([(x + bend * t * (1 - t) * 4, y + t * (.95 - y)) for t in np.linspace(0, 1, 12)], 6, '7d9a68')
        for t, side in ((.45, 1), (.68, -1)):
            s.leaf(x, y + t * (.95 - y), -90 + side * 48, 62, '86a572', .95)
        for k in range(6):
            a = k * 60 + rng.uniform(-9, 9)
            s.dot(x + np.cos(np.radians(a)) * 25 / 550, y + np.sin(np.radians(a)) * 25 / 620, 19, colour, .92, .66, a)
        s.dot(x, y, 11, 'f3d27a')


def blue_leaves(s):
    ink = '40659e'
    for y in (.085, .90):
        s.line([(-1, y), (1, y)], 8, ink, .9)
    s.line([(x, .49 + .10 * np.sin(x * 9)) for x in np.linspace(-1, 1, 160)], 6, ink, .95)
    for i, x in enumerate(np.linspace(-.95, .95, 16)):
        y, slope = .49 + .10 * np.sin(x * 9), np.degrees(np.arctan(.9 * np.cos(x * 9) * 620 / 550))
        side = 1 if i % 2 else -1
        s.leaf(x, y, slope + side * 58, 102, ink if i % 3 else '6f92c4', .92, .42)
        s.dot(x + .06, y - side * .15, 9, '6f92c4', .9)


# Key: glaze and the drawing on it.
DESIGNS = {
    'terracotta': ('d58a62', None), 'sage': ('9db890', None), 'sky': ('9dbcd8', None), 'pink': ('e3b1ae', None),
    'dots': ('e2b34f', dots), 'flowers': ('f4ecdc', wildflowers), 'leaves': ('f3f1ea', blue_leaves),
}


def paint(key, seed):
    colour, alpha, glaze, light = plain_pot()
    base, draw = DESIGNS[key]
    tint = np.broadcast_to(rgb(base), colour.shape).copy()
    tint += stroke_noise(seed, 3.2)[..., None] * np.float32([.013, .011, .012])
    if draw:
        sheet, (across, down) = Sheet(), surface()
        draw(sheet)
        # A hand-painted edge is never quite straight.
        mx = ((across + 1) / 2 * (Sheet.W - 1) + stroke_noise(seed + 9, 5) * 2.2).astype(np.float32)
        my = (down * (Sheet.H - 1) + stroke_noise(seed + 19, 5) * 2.2).astype(np.float32)
        flat, cover = blur(sheet.colour, 1.5), blur(sheet.cover, 1.5)
        flat = cv2.remap(flat, mx, my, cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        cover = cv2.remap(cover, mx, my, cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT)
        cover = np.clip(cover * (1 + .07 * stroke_noise(seed + 5, 2)), 0, 1)[..., None]
        tint = tint * (1 - cover) + flat
    # The painted light and shade of the first pot, a little stronger on a coloured glaze.
    shade = np.clip(light / .90, 0, 1.12)[..., None] ** 1.15
    round_ = surface()[0]
    form = 1.03 - .20 * np.clip(round_, 0, 1)[..., None] ** 2 - .10 * np.clip(-round_ - .55, 0, 1)[..., None]
    warm = colour / np.maximum(light, .05)[..., None]
    painted = tint * shade * form * (1 + .35 * (warm - 1))
    out = colour * (1 - glaze[..., None]) + painted * glaze[..., None]
    return np.dstack([out.clip(0, 1), alpha])


def pots():
    keys = [key for key, _ in LOOK['pot']]
    first = np.asarray(Image.open(ART / 'growth.webp').convert('RGBA').crop((0, 0, CELL, CELL)), np.float32) / 255
    sheet = np.concatenate([first] + [paint(key, i + 3) for i, key in enumerate(keys[1:])], 1)
    Image.fromarray((sheet * 255).round().astype(np.uint8)).save(ART / 'greenhouse-pot-designs.webp', quality=88, method=6)


# Small pictures: about three times the size they are shown at, cut around one clear subject.
W, H = 240, 160
CROP = {  # left, top and width, as shares of the painting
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
