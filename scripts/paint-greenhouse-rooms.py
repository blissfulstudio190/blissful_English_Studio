"""Paint the two rooms a Greenhouse can have, and calm the skies behind them.

stone: a pale stone ledge, the usual room. oak: a light oak ledge.
walnut: a dark oak one.
Neither has a window frame: nothing stands between the plants and the sky.

    python scripts/paint-greenhouse-rooms.py            the rooms and their small pictures
    python scripts/paint-greenhouse-rooms.py SKIES_DIR  the skies too, from the first paintings
                                                        (static/garden at commit 3a7c99af), never from their own result
"""
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

ART = Path(__file__).resolve().parents[1] / 'static/garden'
# Width, height and the row where the ledge begins.
SIZES = {'': (1200, 750, 622), '-wide': (1040, 800, 640)}
LEDGE = {'stone': (222, 219, 212), 'oak': (226, 208, 184), 'walnut': (101, 78, 61)}


def noise(rng, h, w, x, y):
    n = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), sigmaX=x, sigmaY=y)
    return n / n.std()


def room(name, w, h, ledge):
    rng = np.random.default_rng(5)
    art, deep = np.zeros((h, w, 4), np.float32), h - ledge
    y, x = np.mgrid[:deep, :w].astype(np.float32)
    y, x = y / deep, x / w
    grain = (noise(rng, deep, w, 70, 1.3) * .010 + noise(rng, deep, w, 130, 4) * .012 if name != 'stone'
             else noise(rng, deep, w, 46, 30) * .006 + noise(rng, deep, w, 1.2, 1.2) * .0035)
    # Quiet daylight from the upper left.
    light = .955 + .075 * np.exp(-((x - .35) / .5) ** 2) - .05 * y
    art[ledge:, :, :3] = np.clip((np.float32(LEDGE[name]) / 255 + grain[..., None]) * light[..., None], 0, 1)
    art[ledge:, :, 3] = 1
    return Image.fromarray((art.clip(0, 1) * 255).round().astype(np.uint8))


def rooms():
    sheet = Image.new('RGB', (240 * len(LEDGE), 160))
    pot = Image.open(ART / 'greenhouse-pot-designs.webp').convert('RGBA').crop((0, 0, 320, 320)).resize((104, 104), Image.LANCZOS)
    shadow = Image.open(ART / 'greenhouse-pot-shadow.webp').convert('RGBA').resize((224, 72), Image.LANCZOS)
    for i, name in enumerate(LEDGE):
        for size, (w, h, ledge) in SIZES.items():
            painted = room(name, w, h, ledge)
            painted.save(ART / f'greenhouse-room-{name}{size}.webp', quality=88, method=6)
        t = np.linspace(0, 1, 160)[:, None, None]
        sky = np.float32([206, 224, 236]) * (1 - t) + np.float32([238, 243, 241]) * t
        small = Image.fromarray(np.broadcast_to(sky, (160, 240, 3)).round().astype(np.uint8)).convert('RGBA')
        small.alpha_composite(painted.crop((130, 250, 910, 770)).resize((240, 160), Image.LANCZOS))
        small.alpha_composite(shadow, (8, 103))
        small.alpha_composite(pot, (68, 56))
        sheet.paste(small.convert('RGB'), (i * 240, 0))
    sheet.save(ART / 'greenhouse-pick-room.webp', quality=88, method=6)


def skies(source):
    """Softer and paler, so the plants are the clearest thing in the picture. The scene can still be told."""
    for path in sorted(source.glob('greenhouse-sky-*.webp')):
        art = np.asarray(Image.open(path).convert('RGB'), np.float32) / 255
        name = path.stem.removeprefix('greenhouse-sky-')
        dark = name.startswith('night') or name == 'overcast'
        # The stars and the moon stay sharp.
        art = art if dark else cv2.GaussianBlur(art, (0, 0), art.shape[1] / 150)
        grey = art.mean(2, keepdims=True)
        art = grey + (art - grey) * (.82 if dark else .86)
        if not dark:
            pale = .16 if name in ('rain', 'cloudy-3') else .36
            art = art * (1 - pale) + np.float32([1, .99, .97]) * pale
        Image.fromarray((art.clip(0, 1) * 255).round().astype(np.uint8)).save(ART / path.name, quality=84, method=6)


if __name__ == '__main__':
    rooms()
    if len(sys.argv) > 1:
        skies(Path(sys.argv[1]))
