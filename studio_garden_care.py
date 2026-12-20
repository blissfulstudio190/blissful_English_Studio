"""Visual care is independent of earned points, levels and garden milestones."""
from datetime import date


def water_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS garden_water(
        owner TEXT, day TEXT, visitor TEXT, PRIMARY KEY(owner,day,visitor))""")


def care(c, owner, today, visitor):
    water_schema(c)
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


def appearance(growth):
    n = growth['growth_points']
    # Only the visual phase is shared, never the actual score or assessment.
    return dict(phase=max(i for i in (0,5,15,35,43,51,60,70,80,90) if n >= i),
                new_seed=bool(growth['master_count'] and n < 5),
                variety_offset=growth['master_count'] % 19)
