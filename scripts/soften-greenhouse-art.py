"""Repaint the greenhouse art with a softer hand, between Renoir and Monet.

The first paintings had short, dry strokes: broken window bars, ragged pots and dark
flecks in the leaves. This melts them into long feathered strokes that follow each form,
rounds the outlines, and lays a light warm and cool shimmer over the colour. Composition,
sizes and sheet positions stay the same.

It must start from the first paintings (static/garden at commit e47d8531), not from its own result:
    python scripts/soften-greenhouse-art.py SOURCE_DIR [OUT_DIR]
"""
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

SHEETS = ('leaves', 'flowers', 'buds', 'fruit', *(f'species-{i}' for i in range(30)))


def flow(grey, sigma):
    """The direction along each form, never across its edge."""
    gx, gy = cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)
    xx, yy, xy = (cv2.GaussianBlur(v, (0, 0), sigma) for v in (gx * gx, gy * gy, gx * gy))
    angle = .5 * np.arctan2(2 * xy, xx - yy) + np.pi / 2
    return np.cos(angle).astype(np.float32), np.sin(angle).astype(np.float32)


def along(image, vx, vy, reach, tolerance=None):
    """Average each point along the flow. Colours far from its own count for less."""
    h, w = image.shape[:2]
    x0, y0 = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    total, weight = image.copy(), np.ones((h, w), np.float32)
    for sign in (1, -1):
        x, y, px, py = x0.copy(), y0.copy(), vx * sign, vy * sign
        for step in range(1, int(reach * 2) + 1):
            x, y = x + px, y + py
            nx, ny = (cv2.remap(v, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for v in (vx, vy))
            turn = np.where(nx * px + ny * py < 0, -1, 1).astype(np.float32)
            px, py = nx * turn, ny * turn
            seen = cv2.remap(image, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            k = np.full((h, w), np.exp(-.5 * (step / reach) ** 2), np.float32)
            if tolerance:
                k *= np.exp(-((seen - image) ** 2).sum(2) / (2 * tolerance ** 2))
            total += seen * (k[..., None] if image.ndim == 3 else k)
            weight += k
    return total / (weight[..., None] if image.ndim == 3 else weight)


def shimmer(rgb, vx, vy, reach, amount, seed):
    """Feathered strokes a little warmer in the light and cooler in the shade."""
    h, w = rgb.shape[:2]
    rng = np.random.default_rng(seed)
    out = []
    for size in (1.6, 2.6):
        n = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), size)
        n = along(n, vx, vy, reach)
        out.append(n / (n.std() + 1e-6))
    return rgb + amount * (out[0][..., None] + out[1][..., None] * np.float32([.8, .1, -.8]))


def soften(rgba, reach, melt, tolerance, amount, round_edge=0., seed=1):
    a = rgba[..., 3:]
    paint = np.concatenate([rgba[..., :3] * a, a], 2).astype(np.float32)
    if melt:
        paint = cv2.bilateralFilter(paint[..., :3], 0, tolerance, melt), paint[..., 3]
        paint = np.dstack(paint)
    grey = paint[..., :3] @ np.float32([.3, .59, .11]) + paint[..., 3]
    vx, vy = flow(grey, max(2., reach * .5))
    for _ in range(2):
        paint = along(paint, vx, vy, reach, tolerance)
    alpha = paint[..., 3]
    rgb = paint[..., :3] / np.maximum(alpha, 1e-3)[..., None]
    if round_edge:
        soft = cv2.GaussianBlur(alpha, (0, 0), round_edge)
        alpha = np.clip((soft - .5) * 1.7 + .5, 0, 1)
        # Colour for the points the rounder outline adds.
        near = cv2.GaussianBlur(paint, (0, 0), round_edge * 1.5)
        rgb = np.where(paint[..., 3:] > .5, rgb, near[..., :3] / np.maximum(near[..., 3:], 1e-3))
    rgb = shimmer(rgb, vx, vy, reach, amount, seed)
    return np.dstack([rgb.clip(0, 1), alpha.clip(0, 1)])


def load(path):
    return np.asarray(Image.open(path).convert('RGBA'), np.float32) / 255


def save(art, path, keep_alpha, quality=86):
    art = (art * 255).round().astype(np.uint8)
    Image.fromarray(art if keep_alpha else art[..., :3]).save(path, quality=quality, method=6)


def lift(rgba, amount):
    """Renoir kept black out of his shadows: open the darkest tones and warm them."""
    rgb = rgba[..., :3]
    dark = np.clip(1 - rgb.max(2, keepdims=True) / .55, 0, 1)
    rgba[..., :3] = rgb + amount * dark * np.float32([.30, .24, .26])
    return rgba


# Where the bars of the first painting stand: height of the ridge, the two roof bars, the eave and the
# wall bar, then each upright at the ridge and at the eave.
FRAMES = {
    'greenhouse-wide': ((35, 109, 178, 238, 448), (423, 456, 488.5, 519.7, 551, 585, 616), (36, 197.5, 358.8, 519.7, 681.5, 842, 1003)),
    'greenhouse': ((34, 103, 167.5, 224.5, 431), (488, 530.5, 563, 598.7, 635, 672, 708), (41.8, 228, 413.5, 599, 785.8, 971.5, 1157.6)),
}


def main(source, out):
    for path in sorted(source.glob('greenhouse-sky-*.webp')):
        save(soften(load(path), 8, 2.5, .085, .008, seed=len(path.stem)), out / path.name, False, 82)
    save(lift(soften(load(source / 'greenhouse-pots.webp'), 7, 3, .22, .012, 2.6), .25), out / 'greenhouse-pots.webp', True)
    # The growing pot stands on a thin shadow that rounding would eat.
    save(soften(load(source / 'growth.webp'), 5, 2.4, .2, .01), out / 'growth.webp', True)
    for name in SHEETS:
        save(lift(soften(load(source / f'{name}.webp'), 5, 2.4, .2, .012, .9), .3), out / f'{name}.webp', True, 80)


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else 'static/garden'))
