"""Build the pot, shadow, watering can and paper from the repository root.

Run python3 scripts/build-garden-stages.py with numpy, Pillow and OpenCV.
The botanical paintings are independent masters. Pack their additional views
with node scripts/pack-garden-views.mjs after changing those sheets.
"""
import cv2
import numpy as np
from PIL import Image

INK = np.array([84, 68, 52], np.float32)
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
YY, XX = np.mgrid[0:N, 0:N].astype(np.float32)


class Cell:
    def __init__(self):
        self.rgb = np.zeros((N, N, 3), np.float32)
        self.a = np.zeros((N, N), np.float32)

    def over(self, mask, color):
        a = mask + self.a * (1 - mask)
        safe = np.maximum(a, 1e-4)
        self.rgb = (color * mask[..., None] + self.rgb * (self.a * (1 - mask))[..., None]) / safe[..., None]
        self.a = a

    def line(self, pts, color, width, alpha=1., taper=0.):
        p = A(pts, float) * N
        mask = np.zeros((N, N), np.uint8)
        steps = max(1, len(p) - 1)
        for i in range(steps):                                          # brush strokes thin out
            w = max(1, int(round(width * N * (1 - taper * i / steps))))
            cv2.line(mask, *[tuple(np.round(q * 16).astype(int)) for q in (p[i], p[i + 1])], 255, w, cv2.LINE_AA, 4)
        soft = cv2.GaussianBlur(mask, (0, 0), 1.1).astype(np.float32) / 255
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


def field(own, w, h, cells):
    noise = cv2.resize(own.normal(0, 1, (cells[1], cells[0])).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    return noise / (noise.std() + 1e-6)


def by_hand(cell, own, wobble=1.):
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
    out = cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2RGB).clip(0, 1) * 255
    return np.dstack([out, alpha[..., 0]])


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
    growth()
    watering()
    paper_texture()
