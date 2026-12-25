"""Paint every sheet used by garden-art.js in the manner of an antique botanical plate.

Clear, cheerful pigment as if freshly painted: spring-green leaves, bright petals over white,
tone-on-tone brush lines instead of black outlines, and light from the upper left. The detailed
paintings in scripts/garden-source are the drawings underneath the flower, fruit,
seed-head and watering-can washes; they are never served.

Run from the repository root: python3 scripts/build-garden-stages.py
Needs numpy, Pillow and OpenCV. Every row follows the species order in garden-art.js.
"""
import cv2
import numpy as np
from PIL import Image

INK = np.array([84, 68, 52], np.float32)                              # sepia; leaves and petals use their own dark tone
SOURCE, OUT, CELL, SS = 'scripts/garden-source/', 'static/garden/', 152, 4
N = CELL * SS
rng = np.random.default_rng(7)
A = np.array
rad = np.deg2rad


def noise():
    total = np.zeros((N, N), np.float32)
    for size, weight in ((6, .35), (18, .3), (60, .2), (200, .15)):
        total += weight * cv2.resize(rng.random((size, size)).astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)
    return (total - total.mean()) / total.std()


GRAIN = [noise() for _ in range(6)]


def bloom(size):
    field = cv2.resize(rng.random((size, size)).astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)
    return (field - field.mean()) / field.std()


WASH = [.8 * bloom(5) + .45 * bloom(13) for _ in range(6)]             # broad, wet pigment


def paper():
    """Pigment texture lifted from the hand-painted rose bud, so every sheet shares one paper."""
    art = np.asarray(Image.open(SOURCE + 'flowers.webp').convert('L').crop((52, 796, 96, 846))).astype(np.float32)
    art -= cv2.GaussianBlur(art, (0, 0), 4)
    art = np.clip(art / art.std(), -2.5, 2.5)
    tile = np.block([[art, art[:, ::-1]], [art[::-1], art[::-1, ::-1]]])
    tile = np.tile(tile, (2, 2))[:CELL, :CELL]
    return cv2.resize(tile, (N, N), interpolation=cv2.INTER_CUBIC)


PAPER = paper()
STREAK = np.interp(np.linspace(0, 1, 4 * N), np.linspace(0, 1, 260), rng.normal(0, 1, 260)).astype(np.float32)
YY, XX = np.mgrid[0:N, 0:N].astype(np.float32)


class Cell:
    def __init__(self):
        self.rgb = np.zeros((N, N, 3), np.float32)
        self.a = np.zeros((N, N), np.float32)
        self.k = 0
        self.clip = None

    def over(self, mask, color):
        a = mask + self.a * (1 - mask)
        safe = np.maximum(a, 1e-4)
        self.rgb = (color * mask[..., None] + self.rgb * (self.a * (1 - mask))[..., None]) / safe[..., None]
        self.a = a

    def paint(self, pts, dark, light, toward=(0, -1), edge=.76, streak=0., relief=1., grain=1.):
        """A watercolor form: rounded light, warm glow, cool shade, paper grain and a pooled rim."""
        pts = A(pts, np.float32) * N
        mask = np.zeros((N, N), np.uint8)
        cv2.fillPoly(mask, [np.round(pts * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
        d = cv2.distanceTransform((mask > 127).astype(np.uint8), cv2.DIST_L2, 5)
        top = max(1., float(d.max()))
        height = cv2.GaussianBlur(top * (1 - (1 - np.clip(d / top, 0, 1)) ** 2), (0, 0), max(1., top * .12))
        gx, gy = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) / 8
        lit = np.clip(.62 * gx + .74 * gy, -1.2, 1.2) * relief
        along = XX * toward[0] + YY * toward[1]
        proj = pts @ A(toward, np.float32)
        t = (along - proj.min()) / max(1, np.ptp(proj))
        self.k += 1
        value = .34 + .3 * t + .26 * lit + .11 * GRAIN[self.k % 6]
        if streak:
            across = (XX * toward[1] - YY * toward[0] + 2 * N).astype(np.int32) % (4 * N)
            value = value + streak * STREAK[across]
        value = np.clip(value, 0, 1)[..., None]
        dark, light = A(dark, np.float32), A(light, np.float32)
        color = dark * (1 - value) + light * value
        wash = GRAIN[(self.k + 2) % 6][..., None]                      # pigment drifts warm and cool
        color = color * (1 + wash * grain * A([.035, .012, -.03], np.float32)) * (1 + .05 * grain * PAPER[..., None])
        rim = np.clip(1 - d / (N * .013), 0, 1)[..., None] ** 1.3
        soft = cv2.GaussianBlur(mask, (0, 0), 1.6).astype(np.float32) / 255
        self.form = (cv2.erode(mask, np.ones((5, 5), np.uint8)) / 255.).astype(np.float32)
        self.over(np.minimum(soft, 1), np.clip(color * (1 - rim * (1 - edge)), 0, 255))

    def wash(self, pts, green, base, angle, length):
        """One wet leaf: pigment settles at the base, on one half and along the rim."""
        pts = A(pts, np.float32) * N
        mask = np.zeros((N, N), np.uint8)
        cv2.fillPoly(mask, [np.round(pts * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
        d = cv2.distanceTransform((mask > 127).astype(np.uint8), cv2.DIST_L2, 5)
        s, c = np.sin(rad(angle)), np.cos(rad(angle))
        dx, dy = (XX / N - base[0]) / length, (YY / N - base[1]) / length
        t, side = dx * s - dy * c, dx * c + dy * s
        self.k += 1
        pool, half = WASH[self.k % 6], 1 / (1 + np.exp(np.clip(-side * 60, -30, 30)))
        rim = np.clip(1 - d / (N * .011), 0, 1) ** 1.4
        # Paper shows along the lighter half; pigment runs to the base, the tip and the edge.
        ends = np.abs(np.clip(t, 0, 1) - .56) ** 1.5
        curl = np.clip(np.abs(side) / (np.abs(side[mask > 0]).max() + 1e-4), 0, 1)
        depth = np.clip(.18 + .4 * ends + half * (.28 + .28 * curl) - .1 * (1 - half) * curl + .09 * pool + .2 * rim + .03 * PAPER, 0, 1)
        lit = green * .5 + A([112, 116, 62])
        shade = green * A([.66, .74, .56]) + A([4, 4, 2])
        grain = depth + .05 * GRAIN[self.k % 6] + .04 * GRAIN[(self.k + 3) % 6]
        color = lit * (1 - grain[..., None]) + shade * grain[..., None]
        # Age shows first at the tip and margin: a little ochre, now and then russet.
        ochre = np.clip(.05 + .42 * (t - .66) + .2 * rim + .12 * WASH[(self.k + 2) % 6], 0, .36)[..., None]
        color = color * (1 - ochre) + (A([196, 172, 84]) * (1.12 - .5 * grain[..., None])) * ochre
        soft = cv2.GaussianBlur(mask, (0, 0), 1.6).astype(np.float32) / 255
        self.form = (cv2.erode(mask, np.ones((5, 5), np.uint8)) / 255.).astype(np.float32)
        self.over(soft * .95, np.clip(color, 0, 255))
        # The pencil drawing sits a hair off the wash and lifts now and then.
        slip = pts + np.float32([1.6, -1.2]) * N / 608
        for i in range(0, len(slip) - 6, 6):
            press = .78 + .2 * np.sin(i * .021 + self.k * 1.7)       # the pen presses and eases
            self.line(slip[i:i + 7] / N, green * A([.5, .47, .4]), .0036, .62 * press * min(1, .45 + length))
        self.clip = self.form
        if length > .6:                                                 # a few hatches turn the shaded half
            for q in np.linspace(.3, .66, 7):
                a, b = (A(base) * N + length * N * (A([s, -c]) * (q + lift) + A([c, s]) * out) for lift, out in ((.035, .1), (.0, .19)))
                self.line([a / N, b / N], green * .5, .003, .2)
        self.clip = None

    def shade(self, paths, width, amount):
        """Darken softly along folds and veins without changing the outline."""
        mask = np.zeros((N, N), np.uint8)
        for p in paths:
            cv2.polylines(mask, [np.round(A(p) * N * 16).astype(np.int32)], False, 255, max(1, int(width * N)), cv2.LINE_AA, 4)
        blur = cv2.GaussianBlur(mask, (0, 0), width * N * .8).astype(np.float32) / 255
        self.rgb *= 1 - amount * blur[..., None]

    def line(self, pts, color, width, alpha=1., taper=0.):
        p = A(pts, float) * N
        mask = np.zeros((N, N), np.uint8)
        steps = max(1, len(p) - 1)
        for i in range(steps):                                          # brush strokes thin out
            w = max(1, int(round(width * N * (1 - taper * i / steps))))
            cv2.line(mask, *[tuple(np.round(q * 16).astype(int)) for q in (p[i], p[i + 1])], 255, w, cv2.LINE_AA, 4)
        soft = cv2.GaussianBlur(mask, (0, 0), 1.1).astype(np.float32) / 255
        if self.clip is not None:
            soft = soft * self.clip
        self.over(soft * alpha, np.clip(A(color, np.float32) * (1 + .05 * PAPER[..., None]), 0, 255))

    def tile(self, CELL=CELL):
        premult = np.dstack([self.rgb * self.a[..., None], self.a * 255])
        small = cv2.resize(premult, (CELL, CELL), interpolation=cv2.INTER_AREA)
        a = small[..., 3:] / 255
        rgb = small[..., :3] / np.maximum(a, 1e-3)
        return Image.fromarray(np.dstack([rgb, small[..., 3]]).clip(0, 255).round().astype(np.uint8))


def place(local, base, angle, length):
    """Local coordinates: base (0, 0), tip (0, 1). Angle is clockwise from up."""
    s, c = np.sin(rad(angle)), np.cos(rad(angle))
    p = A(local, float) * length
    return np.stack([base[0] + p[:, 0] * c + p[:, 1] * s, base[1] + p[:, 0] * s - p[:, 1] * c], 1)


def curve(p0, p1, p2, n=24):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * A(p0) + 2 * t * (1 - t) * A(p1) + t ** 2 * A(p2)


# ---- Leaves -------------------------------------------------------------
def leaf(c, base, angle, length, green, width=.5, peak=.42, tip=1., teeth=0, depth=.05,
         lobes=0, cut=0., heart=0., arc=.17, veins=6, petiole=.0, start=0.):
    """width: full width / length; peak: widest point; tip > 1 draws a longer point."""
    t = np.linspace(0, 1, 700)
    a = 1.1 * peak / (1 - peak) if peak < .5 else 1.1
    b = a * (1 - peak) / peak * tip
    a *= tip ** .3
    w = t ** a * (1 - t) ** b
    w /= w.max()
    if heart:
        w = np.maximum(w, np.where(t < peak, np.sin(np.pi / 2 * np.clip(t / peak, 0, 1)) ** .45, w))
    if lobes:
        w *= 1 - cut * (.5 + .5 * np.cos(2 * np.pi * lobes * t)) ** .8
    if teeth:
        saw = (t * teeth) % 1
        w = w + depth / width * 2 * saw * np.clip(w * 4, 0, 1) * (t > start)
    x = w * width / 2
    y = t - heart * np.exp(-((w - .55) / .32) ** 2) * (1 - t) ** 6
    if teeth:
        y = y + .4 / teeth * ((t * teeth) % 1) * (t > start) * (t < .97)
    bow = lambda p: A(p, float) + np.stack([.07 * (1 - (2 * np.clip(A(p, float)[:, 1], 0, 1) - 1) ** 2), 0 * A(p, float)[:, 1]], 1)
    put = lambda p: place(bow(p), base, angle, length)                 # a living leaf is never quite straight
    shape = np.concatenate([np.stack([x, y], 1), np.stack([-x * .95, y], 1)[::-1]])
    if petiole:
        c.line(place([[0, -petiole], [0, .05]], base, angle, length), living(green) * .8, .013)
    c.wash(put(shape), living(green), base, angle, length)
    mid = put(np.stack([np.zeros(30), np.linspace(0, .97 if tip < 1.1 else .88, 30)], 1))
    ink = living(green) * A([.5, .48, .4])
    pale = living(green) * .4 + A([128, 122, 84])                      # veins catch the light
    c.clip = c.form                                                    # veins never leave the leaf
    small = length < .6
    count = min(veins, 3) if small else min(veins, 8)
    for i in range(count):                                             # a furrow, its lit ridge and the vein
        s = .1 + .7 * i / max(1, count - 1)
        for side in (-1, 1):
            at = s + (.03 if side > 0 else 0)
            reach = np.interp(min(at + arc, .99), t, x) * .74
            vein = curve([0, at], [side * reach * .62, at + arc * .32], [side * reach, at + arc * .9], 14)
            c.shade([put(vein + A([0, .022]))], .012 if small else .02, .12)
            if not small:
                c.line(put(vein - A([0, .012])), pale, .006, .34, .5)
            c.line(put(vein), ink if small else pale, .003 if small else .0042, .4 if small else .62, .6)
    c.shade([mid], .016 if small else .026, .14)
    c.line(mid, ink if small else pale, .0036 if small else .0066, .85, .6)
    c.line(mid + A([.004, .004]), ink, .0036, .5, .6)
    c.clip = None


def living(green):
    """The species' own green in spring light: fresh, a little warm, never neon."""
    return A([120, 148, 66]) * .46 + A(green, float) * .54


B, D = (.08, .95), 45            # blade() in garden-art.js expects this diagonal
FULL = 1.2


def along(t, side=0., length=FULL):
    return place([[side, t]], B, D, length)[0]


def simple(green, **spec):
    c = Cell()
    size, at = spec.pop('size', FULL), spec.pop('at', .06)
    if at > .06:                 # broad leaves stand clear of the stem on a long stalk
        c.line([along(0), along(at + .03)], living(green) * .95, .016)
    leaf(c, along(at), D, size - .08, green, petiole=.07 if at <= .06 else 0, **spec)
    return c


def pinnate(green, pairs, size, **spec):
    c = Cell()
    stalk = living(green) * .8
    c.line([along(0), along(.72)], stalk, .014)
    for i in range(pairs):
        t = .26 + .4 * i / max(1, pairs - 1) if pairs > 1 else .42
        for side in (-1, 1):
            leaf(c, along(t), D + side * 62, size * (.86 + .1 * i / pairs), green, **spec)
    leaf(c, along(.7), D, size, green, **spec)
    return c


def akebia():
    c = Cell()
    g = (112, 160, 72)
    c.line([along(0), along(.46)], living(g) * .8, .014)
    for a, s in ((-118, .42), (118, .42), (-58, .5), (58, .5), (0, .54)):
        leaf(c, along(.46), D + a, s, g, width=.52, peak=.6, tip=.8, veins=5)
    return c


def yuzu():
    c = simple((82, 138, 50), width=.44, peak=.42, teeth=16, depth=.012, veins=7, size=1.16)
    d = Cell()
    leaf(d, along(0), D, .3, (82, 138, 50), width=.5, peak=.68, tip=.8, veins=3)      # winged petiole
    leaf(d, along(.24), D, .92, (82, 138, 50), width=.5, peak=.42, tip=1.15, teeth=16, depth=.012, veins=7)
    return d


def hibiscus():
    c = Cell()
    g = (104, 154, 62)
    c.line([along(0), along(.28)], living(g) * .8, .014)
    for a, s, w in ((-40, .58, .46), (40, .58, .46), (0, .8, .5)):
        leaf(c, along(.26), D + a, s, g, width=w, peak=.45, teeth=8, depth=.04, veins=5)
    return c


def peony():
    c = Cell()
    g = (76, 132, 60)
    c.line([along(0), along(.52)], living(g) * .85 + A([25, -8, -8]), .016)
    for at, turn, size in ((.34, -60, .42), (.34, 60, .42), (.5, 0, .54)):
        o = along(at)
        for a, s in ((-34, .86), (34, .86), (0, 1.)):
            leaf(c, o, D + turn + a, size * s, g, width=.36, peak=.48, tip=1.15, veins=5)
    return c


def dissected(green, pairs, thin, silky=False):
    c = Cell()
    c.line([along(0), along(.85)], living(green) * .85, .014)
    for i in range(pairs):
        t = .24 + .56 * i / (pairs - 1)
        s = .42 * np.sin(np.pi * (.22 + .62 * i / (pairs - 1)))
        for side in (-1, 1):
            leaf(c, along(t), D + side * (52 - 12 * i / pairs), s, green, width=thin, peak=.5, teeth=4, depth=.1, veins=3)
            if silky:
                leaf(c, along(t + .05), D + side * 24, s * .6, green, width=thin * .8, veins=0)
    leaf(c, along(.76), D, .34, green, width=thin * 1.1, teeth=4, depth=.08, veins=3)
    if silky:
        for _ in range(110):
            p = along(rng.uniform(.1, 1), rng.uniform(-.2, .2))
            if c.a[int(np.clip(p[1], 0, .99) * N), int(np.clip(p[0], 0, .99) * N)] > .5:
                q = p + rng.normal(0, .02, 2)
                c.line([p, q], (236, 240, 228), .003, .7)
    return c


def painted_dandelion():
    """The original runcinate leaf already matches a dandelion; only its angle changes."""
    art = Image.open(SOURCE + 'growth.webp').convert('RGBA').crop((320, 0, 480, 160))
    a = np.asarray(art).astype(np.float32)
    a[..., :3] *= a[..., 3:] / 255
    m = cv2.getRotationMatrix2D((58, 157), -10, .97)
    m[:, 2] += A([.1 * 152 - 58, .955 * 152 - 157])
    o = cv2.warpAffine(a, m, (CELL, CELL), flags=cv2.INTER_AREA)
    o[..., :3] /= np.maximum(o[..., 3:] / 255, 1e-3)
    return thin(Image.fromarray(o.clip(0, 255).astype(np.uint8)))


def cotyledon(green, width, peak, size, notch=0.):
    c = Cell()
    leaf(c, along(.05), D, size, green, width=width, peak=peak, tip=.55, veins=0, petiole=.06)
    return c


LEAVES = [
    akebia,
    lambda: simple((112, 164, 66), width=.5, peak=.5, tip=1.25, teeth=24, depth=.02, veins=9),
    lambda: simple((100, 156, 62), width=.54, peak=.4, tip=1.35, arc=.36, veins=6),
    lambda: simple((114, 164, 70), size=1.06, at=.12, width=.62, peak=.4, tip=1.6, teeth=26, depth=.016, veins=7),
    lambda: simple((84, 142, 52), width=.27, peak=.55, tip=.8, veins=8),
    yuzu,
    lambda: pinnate((72, 132, 52), 3, .36, width=.62, peak=.5, tip=.8, teeth=9, depth=.035, veins=6),
    lambda: simple((94, 154, 58), size=1., at=.16, width=.68, peak=.38, tip=1.1, teeth=26, depth=.012, veins=8),
    lambda: simple((86, 148, 46), width=.46, peak=.46, teeth=18, depth=.01, veins=8),
    lambda: simple((128, 150, 112), width=.2, peak=.5, veins=4),
    lambda: simple((70, 130, 54), width=.36, peak=.58, tip=.9, teeth=18, depth=.022, veins=9),
    painted_dandelion,
    lambda: simple((104, 158, 58), width=.76, peak=.3, tip=1.15, teeth=11, depth=.035, heart=.09, arc=.26, veins=5, size=.94, at=.3),
    lambda: simple((100, 156, 64), width=.36, peak=.76, tip=.7, teeth=8, depth=.03, veins=4, size=1.),
    lambda: dissected((112, 164, 74), 5, .26),
    lambda: simple((78, 142, 58), width=.86, peak=.3, tip=.95, teeth=16, depth=.022, heart=.16, arc=.28, veins=5, size=.88, at=.34),
    lambda: simple((116, 164, 72), width=.44, peak=.3, tip=1.1, arc=.3, veins=5),
    lambda: simple((118, 160, 106), width=.1, peak=.5, veins=0),
    lambda: simple((92, 150, 58), width=.46, peak=.4, tip=.8, teeth=7, depth=.055, veins=5, size=1.05),
    lambda: pinnate((66, 126, 54), 2, .36, width=.6, peak=.45, teeth=12, depth=.03, veins=6),
    lambda: simple((112, 160, 68), width=.36, peak=.5, tip=1.1, veins=7),
    hibiscus,
    lambda: simple((106, 160, 64), width=.58, peak=.62, tip=.9, arc=.14, veins=9, size=1.1),
    lambda: simple((88, 152, 68), width=.78, peak=.28, tip=1.35, heart=.12, arc=.28, veins=6, size=.92, at=.3),
    lambda: simple((92, 158, 58), width=.68, peak=.45, tip=1.2, teeth=16, depth=.035, veins=7, size=1.02, at=.14),
    peony,
    lambda: simple((102, 158, 54), width=.33, peak=.48, tip=1.05, teeth=22, depth=.025, start=.45, veins=7),
    lambda: simple((98, 152, 62), width=.62, peak=.68, tip=.75, veins=6, size=1.02),
    lambda: dissected((118, 162, 84), 4, .2, silky=True),
    lambda: simple((108, 168, 70), width=.28, peak=.5, tip=1.1, teeth=18, depth=.035, veins=8),
    # Seed leaves: oval, round, slim, wide, paddle and notched.
    lambda: cotyledon((134, 172, 84), .52, .55, .86),
    lambda: cotyledon((130, 170, 86), .82, .55, .74),
    lambda: cotyledon((138, 172, 92), .22, .5, .92),
    lambda: cotyledon((124, 166, 76), .62, .6, 1.02),
    lambda: cotyledon((132, 170, 86), .4, .7, .86),
    lambda: cotyledon((126, 166, 82), .72, .62, .82),
]

# ---- Buds ---------------------------------------------------------------
STEM, SEPAL = (136, 147, 78), (128, 152, 76)
UP = (0, -1)


def drop(c, base, angle, length, width, color, peak=.42, tip=1., folds=2, edge=.76):
    color = A(color, float)
    t = np.linspace(0, 1, 120)
    a = .62
    w = t ** a * (1 - t) ** (a * (1 - peak) / peak * tip)
    w = w / w.max() * width / 2 / length
    shape = np.concatenate([np.stack([w, t], 1), np.stack([-w, t], 1)[::-1]])
    v = (np.sin(rad(angle)), -np.cos(rad(angle)))
    deep = color * A([.74, .64, .68]) if color[0] > color[1] else color * A([.66, .7, .72])
    c.paint(place(shape, base, angle, length), deep, np.minimum(color * 1.1 + 16, 255), v, edge, streak=.055)
    for i in range(folds):
        side = -1 if i % 2 else 1
        q = width / length
        fold = place(curve([side * q * .3, .12], [side * q * .36, .6], [-side * q * .06, .96]), base, angle, length)
        c.shade([fold], .03 * min(1, length * 1.4), .3)
        c.line(fold, color * .6, .006, .5, .5)


def calyx(c, base, angle, length, width, color=SEPAL, count=3):
    for a in ((-1, 1, 0) if count == 3 else (-1, 1)):
        o = A(base) + A([a * width * .2 * np.cos(rad(angle)), a * width * .2 * np.sin(rad(angle))])
        drop(c, o, angle + a * 24, length * (1 if a else .88), width * .42, color, peak=.36, tip=1.2, folds=0)
    drop(c, place([[0, -.35]], base, angle, length)[0], angle, length * .62, width * .5, A(color) * .95, folds=0)


def bud(c, base, angle, length, width, color, sepal=SEPAL, cover=.45, **kw):
    drop(c, base, angle, length, width, color, **kw)
    calyx(c, base, angle, length * cover, width, sepal)


def single(length, width, color, sepal=SEPAL, cover=.5, **kw):
    c = Cell()
    c.line([(.5, .99), (.5, .84)], STEM, .03)
    bud(c, (.5, .86), 0, length, width, color, sepal, cover, **kw)
    return c


def umbel(color, sepal, items, stalk=STEM, **kw):
    c = Cell()
    for x, y, a, l, w in items:
        base = (x, y)
        c.line(curve((.5, .99), ((.5 + x) / 2, y + .05), base), stalk, .018)
    for x, y, a, l, w in items:
        bud(c, (x, y), a, l, w, color, sepal, **kw)
    return c


def cluster(color, green, points, size):
    c = Cell()
    for x, y in points:
        c.line(curve((.5, .99), (.5, y + .12), (x, y)), STEM, .013)
    for i, (x, y) in enumerate(sorted(points, key=lambda p: p[1])):
        tint = A(color) * (1 - .5 * (i % 4 == 3)) + A(green) * .5 * (i % 4 == 3)
        drop(c, (x, y + size * .4), rng.uniform(-25, 25), size, size * .82, tint, peak=.52, tip=.8, folds=1)
    return c


def composite(color, width, height, bracts, tips):
    """Daisy family: a green involucre with ray tips just showing."""
    c = Cell()
    c.line([(.5, .99), (.5, .8)], STEM, .034)
    for a in np.linspace(-1, 1, tips):
        drop(c, (.5 + a * width * .3, .58), a * 24, height * .62, width / tips * 1.9, color, tip=.8, folds=1)
    drop(c, (.5, .88), 0, height * .86, width, SEPAL, peak=.42, tip=.5, folds=0)
    for row in range(3):
        for a in np.linspace(-1, 1, bracts - row):
            drop(c, (.5 + a * width * (.2 + .04 * row), .87 - .02 * row), a * (40 - 9 * row), height * (.5 + .13 * row), width * .28,
                 A(SEPAL) * (.9 + .07 * row), tip=1.2, folds=0)
    return c


def hairs(c, count, color=(238, 240, 230), spread=.03):
    ys, xs = np.nonzero((c.a > .6) & (c.a <= 1.1))
    for i in rng.integers(0, len(ys), count):
        p = A([xs[i], ys[i]]) / N
        out = p - A([.5, .5])
        c.line([p, p + out / (np.linalg.norm(out) + .01) * spread + rng.normal(0, .008, 2)], color, .0035, .75)
    return c


def poppy():
    c = Cell()
    c.line(curve((.5, .99), (.5, .16), (.42, .2)), STEM, .026)
    drop(c, (.4, .2), 188, .58, .36, (122, 148, 86), peak=.45, tip=.7, folds=0)
    drop(c, (.4, .25), 188, .46, .1, (236, 92, 60), tip=.9, folds=0)     # the red petals show at the seam
    return hairs(c, 260, (170, 184, 140))


def pasque():
    c = Cell()
    c.line(curve((.5, .99), (.52, .1), (.42, .2)), STEM, .026)
    drop(c, (.41, .2), 190, .62, .36, (150, 94, 140), peak=.45, tip=.8)
    for a in (-24, 0, 24):
        drop(c, (.42, .17), 190 + a, .34, .1, (140, 152, 112), folds=0)
    return hairs(c, 420)


def magnolia():
    c = single(.74, .34, (244, 230, 208), (150, 140, 112), .52, peak=.42, tip=.9)
    return hairs(c, 200, (206, 198, 172), .016)


def nodding(color, extra=None):
    """Violets hold a pointed bud sideways on a hooked stalk, with a short spur."""
    c = Cell()
    c.line(curve((.5, .99), (.54, .12), (.36, .2)), STEM, .022)
    drop(c, (.3, .24), 118, .6, .27, color, peak=.45)
    if extra:
        drop(c, (.4, .34), 120, .4, .1, extra, folds=0)
    drop(c, (.36, .29), 298, .2, .13, color, folds=0)
    for a in (-22, 14):
        drop(c, (.31, .24), 118 + a, .32, .11, SEPAL, folds=0)
    return c


def forsythia():
    c = Cell()
    wood = (150, 118, 78)
    c.line([(.5, .99), (.5, .8)], wood, .036)
    for base, a, l in (((.42, .84), -17, .6), ((.58, .84), 17, .6), ((.5, .82), 0, .74)):
        bud(c, base, a, l, .19, (250, 208, 58), (150, 152, 70), .34, peak=.45)
    return c


def arbutus():
    c = Cell()
    pts = ((.3, .36, 196), (.68, .36, 166), (.48, .3, 180))
    c.line(curve((.5, .99), (.52, .1), (.46, .16)), STEM, .022)
    for x, y, a in pts:
        c.line(curve((.48, .14), (x, .14), (x, y)), STEM, .016)
        drop(c, (x, y - .02), a, .36, .22, (240, 196, 184), peak=.42, tip=.55)
        drop(c, (x, y - .02), a, .12, .13, (190, 110, 104), folds=0)
    return c


def pomegranate():
    c = single(.74, .36, (240, 104, 74), (214, 78, 56), .7, peak=.38, tip=.7)
    return c


def scatter(n, cx, cy, rx, ry, top=1.):
    pts = []
    for i in range(n):
        r, a = np.sqrt((i + .5) / n), i * 2.39996
        x, y = r * np.cos(a), r * np.sin(a)
        pts.append((cx + x * rx * (1 - (1 - top) * (.5 - y / 2)), cy + y * ry))
    return pts


THREE = ((.26, .5, -20, .4, .25), (.75, .5, 20, .4, .25), (.5, .42, 0, .4, .25))
SLIM = ((.4, .8, -24, .64, .19), (.6, .8, 24, .64, .19), (.5, .8, 0, .72, .2))
RED = (168, 92, 82)
BUDS = [
    lambda: umbel((160, 104, 128), (140, 118, 104), THREE, cover=.3, tip=.6),
    lambda: umbel((240, 140, 156), RED, THREE, cover=.42, tip=.6),
    lambda: cluster((248, 206, 70), (170, 170, 70), scatter(17, .5, .38, .3, .24), .17),
    lambda: umbel((224, 74, 112), (150, 58, 60), ((.3, .62, -26, .36, .29), (.7, .6, 26, .36, .29), (.5, .46, 0, .4, .32)), (140, 104, 76), cover=.45, tip=.5),
    pomegranate,
    lambda: umbel((246, 240, 228), SEPAL, THREE, cover=.24, tip=.55, edge=.7),
    lambda: single(.78, .34, (232, 82, 130), cover=.72),
    lambda: umbel((246, 236, 226), SEPAL, THREE + ((.38, .66, -34, .28, .19),), cover=.4, tip=.55, edge=.7),
    lambda: umbel((240, 226, 232), SEPAL, ((.32, .62, -22, .44, .23), (.66, .56, 18, .5, .25)), cover=.22, tip=.6, edge=.7),
    lambda: cluster((240, 230, 200), (150, 166, 96), [(x, y) for x, y in scatter(18, .5, .42, .3, .34, .5)], .13),
    arbutus,
    lambda: composite((248, 204, 48), .44, .72, 7, 7),
    lambda: composite((250, 196, 46), .66, .66, 9, 9),
    lambda: composite((248, 240, 236), .42, .56, 7, 7),
    poppy,
    lambda: nodding((132, 112, 208)),
    lambda: composite((240, 116, 118), .5, .64, 7, 6),
    lambda: umbel((132, 158, 230), SEPAL, ((.3, .56, -24, .42, .2), (.7, .5, 20, .42, .2), (.5, .36, 0, .34, .15)), cover=.52),
    lambda: nodding((112, 66, 140), (244, 218, 120)),
    lambda: single(.8, .38, (208, 48, 80), cover=.62),
    lambda: umbel((240, 130, 172), (160, 112, 74), SLIM, (150, 118, 78), cover=.3),
    lambda: single(.8, .34, (206, 150, 206), cover=.62, tip=.8),
    magnolia,
    lambda: cluster((168, 124, 200), (140, 120, 150), scatter(30, .5, .42, .28, .38, .25), .12),
    lambda: cluster((156, 182, 230), (172, 194, 124), scatter(26, .5, .4, .38, .24), .15),
    lambda: single(.66, .56, (240, 142, 160), cover=.62, peak=.5, tip=.55),
    forsythia,
    lambda: umbel((242, 124, 142), (150, 146, 80), SLIM, (150, 118, 78), cover=.34),
    pasque,
    lambda: single(.62, .32, (236, 88, 150), cover=.4, tip=.7),
]


# ---- Seeds --------------------------------------------------------------
def seed(color, length=.7, width=.4, peak=.45, tip=1., ridges=0, stripes=None, dots=0, count=1, extra=None):
    """Seeds lie at the same slant as the original one, resting on the soil."""
    c = Cell()
    spots = {1: [((.5, .5), 42)], 2: [((.34, .56), 30), ((.68, .5), 58)], 3: [((.32, .64), 20), ((.7, .62), 65), ((.5, .34), 42)]}[count]
    size = {1: 1., 2: .68, 3: .56}[count]
    for center, angle in spots:
        l, w = length * size, width * size
        base = place([[0, -.5]], center, angle, l)[0]
        if extra:
            extra(c, center, angle, l, w)
        drop(c, base, angle, l, w, color, peak=peak, tip=tip, folds=0)
        for i in range(ridges):
            x = (i - (ridges - 1) / 2) / max(1, ridges) * 1.5 * w / l
            c.line(place(curve([x * .3, .08], [x * 1.1, .5], [x * .25, .92]), base, angle, l), stripes or A(color) * .66, .012 if stripes else .008, .8)
        for _ in range(dots):
            t, x = rng.uniform(.15, .85), rng.uniform(-.38, .38)
            p = place([[x * w / l * np.sin(np.pi * t), t]], base, angle, l)[0]
            c.line([p, p + .006], A(color) * .62, .016, .7)
        glint = place(curve([-.2 * w / l, .35], [-.27 * w / l, .55], [-.14 * w / l, .72]), base, angle, l)
        c.line(glint, np.minimum(A(color) * 1.3 + 60, 255), .02, .5)
    return c


def wing(color, wide):
    def draw(c, center, angle, l, w):
        base = place([[0, -.62]], center, angle, l)[0]
        drop(c, base, angle, l * 1.24, w * wide, color, tip=.7, folds=0)
    return draw


def pappus(color, spread, feathery=False):
    def draw(c, center, angle, l, w):
        top = place([[0, .45]], center, angle, l)[0]
        if feathery:
            path = curve(top, top + A([.1, -.2]), top + A([.26, -.2]))
            c.line(path, (176, 160, 130), .008)
            for p in path[3:]:
                for s in (-1, 1):
                    c.line([p, p + A([.03, s * .05 - .03])], color, .004, .8)
            return
        tip = place([[0, 1.05]], center, angle, l)[0]
        c.line([top, tip], (176, 166, 140), .008)
        for a in np.linspace(-75, 75, 19):
            c.line([tip, place([[0, 1]], tip, angle + a, spread)[0]], color, .005, .85)
    return draw


BROWN = (168, 120, 74)


def water(tail=.62):
    """Clear water: the paper shows through, light gathers low and one window reflects."""
    c = Cell()
    t = np.linspace(0, 1, 200)
    round_, neck = np.sqrt(np.clip(1 - ((t - .34) / .34) ** 2, 0, 1)), np.clip((1 - t) / .66, 0, 1)
    w = .33 * np.where(t < .34, round_, np.sin(np.pi / 2 * neck) ** (1 + tail))
    shape = place(np.concatenate([np.stack([w, t], 1), np.stack([-w, t], 1)[::-1]]), (.5, .95), 0, .9) * N
    mask = np.zeros((N, N), np.uint8)
    cv2.fillPoly(mask, [np.round(shape * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    d = cv2.distanceTransform((mask > 127).astype(np.uint8), cv2.DIST_L2, 5)
    x, y = XX / N, YY / N
    rim = np.exp(-d / (N * .022))
    shade = np.clip(1 - np.hypot((x - .44) / .3, (y - .5) / .3), 0, 1)  # the sky, upside down
    light = np.exp(-(((x - .56) / .13) ** 2 + ((y - .8) / .07) ** 2))
    amount = np.clip(.3 + .52 * rim + .26 * shade - .16 * light, .1, .88)
    color = A([126, 176, 208]) * (1 - rim[..., None]) + A([58, 108, 146]) * rim[..., None]
    color = color * (1 - light[..., None]) + 255 * light[..., None]
    c.over(cv2.GaussianBlur(mask, (0, 0), 1.4).astype(np.float32) / 255 * (amount + .35 * light), np.clip(color, 0, 255))
    window = np.exp(-(((x - .4) * .94 + (y - .56) * .34) / .022) ** 2 - (((y - .56) * .94 - (x - .4) * .34) / .06) ** 2)
    c.over((window * .95).astype(np.float32), A([255, 255, 255.]))
    return c


SEEDS = [
    lambda: seed((62, 48, 44), .56, .4, tip=.7, count=2),
    lambda: seed((206, 172, 124), .66, .56, tip=.7, ridges=1),
    lambda: seed((176, 132, 86), .8, .34, tip=.8, ridges=2),
    lambda: seed((186, 142, 94), .72, .5, tip=1., ridges=1, dots=34),
    lambda: seed((206, 70, 84), .62, .42, tip=1.1, count=3),
    lambda: seed((232, 216, 176), .72, .46, tip=1.1, ridges=2),
    lambda: seed((206, 172, 122), .6, .38, tip=1., count=3),
    lambda: seed((92, 60, 44), .74, .42, peak=.4, tip=1.2),
    lambda: seed((236, 222, 184), .74, .4, tip=1.2, ridges=1),
    lambda: seed((160, 120, 84), .84, .36, tip=.9, ridges=4),
    lambda: seed((156, 102, 66), .5, .32, tip=1., count=3),
    lambda: seed((150, 122, 84), .4, .13, tip=1., ridges=2, extra=pappus((214, 212, 204), .28)),
    lambda: seed((66, 60, 58), .82, .44, peak=.4, tip=1.1, ridges=4, stripes=(232, 226, 212)),
    lambda: seed((196, 172, 124), .6, .28, tip=.9, ridges=2, count=3),
    lambda: seed((92, 78, 82), .44, .36, tip=.7, dots=12, count=3),
    lambda: seed((142, 96, 62), .5, .38, tip=.8, count=3),
    lambda: seed((146, 124, 90), .84, .28, peak=.4, tip=.8, ridges=3),
    lambda: seed((158, 98, 52), .74, .38, tip=1.1),
    lambda: seed((186, 140, 82), .52, .34, tip=1., count=3),
    lambda: seed((204, 164, 112), .62, .4, tip=1.1, count=2),
    lambda: seed((160, 116, 70), .54, .18, tip=.9, count=3, extra=wing((212, 184, 134), 1.7)),
    lambda: hairs(seed((116, 88, 66), .62, .5, tip=.7, count=2), 160, (206, 178, 132), .05),
    lambda: seed((206, 66, 50), .66, .52, tip=.7),
    lambda: seed((146, 98, 58), .74, .2, tip=.9, extra=wing((196, 154, 100), 1.9)),
    lambda: seed((164, 124, 78), .4, .18, tip=.9, count=3, extra=wing((206, 174, 124), 1.5)),
    lambda: seed((52, 48, 60), .6, .5, tip=.6, count=2),
    lambda: seed((160, 106, 58), .76, .22, tip=.9, extra=wing((204, 160, 98), 1.7)),
    lambda: seed((156, 112, 68), .54, .18, tip=.9, count=3, extra=wing((208, 178, 128), 1.7)),
    lambda: seed((150, 122, 88), .4, .16, tip=1., extra=pappus((232, 230, 224), .3, True)),
    lambda: seed((110, 76, 56), .52, .44, tip=.7, dots=10, count=3),
    water,
]


# ---- Washes over the detailed paintings ---------------------------------
def thin(art, strength=1., size=1.):
    """Redraw a painting with a fine pen, washes, and light falling from the upper left."""
    art = np.asarray(art.convert('RGBA')).astype(np.float32)
    h, w = art.shape[:2]
    k = 4
    a = art[..., 3] / 255
    weight = cv2.GaussianBlur(a, (0, 0), 3)[..., None] + 1e-4
    spread = cv2.GaussianBlur(art[..., :3] * a[..., None], (0, 0), 3) / weight
    rgb = np.where(a[..., None] > .6, art[..., :3], spread)            # no dark fringe at the edge
    big = cv2.resize(rgb.clip(0, 255).astype(np.uint8), (w * k, h * k), interpolation=cv2.INTER_CUBIC)
    alpha = cv2.resize(a, (w * k, h * k), interpolation=cv2.INTER_CUBIC).clip(0, 1)
    pick = int(art.sum()) % 6
    pool, fine = (cv2.resize(field, (w * k, h * k)) for field in (WASH[pick], WASH[(pick + 1) % 6]))
    detail = cv2.cvtColor(cv2.GaussianBlur(big, (0, 0), 1.6), cv2.COLOR_RGB2GRAY).astype(np.float32)
    drawing = np.clip((cv2.GaussianBlur(detail, (0, 0), 7) - detail - 3) / 30, 0, 1)
    solid = (alpha > .5).astype(np.uint8)
    inside = cv2.distanceTransform(solid, cv2.DIST_L2, 5)
    contour = np.exp(-((inside - 1.7) / 1.25) ** 2) * np.clip(.86 + .16 * fine, .5, 1) * solid
    # Every form turns: a broad dome gives each flower, bud or fruit one lit and one shaded side.
    broad = cv2.GaussianBlur(alpha, (0, 0), w * k * .11)
    gx, gy = cv2.Sobel(broad, cv2.CV_32F, 1, 0, ksize=5), cv2.Sobel(broad, cv2.CV_32F, 0, 1, ksize=5)
    turn = (.6 * gx + .8 * gy)
    turn = np.clip(turn / (np.percentile(np.abs(turn[solid > 0]), 92) + 1e-6), -1, 1) if solid.any() else turn
    smooth = cv2.edgePreservingFilter(big, flags=cv2.RECURS_FILTER, sigma_s=12, sigma_r=.28)
    smooth = cv2.GaussianBlur(smooth, (0, 0), 1.3)
    lab = cv2.cvtColor(smooth.astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    lab[..., 0] = 60 + (lab[..., 0] - 60) * 1.16                       # deeper folds
    lab[..., 0] = np.clip(lab[..., 0] + np.where(turn > 0, 5, 15) * turn, 8, 99)
    leafy = np.clip((-lab[..., 1] - 4) / 14, 0, 1) * np.clip(lab[..., 2] / 20, 0, 1)
    tint = np.hypot(lab[..., 1], lab[..., 2])
    rim = np.exp(-np.maximum(inside - 1, 0) / 3.4) * solid
    dark = np.clip((94 - lab[..., 0]) / 60, 0, 1)
    # How much pigment stays on the paper: more in shade, at the edge and in wet pools.
    depth = np.clip(.44 + .62 * dark + .1 * pool + .05 * fine + .1 * rim, .2, 1)
    depth = depth * strength + (1 - strength) * np.clip(depth + .25, 0, 1)
    pigment = lab.copy()
    pigment[..., 0] = np.clip(lab[..., 0] - 5, 16, 94)
    pigment[..., 0] += 2.5
    pigment[..., 1:] *= 1.06 - .16 * leafy[..., None]                  # clear and lively, greens a little calmer
    pigment[..., 1] += .8 + 1.5 * leafy
    pigment[..., 2] += 1.5 + 2 * leafy
    pigment = cv2.cvtColor(pigment.astype(np.float32), cv2.COLOR_LAB2RGB).clip(0, 1) * 255
    out = A([255, 251, 243], np.float32) * (1 - depth[..., None]) + pigment * depth[..., None]
    ink = cv2.GaussianBlur(pigment, (0, 0), 4) * .5 + INK * .2
    pale = np.clip(1 - tint / 22, 0, 1)                                # white petals live by their line
    line = np.clip(.62 * drawing + (.42 + .14 * pale) * contour, 0, .72)[..., None]
    out = out * (1 - line) + ink * line
    size = (round(w * size), round(h * size))
    small = cv2.resize(np.dstack([out * alpha[..., None], alpha * 255]).astype(np.float32), size, interpolation=cv2.INTER_AREA)
    rgb = small[..., :3] / np.maximum(small[..., 3:] / 255, 1e-3)
    return Image.fromarray(np.dstack([rgb, small[..., 3]]).clip(0, 255).round().astype(np.uint8))


def rewash(name, columns, rows, size=1.):
    art = Image.open(f'{SOURCE}{name}.webp').convert('RGBA')
    w, h = art.width // columns, art.height // rows
    W, H = round(w * size), round(h * size)
    out = Image.new('RGBA', (columns * W, rows * H))
    for i in range(columns * rows):
        x, y = i % columns * w, i // columns * h
        cell = thin(art.crop((x, y, x + w, y + h)), size=size)
        out.paste(brighten(cell) if name == 'fruit' else cell, (i % columns * W, i // columns * H))
    out.save(f'{OUT}{name}.webp', quality=86, method=6)


# ---- A porcelain pot with one lavender brush stroke ------------------------
def ellipse(cx, cy, rx, ry, a=0, b=360, n=90):
    t = rad(np.linspace(a, b, n))
    return np.stack([cx + rx * np.cos(t), cy + ry * np.sin(t)], 1)


def filled(c, shape, color, amount):
    mask = np.zeros((N, N), np.uint8)
    cv2.fillPoly(mask, [np.round(A(shape) * N * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    c.over(cv2.GaussianBlur(mask, (0, 0), 1.6).astype(np.float32) / 255 * amount, np.clip(color, 0, 255))


def pot():
    """Wide and low, so it looks able to carry the plant."""
    c = Cell()
    side = curve((.84, .2), (.83, .56), (.69, .725))
    left = side.copy()
    left[:, 0] = 1 - left[:, 0]
    foot = curve((.31, .725), (.5, .768), (.69, .725), 20)
    body = np.concatenate([left, foot, side[::-1], ellipse(.5, .2, .34, .068, 0, -180)])
    u = (XX / N - .16) / .68
    fall = .12 * np.clip(.16 - u, 0, 1) / .16 + .95 * np.clip((u - .36) / .46, 0, 1) ** 1.5 - .3 * np.clip((u - .86) / .14, 0, 1)
    fall = (fall + .3 * np.exp(-((YY / N - .27) / .045) ** 2) + .16 * np.clip((YY / N - .56) / .18, 0, 1) + .04 * WASH[2])[..., None].clip(0, 1)
    filled(c, body, A([253, 247, 232]) * (1 - fall) + A([190, 166, 138]) * fall, 1)
    form = c.a.copy()
    x = np.linspace(.1, .9, 80)                                          # the stroke fades as the brush dries
    low = curve((.1, .435), (.5, .53), (.9, .42), 80)[:, 1]
    band = np.concatenate([np.stack([x, low - .042 - .012 * np.sin(9 * x)], 1), np.stack([x, low + .05 + .014 * np.sin(13 * x + 1)], 1)[::-1]])
    dry = np.clip(.82 - .4 * XX / N + .16 * WASH[4] + .08 * GRAIN[1], .08, .9)
    filled(c, band, A([176, 148, 206]) * (1 - .3 * fall) * (1 + .02 * PAPER[..., None]), dry * form)
    filled(c, ellipse(.5, .2, .34, .068), A([250, 241, 222]) * np.ones((N, N, 1)), 1)
    soil = (.72 + .14 * WASH[5] - .9 * (XX / N - .5))[..., None].clip(.3, 1)     # the rim shades the near-light side
    filled(c, ellipse(.5, .206, .295, .053), A([206, 180, 148]) * (1 - soil) + A([92, 68, 50]) * soil, 1)
    for q in np.linspace(.29, .66, 11):                                   # hatching on the shaded wall
        edge = np.interp(q, side[:, 1], side[:, 0]) - .02
        c.line([(edge - .1 - .03 * np.sin(9 * q), q + .035), (edge, q)], INK, .0036, .2)
    ink = INK
    for path in (left, side, foot, ellipse(.5, .2, .34, .068), ellipse(.5, .206, .295, .053, 175, 365)):
        c.line(path, ink, .006, .6)
    return c


def ground():
    """The pot's shadow, cast to the lower right: dark where it touches, soft far away."""
    c = Cell()
    x, y = XX / N, YY / N
    cast = np.exp(-(((x - .59) / .2) ** 2 + ((y - .815 - .05 * (x - .5)) / .02) ** 2) ** 1.3)
    touch = np.exp(-(((x - .515) / .1) ** 2 + ((y - .812) / .012) ** 2) ** 1.4)
    c.over(np.clip(.42 * cast + .5 * touch + .03 * WASH[3] * cast, 0, .8).astype(np.float32),
           A([150, 128, 104], np.float32) * np.ones((N, N, 1), np.float32))
    for q, l in ((.80, .1), (.812, .15), (.824, .12)):                    # three pen strokes ground it
        c.line([(.62, q), (.62 + l, q + .006)], INK, .0026, .32)
    c.line([(.3, .823), (.385, .826)], INK, .0026, .32)
    return c


def growth():
    out = Image.new('RGBA', (960, 960))
    for i, make in enumerate((pot, ground)):
        art = np.asarray(make().tile(320)).astype(np.float32)
        art = Image.fromarray(by_hand(art, np.random.default_rng(40 + i), wobble=.3).round().astype(np.uint8))
        out.paste(art.crop((4, 4, 316, 316)), (i * 320 + 4, 4))
    out.save(f'{OUT}growth.webp', quality=88, method=6)


def watering():
    """Keep the blue can where garden-art.js crops it, pouring clear drops into the pot."""
    art = Image.open(SOURCE + 'watering-pot.webp').convert('RGBA')
    can = np.asarray(art).copy()
    can[199:] = 0
    # Repaint the rose without the old cartoon drops that crossed its rim.
    k, box = 8, (140, 90, 240, 205)
    part = cv2.resize(can[box[1]:box[3], box[0]:box[2]], None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    keep = np.zeros(part.shape[:2], np.uint8)
    cv2.ellipse(keep, (326, 325), (90, 162), -6, 0, 360, 255, -1, cv2.LINE_AA)
    keep[:, 340:] = 255
    mend = np.zeros_like(keep)
    cv2.fillPoly(mend, [np.array([[225, 330], [322, 312], [330, 400], [300, 470], [240, 440]])], 255)
    mend &= keep
    face = part.copy()
    cv2.ellipse(face, (326, 325), (90, 162), -6, 0, 360, (238, 214, 184, 255), -1, cv2.LINE_AA)
    cv2.ellipse(face, (322, 325), (69, 134), -6, 0, 360, (150, 178, 220, 255), -1, cv2.LINE_AA)
    for hole in ((282, 366), (322, 356), (303, 411)):
        cv2.ellipse(face, hole, (9, 13), 0, 0, 360, (26, 34, 52, 255), -1, cv2.LINE_AA)
    part = np.where(cv2.GaussianBlur(mend, (0, 0), 2)[..., None] > 100, face, part)
    part[..., 3] = (part[..., 3].astype(np.float32) * keep / 255).astype(np.uint8)
    can[box[1]:box[3], box[0]:box[2]] = cv2.resize(part, (100, 115), interpolation=cv2.INTER_AREA)
    can[:, :box[0]] = 0
    out = Image.new('RGBA', art.size)
    out.alpha_composite(ground().tile().resize((330, 330), Image.LANCZOS), (0, 104))
    cup = by_hand(np.asarray(pot().tile(320)).astype(np.float32), np.random.default_rng(40), wobble=.3)
    out.alpha_composite(Image.fromarray(cup.round().astype(np.uint8)).resize((250, 250), Image.LANCZOS), (21, 182))
    drop = water(.1).tile()
    spray = np.random.default_rng(3)
    for i in range(30):
        u, lane = (i + spray.uniform(0, 1)) / 30, spray.uniform(-1, 1)
        reach = 26 - 14 * lane
        x, y = 176 - reach * u, 131 + 14 * lane + 20 * u + (66 - 14 * lane) * u * u
        size = spray.uniform(6, 12)
        lean = np.degrees(np.arctan2(reach, 20 + 132 * u))
        one = drop.resize((max(3, int(size * .8)), int(size * (1.1 + .5 * u))), Image.LANCZOS).rotate(-lean, expand=True, resample=Image.BICUBIC)
        out.alpha_composite(one, (int(x - one.width / 2), int(y - one.height / 2)))
    out.alpha_composite(thin(Image.fromarray(can)))
    out.save(f'{OUT}watering-pot.webp', quality=90, method=6)


def sheet(name, cells, CELL=CELL):
    rows = -(-len(cells) // 6)
    out = Image.new('RGBA', (6 * CELL, rows * CELL))
    for i, make in enumerate(cells):
        art = make()
        art = art if isinstance(art, Image.Image) else art.tile(CELL)
        art = art.resize((CELL, CELL), Image.LANCZOS) if art.width != CELL else art
        if name != 'leaves' and make is not water:
            art = brighten(thin(art, .85))
        gutter = 3                       # clear edges, so a scaled cell never shows its neighbor
        out.paste(art.crop((gutter, gutter, CELL - gutter, CELL - gutter)), (i % 6 * CELL + gutter, i // 6 * CELL + gutter))
    out.save(f'{OUT}{name}.webp', quality=86, method=6)


def field(own, w, h, cells):
    noise = cv2.resize(own.normal(0, 1, (cells[1], cells[0])).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    return noise / (noise.std() + 1e-6)


def by_hand(cell, own, stroke=None, wobble=1.):
    """What a machine-clean cell lacks: an unsteady contour, brush strokes and paper tooth."""
    h, w = cell.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    amount = w * .0075 * wobble
    dx = amount * (field(own, w, h, (5, 5)) + .45 * field(own, w, h, (13, 13)))
    dy = amount * (field(own, w, h, (5, 5)) + .45 * field(own, w, h, (13, 13)))
    edge = np.clip(np.minimum.reduce([x, y, w - 1 - x, h - 1 - y]) / (w * .06), 0, 1)
    premult = cell.copy()
    premult[..., :3] *= cell[..., 3:] / 255
    premult = cv2.remap(premult, x + dx * edge, y + dy * edge, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT).clip(0, 255)
    alpha = premult[..., 3:]
    rgb = premult[..., :3] / np.maximum(alpha / 255, 1e-3)
    lab = cv2.cvtColor((rgb / 255).clip(0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)
    tooth = cv2.GaussianBlur(own.normal(0, 1, (h, w)).astype(np.float32), (0, 0), .8)
    lab[..., 0] += 1.5 * tooth / tooth.std() + 1.7 * field(own, w, h, (9, 9))
    if stroke == 'along':                                              # strokes follow the leaf from base to tip
        u, v = (x - y) / w, (x + y) / w
        streak = .6 * field(own, 256, 32, (34, 9)) + .5 * field(own, 256, 32, (75, 14))
        lab[..., 0] += 1.5 * cv2.remap(streak, ((v * .5) * 255).astype(np.float32), ((u + 1) * 15.5).astype(np.float32), cv2.INTER_LINEAR)
    if stroke == 'radial':                                             # and run outward on a petal
        angle, reach = np.arctan2(y - h * .52, x - w * .5), np.hypot(x - w * .5, y - h * .52) / w
        streak = .7 * field(own, 720, 32, (70, 7)) + .5 * field(own, 720, 32, (150, 9))
        lines = cv2.remap(streak, ((angle / 6.2832 + .5) * 719).astype(np.float32), (reach * 44).clip(0, 31).astype(np.float32), cv2.INTER_LINEAR)
        lab[..., 0] += 2.3 * lines * np.clip(reach * 5 - .5, 0, 1)
        lab[..., 1] -= .9 * lines * np.clip(reach * 5 - .5, 0, 1)
    out = cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2RGB).clip(0, 1) * 255
    return np.dstack([out, alpha[..., 0]])


def sunlit(rgb):
    """A bright morning rather than an aged page: clear petals and fresh leaves, never neon.
    Wood, soil and clay stay as they are. Takes and returns RGB from 0 to 255."""
    lab = cv2.cvtColor((rgb / 255).clip(0, 1).astype(np.float32), cv2.COLOR_RGB2LAB)
    light, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    chroma, hue = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
    leaf = np.clip((hue - 88) / 12, 0, 1) * np.clip((165 - hue) / 15, 0, 1) * np.clip((chroma - 6) / 8, 0, 1)
    wood = np.clip((hue - 48) / 10, 0, 1) * np.clip((92 - hue) / 8, 0, 1) * np.clip((66 - light) / 14, 0, 1)
    petal = (1 - leaf) * (1 - wood) * np.clip((chroma - 3) / 7, 0, 1)
    glow = 1 + .3 * petal * np.clip((78 - chroma) / 40, 0, 1) + .14 * leaf
    pink = petal * np.clip((58 - np.abs((hue - 10 + 180) % 360 - 180)) / 22, 0, 1) * np.clip((light - 52) / 14, 0, 1)
    lab[..., 0] = 100 - (100 - light) * (1 - .17 * petal - .19 * leaf)
    lab[..., 1] = a * glow - 6 * leaf + 3 * pink
    lab[..., 2] = b * glow + 2 * leaf - np.minimum(9, .5 * np.maximum(b, 0)) * pink
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB).clip(0, 1) * 255


def brighten(art):
    """Apply sunlit to a finished picture and keep its transparency."""
    art = np.asarray(art.convert('RGBA')).astype(np.float32)
    return Image.fromarray(np.dstack([sunlit(art[..., :3]), art[..., 3]]).round().astype(np.uint8))


def second_tone(name, columns, rows, shift, petals=False):
    """A second tint of a finished sheet. garden-art.js blends the two differently for each
    leaf and flower, so no two on a plant match. Petals also differ within every flower."""
    art = np.asarray(Image.open(f'{OUT}{name}.webp').convert('RGBA')).astype(np.float32)
    art[..., :3] = sunlit(art[..., :3])
    h, w = art.shape[0] // rows, art.shape[1] // columns
    base, light = art.copy(), art.copy()
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    angle = np.arctan2(y - h * .5, x - w * .5)
    for i in range(columns * rows):
        area = np.s_[i // columns * h:(i // columns + 1) * h, i % columns * w:(i % columns + 1) * w]
        art[area] = by_hand(art[area], np.random.default_rng(500 + i), 'radial' if petals else 'along')
        base[area], light[area] = art[area], art[area]
        patch = cv2.resize(WASH[i % 6], (w, h))
        lab = cv2.cvtColor(art[area][..., :3] / 255, cv2.COLOR_RGB2LAB)
        own = np.random.default_rng(100 + i)
        tone = np.zeros((h, w), np.float32)
        if petals:                                                     # uneven steps around the flower
            for k in (2, 3, 5):
                tone += own.uniform(.4, .8) * np.sin(k * angle + own.uniform(0, 6.3))
            tone *= np.clip(np.hypot(x - w * .5, y - h * .5) / (w * .22) - .35, 0, 1)
        colorful = np.clip(np.hypot(lab[..., 1], lab[..., 2]) / 14, .25, 1)
        first, other = lab.copy(), lab.copy()
        first[..., 0] += 3.6 * tone - (0 if petals else 3)
        first[..., 1] += 2.6 * tone * colorful
        first[..., 2] += 3.2 * np.roll(tone, w // 6, 1) * colorful
        other[..., 0] += shift[0] - 3 * tone + 1.6 * patch
        other[..., 1] += (shift[1] + 1.4 * patch - 2 * tone) * colorful
        other[..., 2] += (shift[2] + 2.6 * patch + 2 * tone) * colorful
        for target, value in ((base, first), (light, other)):
            target[area][..., :3] = cv2.cvtColor(value.astype(np.float32), cv2.COLOR_LAB2RGB).clip(0, 1) * 255
    Image.fromarray(base.clip(0, 255).round().astype(np.uint8)).save(f'{OUT}{name}.webp', quality=74, method=6)
    return base, light


COMPOUND = {0, 6, 14, 19, 25, 28}                                       # many leaflets: they turn, but never fold as one


CLOSED_FORM = {0, 2, 9, 10, 15, 18, 22, 23, 24, 26, 28, 29}              # clusters, bells and faces cannot open as a cup


def premultiplied(cell):
    out = cell.copy()
    out[..., :3] *= out[..., 3:] / 255
    return out


def sample(cell, sx, sy, keep=1.):
    """Draw a premultiplied cell through new coordinates (0 to 1), wherever keep is positive."""
    h, w = cell.shape[:2]
    got = cv2.remap(cell, (sx * w).astype(np.float32), (sy * h).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT).clip(0, 255)
    return got * np.clip(keep * 268 + .5, 0, 1)[..., None] if isinstance(keep, np.ndarray) else got


def over(under, top):
    return top + under * (1 - top[..., 3:] / 255)


def shaded(got, amount):
    got[..., :3] *= 1 - np.clip(amount, 0, .6)[..., None]
    return got


def cast(top, amount, n):
    return amount * cv2.GaussianBlur(top[..., 3], (0, 0), n * .014) / 255


def below(got):
    """The underside of a leaf is dull and silvery."""
    gray = got[..., :3].mean(2, keepdims=True)
    got[..., :3] = got[..., :3] * .55 + gray * .3 + A([30, 32, 24], np.float32) * got[..., 3:] / 255
    return got


def leaf_poses(i, dark, light, x, y):
    """Second tint, folded along the rib, tip rolled over, from the side, and weathered."""
    n, k = x.shape[0], .7071 / FULL
    t, v = ((x - .08) - (y - .95)) * k, ((x - .08) + (y - .95)) * k      # along the rib, and across it
    look = lambda art, tt, vv, keep: sample(art, .08 + (tt + vv) * .7071 * FULL, .95 + (vv - tt) * .7071 * FULL, keep)
    own = np.random.default_rng(900 + i)
    arc = lambda a: a * np.sin(np.pi * np.clip(t, 0, 1)) + a * .6 * np.clip(t, 0, 1.2) ** 2
    poses = [sample(light, x, y)]
    for pose in range(3):
        if i in COMPOUND:
            squeeze, bend = ((.72, .05), (.6, -.06), (.46, .08))[pose]
            vv = (v - arc(bend)) / squeeze
            got = shaded(look(light if pose == 1 else dark * .5 + light * .5, t, vv, np.ones_like(t)), .14 * (vv > 0))
        elif pose == 0:                                                # one half folds up over the other
            u = v - arc(.035)
            flap = below(look(light, t, -u / (.5 + .1 * np.sin(5 * t + i)), u + .002))
            got = over(shaded(look(dark, t, u / .94, u + .004), cast(flap, .42, n)), shaded(flap, .22 * np.exp(-np.maximum(u, 0) / .012)))
        elif pose == 1:                                                # the tip rolls back softly over an oblique crease
            u = v - arc(-.03)
            line = .74 + own.uniform(-.03, .04) + .3 * u - 2.2 * u ** 2
            back = (line - t) / .8
            flap = below(look(dark, line + back, u + .25 * back, line - t + .002))
            both = dark * .45 + light * .55
            got = over(shaded(look(both, t, u, line - t), cast(flap, .4, n)), shaded(flap, .34 * np.exp(-np.maximum(line - t, 0) / .02) - .06))
        else:                                                          # narrow and bowed, the far edge just showing
            u = v - arc(.1)
            lower = below(look(light, t, u / .17, -u - .008))
            got = over(shaded(lower, np.full_like(u, .1)), shaded(look(dark, t, u / .4, u + .012), .12 * np.exp(-np.abs(u) / .01)))
        poses.append(got)
    # Weathered: a dry russet tip and, on simple leaves, the marks of a caterpillar.
    old = sample(dark * .7 + light * .3, x, y)
    dry = np.clip((t - .74 + .05 * np.sin(38 * v + i)) / .16, 0, 1) * .75
    if i not in COMPOUND:
        for at, side, size in ((.46, own.choice((-1, 1)) * .17, .05), (.62, own.choice((-1, 1)) * .07, .02)):
            d = np.hypot(t - at, v - side) / (size * (1 + .22 * np.sin(2 * np.arctan2(v - side, t - at) + i) + .13 * np.sin(3 * np.arctan2(v - side, t - at) + 2.2 * i)))
            old *= np.clip((d - 1) * size * n + .5, 0, 1)[..., None]
            dry = np.maximum(dry, .8 * np.exp(-((d - 1.1) / .3) ** 2))
    old[..., :3] = old[..., :3] * (1 - dry[..., None]) + (A([150, 108, 62], np.float32) * old[..., 3:] / 255) * dry[..., None]
    return poses + [old]


def flower_poses(i, dark, light, x, y):
    """Second tint, other petals, three-quarter view, profile, and half open."""
    n, own = x.shape[0], np.random.default_rng(700 + i)
    waves = [(k, own.uniform(.03, .06), own.uniform(0, 6.3)) for k in (2, 3, 5)]

    def petals(sx, sy, strength=1.):                                    # longer here, shorter there
        dx, dy = sx - .5, sy - .5
        reach = 1 + strength * sum(a * np.sin(k * np.arctan2(dy, dx) + phase) for k, a, phase in waves)
        return .5 + dx / reach, .5 + dy / reach

    def turned(dx, dy, degrees):
        c, s_ = np.cos(rad(degrees)), np.sin(rad(degrees))
        return .5 + dx * c - dy * s_, .5 + dx * s_ + dy * c

    dx, dy, half = x - .5, y - .5, dark * .5 + light * .5
    if i in CLOSED_FORM:
        return [sample(light, x, y),
                sample(half, *petals(.5 - dx / .9, .5 + dy / .9 - .03, 1.2)),
                shaded(sample(dark, *petals(.5 + dx / .78 + .1 * dy, y)), np.clip(.5 * dx, 0, .2)),
                shaded(sample(light, *petals(.5 - dx / .58, .5 + dy * (1 + .12 * dx))), np.clip(.7 * dx + .06, 0, .26)),
                shaded(sample(dark, *petals(.5 + dx / .62, .5 + (dy - .06) / .84, 1.4)), np.clip(.5 * dx, 0, .2))]
    tilt = dy - .06
    quarter = sample(half, *petals(*turned(dx / (.97 - .22 * tilt), np.where(tilt < 0, tilt / .74, tilt / .46), own.uniform(24, 48)), 1.1))
    c = Cell()
    calyx(c, (.5, .93), 0, .17, .17)
    sepals = premultiplied(np.asarray(thin(c.tile(n)).convert('RGBA')).astype(np.float32))

    def cup(art, width, height, spin, lean=0., inner=0.):
        rise = np.clip((.83 - y) / height, 0, 1.3)                      # petals leave the calyx and flare
        flare = width * (.2 + .8 * np.clip(rise, 0, 1) ** .62)
        px = (dx - lean * rise) / flare
        got = sample(art, *petals(*turned(px * .98, -rise * .5 * np.sqrt(np.clip(1.04 - .35 * px ** 2, 0, 1)), spin), 1.3), .83 - y)
        return shaded(got, .34 * np.exp(-rise / .22) + inner)

    def open_cup(width, height, layers):
        got = cup(dark, width, height, own.uniform(-20, 20), inner=.12)
        for w_, h_, lean, art in layers:
            front = cup(art, width * w_, height * h_, own.uniform(120, 240), lean)
            got = over(shaded(got, cast(front, .3, n)), front)
        return over(shaded(got, cast(sepals, .2, n)), sepals)

    return [sample(light, x, y),
            sample(half, *petals(*turned(dx / .87, dy / .87, own.uniform(26, 58)), 1.4)),
            shaded(quarter, np.clip(.9 * tilt, 0, .2)),
            open_cup(.98, .5, ((.62, .74, -.12, light), (.6, .66, .13, light))),
            open_cup(.6, .6, ((.72, .92, -.06, half), (.66, .8, .08, light)))]


# Buds that grow in bunches, drawn once more as a single bud for the progress strip.
LONE_BUDS = {
    0: lambda: single(.66, .42, (160, 104, 128), (140, 118, 104), .34, tip=.6),
    1: lambda: single(.7, .4, (240, 140, 156), RED, .44, tip=.6),
    2: lambda: single(.6, .44, (248, 206, 70), (170, 170, 70), .5, tip=.7),
    3: lambda: single(.66, .5, (224, 74, 112), (150, 58, 60), .46, tip=.5),
    5: lambda: single(.74, .42, (246, 240, 228), SEPAL, .26, tip=.55, edge=.7),
    7: lambda: single(.68, .46, (246, 232, 226), SEPAL, .42, tip=.55, edge=.7),
    8: lambda: single(.76, .38, (240, 226, 232), SEPAL, .24, tip=.6, edge=.7),
    9: lambda: single(.56, .4, (240, 230, 200), (150, 166, 96), .5, tip=.6, edge=.7),
    10: lambda: single(.62, .46, (240, 176, 172), SEPAL, .34, tip=.6),
    17: lambda: single(.74, .34, (132, 158, 230), SEPAL, .54),
    20: lambda: single(.78, .34, (240, 130, 172), (160, 112, 74), .32),
    23: lambda: single(.7, .32, (168, 124, 200), (140, 120, 150), .36, tip=.7),
    24: lambda: single(.56, .5, (156, 182, 230), (172, 194, 124), .46, tip=.6),
    26: lambda: single(.78, .3, (248, 208, 64), (150, 146, 80), .4),
    27: lambda: single(.76, .38, (242, 124, 142), (150, 146, 80), .36),
}
# One petal of each species: width, widest point, pointedness, notch, ruffle.
PETALS = [(.62, .6, .4, 0, .01), (.64, .62, .36, .1, 0), (.26, .5, .9, 0, 0), (.8, .6, .34, 0, 0), (.8, .64, .34, 0, .05), (.38, .5, .7, 0, 0),
          (.86, .68, .32, .07, .02), (.72, .6, .36, 0, .01), (.36, .5, .8, 0, 0), (.42, .5, .6, 0, 0), (.58, .5, .5, .05, 0), (.2, .7, .3, .05, 0),
          (.3, .45, .95, 0, 0), (.24, .66, .34, 0, 0), (.95, .68, .3, 0, .05), (.7, .64, .36, 0, 0), (.36, .66, .34, .03, 0), (.76, .7, .3, 0, .015),
          (.88, .62, .34, 0, .02), (.88, .62, .34, 0, .015), (.64, .6, .42, 0, .03), (.8, .68, .32, 0, .03), (.5, .62, .45, 0, 0), (.42, .56, .7, 0, 0),
          (.8, .6, .4, 0, 0), (.74, .68, .32, .08, .04), (.3, .5, .8, 0, 0), (.7, .62, .36, 0, .02), (.42, .5, .85, 0, 0), (.8, .66, .32, .13, .01)]


def petal(i, flower, x, y):
    """A single fallen petal in the flower's own colors, base at the foot of the cell."""
    n, own = x.shape[0], np.random.default_rng(300 + i)
    width, peak, point, notch, ruffle = PETALS[i]
    dx, dy = x - .5, y - .5
    reach, seen = np.hypot(dx, dy), flower[..., 3] > 200
    rgb = flower[..., :3] / np.maximum(flower[..., 3:] / 255, 1e-3)
    ring = lambda a, b: np.median(rgb[seen & (reach > a) & (reach < b)], axis=0)
    inner, outer = ring(.16, .25), ring(.32, .44)
    t = (.93 - y) / .86 + .02 * np.sin(5 * x + i)                       # 0 at the claw, 1 at the lip
    u = dx + .035 * np.sin(np.pi * t.clip(0, 1)) * (-1) ** i             # nothing in nature is quite straight
    a = point * peak / (1 - peak)
    top = peak ** a * (1 - peak) ** point
    lip = t + notch * np.exp(-(u / (.13 * width)) ** 2) * (t > .5) + ruffle * np.sin(34 * u + i) * (t > .6) * .6
    half = width / 2 * .86 * np.clip(lip, 0, 1) ** a * np.clip(1 - lip, 0, 1) ** point / top + .016 * np.exp(-(t / .07) ** 2)
    alpha = np.clip((half - np.abs(u)) * n * .7 + .5, 0, 1) * (t > 0) * np.clip(half * 160, 0, 1)
    v = u / np.maximum(half, .01)
    streak = cv2.remap(field(own, 256, 32, (46, 5)), ((v * .5 + .5) * 255).clip(0, 255).astype(np.float32), (t * 31).clip(0, 31).astype(np.float32), cv2.INTER_LINEAR)
    mix = np.clip(t * 1.5 - .1 + .1 * streak + .12 * cv2.resize(WASH[i % 6], (n, n)), 0, 1)[..., None]
    color = inner * (1 - mix) + outer * mix
    light = 1.05 + .05 * streak * (1 - np.abs(v)).clip(0, 1) - .17 * np.clip(v, 0, 1) ** 1.6 - .16 * np.exp(-t / .12) - .1 * np.exp(-(1 - np.abs(v)).clip(0, 1) / .06) - .07 * np.exp(-(v / .05) ** 2) * (1 - t)
    out = np.dstack([np.clip(color * light[..., None], 0, 255), alpha * 255]).astype(np.float32)
    return premultiplied(by_hand(out, own, wobble=1.1))


def species_sheets(leaves, flowers, size=200):
    """One small strip per species, so a page only loads the plant it shows."""
    n = 400
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    pick = lambda art, i: premultiplied(art[i // 6 * art.shape[0] // 6:(i // 6 + 1) * art.shape[0] // 6, i % 6 * art.shape[1] // 6:(i % 6 + 1) * art.shape[1] // 6])
    for i in range(30):
        strip = Image.new('RGBA', (12 * size, size))
        lone = brighten(thin(LONE_BUDS.get(i, BUDS[i])().tile(n), .85))
        lone = by_hand(np.asarray(lone.convert('RGBA')).astype(np.float32), np.random.default_rng(200 + i), wobble=.7)
        cells = leaf_poses(i, *(pick(a, i) for a in leaves), x, y) + flower_poses(i, *(pick(a, i) for a in flowers), x, y)
        cells += [premultiplied(lone), petal(i, cv2.resize(pick(flowers[0], i), (n, n)), x, y)]
        for k, got in enumerate(cells):
            small = cv2.resize(got.astype(np.float32), (size, size), interpolation=cv2.INTER_AREA)
            small[..., :3] /= np.maximum(small[..., 3:] / 255, 1e-3)
            small[:2], small[-2:], small[:, :2], small[:, -2:] = 0, 0, 0, 0
            strip.paste(Image.fromarray(small.clip(0, 255).round().astype(np.uint8)), (k * size, 0))
        strip.save(f'{OUT}species-{i}.webp', quality=74, method=6)


def paper_texture(n=512):
    """Soft white watercolor paper that repeats without a seam."""
    own = np.random.default_rng(11)
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n)))
    def cloud(low, high):
        g = np.fft.ifft2(np.fft.fft2(own.normal(0, 1, (n, n))) * np.exp(-(f / high) ** 2) * (1 - np.exp(-(f / low) ** 2))).real
        return (g / g.std()).astype(np.float32)[..., None]
    stains, mottled, fibers = cloud(.001, .006), cloud(.01, .04), cloud(.08, .3)
    rgb = A([252.5, 249.5, 242]) + stains * A([.9, 1.2, 2.]) + mottled * A([.5, .6, .9]) + fibers * 1.5
    Image.fromarray(rgb.clip(0, 255).round().astype(np.uint8)).save(f'{OUT}paper.webp', quality=88, method=6)


if __name__ == '__main__':
    sheet('leaves', LEAVES, 200)
    sheet('buds', BUDS)
    sheet('kernels', SEEDS)
    rewash('flowers', 6, 6, 1.35)
    rewash('fruit', 4, 3)
    rewash('seeds', 6, 3)
    growth()
    watering()
    species_sheets(second_tone('leaves', 6, 6, (11, 3, 13)), second_tone('flowers', 6, 6, (7, -4, 1), petals=True))
    paper_texture()
