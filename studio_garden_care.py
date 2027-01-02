"""Garden plants and care. The level picks the kind of plant; it never holds growth back."""
import json
import random
from collections import Counter
from datetime import date, datetime
from pathlib import Path

VARIETIES = 30
# Only these stages are public. At 100 points the next cycle begins at zero.
PUBLIC_GROWTH_STAGES = (0, 5, 15, 35, 43, 51, 60, 70, 80, 90)
# Species indexes in garden-art.js: garden flowers, then flowering shrubs, then fruit trees.
LEVEL_SPECIES = (
    (('unassessed', 'A0', 'A1', 'A2'), frozenset({11, 12, 13, 14, 15, 16, 17, 18, 28, 29})),
    (('B1', 'B2'), frozenset({6, 19, 20, 21, 22, 23, 24, 25, 26, 27})),
    (('C1', 'C2'), frozenset({0, 1, 2, 3, 4, 5, 7, 8, 9, 10})),
)

# Keep every previously earned plant and the one in progress at the palette
# change. Null timestamps belong to the original garden. No member migration.
PALETTE_CHANGE = datetime.fromisoformat('2026-12-21T04:00:00+09:00').timestamp()


def _choices(c, owner):
    return dict(c.execute('SELECT cycle,variety FROM garden_seed_choices WHERE owner=?', (owner,)).fetchall())


def garden_order(c, owner, growth=None):
    """Species slot for every plant. With growth, a pot still sprouting follows the member's level."""
    order, chosen = _base_order(c, owner), _choices(c, owner)
    if growth and growth['growth_points'] < 5 and growth['master_count'] not in chosen:
        chosen[growth['master_count']] = _level_plant(order, chosen, owner, growth)
    return planted_order(order, chosen) if chosen else order


def species_index(owner, slot):
    """The species garden-art.js draws for this member's slot (gardenVariety)."""
    seed, mask = art_seed(owner), 0xffffffff

    def pick(salt, count):
        v = seed ^ salt
        v = ((v ^ (v >> 16)) * 0x7feb352d) & mask
        v = ((v ^ (v >> 15)) * 0x846ca68b) & mask
        return (v ^ (v >> 16)) % count
    start, count = (0, 19) if slot < 19 else (19, 11)
    return start + (pick(0x125adf, count) + (slot - start) * (1 + pick(0x7391ac, count - 1))) % count


def level_slots(owner, level):
    species = next((group for levels, group in LEVEL_SPECIES if level in levels), LEVEL_SPECIES[0][1])
    return [slot for slot in range(VARIETIES) if species_index(owner, slot) in species]


def _level_plant(base, chosen, owner, growth):
    order, cycle = planted_order(base, chosen) if chosen else base, growth['master_count']
    grown = Counter(order[i % len(order)] for i in range(cycle))
    slots = level_slots(owner, growth['level'])
    fewest = min(grown[slot] for slot in slots)
    return random.Random(f'garden-plant:{owner}:{cycle}').choice([slot for slot in slots if grown[slot] == fewest])


def settle_plant(c, owner, before, after):
    """Fix the kind once its sprout is grown, so a later level change never swaps the plant."""
    if before['master_count'] == after['master_count'] and before['growth_points'] < 5 <= after['growth_points']:
        chosen = _choices(c, owner)
        if before['master_count'] not in chosen:
            c.execute('INSERT OR IGNORE INTO garden_seed_choices(owner,cycle,variety) VALUES(?,?,?)',
                      (owner, before['master_count'], _level_plant(_base_order(c, owner), chosen, owner, before)))


def planted_order(base, chosen):
    """Apply chosen seeds. Later plants without a choice use the least grown species first."""
    first, last = min(chosen), max(chosen)
    order = [base[i % len(base)] for i in range(first)]
    grown = Counter(order)
    for cycle in range(first, last + 1 + VARIETIES):
        pick = chosen.get(cycle)
        if pick is None:
            pick = min(base[-VARIETIES:], key=lambda slot: grown[slot])
        order.append(pick)
        grown[pick] += 1
    return order


def seed_choice(growth, order, owner, chosen=None, slots=range(VARIETIES)):
    """Three seeds from the level's species this garden has grown least, once the current seeds are ripe.

    A seed can be chosen while the soil is watered (90-99 points) or, when points jump
    past that window, before the new seed has sprouted. The offer never changes on refresh.
    """
    cycle, n = growth['master_count'], growth['growth_points']
    if n >= 90:
        cycle += 1
    elif not cycle or n >= 5 or (chosen is not None and cycle in chosen):
        return None
    grown = Counter(order[i % len(order)] for i in range(cycle))
    fewest = min(grown[slot] for slot in slots)
    pool = [slot for slot in slots if grown[slot] == fewest]
    offers = random.Random(f'garden-seeds:{owner}:{cycle}').sample(pool, min(3, len(pool)))
    return dict(cycle=cycle, offers=offers, chosen=(chosen or {}).get(cycle))


def garden_seeds(c, owner, growth):
    return seed_choice(growth, garden_order(c, owner, growth), owner, _choices(c, owner), level_slots(owner, growth['level']))


def plant_seed(c, owner, growth, cycle, variety):
    """Save one offered seed inside the caller's write transaction."""
    offer = garden_seeds(c, owner, growth)
    if not offer or type(cycle) is not int or type(variety) is not int:
        return False
    if cycle != offer['cycle'] or variety not in offer['offers']:
        return False
    c.execute("""INSERT INTO garden_seed_choices(owner,cycle,variety) VALUES(?,?,?)
        ON CONFLICT(owner,cycle) DO UPDATE SET variety=excluded.variety""", (owner, cycle, variety))
    return True


def _base_order(c, owner):
    prior = c.execute("""SELECT COUNT(*) FROM learning_garden
                         WHERE owner=? AND (created IS NULL OR created<?)""",
                      (owner, PALETTE_CHANGE)).fetchone()[0]
    # Each full old rotation stays intact. Weave the new flowers into the
    # unfinished rotation starting immediately after the current plant.
    full, keep = divmod(prior // 100, 19)
    order = list(range(19)) * full + list(range(keep + 1))
    remaining = list(range(keep + 1, 19))
    for new in range(19, 30):
        order.append(new)
        order.extend(remaining[:2])
        del remaining[:2]
    return order


def water_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water(
        owner TEXT, day TEXT, visitor TEXT, PRIMARY KEY(owner,day,visitor))""")
    # The receipt remains unique per owner/day/visitor, including a same-day plant transition.
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_cycles(
        owner TEXT NOT NULL,day TEXT NOT NULL,visitor TEXT NOT NULL,cycle INTEGER NOT NULL CHECK(cycle>=0),
        PRIMARY KEY(owner,day,visitor))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_water_cycle AFTER DELETE ON garden_water BEGIN
        DELETE FROM garden_water_cycles WHERE owner=OLD.owner AND day=OLD.day AND visitor=OLD.visitor;
    END""")
    # When each day's latest water arrived, for its notice.
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_news(
        owner TEXT NOT NULL, day TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TABLE IF NOT EXISTS garden_seed_choices(
        owner TEXT NOT NULL, cycle INTEGER NOT NULL, variety INTEGER NOT NULL, PRIMARY KEY(owner,cycle))""")
    c.execute("""CREATE TABLE IF NOT EXISTS garden_layouts(
        owner TEXT NOT NULL, view TEXT NOT NULL, places TEXT NOT NULL, PRIMARY KEY(owner,view))""")
    c.execute('CREATE TABLE IF NOT EXISTS garden_looks(owner TEXT PRIMARY KEY, look TEXT NOT NULL)')


# Places a pot can stand: the middle of the bench first, then both sides, then the shelves.
LAYOUT_PLACES = {'wide': 9, 'phone': 5}


def garden_layouts(c, owner):
    return {row[0]: json.loads(row[1]) for row in c.execute('SELECT view,places FROM garden_layouts WHERE owner=?', (owner,))}


def save_garden_layout(c, owner, growth, data):
    """places[i] is the finished plant's cycle, -1 for the growing pot, or None for an empty place."""
    view, places = (data.get('view'), data.get('places')) if isinstance(data, dict) else (None, None)
    if not isinstance(view, str) or view not in LAYOUT_PLACES or not isinstance(places, list) or len(places) != LAYOUT_PLACES[view]:
        return False
    pots = [pot for pot in places if pot is not None]
    if any(type(pot) is not int or not -1 <= pot < growth['master_count'] for pot in pots) or len(set(pots)) != len(pots) or -1 not in pots:
        return False
    c.execute("""INSERT INTO garden_layouts(owner,view,places) VALUES(?,?,?)
        ON CONFLICT(owner,view) DO UPDATE SET places=excluded.places""", (owner, view, json.dumps(places)))
    return True


# The backgrounds and pots a member can choose. The page reads the same file.
LOOKS = {part: frozenset(key for key, _ in choices) for part, choices in json.loads(
    (Path(__file__).resolve().parent / 'frontend/shared/greenhouse-look.json').read_text(encoding='utf-8')).items()}


def garden_look(c, owner):
    """Only what the member chose. A choice that is no longer offered falls back to the usual one."""
    row = c.execute('SELECT look FROM garden_looks WHERE owner=?', (owner,)).fetchone()
    return {part: key for part, key in json.loads(row[0]).items() if key in LOOKS.get(part, ())} if row else {}


def save_garden_look(c, owner, data):
    if not isinstance(data, dict) or not data or any(
            part not in LOOKS or not isinstance(key, str) or key not in LOOKS[part] for part, key in data.items()):
        return False
    c.execute('INSERT INTO garden_looks(owner,look) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET look=excluded.look',
              (owner, json.dumps({**garden_look(c, owner), **data})))
    return True


def greenhouse(c, owner, growth, order):
    """The finished pots a visitor sees, where the owner placed them on a small screen.

    The same rules as greenhousePlaces in learning-tools.js. Only the pots on view are sent,
    never how many plants the member has grown.
    """
    size, count, growing = LAYOUT_PLACES['phone'], growth['master_count'], -1
    recent = [count - 1 - i for i in range(min(count, size - 1))]
    places = [None] * size
    for place, pot in enumerate(garden_layouts(c, owner).get('phone', [])[:size]):
        if (pot == growing and place < 3 or pot in recent) and pot not in places:
            places[place] = pot
    if growing not in places:
        places[0 if places[0] is None else next(i for i in range(3) if places[i] is None)] = growing
    for cycle in reversed(recent):
        if cycle not in places:
            usual = cycle % (size - 1) + 1
            places[usual if places[usual] is None else places.index(None)] = cycle
    return dict(look=garden_look(c, owner), growing_place=places.index(growing),
                pots=[dict(place=place, slot=order[pot % len(order)], glaze=pot % 5)
                      for place, pot in enumerate(places) if pot is not None and pot != growing],
                pot_cycles=[pot for pot in places if pot is not None and pot != growing])


def care(c, owner, today, visitor, scope=None):
    last = c.execute('SELECT MAX(day) FROM learning_garden WHERE owner=? AND day<=?',
                     (owner, today)).fetchone()[0]
    days = (date.fromisoformat(today)-date.fromisoformat(last)).days if last else 0
    # Received water adds up over every day, like hearts. Only today's water revives the plant.
    total, fresh, mine = c.execute("""SELECT COUNT(*), TOTAL(day=?1), TOTAL(day=?1 AND visitor=?2)
        FROM garden_water WHERE owner=?3""", (today, visitor, owner)).fetchone()
    wilt = max(0, int(days >= 3) + int(days >= 7) - int(bool(fresh)))
    if scope is not None:
        from studio_garden_water_history import water_count
        total = water_count(c, owner, scope)
    return dict(wilt=wilt, watered=bool(mine), drops=total)


def art_seed(owner):
    # Match the existing StudioGardenArt palette without sending the account id.
    value = 2166136261
    for char in 'student:' + owner:
        value = ((value ^ ord(char)) * 16777619) & 0xffffffff
    return value


def appearance(growth, order, *, own=False):
    n = growth['growth_points']
    # Draw the same plant in the owner’s feed and dashboard. Other viewers
    # only receive the public milestone, never the exact progress between them.
    phase = n if own else max(i for i in PUBLIC_GROWTH_STAGES if n >= i)
    return dict(phase=phase,
                new_seed=bool(growth['master_count'] and n < 5),
                variety_offset=order[growth['master_count'] % len(order)])
