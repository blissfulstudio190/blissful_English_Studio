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


def growth_steps(c, owner):
    earlier, days = c.execute('''SELECT COUNT(CASE WHEN day<? THEN 1 END),COUNT(DISTINCT CASE WHEN day>=? THEN day END)
                        FROM learning_garden WHERE owner=?''', (GARDEN_DAILY_FROM, GARDEN_DAILY_FROM, owner)).fetchone()
    return earlier + days * GARDEN_PLANT_STEPS // GARDEN_PLANT_DAYS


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


def garden_progress(c, owner, day=None, *, persist=False):
    rows = c.execute('''SELECT activity, COUNT(*) AS n, SUM(day=?) AS today
                        FROM learning_garden WHERE owner=? GROUP BY activity''', (day, owner)).fetchall()
    counts = {row['activity']: row['n'] for row in rows}
    total = sum(counts.values())
    result = garden_level_progress(c, owner, persist=persist)
    result.update(points=total, counts=counts, variety_order=garden_order(c, owner, result))
    if day is not None:
        result.update(today=sum(row['today'] or 0 for row in rows), limit=GARDEN_LIMIT, gifts=gifts_today(c, owner, day))
    return result
