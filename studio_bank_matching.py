"""Bank remitter identity and reconciliation matching; independent of Flask and SQLite connections."""
import hashlib
import hmac
import re
import unicodedata


def bank_display_name(value):
    return unicodedata.normalize('NFKC',value or '').strip()

def bank_match_name(value):
    # ASCII English case only; preserve Korean, punctuation and internal spaces.
    return bank_display_name(value).translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))

def bank_name_keys(value,token):
    display=bank_display_name(value)
    normalized=bank_match_name(display)
    sign=lambda name: hmac.new(token.encode(),name.encode(),hashlib.sha256).hexdigest()
    canonical='ci:'+sign('ci:'+normalized)
    # Old private relays send only the exact-case digest. Bounded compatibility
    # for short bank remitter names; never expand arbitrarily long names.
    complete=sum('a'<=ch<='z' for ch in normalized)<=12
    variants=[normalized] if complete else [display,normalized,normalized.translate(str.maketrans('abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'))]
    if complete:
        variants=['']
        for ch in normalized:
            variants=[v+letter for v in variants for letter in ((ch,ch.upper()) if 'a'<=ch<='z' else (ch,))]
    return canonical,{sign(v) for v in variants},complete

def bank_history_matches(history,keys):
    canonical,legacy,complete=keys
    # Pre-upgrade history contains irreversible exact-case hashes. For longer
    # names we cannot prove noncollision; reserve ambiguity instead of issuing.
    return canonical in history or bool(legacy.intersection(history)) or (not complete and any(not d.startswith('ci:') for d in history))

def bank_confirmed_predecessor(row,owner,created):
    # Only a reconciled live payment belonging to this student can be retired
    # as a candidate for a subsequent order. Legacy/manual and cross-owner
    # matches remain ambiguous, even if their order status says paid.
    return (row['student_id']==owner and row['status'] in ('paid','refund_pending','refunded','revoked')
            and row['bank_auto']==1 and bool(re.fullmatch(r'bankapi:[0-9a-f]{64}(?:#[23])?',row['bank_reference'] or ''))
            and row['paid_live']==1 and row['paid_at'] is not None
            and row['created']<row['paid_at']<created)
