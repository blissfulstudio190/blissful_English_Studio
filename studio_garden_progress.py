"""One progress projection for the owner, teacher, and read-only preview.

Callers must authorize the owner first. Only trusted learning/assessment writes
(and the owner's garden refresh) persist an earned cycle.
"""
from studio_garden_care import garden_order
from studio_items import studio_read
from studio_learning_rules import garden_growth_state

GARDEN_LIMIT = 12


def garden_level_progress(c, owner, *, total=None, persist=True):
    latest = next(iter(studio_read(c, 'teacher_level_history', owner, limit=1)), {})
    if total is None:
        total = c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=?', (owner,)).fetchone()[0]
    old = c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?', (owner,)).fetchone()
    completed = old['completed'] if old else 0
    result = garden_growth_state(latest.get('level', 'unassessed'), total, completed)
    if persist and result['master_count'] > completed:
        c.execute("""INSERT INTO learning_garden_cycles(owner,completed) VALUES(?,?)
            ON CONFLICT(owner) DO UPDATE SET completed=MAX(completed,excluded.completed)""",
                  (owner, result['master_count']))
    return result


def garden_progress(c, owner, day=None, *, persist=False):
    counts = {r['activity']: r['n'] for r in c.execute(
        'SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity', (owner,))}
    total = sum(counts.values())
    result = garden_level_progress(c, owner, total=total, persist=persist)
    result.update(points=total, counts=counts, variety_order=garden_order(c, owner))
    if day is not None:
        result.update(today=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?',
                                      (owner, day)).fetchone()[0], limit=GARDEN_LIMIT)
    return result
