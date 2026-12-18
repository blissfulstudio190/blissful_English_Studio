"""Provider response validation of one SMS registration and sanitized diagnostics.

A successful registration is not confirmation of delivery. This module never
sends a message, handles credentials, or logs untrusted response values.
"""
import re


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _items(value):
    return list(value.values()) if isinstance(value, dict) else value


def _accepted_item(items):
    return (isinstance(items, list) and len(items) == 1
            and isinstance(items[0], dict)
            and str(items[0].get('statusCode')) in {'2000', '3000', '4000'}
            and bool(items[0].get('messageId')))


def _accepted_group(group, counts):
    return (bool(group.get('groupId')) and counts.get('total') == 1
            and counts.get('registeredSuccess') == 1 and counts.get('registeredFailed') == 0
            and counts.get('sentFailed', 0) == 0)


def _first_status(items):
    if not isinstance(items, list) or not items or not isinstance(items[0], dict):
        return 'unknown'
    value = str(items[0].get('statusCode', ''))
    return value if re.fullmatch(r'[0-9]{4}', value) else 'unknown'


def _safe_count(counts, key):
    value = counts.get(key)
    return value if type(value) is int and 0 <= value <= 10000 else 'missing'


def registration_evidence(result):
    """Require exactly one registered item or group with no contradictory failures."""
    accepted, failed = result.get('messageList'), result.get('failedMessageList')
    items, failures = _items(accepted), _items(failed)
    group = _mapping(result.get('groupInfo'))
    counts = _mapping(group.get('count'))
    item_ok = _accepted_item(items)
    group_ok = _accepted_group(group, counts)
    no_failures = isinstance(failed, (list, dict)) and not failed
    no_conflict = (counts.get('registeredFailed', 0) == 0 and counts.get('sentFailed', 0) == 0
                   and (accepted is None or (isinstance(items, list) and (not items or item_ok))))
    diagnostics = (_first_status(failures), _first_status(items),
                   *(_safe_count(counts, key) for key in ('registeredSuccess','registeredFailed','sentFailed')),
                   type(accepted).__name__, type(failed).__name__)
    return no_failures and no_conflict and (item_ok or group_ok), diagnostics
