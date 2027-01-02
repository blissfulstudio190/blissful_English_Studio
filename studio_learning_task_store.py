"""Owner-scoped To-do ordering and compact completed-history projections."""
import hashlib
import json
from datetime import datetime, timezone
from studio_items import studio_read
from studio_learning_task_groups import task_groups

TASK_KIND = 'learning_task'
TASK_LIMIT = 100
HISTORY_PAGE_SIZE = 5


def preserve_group_slots(rows, lookup, ids, group_ids):
    def key(row):
        return row.get('group_id') if row.get('group_id') in group_ids else None
    selected = {key(lookup[ident]) for ident in ids}
    if len(selected) != 1:
        return ids
    group = next(iter(selected))
    def position(row):
        value = row.get('position')
        return value if isinstance(value, int) else -1
    ordered = sorted((row for row in rows if key(row) == group),
                     key=lambda row: (position(row), not row.get('urgent'), not row.get('important'), row.get('deadline') or '9999-12-31'))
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
