"""Re-encode the garden pictures for the web without visible change (run once after repainting).

The painted colours keep their quality; only the invisible noise in the transparency and
in the last few colour levels goes. Raise artVersion, or the ?v= of a greenhouse picture, afterwards.
Never run it twice on the same file: each pass loses a little.
"""
import io
import sys
from pathlib import Path

from PIL import Image

QUALITY = {'greenhouse': 90, 'greenhouse-wide': 90, 'greenhouse-glow': 90, 'greenhouse-pots': 86,
           'buds': 86, 'kernels': 90, 'seeds': 88, 'fruit': 88}


def shrink(path, quality):
    out = io.BytesIO()
    with Image.open(path) as art:
        art.convert('RGBA').save(out, 'WEBP', quality=quality, alpha_quality=60, method=6)
    if out.tell() < path.stat().st_size * .95:
        path.write_bytes(out.getvalue())


if __name__ == '__main__':
    for name in sys.argv[1:]:
        shrink(Path('static/garden') / f'{name}.webp', QUALITY.get(name, 82))
