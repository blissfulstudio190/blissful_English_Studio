"""Aggregate operational diagnostics. Read-only queries; never expose account identifiers."""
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
