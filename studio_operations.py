"""Aggregate operational diagnostics. Read-only queries; never expose account identifiers."""
from studio_offsite_backup import enabled as offsite_enabled
from backup import required_copy_space
from studio_notification_state import record_teacher_notice

def operational_integrity(c, current):
    day=current.strftime('%Y-%m-%d')
    clock=current.strftime('%H:%M')
    # Expired pending holds are not active reservations. Historical lessons
    # and administrator blocks are intentionally outside this diagnostic.
    conflicts=c.execute("""
        WITH active AS (
          SELECT id,date,start,end FROM bookings
          WHERE status IN ('paid','demo','processing','review','pending')
            AND (status<>'pending' OR expires>?)
            AND (date>? OR (date=? AND end>?))
        )
        SELECT COUNT(*) FROM active a JOIN active b
          ON a.date=b.date AND a.id<b.id AND a.start<b.end AND b.start<a.end
        """,(current.timestamp(),day,day,clock)).fetchone()[0]
    orphan_payments=c.execute("""
        SELECT COUNT(*) FROM accounting_payments a
        LEFT JOIN pass_orders p ON p.id=a.order_id WHERE p.id IS NULL
        """).fetchone()[0]
    pending_receipts=c.execute("""
        SELECT COUNT(*) FROM bank_cash_receipts
        WHERE status IN ('queued','submitting','PENDING')
           OR cancel_status IN ('queued','submitting','PENDING')
        """).fetchone()[0]
    uncertain_receipts=c.execute("""
        SELECT COUNT(*) FROM bank_cash_receipts
        WHERE status='uncertain' OR cancel_status='uncertain'
        """).fetchone()[0]
    return dict(overlapping_reservations=conflicts,orphan_payments=orphan_payments,
                pending_cash_receipts=pending_receipts,uncertain_cash_receipts=uncertain_receipts)


def _valid_booking_allocation(orders, owner, duration, primary, raw):
    """Validate one lesson's credit: split half credits, or the returned half of one longer pass."""
    import json
    try:
        alloc = json.loads(raw) if raw else [[primary, 1]]
    except (ValueError, TypeError):
        return False
    if not isinstance(alloc, list) or not 1 <= len(alloc) <= 2:
        return False
    seen = set()
    total = 0
    for item in alloc:
        if not isinstance(item, list) or len(item) != 2:
            return False
        oid, units = item
        if not isinstance(oid, str) or oid in seen:
            return False
        if type(units) not in (int, float) or units not in (0.5, 1):
            return False
        holder, minutes = orders.get(oid, (None, 0))
        if holder != owner or minutes < duration or (minutes > duration and len(alloc) > 1):
            return False
        seen.add(oid)
        total += units * minutes / duration
    return total == 1 and isinstance(primary, str) and primary in seen


def _count_invalid_allocations(c):
    # Ignore cancelled records whose credits may have been returned.
    orders = {r[0]: (r[1], r[2]) for r in c.execute('SELECT id,student_id,duration FROM pass_orders')}
    rows = c.execute("""SELECT student_id,duration,pass_order,pass_allocations
        FROM bookings WHERE status IN ('paid','demo','no_show')
        AND (pass_order IS NOT NULL OR COALESCE(pass_allocations,'')<>'')""")
    return sum(not _valid_booking_allocation(orders, *row) for row in rows)


def financial_integrity(c):
    """Aggregate structural checks, not a provider-side reconciliation."""
    count = lambda sql: c.execute(sql).fetchone()[0]
    columns = lambda table: {r[1] for r in c.execute('PRAGMA table_info(' + table + ')')}
    out = {}
    order_cols = columns('pass_orders')
    booking_cols = columns('bookings')
    if {'paymentKey','status','amount','quantity','remaining'} <= order_cols:
        out['duplicate_payment_reference'] = count("""SELECT COUNT(*) FROM (
            SELECT paymentKey FROM pass_orders
            WHERE COALESCE(paymentKey,'')<>'' AND amount>0
              AND status IN ('paid','refund_pending','refunded')
            GROUP BY paymentKey HAVING COUNT(*)>1)""")
        out['invalid_pass_units'] = count("""SELECT COUNT(*) FROM pass_orders
            WHERE quantity<=0 OR quantity<>CAST(quantity AS INTEGER)
              OR remaining*2<>CAST(remaining*2 AS INTEGER)""")
    if 'order_id' in columns('bank_cash_receipts'):
        out['orphan_receipt'] = count("""SELECT COUNT(*) FROM bank_cash_receipts b
            LEFT JOIN pass_orders p ON b.order_id=p.id WHERE p.id IS NULL""")
        out['receipt_not_queued'] = count("""SELECT COUNT(*) FROM bank_cash_receipts b
            JOIN pass_orders p ON b.order_id=p.id
            JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
            WHERE b.status='waiting_payment' AND p.payment_method='bank'
              AND p.status IN ('paid','refund_pending','refunded')""")
    if {'order_id','amount','action'} <= columns('pass_refund_events'):
        out['invalid_refund_total'] = count("""SELECT COUNT(*) FROM (
            SELECT f.order_id FROM pass_refund_events f LEFT JOIN pass_orders p ON p.id=f.order_id
            WHERE f.action='complete' GROUP BY f.order_id
            HAVING p.id IS NULL OR SUM(f.amount)>p.amount OR MIN(f.amount)<=0)""")
    if {'pass_order','pass_allocations','student_id','duration'} <= booking_cols and {'student_id','duration'} <= order_cols:
        out['invalid_booking_allocation'] = _count_invalid_allocations(c)
    return out


def _diagnostic_counts(c, stamp, month, tables):
    """Read local counters; check the optional schema only once per diagnostic."""
    count = lambda sql, args=(): c.execute(sql, args).fetchone()[0]
    exists = tables.__contains__
    # A paid order may be fully used or expired. Never treat zero remaining as missing issuance.
    # Restrict missing-ledger checks to payment references, not complimentary or legacy manual grants.
    missing_ledger = count("""SELECT COUNT(*) FROM pass_orders p
        LEFT JOIN accounting_payments a ON p.id=a.order_id
        WHERE p.status IN ('paid','refund_pending','refunded') AND p.amount>0
          AND (COALESCE(p.paymentKey,'')<>'' OR (p.payment_method='bank' AND COALESCE(p.bank_reference,'')<>''))
          AND a.order_id IS NULL""")
    invalid_balances = count("SELECT COUNT(*) FROM pass_orders WHERE remaining<0 OR remaining>quantity")
    unresolved = count("SELECT COUNT(*) FROM pass_orders WHERE status IN ('processing','review') AND created<?", (stamp-1800,))
    failed_receipts = count("SELECT COUNT(*) FROM bank_cash_receipts WHERE status IN ('FAILED','uncertain') OR cancel_status IN ('FAILED','uncertain')")
    stale_receipts = count("""SELECT COUNT(*) FROM bank_cash_receipts
        WHERE (status IN ('queued','submitting','PENDING') OR cancel_status IN ('queued','submitting','PENDING'))
          AND updated<?""", (stamp-86400,))
    notification_failures = count("SELECT COUNT(*) FROM notification_log WHERE state='failed_or_uncertain' AND claimed>=?", (stamp-86400,)) if exists('notification_log') else None
    calendar_delayed = count("SELECT COUNT(*) FROM calendar_outbox WHERE synced<revision AND touched<?", (stamp-1800,)) if exists('calendar_outbox') else None
    # Existing schema only; older isolated test databases may not have error fields.
    calendar_failed = calendar_auth_rejected = 0
    if exists('calendar_outbox') and 'error' in {r[1] for r in c.execute('PRAGMA table_info(calendar_outbox)')}:
        calendar_failed = count("SELECT COUNT(*) FROM calendar_outbox WHERE synced<revision AND COALESCE(error,'')<>''")
        calendar_auth_rejected = count("SELECT COUNT(*) FROM calendar_outbox WHERE synced<revision AND (error LIKE 'Google authorization rejected%' OR error LIKE 'Google authorization failed (HTTP 400)%' OR error LIKE 'Google authorization failed (HTTP 401)%' OR error LIKE 'Google authorization failed (HTTP 403)%')")
    tts_used = count("SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day LIKE ?", (month+'-%',)) if exists('tts_usage') else 0
    openai_used = count("SELECT COALESCE(SUM(nanodollars),0) FROM studio_openai_cost WHERE month=?", (month,))/1e9 if exists('studio_openai_cost') else 0

    return dict(missing_ledger=missing_ledger, invalid_balances=invalid_balances,
                unresolved=unresolved, failed_receipts=failed_receipts,
                stale_receipts=stale_receipts, notification_failures=notification_failures,
                calendar_delayed=calendar_delayed, calendar_failed=calendar_failed,
                calendar_auth_rejected=calendar_auth_rejected, tts_used=tts_used, openai_used=openai_used)


def _add_storage_checks(c, tables, add, stamp, latest_backup, backup_configured, disk_warning, backup_free_bytes):
    exists = tables.__contains__
    age = max(0, stamp-latest_backup) if latest_backup is not None else None
    attempt=c.execute("SELECT state,checked_at FROM backup_restore_evidence WHERE name LIKE 'attempt-%' ORDER BY checked_at DESC LIMIT 1").fetchone() if exists('backup_restore_evidence') else None
    failed=bool(attempt and attempt[0]=='failed' and (latest_backup is None or attempt[1]>=latest_backup))
    detail='No daily backup found' if age is None else f'Last daily file {age/3600:.1f} hours old; restore not verified'
    if failed: detail='Latest automatic backup failed; '+detail
    # Match the writer's conservative free-space guard before the next backup.
    required=required_copy_space(c.execute('PRAGMA page_count').fetchone()[0]*c.execute('PRAGMA page_size').fetchone()[0]) if backup_free_bytes is not None else None
    low_headroom=required is not None and backup_free_bytes<required
    if low_headroom: detail+=f'; backup requires {required/1048576:.1f} MB free, {backup_free_bytes/1048576:.1f} MB available'
    add('backup','Daily backup','warning' if not backup_configured else 'critical' if failed or low_headroom or age is None or age>36*3600 else 'ok',
        'Automatic backup not configured' if not backup_configured else detail)
    add('disk','Disk capacity','unknown' if disk_warning=='unknown' else 'critical' if disk_warning=='critical' else 'warning' if disk_warning=='high' else 'ok',str(disk_warning))
    if exists('reader_library') and exists('reader_library_policy'):
        documents,raw_bytes,text_bytes=c.execute("SELECT COUNT(*),COALESCE(SUM(length(raw)),0),COALESCE(SUM(length(CAST(pages AS BLOB))),0) FROM reader_library").fetchone()
        limits=c.execute('SELECT student_limit,teacher_limit FROM reader_library_policy WHERE id=1').fetchone()
        add('reader_storage','Reader document storage','ok',f'{documents:,} documents · {raw_bytes/1048576:.1f} MB files + {text_bytes/1048576:.1f} MB extracted data · member limit {limits[0]} / admin {limits[1]} (excludes database overhead and backups)')


def _add_bank_check(add, stamp, bank_sync, bank_auto_enabled):
    bank_age = max(0, stamp-bank_sync['checked']) if bank_sync else None
    bank_live = bank_sync and bank_sync['mode']=='automatic'
    add('bank','BankAPI reconciliation','not_configured' if not bank_auto_enabled else 'warning' if not bank_live or bank_age>900 else 'ok',
        'Automatic mode not configured' if not bank_auto_enabled else 'No automatic check recorded' if not bank_live else f'Last automatic check {bank_age/60:.0f} minutes ago')


def _add_financial_checks(c, issue_count, integrity, counts):
    issue_count('overlap','Conflicting reservations',integrity['overlapping_reservations'],critical=True)
    issue_count('orphan_payment','Payments without orders',integrity['orphan_payments'],critical=True)
    issue_count('missing_ledger','Referenced paid orders without ledger entry',counts['missing_ledger'],critical=True)
    issue_count('pass_balance','Out-of-range lesson pass balances',counts['invalid_balances'],critical=True)
    finance = financial_integrity(c)
    for key,label in (
        ('duplicate_payment_reference','Duplicate payment references'),
        ('invalid_pass_units','Invalid lesson pass units'),
        ('orphan_receipt','Cash receipts without orders'),
        ('receipt_not_queued','Paid cash receipts not queued'),
        ('invalid_refund_total','Invalid completed refund totals'),
        ('invalid_booking_allocation','Invalid booking pass allocations'),
    ):
        issue_count(key,label,finance.get(key),critical=True)


def _add_restore_check(c, tables, add, stamp, backup_configured):
    exists = tables.__contains__
    if exists('backup_restore_evidence'):
        drill=c.execute("SELECT state,checked_at FROM backup_restore_evidence WHERE name NOT LIKE 'offsite-%' AND name NOT LIKE 'attempt-%' ORDER BY checked_at DESC LIMIT 1").fetchone()
        age_days=(stamp-drill[1])/86400 if drill else None
        add('restore_drill','Isolated database restore',
            'not_configured' if not backup_configured and not drill else 'warning' if not drill else 'critical' if drill[0]=='failed' else 'warning' if age_days>8 else 'ok',
            'No recorded restore drill' if not drill else ('Last drill failed' if drill[0]=='failed' else 'Last drill passed')+f' · {max(0,age_days):.1f} days ago')
        tries,arrived=c.execute("SELECT COUNT(*),MAX(CASE WHEN state='passed' THEN checked_at END) FROM backup_restore_evidence WHERE name LIKE 'offsite-%'").fetchone()
        hours=(stamp-arrived)/3600 if arrived else None
        add('offsite_backup','Outside backup copy',
            'not_configured' if not offsite_enabled() else 'ok' if arrived and hours<=36 else 'critical' if tries else 'warning',
            'Backups are only on this server' if not offsite_enabled() else f'Last copy arrived {max(0,hours):.1f} hours ago' if arrived else
            'No copy has arrived' if tries else 'No copy sent yet')


def _add_processing_checks(add, issue_count, counts, calendar_enabled):
    issue_count('payment_review','Unresolved payments older than 30 minutes',counts['unresolved'])
    issue_count('receipt_failure','Failed or uncertain cash receipts',counts['failed_receipts'])
    issue_count('receipt_delay','Cash receipt processing older than 24 hours',counts['stale_receipts'])
    issue_count('notification_failure','Notification failures in last 24 hours',counts['notification_failures'])
    if calendar_enabled:
        if counts['calendar_failed']:
            detail=f"{counts['calendar_failed']} failed · {counts['calendar_delayed'] or 0} delayed over 30 minutes"
            if counts['calendar_auth_rejected']:
                detail+=' · Google authorization rejected; check Calendar settings for the OAuth error code'
            add('calendar_delay','Calendar synchronization','warning',detail)
        else:
            issue_count('calendar_delay','Calendar sync pending over 30 minutes',counts['calendar_delayed'])
    else:
        add('calendar_delay','Calendar synchronization','not_configured','Not configured')


def _add_provider_checks(add, configured, counts, tts_ceiling, openai_monthly_limit):
    import math
    tts_used, openai_used = counts['tts_used'], counts['openai_used']
    try:
        monthly_limit = float(openai_monthly_limit)
        if not math.isfinite(monthly_limit) or monthly_limit<=0: monthly_limit = None
    except (ValueError, TypeError):
        monthly_limit = None
    for key,label in [('email','Email delivery'),('paysync','PaySync'),('openai','OpenAI'),('azure','Azure Speech'),('toss','Toss Payments')]:
        add(key,label,'configured' if configured.get(key) else 'not_configured',
            'Configured; live provider availability not verified' if configured.get(key) else 'Not configured or not enabled')
    add('tts_budget','Azure monthly generated characters',
        'warning' if tts_ceiling and tts_used>=.8*tts_ceiling else 'ok',
        f'{tts_used:,} / {tts_ceiling:,} characters (local usage)')
    add('openai_budget','OpenAI monthly estimated cost',
        'unknown' if monthly_limit is None else 'warning' if openai_used>=.8*monthly_limit else 'ok',
        f'USD {openai_used:.2f} estimated' + (f' / {monthly_limit:.2f} monthly limit' if monthly_limit else '') + '; not actual provider billing')


def health_diagnostics(c, current, *, latest_backup, backup_configured,
                       bank_sync, bank_auto_enabled, calendar_enabled,
                       configured, tts_ceiling, openai_monthly_limit, disk_warning, backup_free_bytes=None):
    """Local evidence only: no provider requests, secrets, or individual records."""
    stamp = current.timestamp()
    month = current.strftime('%Y-%m')
    tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    integrity = operational_integrity(c, current)
    counts = _diagnostic_counts(c, stamp, month, tables)
    checks = []
    def add(key, label, state, detail):
        checks.append(dict(key=key,label=label,state=state,detail=detail))
    def issue_count(key,label,n, *, critical=False):
        add(key,label,'unknown' if n is None else ('critical' if critical else 'warning') if n else 'ok',
            'No recorded data' if n is None else f'{n} flagged')
    add('database','Database','ok','Local diagnostic queries succeeded; full integrity not tested')
    _add_storage_checks(c, tables, add, stamp, latest_backup, backup_configured, disk_warning, backup_free_bytes)
    _add_bank_check(add, stamp, bank_sync, bank_auto_enabled)
    _add_financial_checks(c, issue_count, integrity, counts)
    _add_restore_check(c, tables, add, stamp, backup_configured)
    _add_processing_checks(add, issue_count, counts, calendar_enabled)
    _add_provider_checks(add, configured, counts, tts_ceiling, openai_monthly_limit)
    return checks


def record_health_alerts(c, checks, current):
    """At most one notice per check and Korean calendar day; no personal data."""
    day = current.strftime('%Y-%m-%d')
    for check in checks:
        if check['state'] not in ('critical','warning'):
            continue
        # Budget warnings already have their own 80/90/100 percent deduplication.
        if check['key'] in ('tts_budget','openai_budget'):
            continue
        # A critical disk warning must still arrive after the 80% warning on the same day.
        key=check['key']+(':'+check['state'] if check['key']=='disk' else '')
        record_teacher_notice(c, 'system_error:health:'+key+':'+day,
                              'system_error','__system__',check['label']+' · '+check['detail'],current.timestamp())
