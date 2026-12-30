"""Draw the Toofish, Treedays and Favbread wordmarks in the hand of the website banner.

The letters are Kalam Bold (SIL Open Font License) turned into outlines, so no page loads the font:
    python scripts/build-service-wordmarks.py kalam-latin-700-normal.woff2
Needs fonttools and brotli. The files go to static/*-wordmark.svg.
"""
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

STATIC = Path(__file__).resolve().parents[1] / 'static'
WORDS = (('Toofish', '#35518a', '#e08b5f'), ('Treedays', '#35694a', '#9ccaa3'), ('Favbread', '#7a4a26', '#eab765'))
NARROW, RISE = .88, .045  # The banner's letters are close-set and climb a little to the right.


def draw(font, word, ink, brush):
    glyphs, names, scale = font.getGlyphSet(), font.getBestCmap(), 100 / font['head'].unitsPerEm
    outline, box, x = SVGPathPen(glyphs, ntos=lambda v: f'{v:.1f}'.rstrip('0').rstrip('.')), BoundsPen(glyphs), 0
    for letter in word:
        name = names[ord(letter)]
        for pen in (outline, box):
            glyphs[name].draw(TransformPen(pen, (scale * NARROW, -scale * NARROW * RISE, 0, -scale, x, -x * RISE)))
        x += glyphs[name].width * scale * NARROW - 1
    left, top, right, bottom = box.bounds
    base = 14
    start, end = left + (right - left) * .3, right - 2
    low, high = base - start * RISE, base - end * RISE
    mid = (start + end) / 2
    stroke = (f'M{start:.1f} {low:.1f}C{mid - 12:.1f} {low - 7:.1f} {mid + 22:.1f} {high - 6:.1f} {end:.1f} {high:.1f}'
              f'C{mid + 24:.1f} {high + 1:.1f} {mid - 8:.1f} {low + 1:.1f} {start:.1f} {low + 5:.1f}Z')
    # The brush line goes under the letters, so a descender crosses it as in the banner.
    bottom = max(bottom, low + 5)
    view = f'{left - 2:.1f} {top - 2:.1f} {right - left + 4:.1f} {bottom - top + 4:.1f}'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"><path d="{stroke}" fill="{brush}" stroke="{brush}" stroke-width="2" stroke-linejoin="round"/>'
            f'<path d="{outline.getCommands()}" fill="{ink}"/></svg>\n'), (right - left + 4) / (bottom - top + 4)


if __name__ == '__main__':
    source = TTFont(sys.argv[1])
    for word, ink, brush in WORDS:
        image, ratio = draw(source, word, ink, brush)
        (STATIC / f'{word.lower()}-wordmark.svg').write_text(image)
        print(word, f'{ratio:.3f}', len(image))
