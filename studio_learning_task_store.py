"""Owner-scoped To-do ordering and compact completed-history projections."""
import hashlib
import json
from datetime import datetime, timezone
from studio_items import studio_read
from studio_learning_task_groups import task_groups

TASK_KIND = 'learning_task'
TASK_LIMIT = 100
HISTORY_PAGE_SIZE = 5


def task_order_key(row):
    position = row.get('position')
    return (position if isinstance(position, int) else -1,
            not row.get('urgent'), not row.get('important'), row.get('deadline') or '9999-12-31')


def task_move_undo(c, owner, ident, group, destination):
    """Capture the actual prior slot, including archived rows absent from compact UI snapshots."""
    ordered = sorted((r for r in studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT)
                      if not r.get('delete_until') and (r.get('group_id') or None) == group),
                     key=task_order_key)
    ids = [r['id'] for r in ordered]
    index = ids.index(ident)
    undo = dict(action='move_group', id=ident, group_id=group, expected_group_id=destination)
    if index+1 < len(ids):
        undo.update(placement='before', anchor_id=ids[index+1])
    elif index:
        undo.update(placement='after', anchor_id=ids[index-1])
    else:
        undo['placement'] = 'start'
    return undo


def place_task_in_group(c, owner, ident, group, placement, anchor=None):
    """Move one task relative to an owner-scoped destination row, atomically.

    Include hidden completed/expired rows when rewriting just this group's
    positions. Never rewrite their other payload fields or another group's order.
    """
    if placement not in ('before', 'after', 'start', 'end'):
        raise ValueError('이동 위치를 확인해 주세요.')
    if placement in ('before', 'after'):
        if not isinstance(anchor, str) or not anchor or len(anchor) > 100 or anchor == ident:
            raise ValueError('이동 위치를 확인해 주세요.')
    elif anchor is not None:
        raise ValueError('이동 위치를 확인해 주세요.')
    rows = [r for r in studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT)
            if not r.get('delete_until') and (r.get('group_id') or None) == group]
    ordered = sorted(rows, key=task_order_key)
    ids = [r['id'] for r in ordered if r['id'] != ident]
    if placement in ('before', 'after'):
        if anchor not in ids:
            raise LookupError('이동할 위치가 변경되었어요. 다시 시도해 주세요.')
        index = ids.index(anchor) + (placement == 'after')
    else:
        index = 0 if placement == 'start' else len(ids)
    ids.insert(index, ident)
    positions = {r['id']: r.get('position') for r in rows}
    for position, task_id in enumerate(ids):
        if positions.get(task_id) == position:
            continue
        c.execute("""UPDATE studio_items SET payload=json_set(payload,'$.position',?)
            WHERE kind=? AND owner=? AND id=? AND json_extract(payload,'$.delete_until') IS NULL""",
                  (position, TASK_KIND, owner, task_id))


def preserve_group_slots(rows, lookup, ids, group_ids):
    def key(row):
        return row.get('group_id') if row.get('group_id') in group_ids else None
    selected = {key(lookup[ident]) for ident in ids}
    if len(selected) != 1:
        return ids
    group = next(iter(selected))
    ordered = sorted((row for row in rows if key(row) == group), key=task_order_key)
    changes = iter(ids)
    selected_ids = set(ids)
    return [next(changes) if row['id'] in selected_ids else row['id'] for row in ordered]


def reorder_tasks(c, owner, ids):
    """Save the member's own order. Every id must belong to this owner."""
    if (not isinstance(ids, list) or not 0 < len(ids) <= TASK_LIMIT
            or not all(isinstance(ident, str) for ident in ids) or len(set(ids)) != len(ids)):
        raise ValueError('할 일 순서를 확인해 주세요.')
    # Preserve completed/expired slots in a group when its remaining active tasks
    # are reordered. A later reopen returns to the same slot rather than colliding.
    rows = [r for r in studio_read(c, TASK_KIND, owner, limit=TASK_LIMIT) if not r.get('delete_until')]
    lookup = {r['id']: r for r in rows}
    if any(ident not in lookup for ident in ids):
        raise LookupError('할 일을 찾을 수 없어요.')
    group_ids = {r['id'] for r in task_groups(c, owner)}
    ids = preserve_group_slots(rows, lookup, ids, group_ids)
    for position, ident in enumerate(ids):
        if lookup[ident].get('position') == position:
            continue
        c.execute("""UPDATE studio_items SET payload=json_set(payload,'$.position',?)
            WHERE kind=? AND owner=? AND id=? AND json_extract(payload,'$.delete_until') IS NULL""", (position, TASK_KIND, owner, ident))


def completed_task_buckets(items, groups):
    """Stable newest-first history, including legacy completions without a date."""
    buckets = {g['id']: [] for g in groups}
    buckets[''] = []
    for item in items:
        if item['done'] and not item['expired']:
            buckets.get(item.get('group_id') or '', buckets['']).append(item)
    def completed_stamp(item):
        try:
            stamp = datetime.fromisoformat(item.get('completed_at') or '')
            return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
        except (ValueError, TypeError, OverflowError):
            return 0
    for rows in buckets.values():
        # Stable sort preserves the saved source ordering of older undated rows.
        rows.sort(key=completed_stamp, reverse=True)
    return buckets


def history_meta(rows):
    return dict(count=len(rows), version=hashlib.sha256(
        json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest())


def task_snapshot(items, groups, compact=False, raw_limits=None):
    if not compact:
        return dict(items=items, groups=groups)
    limits = json.loads(raw_limits) if raw_limits else {}
    if not isinstance(limits, dict) or len(limits) > 31 or any(
            not isinstance(key, str) or len(key) > 100 or type(value) is not int or not HISTORY_PAGE_SIZE <= value <= TASK_LIMIT
            for key, value in limits.items()):
        raise ValueError('완료 기록 범위를 확인해 주세요.')
    buckets = completed_task_buckets(items, groups)
    active = [r for r in items if not r['done'] or r['expired']]
    for group, rows in buckets.items():
        active.extend(rows[:limits.get(group, HISTORY_PAGE_SIZE)])
    return dict(items=active, groups=groups, history={key: history_meta(rows) for key, rows in buckets.items()})


def task_history_page(items, groups, group, after, version):
    buckets = completed_task_buckets(items, groups)
    if group not in buckets:
        raise LookupError('그룹을 찾을 수 없어요.')
    rows = buckets[group]
    meta = history_meta(rows)
    start = next((i + 1 for i, item in enumerate(rows) if item['id'] == after), None)
    reset = version != meta['version'] or start is None
    if reset:
        start = 0
    return dict(items=rows[start:start + HISTORY_PAGE_SIZE], history=meta, reset=reset)
