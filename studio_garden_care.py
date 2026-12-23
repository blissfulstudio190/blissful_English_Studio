"""Visual care is independent of earned points, levels and garden milestones."""
import random
from collections import Counter
from datetime import date, datetime

VARIETIES = 30

# Keep every previously earned plant and the one in progress at the palette
# change. Null timestamps belong to the original garden. No member migration.
PALETTE_CHANGE = datetime.fromisoformat('2026-12-21T04:00:00+09:00').timestamp()


def garden_order(c, owner):
    order = _base_order(c, owner)
    chosen = dict(c.execute('SELECT cycle,variety FROM garden_seed_choices WHERE owner=?', (owner,)).fetchall())
    return planted_order(order, chosen) if chosen else order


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


def seed_choice(growth, order, owner, chosen=None):
    """Three seeds from species this garden has not grown, once the current seeds are ripe.

    A seed can be chosen while the soil is watered (90-99 points) or, when points jump
    past that window, before the new seed has sprouted. The offer never changes on refresh.
    """
    cycle, n = growth['master_count'], growth['growth_points']
    if n >= 90:
        cycle += 1
    elif not cycle or n >= 5 or (chosen is not None and cycle in chosen):
        return None
    grown = Counter(order[i % len(order)] for i in range(cycle))
    fewest = min(grown[slot] for slot in range(VARIETIES))
    pool = [slot for slot in range(VARIETIES) if grown[slot] == fewest]
    offers = random.Random(f'garden-seeds:{owner}:{cycle}').sample(pool, min(3, len(pool)))
    return dict(cycle=cycle, offers=offers, chosen=(chosen or {}).get(cycle))


def garden_seeds(c, owner, growth):
    chosen = dict(c.execute('SELECT cycle,variety FROM garden_seed_choices WHERE owner=?', (owner,)).fetchall())
    return seed_choice(growth, garden_order(c, owner), owner, chosen)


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
    c.execute("""CREATE TABLE IF NOT EXISTS garden_seed_choices(
        owner TEXT NOT NULL, cycle INTEGER NOT NULL, variety INTEGER NOT NULL, PRIMARY KEY(owner,cycle))""")


def care(c, owner, today, visitor):
    last = c.execute('SELECT MAX(day) FROM learning_garden WHERE owner=? AND day<=?',
                     (owner, today)).fetchone()[0]
    days = (date.fromisoformat(today)-date.fromisoformat(last)).days if last else 0
    total, mine = c.execute("""SELECT COUNT(*), MAX(visitor=?) FROM garden_water
        WHERE owner=? AND day=?""", (visitor, owner, today)).fetchone()
    wilt = max(0, int(days >= 3) + int(days >= 7) - int(bool(total)))
    return dict(wilt=wilt, watered=bool(mine), drops=total)


def art_seed(owner):
    # Match the existing StudioGardenArt palette without sending the account id.
    value = 2166136261
    for char in 'student:' + owner:
        value = ((value ^ ord(char)) * 16777619) & 0xffffffff
    return value


def appearance(growth, order, *, own=False):
    n = growth['growth_points']
    # Only the owner sees the individual sprouting steps. Other visitors
    # still get the broad visual phase without the score or assessment.
    phase = n if own and n < 5 else max(i for i in (0,5,15,35,43,51,60,70,80,90) if n >= i)
    return dict(phase=phase,
                new_seed=bool(growth['master_count'] and n < 5),
                variety_offset=order[growth['master_count'] % len(order)])
