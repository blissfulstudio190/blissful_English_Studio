"""One progress projection for the owner, teacher, and read-only preview.

Callers must authorize the owner first. Only trusted learning/assessment writes
(and the owner's garden refresh) persist an earned cycle.
"""
from studio_garden_care import garden_order
from studio_items import studio_read
from studio_learning_rules import GARDEN_PLANT_STEPS, garden_growth_state

GARDEN_LIMIT = 12
# From this day a plant grows once per learning day, however many times it is watered:
# 100 steps in 40 learning days. Earlier activities keep the single step they already
# earned, so no garden shrinks and no half-grown plant changes.
GARDEN_PLANT_DAYS = 40
GARDEN_DAILY_FROM = '2027-01-01'


def growth_steps(c, owner, through='9999-12-31'):
    earlier, days = c.execute('''SELECT COUNT(CASE WHEN day<? THEN 1 END),COUNT(DISTINCT CASE WHEN day>=? THEN day END)
                        FROM learning_garden WHERE owner=? AND day<=?''', (GARDEN_DAILY_FROM, GARDEN_DAILY_FROM, owner, through)).fetchone()
    return earlier + days * GARDEN_PLANT_STEPS // GARDEN_PLANT_DAYS


def growth_timeline(c, owner):
    """(day, steps grown by its end) for every learning day, by the same rule as growth_steps."""
    earlier = days = 0
    for day, count in c.execute('SELECT day,COUNT(*) FROM learning_garden WHERE owner=? GROUP BY day ORDER BY day', (owner,)):
        if day < GARDEN_DAILY_FROM:
            earlier += count
        else:
            days += 1
        yield day, earlier + days * GARDEN_PLANT_STEPS // GARDEN_PLANT_DAYS


def garden_level_progress(c, owner, *, persist=True):
    latest = next(iter(studio_read(c, 'teacher_level_history', owner, limit=1)), {})
    old = c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?', (owner,)).fetchone()
    completed = old['completed'] if old else 0
    result = garden_growth_state(latest.get('level', 'unassessed'), growth_steps(c, owner), completed)
    if persist and result['master_count'] > completed:
        c.execute("""INSERT INTO learning_garden_cycles(owner,completed) VALUES(?,?)
            ON CONFLICT(owner) DO UPDATE SET completed=MAX(completed,excluded.completed)""",
                  (owner, result['master_count']))
    return result


# A finished diary is sunlight and reading is fresh soil (food). Reviewing and every other activity is water.
GARDEN_GIFTS = {'diary': 'sun', 'content': 'food', 'read': 'food', 'listen': 'food', 'shadow': 'food'}


def gifts_today(c, owner, day):
    given = {GARDEN_GIFTS.get(row['activity'], 'water') for row in c.execute(
        'SELECT DISTINCT activity FROM learning_garden WHERE owner=? AND day=?', (owner, day))}
    return {gift: gift in given for gift in ('sun', 'water', 'food')}


def neglected_gift(c, owner, given):
    """Of what is still to come today, what this plant has gone without the longest. None when all three are done."""
    last = {gift: '' for gift, done in given.items() if not done}
    for row in c.execute('SELECT activity,MAX(day) AS day FROM learning_garden WHERE owner=? GROUP BY activity', (owner,)):
        gift = GARDEN_GIFTS.get(row['activity'], 'water')
        if gift in last:
            last[gift] = max(last[gift], row['day'])
    return min(last, key=last.get, default=None)


def garden_progress(c, owner, day=None, *, persist=False):
    rows = c.execute('''SELECT activity, COUNT(*) AS n, SUM(day=?) AS today
                        FROM learning_garden WHERE owner=? GROUP BY activity''', (day, owner)).fetchall()
    counts = {row['activity']: row['n'] for row in rows}
    total = sum(counts.values())
    result = garden_level_progress(c, owner, persist=persist)
    result.update(points=total, counts=counts, variety_order=garden_order(c, owner, result))
    if day is not None:
        gifts = gifts_today(c, owner, day)
        result.update(today=sum(row['today'] or 0 for row in rows), limit=GARDEN_LIMIT, gifts=gifts,
                      next_gift=neglected_gift(c, owner, gifts))
    return result
