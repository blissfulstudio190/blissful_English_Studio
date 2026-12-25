"""Paint every choice in frontend/shared/greenhouse-look.json from the approved greenhouse artwork.

Run from the repository root after the originals change: python scripts/paint-greenhouse-materials.py
Colours are mapped onto the original brush strokes where possible. Needs numpy and Pillow.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ART = Path('static/garden')
LOOK = json.loads(Path('frontend/shared/greenhouse-look.json').read_text())
COLOURS = {  # shadow, middle, light
    'oak': ((74, 42, 28), (124, 88, 56), (168, 126, 84)),
    'walnut': ((38, 24, 18), (78, 52, 38), (120, 86, 64)),
    'cherry': ((86, 34, 22), (146, 72, 48), (192, 114, 80)),
    'birch': ((128, 94, 62), (205, 170, 126), (240, 217, 180)),
    'ash': ((82, 80, 76), (142, 138, 131), (188, 184, 176)),
    'white': ((160, 152, 142), (226, 221, 211), (250, 247, 240)),
    'sage': ((70, 88, 74), (134, 157, 134), (192, 207, 184)),
    'iron': ((22, 25, 28), (56, 61, 66), (112, 119, 124)),
    'brass': ((112, 76, 28), (190, 144, 66), (240, 208, 132)),
    'cream': ((168, 146, 112), (232, 216, 186), (255, 249, 232)),
    'red': ((104, 40, 34), (182, 78, 60), (226, 138, 112)),
    'navy': ((24, 36, 62), (58, 80, 120), (124, 148, 184)),
    'black': ((20, 22, 24), (48, 52, 56), (92, 98, 102)),
    'wood': ((70, 42, 26), (126, 86, 54), (178, 132, 90)),
    'pink': ((168, 108, 112), (222, 168, 168), (250, 216, 212)),
}
MARBLES = {  # ground, cloud, vein, second vein, angle, frequency, turbulence, sharpness
    'white': ((238, 237, 233), (214, 216, 217), (150, 156, 162), (196, 200, 203), .55, 2.6, 5.5, 22),
    'gold': ((244, 240, 232), (228, 222, 210), (184, 142, 72), (170, 168, 162), .95, 1.7, 7.5, 26),
    'grey': ((150, 154, 158), (122, 127, 132), (214, 217, 219), (96, 100, 106), .3, 3.4, 5, 18),
    'black': ((34, 34, 38), (48, 48, 54), (226, 222, 214), (112, 108, 104), .8, 1.9, 8, 34),
    'green': ((44, 84, 68), (30, 62, 52), (168, 200, 180), (88, 134, 110), 1.2, 3, 9, 16),
    'pink': ((228, 192, 184), (212, 166, 160), (166, 104, 104), (246, 224, 216), .4, 2.4, 6.5, 18),
    'beige': ((222, 204, 176), (206, 184, 152), (166, 136, 100), (238, 226, 204), .06, 6.5, 2.6, 7),
}
SCENES = (('greenhouse.webp', '', 621), ('greenhouse-wide.webp', '-wide', 640))
STRIP = (180, 1200)


def ramp(light, colours):
    return np.stack([np.interp(light, (0, .5, 1), [c[i] for c in colours]) for i in range(3)], -1)


def lightness(rgb, mask):
    grey = rgb @ np.array([.3, .59, .11])
    low, high = np.percentile(grey[mask], (2, 98))
    return np.clip((grey - low) / (high - low), 0, 1)


def noise(shape, scale, rng):
    small = rng.random((max(2, int(shape[0] / scale[0])) + 1, max(2, int(shape[1] / scale[1])) + 1)) * 255
    return np.asarray(Image.fromarray(small.astype('uint8')).resize((shape[1], shape[0]), Image.BICUBIC), float) / 255


def cloud(shape, scale, rng, octaves=4):
    return sum(noise(shape, (scale / 2 ** o, scale / 2 ** o), rng) / 2 ** o for o in range(octaves)) / (2 - 2 ** (1 - octaves))


def save(rgb, alpha, name, quality=80):
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0, 255)]).astype('uint8')
    out[out[..., 3] == 0] = 0
    Image.fromarray(out).save(ART / name, quality=quality, method=6)


def brushed(shape, rng):
    return (noise(shape, (3, 40), rng) - .5) * 26 + (noise(shape, (18, 60), rng) - .5) * 34 + (noise(shape, (2, 5), rng) - .5) * 14


def slabs(base, joint, sizes, spread, rng):
    """Two courses of hand-laid stones or tiles, each a little different, with worn joints."""
    height, width = STRIP
    colour, gap = np.empty((height, width, 3)), Image.new('L', (width, height), 0)
    draw, edges = ImageDraw.Draw(gap), [0, int(height * .47), height]
    for row in range(2):
        x = -int(rng.integers(20, sizes[0]))
        while x < width:
            end = x + int(rng.integers(*sizes))
            colour[edges[row]:edges[row + 1], max(0, x):max(0, end)] = np.array(base) + rng.normal(0, spread, 3) * .35 + rng.normal(0, spread)
            draw.line([(end, edges[row]), (end + int(rng.integers(-3, 4)), edges[row + 1])], fill=255, width=4)
            x = end
    draw.line([(x, edges[1] + int(rng.integers(-2, 3))) for x in range(0, width + 60, 60)], fill=255, width=5)
    lines = np.asarray(gap.filter(ImageFilter.GaussianBlur(1.4)), float)[..., None] / 255
    return (colour + brushed(STRIP, rng)[..., None]) * (1 - lines) + np.array(joint) * lines


def marble(name, rng):
    ground, haze, vein, second, angle, frequency, turbulence, sharp = MARBLES[name]
    y, x = np.mgrid[:STRIP[0], :STRIP[1]] / 180.
    along = x * np.cos(angle) + y * np.sin(angle) * 1.6
    warp, fine = cloud(STRIP, 150, rng), cloud(STRIP, 60, rng)
    main = np.exp(-np.abs(np.sin(frequency * along + turbulence * warp)) * sharp) * np.clip(cloud(STRIP, 110, rng) * 2.4 - .55, 0, 1)
    thin = np.exp(-np.abs(np.sin(frequency * 2.3 * (along * .8 + y * .7) + turbulence * 1.3 * fine)) * sharp * 1.3) * .7
    out = np.array(ground) + (np.array(haze) - np.array(ground)) * np.clip(warp * 2 - .5, 0, 1)[..., None]
    for amount, colour in ((thin, second), (main, vein)):
        out = out * (1 - amount[..., None]) + np.array(colour) * amount[..., None]
    return out + (noise(STRIP, (2, 6), rng)[..., None] - .5) * 7


def wood_light(pattern, plank, rng):
    """How light each part of the wood is, 0 to 1; the colour comes afterwards."""
    height, width = STRIP
    y, x = np.mgrid[:height, :width].astype(float)
    if pattern == 'plank':
        return plank
    if pattern == 'grain':
        board, top = (y > height * .5).astype(int), y % (height * .5)
        centre = np.array([[170, 560, 980], [330, 760, 1130]])[board.clip(0, 1), np.clip((x // 400).astype(int), 0, 2)]
        arch = np.hypot((x - centre) / 7.5, (top - height * .25) * 1.15) + (noise(STRIP, (30, 90), rng) - .5) * 16
        light = .56 + .22 * np.sin(arch * .62) + (noise(STRIP, (2, 30), rng) - .5) * .26
        return np.where(np.abs(y - height * .5) < 2.2, .06, light)
    if pattern == 'herringbone':
        size, count = 24., 4
        u, v = (x + y) / 2 ** .5 / size, (x - y) / 2 ** .5 / size
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        d = (i - j) % (2 * count)
        flat = d < count
        first, second = np.where(flat, i - d, i), np.where(flat, j, j - (2 * count - 1 - d))
        across = np.where(flat, v - j, u - i)
        start = np.where(flat, u - first, v - second)
        edge = np.minimum(np.minimum(across, 1 - across), np.minimum(start, count - start))
        run = np.where(flat, u, v)
    else:
        size, count = 88., 4
        i, j = np.floor(x / size).astype(int), np.floor((y + 0) / (height / 2)).astype(int)
        fx, fy = x / size % 1, y / (height / 2) % 1
        flat = (i + j) % 2 == 0
        strip = np.floor(np.where(flat, fy, fx) * count).astype(int)
        first, second = i * 9 + strip, j * 7 + flat
        across = np.where(flat, fy, fx) * count % 1
        edge = np.minimum(np.minimum(across, 1 - across), np.minimum(np.where(flat, fx, fy), 1 - np.where(flat, fx, fy)) * count)
        run = np.where(flat, x, y) / 24
    shade = np.modf(np.abs(np.sin(first * 127.1 + second * 311.7) * 43758.5))[0]
    streak = np.sin(across * 17 + np.sin(run * 1.3 + shade * 40) * 1.6 + shade * 30)
    light = .4 + shade * .32 + streak * .07 + (noise(STRIP, (3, 8), rng) - .5) * .18
    return np.where(edge < .07, .04, light)


def cover(strip, canvas, alpha, top):
    """Lay a strip over the bench of a full greenhouse drawing, with its lit front edge and shaded foot."""
    height = canvas[0] - top
    image = Image.fromarray(np.clip(strip, 0, 255).astype('uint8')).resize((canvas[1], max(height, int(180 * canvas[1] / 1200))), Image.LANCZOS)
    surface = np.zeros(canvas + (3,))
    part = np.asarray(image, float)[:height]
    surface[top:top + len(part)] = part * (1 + np.linspace(.05, -.13, len(part)))[:, None, None]
    surface[top:top + 5] = surface[top:top + 5] * .45 + 138
    return surface


rng = np.random.default_rng(11)
source = np.asarray(Image.open(ART / 'greenhouse.webp').convert('RGBA'), float)
bench = source[626:750, :, :3]
light = lightness(bench, np.ones(bench.shape[:2], bool))
plank = np.asarray(Image.fromarray((light * 255).astype('uint8')).resize((1200, 180), Image.LANCZOS), float) / 255
strips = {}
for pattern in ('plank', 'grain', 'herringbone', 'parquet'):
    tone = np.clip(wood_light(pattern, plank, rng), 0, 1)
    tone = np.asarray(Image.fromarray((tone * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(.8)), float) / 255
    for wood in ('oak', 'walnut', 'cherry', 'birch', 'ash', 'white', 'sage'):
        strips[f'{wood}-{pattern}'] = ramp(tone, COLOURS[wood])
for name in MARBLES:
    strips['marble-' + name] = marble(name, np.random.default_rng(sum(map(ord, name))))
strips['stone'] = slabs((150, 150, 146), (98, 98, 96), (110, 230), 9, np.random.default_rng(7))
strips['terracotta'] = slabs((184, 108, 78), (214, 190, 164), (118, 122), 9, np.random.default_rng(8))
strips['tile'] = slabs((216, 226, 222), (166, 178, 176), (74, 78), 6, np.random.default_rng(9))

for file, suffix, top in SCENES:
    art = np.asarray(Image.open(ART / file).convert('RGBA'), float)
    rgb, alpha = art[..., :3], art[..., 3]
    below, above = alpha.copy(), alpha.copy()
    below[:top] = 0; above[top:] = 0
    for key, _ in LOOK['bench']:
        save(cover(strips[key], alpha.shape, below, top) if key != 'oak-plank' else rgb, below, f'greenhouse-bench-{key}{suffix}.webp', 74)
    # The frame is pale paint on glass: keep its strokes and transparency, change its pigment.
    tone = lightness(rgb, above > 60)
    save(rgb, above, f'greenhouse-frame-white{suffix}.webp')
    for key, _ in LOOK['frame'][1:-1]:
        solid = np.clip(above * 1.25, 0, 255)
        save(ramp(tone * .8 + .1, COLOURS[key]), solid, f'greenhouse-frame-{key}{suffix}.webp')

art = np.asarray(Image.open(ART / 'greenhouse-shelf.webp').convert('RGBA'), float)
tone = lightness(art[..., :3], art[..., 3] > 200)
for key, _ in LOOK['shelf'][1:]:
    save(ramp(tone, COLOURS[key]), art[..., 3], f'greenhouse-shelf-{key}.webp')

# ---------------------------------------------------------------- lamps
art = np.asarray(Image.open(ART / 'greenhouse-lamp.webp').convert('RGBA'), float)
rgb, alpha = art[..., :3], art[..., 3]
height, width = alpha.shape
y, x = np.mgrid[:height, :width].astype(float)
green = (alpha > 0) & (rgb[..., 1] > rgb[..., 0] + 4) & (y > 690)
blend = np.asarray(Image.fromarray((green * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(1)), float)[..., None] / 255
tone = lightness(rgb, green)
rows = np.where(green.any(1))[0]
half = np.interp(np.arange(height), rows, [(np.ptp(np.where(green[r])[0]) + 1) / 2 for r in rows])[:, None]
CX = 120.5
u, v = np.clip((x - CX) / half, -1, 1), (y - rows[0]) / (rows[-1] - rows[0])
turn = np.arcsin(u) / np.pi + .5  # around the shade
rng = np.random.default_rng(5)


def shade(colour):
    return rgb * (1 - blend) + colour * blend


for key in ('cream', 'red', 'navy', 'brass'):
    save(shade(ramp(tone, COLOURS[key])), alpha, f'greenhouse-lamp-{key}.webp')
cream = ramp(tone, COLOURS['cream'])
save(shade(np.where((turn * 9 % 1 < .5)[..., None], ramp(tone, COLOURS['navy']), cream)), alpha, 'greenhouse-lamp-stripe.webp')
rowof = np.floor(v * 4.2)
dots = np.hypot(((turn * 9 + rowof * .5) % 1 - .5) * half / 34, (v * 4.2 % 1 - .5)) < .27
save(shade(np.where(dots[..., None], cream, ramp(tone, COLOURS['red']))), alpha, 'greenhouse-lamp-dots.webp')
check = ((turn * 7 % 1 < .5).astype(float) + (v * 3.4 % 1 < .5)) / 2
save(shade(cream * (1 - check[..., None]) + ramp(tone, COLOURS['sage']) * .8 * check[..., None]), alpha, 'greenhouse-lamp-check.webp')
flower = cream.copy()
for fx, fy, pigment in ((.2, .72, 'pink'), (.42, .8, 'red'), (.63, .68, 'pink'), (.84, .82, 'red'), (.36, .46, 'pink'), (.62, .4, 'red'), (.5, .6, 'pink'), (.5, .18, 'pink')):
    dx, dy = (turn - fx) * half * 2.7, (v - fy) * 78
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    leaf = np.hypot((dx - 9) / 6, (dy - 5) / 2.6) < 1
    flower[leaf] = ramp(tone, COLOURS['sage'])[leaf] * .8
    petal = r < 7.4 * (.68 + .32 * np.cos(a * 5))
    flower[petal] = ramp(tone, COLOURS[pigment])[petal]
    flower[r < 2.1] = (232, 188, 84)
save(shade(flower), alpha, 'greenhouse-lamp-flower.webp')
points = np.column_stack([rng.random(46), rng.random(46) ** .8])
distance = np.sort(np.hypot((turn[..., None] - points[:, 0]) * 2.6, v[..., None] - points[:, 1]), -1)
which = np.argmin(np.hypot((turn[..., None] - points[:, 0]) * 2.6, v[..., None] - points[:, 1]), -1)
glass = np.array([(214, 96, 70), (238, 186, 84), (92, 146, 116), (84, 128, 176), (236, 220, 178), (166, 104, 150)], float)[which % 6] * (.72 + tone[..., None] * .5)
glass[(distance[..., 1] - distance[..., 0]) < .035] = (48, 42, 38)
save(shade(glass), alpha, 'greenhouse-lamp-stained.webp')

cord = alpha.copy(); cord[684:] = 0


def lamp(name, colour, cover_, cap=(664, 677, 22), foot=None):
    """A new shape on the same cord. cover_ is its coverage, 0 to 1."""
    edge = np.clip(cover_, 0, 1)
    body = colour + (noise(alpha.shape, (5, 9), rng)[..., None] - .5) * 12
    out = np.where(cord[..., None] > 0, rgb, body) * (1 - edge[..., None]) + body * edge[..., None]
    metal = Image.new('L', (width, height), 0)
    draw = ImageDraw.Draw(metal)
    for part in filter(None, (cap, foot)):
        draw.rounded_rectangle((CX - part[2], part[0], CX + part[2], part[1]), 4, fill=255)
    metal = np.asarray(metal.filter(ImageFilter.GaussianBlur(.8)), float) / 255
    fitting = ramp(np.clip(.75 - np.abs(x - CX - 0) / 40, 0, 1), COLOURS['wood'])
    out = out * (1 - metal[..., None]) + fitting * metal[..., None]
    save(out, np.maximum(np.maximum(cord, edge * 255), metal * 255), f'greenhouse-lamp-{name}.webp')


def oval(cy, rx, ry, cx=CX):
    return np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)


WARM = ((214, 158, 92), (250, 220, 158), (255, 249, 226))
soft = lambda r, scale: np.clip((1 - r) * scale, 0, 1)
r = oval(742, 84, 70)
ribs = .5 + .5 * np.cos((y - 742) / 70 * np.pi * 7.5 + ((x - CX) / 84) ** 2 * .9 * np.sign(y - 742))
lamp('lantern', ramp(np.clip((1.08 - r ** 2 * .62) * .88 + ribs * .1, 0, 1), WARM), soft(r, 60), foot=(808, 819, 20))
r = oval(746, 70, 68)
shine = np.exp(-(((x - 96) / 13) ** 2 + ((y - 716) / 20) ** 2))
lamp('globe', ramp(np.clip(1.05 - r ** 2 * .5 + shine * .3, 0, 1), ((190, 176, 150), (246, 232, 200), (255, 253, 244))), soft(r, 50) * .96)
r = oval(772, 88, 92); bulb = oval(776, 25, 25)
dome = soft(r, 60) * np.clip(777 - y, 0, 1)
tint = ramp(np.clip(.62 - (x - CX) / 260 - r * .1 + np.exp(-((x - 84) / 16) ** 2) * .2, 0, 1), COLOURS['black'])
rim = np.abs(y - 775) < 3
lit = ramp(np.clip(1.1 - bulb ** 2 * .6, 0, 1), WARM)
inside = soft(bulb, 20) * (y >= 776)
lamp('dome', np.where(inside[..., None] > 0, lit, np.where(rim[..., None], ramp(np.full_like(x, .7), COLOURS['brass']), tint)), np.maximum(dome, inside))
side = np.maximum(62 + (y - 684) * .2, 1)
drum = np.clip(side - np.abs(x - CX), 0, 1) * ((y > 684) & (y < 800))
pleat = .5 + .5 * np.sin(np.arcsin(np.clip((x - CX) / side, -1, 1)) * 26)
lamp('drum', np.where(((y < 690) | (y > 793))[..., None], ramp(np.full_like(x, .5), COLOURS['brass']), ramp(np.clip(.96 - ((x - CX) / side) ** 2 * .45 - np.abs(y - 746) / 260 - pleat * .13, 0, 1), WARM)), drum)
t = np.clip((y - 676) / 132, 0, 1)
bell = 18 + 58 * np.sin(np.clip(t * 1.25, 0, 1) * np.pi / 2) ** 1.4 + np.where(t > .8, (t - .8) * 60, 0)
lobe = np.abs(np.sin(np.arcsin(np.clip((x - CX) / bell, -1, 1)) * 2.5 + np.pi / 2))
tulip = np.clip(bell - np.abs(x - CX), 0, 1) * (y > 676) * (y < 800 + lobe * 12)
lamp('tulip', ramp(np.clip(1.02 - ((x - CX) / bell) ** 2 * .5 - (lobe < .16) * .16 - t * .1, 0, 1), ((206, 132, 126), (248, 204, 186), (255, 246, 228))), tulip * .97)
neck = np.clip(1 - np.abs(x - CX) / 17, 0, 1) * 12 * ((y > 676) & (y < 720))
r = oval(752, 42, 46)
wire = np.exp(-np.abs(np.abs(x - CX) - 9 - 4 * np.sin(y / 5)) / 1.3) * ((y > 722) & (y < 772))
halo = np.clip(1 - r ** 2 * .75, 0, 1)
lamp('bulb', ramp(halo * .8 + .15, WARM) * (1 - wire[..., None]) + np.array((236, 128, 40)) * wire[..., None], np.maximum(soft(r, 30), np.clip(neck, 0, 1)) * .93, cap=(660, 694, 15))
big = Image.new('RGB', (width * 4, height * 4)); mask = Image.new('L', big.size, 0)
paint, keep = ImageDraw.Draw(big), ImageDraw.Draw(mask)
cy = 748
tips = [(np.pi / 4 * k - np.pi / 2, 72 if k % 2 == 0 else 52) for k in range(8)]
for k, (angle, reach) in enumerate(tips):
    tip = (CX + np.cos(angle) * reach, cy + np.sin(angle) * reach)
    for turn_, bright in ((-1, .98), (1, .6)):
        inner = angle + turn_ * np.pi / 8
        shape = [(CX, cy), tip, (CX + np.cos(inner) * 27, cy + np.sin(inner) * 27)]
        shape = [(a * 4, b * 4) for a, b in shape]
        paint.polygon(shape, fill=tuple(ramp(np.array(bright - .1 * (k % 2)), WARM).astype(int))); keep.polygon(shape, fill=255)
        paint.line(shape + shape[:1], fill=(150, 104, 52), width=5)
star = np.asarray(big.resize((width, height), Image.LANCZOS), float)
lamp('star', star, np.asarray(mask.resize((width, height), Image.LANCZOS), float) / 255)

# ---------------------------------------------------------------- one sheet of small pictures per choice
CELL = (96, 64)


def sky_file(key):
    name, _, n = key.rpartition('-')
    return key if name in ('day', 'sunset', 'cloudy', 'night') or key == 'dawn-2' else name


def thumb(part, key):
    cell = Image.new('RGB', CELL, (226, 236, 240))
    if part == 'sky':
        if key == 'auto':
            for i, name in enumerate(('dawn', 'day-1', 'night-1')):
                cell.paste(Image.open(ART / f'greenhouse-sky-{name}.webp').convert('RGB').crop((250, 0, 850, 600)).resize((32, 64), Image.LANCZOS), (i * 32, 0))
            return cell
        if key == 'weather':
            for i, name in enumerate(('cloudy-1', 'rainbow', 'rain')):
                cell.paste(Image.open(ART / f'greenhouse-sky-{name}.webp').convert('RGB').crop((250, 0, 850, 600)).resize((32, 64), Image.LANCZOS), (i * 32, 0))
            return cell
        return Image.open(ART / f'greenhouse-sky-{sky_file(key)}.webp').convert('RGB').crop((0, 0, 1200, 640)).resize(CELL, Image.LANCZOS)
    if key == 'none':
        ImageDraw.Draw(cell).line((30, 48, 66, 16), fill=(110, 124, 130), width=3)
        return cell
    if part == 'bench':
        return Image.fromarray(np.clip(strips[key], 0, 255).astype('uint8')).crop((330, 0, 600, 180)).resize(CELL, Image.LANCZOS)
    if part == 'frame':
        picture = Image.open(ART / f'greenhouse-frame-{key}-wide.webp').crop((40, 0, 1000, 640))
        cell.paste((168, 198, 214), (0, 0, *CELL))
    elif part == 'shelf':
        picture = Image.open(ART / ('greenhouse-shelf.webp' if key == 'oak' else f'greenhouse-shelf-{key}.webp')).crop((0, 0, 210, 60))
    else:
        cell.paste((92, 104, 128), (0, 0, *CELL))
        picture = Image.open(ART / ('greenhouse-lamp.webp' if key == 'green' else f'greenhouse-lamp-{key}.webp')).crop((0, 640, 240, 826))
    picture = picture.convert('RGBA'); picture.thumbnail((CELL[0] - 4, CELL[1] - 2), Image.LANCZOS)
    cell.paste(picture, ((CELL[0] - picture.width) // 2, (CELL[1] - picture.height) // 2), picture)
    return cell


for part, choices in LOOK.items():
    sheet = Image.new('RGB', (CELL[0] * len(choices), CELL[1]))
    for i, (key, _) in enumerate(choices):
        sheet.paste(thumb(part, key), (CELL[0] * i, 0))
    sheet.save(ART / f'greenhouse-pick-{part}.webp', quality=80, method=6)
