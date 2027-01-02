"""Immutable plant-cycle attribution for received water, without replacing the daily receipt.

Existing date-only receipts use the same boundary convention as plant_memory:
the day that completed a plant belongs to that plant. Exact new receipts are
stamped with the actual cycle, even if a plant changes again that day.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class WaterCycle:
    cycle: int
    start: str
    end: str

    def params(self):
        return dict(plant_cycle=self.cycle, cycle_start=self.start, cycle_end=self.end)

    def clause(self, owner, day, visitor):
        # Only trusted constant column names are supplied by callers.
        return f"""COALESCE((SELECT wc.cycle FROM garden_water_cycles wc
            WHERE wc.owner={owner} AND wc.day={day} AND wc.visitor={visitor}),
            CASE WHEN {day}>:cycle_start AND {day}<=:cycle_end
            THEN :plant_cycle ELSE -1 END)=:plant_cycle"""


def cycle_scope(c, owner, cycle=None, current=None):
    from studio_garden_progress import growth_steps, growth_timeline
    from studio_learning_rules import GARDEN_PLANT_STEPS

    if current is None:
        current = growth_steps(c, owner) // GARDEN_PLANT_STEPS
    if cycle is None:
        cycle = current
    if type(cycle) is not int or not 0 <= cycle <= current:
        raise ValueError('Invalid plant cycle')
    start, end = '', '9999-12-31'
    if current:
        for day, steps in growth_timeline(c, owner):
            if cycle and not start and steps >= cycle * GARDEN_PLANT_STEPS:
                start = day
            if steps >= (cycle + 1) * GARDEN_PLANT_STEPS:
                end = day
                break
    return WaterCycle(cycle, start, end)


def record_water(c, owner, day, visitor):
    """Stamp only a new receipt; the caller owns the same write transaction."""
    from studio_garden_progress import growth_steps
    from studio_learning_rules import GARDEN_PLANT_STEPS

    added = c.execute('INSERT OR IGNORE INTO garden_water VALUES(?,?,?)',
                      (owner, day, visitor)).rowcount == 1
    if added:
        cycle = growth_steps(c, owner) // GARDEN_PLANT_STEPS
        c.execute('INSERT INTO garden_water_cycles VALUES(?,?,?,?)',
                  (owner, day, visitor, cycle))
    return added


def water_count(c, owner, scope):
    return c.execute('SELECT COUNT(*) FROM garden_water w WHERE w.owner=:owner AND ' +
                     scope.clause('w.owner', 'w.day', 'w.visitor'),
                     dict(owner=owner, **scope.params())).fetchone()[0]
