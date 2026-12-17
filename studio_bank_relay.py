"""Parse signed bank relay records and resolve matches without issuing or changing passes."""
from collections import defaultdict
import hmac
import re

from studio_bank_matching import (
    bank_confirmed_predecessor, bank_display_name, bank_history_matches, bank_name_keys,
)


def deposit_digest(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ValueError()
    return value


def parse_deposits(entries, current):
    """Reject the entire batch before the caller acquires a database write lock."""
    if not isinstance(entries, list) or len(entries) > 1000:
        raise ValueError()
    deposits = []
    seen = set()
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError()
        ref = deposit_digest(item.get('reference'))
        if ref in seen:
            raise ValueError()
        seen.add(ref)
        name = deposit_digest(item.get('name_digest'))
        ci = item.get('name_digest_ci')
        amount, stamp = item.get('amount'), item.get('timestamp')
        if type(amount) is not int or amount <= 0 or type(stamp) is not int or not current-8*86400 <= stamp <= current+5:
            raise ValueError()
        deposits.append((ref, name, amount, stamp, 'ci:' + deposit_digest(ci) if ci is not None else None))
    return deposits


def bank_candidates(orders, txs, token, used, prior_names):
    """Yield one-to-one matches only after checking ambiguity across all orders."""
    deposits = defaultdict(list)
    for tx in txs:
        if tx[0] not in used:
            deposits[tx[2]].append(tx)
    by_order=defaultdict(list); by_tx=defaultdict(set)
    eligible=defaultdict(list); matching_keys=defaultdict(list); key_cache={}
    for row in orders:
        display=bank_display_name(row['bank_depositor'])
        if not display: continue
        relevant=[t for t in deposits.get(row['amount'], ()) if row['created']<t[3]<=row['created']+86400]
        if not relevant: continue
        if display not in key_cache: key_cache[display]=bank_name_keys(display,token)
        keys=key_cache[display]
        for ref, digest, _, stamp, ci in relevant:
            eligible[ref].append((row, keys))
            if digest in keys[1] or (ci is not None and hmac.compare_digest(ci, keys[0])):
                by_order[row['id']].append((ref, stamp))
                by_tx[ref].add(row['id'])
                matching_keys[ref].append((row['id'], keys))
            elif digest in prior_names[row['id']] or ci in prior_names[row['id']]:
                by_tx[ref].add(row['id'])
    return unambiguous_deposits(orders, matching_keys, eligible, prior_names, by_tx, by_order)


def unambiguous_deposits(orders, matching_keys, eligible, prior_names, by_tx, by_order):
    # In the legacy relay mode a case variant can match a different order's
    # old digest or a long name not directly matched above. Reserve both.
    for ref,matches in matching_keys.items():
        for owner,keys in matches:
            for other,other_keys in eligible[ref]:
                oid=other['id']
                if oid!=owner and (keys[0]==other_keys[0] or bank_history_matches(prior_names[oid],keys)):
                    by_tx[ref].add(oid)
    orders_by_id = {row['id']:row for row in orders}
    for row in orders:
        refs = by_order[row['id']]
        if row['status'] != 'bank_pending' or len(refs) != 1:
            continue
        ref, stamp = refs[0]
        if not competing_deposit(row, ref, by_tx[ref], orders_by_id, by_order):
            yield row, ref, stamp


def competing_deposit(row, ref, candidates, orders_by_id, by_order):
    # Ignore a confirmed earlier order only for the same student's later
    # order, and only if it matched the old order's actual remitter.
    # Historical names and other students' orders still reserve ambiguity.
    return any(oid!=row['id'] and not (
        bank_confirmed_predecessor(orders_by_id[oid],row['student_id'],row['created'])
        and any(old_ref==ref for old_ref,_ in by_order[oid])) for oid in candidates)
