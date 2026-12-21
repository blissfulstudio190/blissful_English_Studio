"""Visual care is independent of earned points, levels and garden milestones."""
from datetime import date, datetime


# Keep every previously earned plant and the one in progress at the palette
# change. Null timestamps belong to the original garden. No member migration.
PALETTE_CHANGE = datetime.fromisoformat('2026-12-21T04:00:00+09:00').timestamp()


def garden_order(c, owner):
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
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water_messages(
        id TEXT PRIMARY KEY NOT NULL, en TEXT NOT NULL, ko TEXT NOT NULL, en_key TEXT NOT NULL UNIQUE)""")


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
