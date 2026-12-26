"""Paint the greenhouse window as a few pieces of real, ivory-painted wood.

One wide arch, two uprights and one rail make large panes, so the sky stays the picture. Light comes from
the upper left: every piece has a lit edge, a shaded edge and a soft shadow, and the window stands on a sill.
Only the glass part of greenhouse.webp and greenhouse-wide.webp is replaced; the bench is kept.

It must start from the window before it (static/garden at commit 634080ab), not from its own result:
    python scripts/paint-greenhouse-frame.py SOURCE_DIR [OUT_DIR]
"""
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

BENCH = {'greenhouse': 622, 'greenhouse-wide': 640}  # the row where the bench starts
S = 3  # drawn this much larger, then reduced
IVORY, LIT, SHADE = (np.float32(c) / 255 for c in ((240, 231, 214), (255, 251, 240), (176, 160, 168)))


def noise(rng, h, w, x, y):
    n = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), sigmaX=x, sigmaY=y)
    return n / n.std()


def window(h, w, seed):
    """Colour and opacity of the frame for h rows above the bench."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:h * S, :w * S].astype(np.float32) / S
    # Nothing made by hand is ruler-straight.
    x += cv2.resize(noise(rng, h, w, 90, 70), (w * S, h * S)) * .7
    y += cv2.resize(noise(rng, h, w, 70, 90), (w * S, h * S)) * .7
    out, cover = np.zeros((h * S, w * S, 3), np.float32), np.zeros((h * S, w * S), np.float32)
    shadow = np.zeros_like(cover)
    post, bar = w * .0175, w * .0095
    left, right, spring, top = post * .9, w - post * .9, h * .44, h * .055
    middle, half = w / 2, (right - left) / 2
    # The arch, as a flattened ellipse resting on the two posts.
    rise = spring - top
    fx, fy = (x - middle) / half, (y - spring) / rise
    ring = np.sqrt(fx ** 2 + fy ** 2)
    slope = np.sqrt((fx / half) ** 2 + (fy / rise) ** 2) / np.maximum(ring, 1e-3)
    arch = np.where(y < spring, (ring - 1) / np.maximum(slope, 1e-5), 1e3)
    inside = (ring < 1) | (y >= spring)
    third = (right - left) / 3

    def piece(distance, width, lean, where=True):
        """distance: across the piece, negative toward the light."""
        nonlocal out, cover, shadow
        t = distance / (width / 2)
        mask = np.clip((1 - np.abs(t)) * width / 2 + .5, 0, 1) * where
        lit, dark = np.clip(-t * lean, 0, 1), np.clip(t * lean, 0, 1)
        colour = IVORY + (LIT - IVORY) * lit[..., None] ** .8 + (SHADE - IVORY) * (dark[..., None] ** 2.2) * .85
        out = out * (1 - mask[..., None]) + colour * mask[..., None]
        cover = np.maximum(cover, mask)
        t = (distance - width * .62) / (width * .75)
        shadow = np.maximum(shadow, np.exp(-t * t * 2.2) * where)

    piece(y - spring, bar, 1, (x > left) & (x < right))
    for at in (left + third, left + 2 * third):
        piece(x - at, bar, 1, inside)
    piece(-arch, post, -1)
    for at in (left, right):
        piece(x - at, post, 1, y > spring)
    # Brushed paint: long soft strokes, a little thicker here and thinner there.
    grain = cv2.resize(noise(rng, h, w, 1.6, 26), (w * S, h * S)) * .5 + cv2.resize(noise(rng, h, w, 26, 1.6), (w * S, h * S)) * .5
    out += grain[..., None] * np.float32([.012, .012, .015])
    # The arch grows paler against the bright sky.
    opacity = cover * (.80 + .15 * np.clip(y / spring, 0, 1)) * (1 + .03 * grain)
    shade = shadow * (1 - cover) * .13
    alpha = opacity + shade * (1 - opacity)
    colour = (out * opacity[..., None] + np.float32([.36, .36, .47]) * (shade * (1 - opacity))[..., None]) / np.maximum(alpha, 1e-4)[..., None]
    small = lambda v: cv2.resize(v, (w, h), interpolation=cv2.INTER_AREA)
    a = small(alpha)
    return np.dstack([small(colour * alpha[..., None]) / np.maximum(a, 1e-4)[..., None], a]).clip(0, 1)


def sill(art, bench, seed):
    """A ledge where the window meets the bench, with its shadow on the wood."""
    h, w = art.shape[:2]
    rng = np.random.default_rng(seed)
    y = np.mgrid[:h, :w][0].astype(np.float32) - bench + noise(rng, h, w, 90, 60) * .6
    tall = round(h * .021)
    t = (y + tall * .75) / tall  # 0 at the top edge, 1 at the bottom one
    mask = np.clip(np.minimum(t, 1 - t) * tall + .5, 0, 1)[..., None]
    grain = noise(rng, h, w, 22, 1.4)[..., None]
    face = IVORY * .97 + (LIT - IVORY) * np.clip(1 - t * 3.2, 0, 1)[..., None] + (SHADE - IVORY) * np.clip(t * 1.7 - .75, 0, 1)[..., None] * .75 + grain * .014
    under = np.where(y > 0, np.exp(-np.maximum(y - tall * .25, 0) / (tall * .95)), 0)[..., None] * .46
    art[..., :3] = art[..., :3] * (1 - under * (art[..., 3:] > .9))
    alpha = np.maximum(art[..., 3:], mask * .98)
    art[..., :3] = art[..., :3] * (1 - mask) + face * mask
    return np.dstack([art[..., :3], alpha]).clip(0, 1)


def daylight(art, bench):
    """Window light on the bench, so the pots' shadows have something to darken.

    The old bench had one long dark streak that read as a shadow with nothing above it; it becomes plain grain.
    """
    h, w = art.shape[:2]
    wood = art[bench:, :, :3]
    wide = cv2.GaussianBlur(wood, (0, 0), sigmaX=60, sigmaY=16)
    detail = wood - wide
    rows = cv2.GaussianBlur(np.repeat(wood.mean(1, keepdims=True), w, 1), (0, 0), 1)
    even = wood - (rows - rows.mean(0, keepdims=True)) * .85
    dark = np.clip((wide.mean(2) - wood.mean(2)) / .05, 0, 1)[..., None]
    even = even * (1 - dark) + (wide - (rows - rows.mean(0, keepdims=True)) * .5 + detail * .3) * dark
    y, x = np.mgrid[:h - bench, :w].astype(np.float32)
    y, x = y / (h - bench), x / w
    # Strongest behind and to the left, falling off toward the viewer.
    light = 1.16 + .34 * np.exp(-((x - .40) / .42) ** 2 - ((y - .28) / .42) ** 2)
    art[bench:, :, :3] = np.clip(even * light[..., None] * np.float32([1.03, 1, .95]), 0, 1)
    return art


def main(source, out):
    for i, (name, bench) in enumerate(BENCH.items()):
        art = np.asarray(Image.open(source / f'{name}.webp').convert('RGBA'), np.float32) / 255
        art = art.copy()
        art[:bench] = window(bench, art.shape[1], 11 + i)
        art = daylight(art, bench)
        art = sill(art, bench, 21 + i)
        Image.fromarray((art * 255).round().astype(np.uint8)).save(out / f'{name}.webp', quality=88, method=6)


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else 'static/garden'))
