#!/usr/bin/env python3
"""Rebuild the self-hosted Gowun Dodum files from the official TTF (SIL OFL 1.1).

    pip install fonttools brotli
    python3 scripts/build-gowun-dodum.py GowunDodum-Regular.ttf

Source: https://github.com/yangheeryu/Gowun-Dodum (fonts/ttf). Every character of
the original stays available. The browser downloads only the slices a page needs:
the common one first, then the remaining everyday syllables, then rare ones.
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'static/fonts'
RARE_SLICE = 700


def is_everyday(code):
    """The 2,350 syllables of KS X 1001 cover ordinary Korean writing."""
    try:
        return len(chr(code).encode('euc_kr')) == 2
    except UnicodeEncodeError:
        return False


def slices(codes):
    text = set()
    for pattern in ('frontend/**/*.html', 'frontend/**/*.js', 'static/*.html', 'static/*.js', 'templates/*.html', '*.py'):
        for path in ROOT.glob(pattern):
            text.update(map(ord, path.read_text(encoding='utf-8')))
    syllables = {code for code in codes if 0xAC00 <= code <= 0xD7A3}
    other = codes - syllables
    basic = {code for code in other if code < 0x250 or 0x2000 <= code < 0x2100 or 0x3000 <= code < 0x3190 or code in text}
    common = syllables & text
    everyday = {code for code in syllables - common if is_everyday(code)}
    rare = sorted(syllables - common - everyday)
    yield 'common', basic | common
    yield 'everyday', everyday
    if other - basic:
        yield 'symbols', other - basic
    for start in range(0, len(rare), RARE_SLICE):
        yield f'rare-{start // RARE_SLICE + 1}', set(rare[start:start + RARE_SLICE])


def unicode_range(codes):
    runs = []
    for code in sorted(codes):
        if runs and code == runs[-1][1] + 1:
            runs[-1][1] = code
        else:
            runs.append([code, code])
    return ','.join(f'U+{a:X}' if a == b else f'U+{a:X}-{b:X}' for a, b in runs)


def build(source):
    codes = set(TTFont(source).getBestCmap())
    for old in OUTPUT.glob('gowun-dodum-*.woff2'):
        old.unlink()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rules = ['/* Gowun Dodum, SIL OFL 1.1 (gowun-dodum-OFL.txt). Built by scripts/build-gowun-dodum.py. */']
    for name, selected in slices(codes):
        options = subset.Options(flavor='woff2', layout_features=['*'], hinting=False, notdef_outline=True)
        options.name_IDs = ['*']
        font = subset.load_font(source, options)
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=selected)
        subsetter.subset(font)
        output = BytesIO()
        subset.save_font(font, output, options)
        body = output.getvalue()
        # The name carries the version, so browsers may keep each file for a year.
        filename = f'gowun-dodum-{name}-{sha256(body).hexdigest()[:12]}.woff2'
        (OUTPUT / filename).write_bytes(body)
        rules.append('@font-face{font-family:"Gowun Dodum";font-style:normal;font-weight:400;font-display:swap;'
                     f'src:url("/static/fonts/{filename}") format("woff2");unicode-range:{unicode_range(selected)}}}')
        print(f'{filename}: {len(selected)} characters, {len(body):,} bytes')
    (OUTPUT / 'gowun-dodum.css').write_text('\n'.join(rules) + '\n', encoding='utf-8')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    build(sys.argv[1])
