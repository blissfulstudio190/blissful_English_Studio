"""Paint the journal's watercolor papers and stickers into static/journal/art.

Original, deterministic artwork. Pigment is layered as optical density, so glazes darken
where they overlap, dry with a darker edge and settle into the grain of the paper.
Usage: python3 scripts/paint-journal-watercolors.py [output folder]
"""
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROSE, PEACH, OCHRE = (0.80, 0.42, 0.44), (0.93, 0.66, 0.52), (0.87, 0.67, 0.30)
SAGE, MOSS, BLUEGREEN = (0.52, 0.63, 0.48), (0.38, 0.49, 0.33), (0.48, 0.62, 0.60)
LAVENDER, PLUM, INDIGO = (0.62, 0.56, 0.76), (0.48, 0.36, 0.52), (0.20, 0.27, 0.45)
UMBER, SKY, LEMON = (0.50, 0.38, 0.30), (0.58, 0.70, 0.80), (0.93, 0.80, 0.38)
AQUA, TEAL, SAND = (0.55, 0.84, 0.88), (0.24, 0.62, 0.72), (0.93, 0.82, 0.66)
BLUSH, CLAY, JADE = (0.95, 0.70, 0.75), (0.82, 0.45, 0.36), (0.40, 0.76, 0.62)


class Sheet:
    def __init__(self, width, height, seed):
        self.w, self.h, self.rng = width, height, np.random.default_rng(seed)
        self.density = np.zeros((height, width, 3), np.float32)
        self.grain = self.noise(1.2) * .6 + self.noise(3) * .4
        self.flow = self.noise(26) * .6 + self.noise(9) * .4
        self.warp = [self.noise(34) * 4.5 + self.noise(12) * 1.7 + self.noise(5) * .5 for _ in range(2)]

    def noise(self, size):
        """Smooth noise, roughly within -1 and 1."""
        small = self.rng.normal(size=(int(self.h / size) + 4, int(self.w / size) + 4)).astype(np.float32)
        field = cv2.resize(small, (self.w, self.h), interpolation=cv2.INTER_CUBIC)
        return np.clip(field / (2 * field.std() + 1e-6), -1, 1)

    def mask(self, points):
        image = np.zeros((self.h, self.w), np.uint8)
        cv2.fillPoly(image, [np.round(np.asarray(points) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
        return image

    def glaze(self, mask, color, strength=1., wobble=1., edge=.55, soft=.8, fade=None):
        ys, xs = np.nonzero(mask)
        if not len(ys):
            return
        pad = 26
        box = np.s_[max(0, ys.min() - pad):ys.max() + pad, max(0, xs.min() - pad):xs.max() + pad]
        area = mask[box].astype(np.float32) / 255
        h, w = area.shape
        gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
        area = cv2.remap(area, gx + self.warp[0][box] * wobble, gy + self.warp[1][box] * wobble, cv2.INTER_LINEAR)
        if soft:
            area = cv2.GaussianBlur(area, (0, 0), soft)
        inner = cv2.GaussianBlur(area, (0, 0), 5)
        rim = np.clip(area - inner, 0, 1) * area                       # pigment pushed to the drying edge
        body = area * (.62 + .34 * self.flow[box]) + rim * edge * 2.2
        body *= 1 + .17 * self.grain[box]
        if fade is not None:
            body *= fade[box]
        pigment = -np.log(np.clip(np.asarray(color, np.float32), .03, .99))
        self.density[box] += np.clip(body, 0, None)[..., None] * pigment * strength

    def lift(self, mask, amount):
        """Take pigment back out, like a damp brush or a touch of white gouache."""
        self.density *= (1 - amount * mask.astype(np.float32) / 255)[..., None]

    def shape(self, points, color, strength=1., **kw):
        self.glaze(self.mask(points), color, strength, **kw)

    def stroke(self, points, width, color, strength=1.):
        image = np.zeros((self.h, self.w), np.uint8)
        points = np.asarray(points, np.float32)
        for i in range(len(points) - 1):
            size = width * (1 - .55 * i / len(points))
            a, b = [tuple(int(v * 16) for v in p) for p in points[i:i + 2]]
            cv2.line(image, a, b, 255, max(1, round(size)), cv2.LINE_AA, 4)
        self.glaze(image, color, strength, wobble=.35, edge=.2, soft=.6)

    def save(self, path, size=None, quality=78):
        light = np.exp(-self.density)
        alpha = 1 - light.min(axis=2, keepdims=True)
        color = np.where(alpha > .003, (light - (1 - alpha)) / np.maximum(alpha, .003), 1)
        image = Image.fromarray((np.clip(np.concatenate([color, alpha], 2), 0, 1) * 255).round().astype(np.uint8), 'RGBA')
        if size:
            image = image.resize(size, Image.LANCZOS)
        image.save(path, 'WEBP', quality=quality, method=6)


def curve(a, b, c, n=26):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.array(a, float) + 2 * t * (1 - t) * np.array(b, float) + t ** 2 * np.array(c, float)


def leaf(x, y, length, angle, width=.32, bend=.12):
    t = np.linspace(0, 1, 24)
    half = width * length * np.sin(np.pi * t ** .8) ** .9 / 2
    spine = bend * length * np.sin(np.pi * t)
    u = np.concatenate([t, t[::-1]]) * length
    v = np.concatenate([spine + half, (spine - half)[::-1]])
    c, s = math.cos(angle), math.sin(angle)
    return np.stack([x + u * c - v * s, y + u * s + v * c], 1)


def round_leaf(x, y, length, angle):
    t = np.linspace(0, 2 * math.pi, 40)
    u, v = length * (.5 - .5 * np.cos(t)), length * .43 * np.sin(t) * (1 - .12 * np.cos(t))
    c, s = math.cos(angle), math.sin(angle)
    return np.stack([x + u * c - v * s, y + u * s + v * c], 1)


def branch(sheet, a, b, c, size, colors, pairs=7, kind=leaf, spread=.95, stem=UMBER):
    line = curve(a, b, c, 60)
    sheet.stroke(line, size * .07, stem, .8)
    for i in range(pairs):
        at = int(8 + (len(line) - 10) * i / max(1, pairs - 1))
        point, along = line[at], line[min(at + 1, 59)] - line[at - 1]
        base, scale = math.atan2(along[1], along[0]), size * (1 - .45 * i / pairs)
        for side in (-1, 1):
            turn = base + side * (spread + sheet.rng.uniform(-.18, .18))
            shape = kind(*point, scale * sheet.rng.uniform(.85, 1.1), turn)
            color = colors[int(sheet.rng.integers(len(colors)))]
            sheet.shape(shape, color, sheet.rng.uniform(.55, .95))
            if sheet.rng.random() < .55:
                sheet.shape(point + (shape - point) * .62, color, .4)
    sheet.shape(kind(*line[-1], size * .5, math.atan2(*(line[-1] - line[-4])[::-1])), colors[0], .8)


def bloom(sheet, x, y, r, color, heart=UMBER, petals=5, start=0.):
    # Keep the paper white under the petals, so stems behind do not muddy them.
    t = np.linspace(0, 2 * math.pi, 40)
    sheet.lift(cv2.GaussianBlur(sheet.mask(np.stack([x + r * .93 * np.cos(t), y + r * .93 * np.sin(t)], 1)), (0, 0), 3), .93)
    for k in range(petals):
        angle = start + 2 * math.pi * k / petals + sheet.rng.uniform(-.12, .12)
        t, size = np.linspace(-1, 1, 30), r * sheet.rng.uniform(.9, 1.1)
        ragged = 1 + .06 * np.sin(t * 9 + k) + .04 * np.sin(t * 17 + 2 * k)
        outer = np.stack([np.cos(angle + t * .72) * size * ragged * (1 - .16 * t ** 4),
                          np.sin(angle + t * .72) * size * ragged * (1 - .16 * t ** 4)], 1)
        points = np.concatenate([[[0, 0]], outer]) + (x, y)
        sheet.shape(points, color, sheet.rng.uniform(.5, .8))
        sheet.shape((points - (x, y)) * .55 + (x, y), color, .5, soft=3)
    t = np.linspace(0, 2 * math.pi, 20)
    sheet.shape(np.stack([x + r * .17 * np.cos(t), y + r * .17 * np.sin(t)], 1), heart, 1.5)
    for k in range(11):
        angle, reach = k * .571 + start, r * sheet.rng.uniform(.24, .36)
        cv_mask = np.zeros((sheet.h, sheet.w), np.uint8)
        cv2.circle(cv_mask, (int(x + reach * math.cos(angle)), int(y + reach * math.sin(angle))), max(1, int(r * .035)), 255, -1, cv2.LINE_AA)
        sheet.glaze(cv_mask, heart, 1.6, wobble=.2, soft=.5)


def spike(sheet, x, y, tip, r, color):
    line = curve((x, y), ((x + tip[0]) / 2 + 12, (y + tip[1]) / 2), tip, 40)
    sheet.stroke(line, r * .4, MOSS, .9)
    for i in range(14, 40):
        for side in (-1, 1):
            px, py = line[i]
            angle = -math.pi / 2 + side * sheet.rng.uniform(.5, 1.1)
            sheet.shape(leaf(px, py, r * (1.5 - .8 * (i - 14) / 26), angle, .75, 0), color, sheet.rng.uniform(.45, .85), wobble=.5)


def berries(sheet, x, y, angle, size, color):
    end = (x + math.cos(angle) * size, y + math.sin(angle) * size)
    sheet.stroke(curve((x, y), (x + math.cos(angle + .4) * size * .6, y + math.sin(angle + .4) * size * .6), end), size * .03, UMBER, .8)
    t = np.linspace(0, 2 * math.pi, 24)
    for k in range(5):
        a = angle + (k - 2) * .42
        px, py, r = x + math.cos(a) * size * (.75 + .1 * (k % 2)), y + math.sin(a) * size * (.75 + .1 * (k % 2)), size * .1
        sheet.stroke([(x + math.cos(angle) * size * .3, y + math.sin(angle) * size * .3), (px, py)], size * .02, UMBER, .7)
        sheet.shape(np.stack([px + r * np.cos(t), py + r * np.sin(t)], 1), color, 1.)


def flower_corner(path, seed, mirrored):
    s = Sheet(960, 400, seed)
    s.shape(np.stack([260 + 270 * np.cos(np.linspace(0, 6.28, 40)), 60 + 150 * np.sin(np.linspace(0, 6.28, 40))], 1), PEACH, .16, wobble=5, soft=16, edge=.1)
    branch(s, (150, 95), (420, 60), (830, 130), 100, (SAGE, MOSS, BLUEGREEN), 8)
    branch(s, (90, 130), (120, 230), (90, 375), 84, (SAGE, BLUEGREEN), 5)
    branch(s, (330, 130), (430, 200), (560, 235), 62, (MOSS, SAGE), 5)
    berries(s, 520, 95, .55, 150, OCHRE)
    berries(s, 190, 190, 1.2, 130, ROSE)
    bloom(s, 150, 105, 112, ROSE, PLUM, 5, .3)
    bloom(s, 335, 92, 78, PEACH, UMBER, 5, 1.1)
    bloom(s, 480, 60, 50, LAVENDER, PLUM, 5, .2)
    if mirrored:
        s.density = s.density[::-1, ::-1].copy()
    s.save(path, (720, 300))


def leaf_corner(path, seed, mirrored):
    s = Sheet(960, 400, seed)
    s.shape(np.stack([300 + 330 * np.cos(np.linspace(0, 6.28, 40)), 40 + 140 * np.sin(np.linspace(0, 6.28, 40))], 1), BLUEGREEN, .15, wobble=5, soft=16, edge=.1)
    branch(s, (0, 40), (360, 10), (850, 105), 104, (BLUEGREEN, SAGE, SAGE), 9, round_leaf, 1.05)
    branch(s, (10, 50), (190, 120), (420, 265), 88, (SAGE, BLUEGREEN), 7, round_leaf, 1.05)
    branch(s, (20, 40), (60, 200), (70, 370), 66, (MOSS, SAGE), 6)
    berries(s, 250, 120, .5, 120, PEACH)
    if mirrored:
        s.density = s.density[::-1, ::-1].copy()
    s.save(path, (720, 300))


def wash_band(path, seed, layers, stars=False, height=330, ridge=.62):
    s = Sheet(1500, height, seed)
    x = np.linspace(-40, 1540, 90)
    down = np.linspace(0, 1, height, dtype=np.float32)[:, None] * np.ones((1, 1500), np.float32)
    for i, (color, strength, reach) in enumerate(layers):
        edge = height * ridge * reach * (1 + .10 * np.sin(x / 97 + i * 1.7) + .06 * np.sin(x / 41 + i * 2.9))
        points = np.concatenate([np.stack([x, edge], 1), [[1560, -60], [-60, -60]]])
        s.glaze(s.mask(points), color, strength, wobble=4, soft=5 if i == 0 else 7, edge=.35, fade=np.clip(1.12 - down * .75, 0, 1.1))
    for _ in range(16):                                               # spatter
        spot = np.zeros((height, 1500), np.uint8)
        cv2.circle(spot, (int(s.rng.uniform(20, 1480)), int(height * s.rng.uniform(ridge, .9))), int(s.rng.uniform(1, 5)), 255, -1, cv2.LINE_AA)
        s.glaze(spot, layers[-1][0], layers[-1][1] * .8, wobble=.5)
    if stars:
        sky = np.zeros((height, 1500), np.uint8)
        for _ in range(120):
            cv2.circle(sky, (int(s.rng.uniform(0, 1500)), int(height * s.rng.uniform(.02, .5))), int(s.rng.choice([1, 1, 2, 2, 3])), int(s.rng.uniform(150, 255)), -1, cv2.LINE_AA)
        s.lift(cv2.GaussianBlur(sky, (0, 0), .8), .96)
    s.save(path, (1200, round(height * .8)), 72)


def dots(sheet, spots):
    image = np.zeros((sheet.h, sheet.w), np.uint8)
    for x, y, r in spots:
        cv2.circle(image, (int(x * 16), int(y * 16)), int(r * 16), 255, -1, cv2.LINE_AA, 4)
    return image


def ribbon(sheet, points, width):
    image = np.zeros((sheet.h, sheet.w), np.uint8)
    cv2.polylines(image, [np.round(np.asarray(points) * 16).astype(np.int32)], False, 255, width, cv2.LINE_AA, 4)
    return image


def band(sheet, color, strength, base, swing, soft=5, edge=.4, wave=97, shift=0., top=-60):
    """One flat wash from the top of the page, or from another height, down to a wavy edge."""
    x = np.linspace(-40, 1540, 120)
    low = base + swing * np.sin(x / wave + shift) + swing * .5 * np.sin(x / 43 + shift * 2)
    sheet.shape(np.concatenate([np.stack([x, low], 1), [[1560, top], [-60, top]]]), color, strength, wobble=2, soft=soft, edge=edge)
    return np.stack([x, low], 1)


def pool_band(path):
    s = Sheet(1500, 330, 61)
    band(s, AQUA, .75, 232, 9, shift=.4)
    band(s, TEAL, .42, 150, 14, 16, .1, shift=1.3)
    # Light on the water: a loose net where two fields of noise cross zero.
    net = np.maximum(1 - np.abs(s.noise(46)) * 9, 1 - np.abs(s.noise(58)) * 9)
    calm = np.clip((236 - np.arange(330, dtype=np.float32)) / 60, 0, 1)[:, None]
    s.lift(cv2.GaussianBlur((np.clip(net, 0, 1) * calm * 255).astype(np.uint8), (0, 0), 1.6), .72)
    x = np.arange(-10, 1520, 34, dtype=np.float32)                      # lane rope
    for i, (px, py) in enumerate(zip(x, 128 + 9 * np.sin(x / 120))):
        float_ = s.mask(np.stack([px + 15 * np.cos(np.linspace(0, 6.28, 24)), py + 11 * np.sin(np.linspace(0, 6.28, 24))], 1))
        s.lift(float_, .97)
        s.glaze(float_, CLAY if i % 4 < 2 else SKY, .95 if i % 4 < 2 else .22, wobble=.3, soft=.6)
    s.glaze(dots(s, [(s.rng.uniform(20, 1480), s.rng.uniform(252, 300), s.rng.uniform(2, 6)) for _ in range(26)]), TEAL, .55, wobble=.4)
    s.save(path, (1200, 264), 72)


def sea_band(path):
    s = Sheet(1500, 330, 62)
    band(s, SAND, .6, 268, 9, 8, .1, 150, .8)
    for color, strength, base, swing, shift in ((AQUA, .7, 214, 13, .2), (TEAL, .4, 160, 10, 1.9), (INDIGO, .28, 96, 6, 2.7)):
        shore = band(s, color, strength, base, swing, 4, .3, 110, shift)
        s.lift(cv2.GaussianBlur(ribbon(s, shore + (0, -5), 9), (0, 0), 2.2), .8)
    s.lift(cv2.GaussianBlur(dots(s, [(s.rng.uniform(0, 1500), s.rng.uniform(20, 190), s.rng.uniform(1, 3)) for _ in range(90)]), (0, 0), .8), .8)
    s.glaze(dots(s, [(s.rng.uniform(20, 1480), s.rng.uniform(262, 306), s.rng.uniform(1.5, 4)) for _ in range(40)]), OCHRE, .7, wobble=.4)
    s.save(path, (1200, 264), 72)


def aurora_band(path):
    s = Sheet(1500, 330, 63)
    down = np.linspace(0, 1, 330, dtype=np.float32)[:, None] * np.ones((1, 1500), np.float32)
    for color, strength, base in ((SKY, .5, 236), (INDIGO, .95, 190), (PLUM, .35, 110)):
        x = np.linspace(-40, 1540, 90)
        s.glaze(s.mask(np.concatenate([np.stack([x, base + 14 * np.sin(x / 97 + base)], 1), [[1560, -60], [-60, -60]]])), color, strength,
                wobble=4, soft=6, edge=.3, fade=np.clip(1.12 - down * .75, 0, 1.1))
    for base, reach, color in ((112, 84, JADE), (70, 60, LAVENDER)):    # curtains of light
        x = np.linspace(-40, 1540, 120)
        low = base + 26 * np.sin(x / 150 + base) + 10 * np.sin(x / 57)
        curtain = cv2.GaussianBlur(s.mask(np.concatenate([np.stack([x, low], 1), np.stack([x, low - reach], 1)[::-1]])), (0, 0), 12)
        rays = np.clip(.72 + .4 * np.sin(np.arange(1500) / 19 + 2 * np.sin(np.arange(1500) / 83)), .3, 1)[None]
        s.lift((curtain * rays).astype(np.uint8), .86)
        s.glaze(curtain, color, .75, soft=3, edge=.1)
    s.lift(cv2.GaussianBlur(dots(s, [(s.rng.uniform(0, 1500), s.rng.uniform(6, 170), s.rng.choice([1, 1.5, 2, 3])) for _ in range(110)]), (0, 0), .8), .95)
    s.save(path, (1200, 264), 72)


def snow_band(path):
    s = Sheet(1500, 330, 64)
    band(s, SKY, .75, 226, 12, 7, .25)
    band(s, INDIGO, .22, 120, 16, 16, .1, shift=1.)
    for px in np.arange(10, 1500, 62) + s.rng.uniform(-16, 16, 25):    # a line of pines
        size = s.rng.uniform(58, 104)
        for k in range(4):
            y, half = 244 - size + size * k * .23, size * (.12 + .075 * k)
            s.shape([(px, y - size * .1), (px + half, y + size * .27), (px - half, y + size * .27)], (BLUEGREEN, MOSS)[k % 2], .7, wobble=.7)
    s.lift(cv2.GaussianBlur(s.mask(np.concatenate([np.stack([np.linspace(-40, 1540, 60), 238 + 7 * np.sin(np.linspace(0, 17, 60))], 1), [[1560, 400], [-60, 400]]])), (0, 0), 5), .93)
    s.lift(cv2.GaussianBlur(dots(s, [(s.rng.uniform(0, 1500), s.rng.uniform(4, 232), s.rng.uniform(2, 7)) for _ in range(130)]), (0, 0), 1), .95)
    s.save(path, (1200, 264), 72)


def cherry_band(path):
    s = Sheet(1500, 330, 65)
    band(s, BLUSH, .3, 170, 22, 18, .1)
    for a, b, c in (((-20, 30), (380, 120), (760, 40)), ((1520, 20), (1120, 130), (720, 60)), ((250, 70), (330, 150), (450, 200)), ((1230, 76), (1150, 150), (1040, 204))):
        s.stroke(curve(a, b, c, 60), 13, UMBER, .9)
    for x, y, r in ((70, 60, 50), (180, 104, 58), (300, 72, 46), (392, 168, 48), (470, 100, 56), (600, 58, 44), (720, 78, 52), (850, 62, 44), (960, 96, 56), (1062, 180, 48), (1150, 78, 50), (1270, 112, 58), (1390, 62, 50), (1470, 116, 44)):
        bloom(s, x, y, r, BLUSH if int(x) % 3 else ROSE, ROSE, 5, x)
    for _ in range(26):                                                # falling petals
        s.shape(leaf(s.rng.uniform(20, 1480), s.rng.uniform(200, 300), s.rng.uniform(14, 24), s.rng.uniform(0, 6.28), .6), BLUSH, .9, wobble=.4)
    s.save(path, (1200, 264), 72)


def track_band(path):
    s = Sheet(1500, 330, 66)
    x = np.linspace(-40, 1540, 90)
    lane = lambda y: np.stack([x, y + 34 * ((x - 750) / 750) ** 2], 1)
    s.shape(np.concatenate([lane(-60), lane(196)[::-1]]), CLAY, .85, wobble=.6, soft=2)
    s.shape(np.concatenate([lane(202), lane(236)[::-1]]), SAGE, .75, wobble=3, soft=3)
    for y in (18, 64, 110, 156):
        s.lift(cv2.GaussianBlur(ribbon(s, lane(y), 6), (0, 0), .8), .93)
    s.glaze(dots(s, [(s.rng.uniform(20, 1480), s.rng.uniform(262, 300), s.rng.uniform(1.5, 5)) for _ in range(22)]), CLAY, .7, wobble=.4)
    s.save(path, (1200, 264), 72)


def stamp(path, seed):
    s = Sheet(420, 200, seed)
    s.shape([(262, 12), (396, 12), (396, 186), (262, 186)], SKY, .3, wobble=.5)
    branch(s, (330, 180), (322, 110), (334, 60), 40, (SAGE, MOSS), 4)
    bloom(s, 332, 66, 34, ROSE, PLUM)
    edge = np.zeros((200, 420), np.uint8)
    cv2.rectangle(edge, (254, 4), (404, 194), 255, 2, cv2.LINE_AA)
    for k in (62, 44):
        cv2.circle(edge, (120, 100), k, 255, 3, cv2.LINE_AA)
    for k in range(4):
        wave = np.stack([np.linspace(180, 330, 40), 58 + k * 26 + 7 * np.sin(np.linspace(0, 12, 40))], 1)
        cv2.polylines(edge, [np.round(wave * 16).astype(np.int32)], False, 255, 3, cv2.LINE_AA, 4)
    s.glaze(edge, INDIGO, .75, wobble=.3, soft=.5)
    s.save(path, (315, 150), 86)


def sticker(path, seed, paint):
    s = Sheet(420, 420, seed)
    paint(s)
    s.save(path, (320, 320), 84)


def moon_sticker(s):
    t = np.linspace(0, 2 * math.pi, 60)
    disc = lambda x, y, r: s.mask(np.stack([x + r * np.cos(t), y + r * np.sin(t)], 1))
    crescent = np.clip(disc(205, 215, 160).astype(int) - disc(270, 180, 138), 0, 255).astype(np.uint8)
    s.glaze(crescent, OCHRE, .8, soft=1)
    s.glaze(crescent, PEACH, .4, soft=2)
    for x, y, r in ((290, 170, 20), (345, 250, 12), (330, 100, 11)):
        points = [(x + math.cos(k * math.pi / 4) * r * (1 if k % 2 == 0 else .3), y + math.sin(k * math.pi / 4) * r * (1 if k % 2 == 0 else .3)) for k in range(8)]
        s.shape(points, OCHRE, 1, wobble=.2)


def swatch(s):
    """A loose brush mark to write or stick things on."""
    for i, color in enumerate((LAVENDER, SKY)):
        x = np.linspace(30, 390, 40)
        top, low = 135 + 14 * np.sin(x / 40 + i), 285 + 12 * np.sin(x / 31 + i * 2)
        s.shape(np.concatenate([np.stack([x, top], 1), np.stack([x, low], 1)[::-1]]), color, .42, wobble=2.6, soft=1.5)


STICKERS = {
    'wc-poppy': lambda s: (s.stroke(curve((215, 410), (190, 300), (212, 170)), 9, MOSS, 1), s.shape(leaf(204, 330, 110, -.5, .3), SAGE, .9),
                           s.shape(leaf(200, 370, 110, -2.5, .3), MOSS, .8), bloom(s, 212, 140, 122, ROSE, PLUM, 5, .4)),
    'wc-lavender': lambda s: (spike(s, 200, 405, (170, 50), 26, LAVENDER), spike(s, 215, 405, (270, 90), 24, LAVENDER), spike(s, 190, 405, (95, 130), 22, PLUM),
                              s.shape(leaf(205, 390, 120, -1.1, .16), SAGE, .8)),
    'wc-eucalyptus': lambda s: branch(s, (90, 400), (150, 220), (330, 60), 100, (BLUEGREEN, SAGE), 6, round_leaf, 1.05),
    'wc-fern': lambda s: branch(s, (120, 405), (170, 230), (310, 40), 128, (MOSS, SAGE), 9, lambda x, y, n, a: leaf(x, y, n, a, .22), .9, MOSS),
    'wc-moon': moon_sticker,
    'wc-wash': swatch,
}

if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'static/journal/art')
    out.mkdir(parents=True, exist_ok=True)
    flower_corner(out / 'wildflower-top.webp', 4, False)
    flower_corner(out / 'wildflower-foot.webp', 9, True)
    leaf_corner(out / 'eucalyptus-top.webp', 5, False)
    leaf_corner(out / 'eucalyptus-foot.webp', 12, True)
    wash_band(out / 'sunset-top.webp', 21, [(PEACH, .62, 1.12), (ROSE, .3, .8), (LAVENDER, .62, .52)])
    wash_band(out / 'night-top.webp', 33, [(SKY, .7, 1.2), (INDIGO, .55, 1.0), (INDIGO, .7, .8), (PLUM, .35, .5)], stars=True)
    for name, paint in (('pool', pool_band), ('sea', sea_band), ('aurora', aurora_band), ('snow', snow_band), ('cherry', cherry_band), ('track', track_band)):
        paint(out / f'{name}-top.webp')
    stamp(out / 'postage.webp', 8)
    for index, (name, paint) in enumerate(STICKERS.items()):
        sticker(out / f'{name}.webp', 50 + index, paint)
