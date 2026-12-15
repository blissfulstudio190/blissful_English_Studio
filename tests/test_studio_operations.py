import sqlite3
import unittest
from datetime import datetime, timezone, timedelta
from studio_operations import operational_integrity

class OperationalIntegrityTests(unittest.TestCase):
    def test_diagnostics_only_count_active_overlaps_and_reconciliation_flags(self):
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.executescript("""
        CREATE TABLE bookings(id TEXT,date TEXT,start TEXT,end TEXT,status TEXT,expires REAL);
        CREATE TABLE pass_orders(id TEXT);
        CREATE TABLE accounting_payments(order_id TEXT);
        CREATE TABLE bank_cash_receipts(status TEXT,cancel_status TEXT);
        INSERT INTO bookings VALUES
            ('a','2027-01-04','12:00','12:50','paid',NULL),
            ('b','2027-01-04','12:30','13:20','paid',NULL),
            ('c','2027-01-04','13:20','14:00','paid',NULL),
            ('expired','2027-01-04','12:00','13:00','pending',0),
            ('cancelled','2027-01-04','12:00','13:00','cancelled',NULL),
            ('past','2026-12-01','12:00','13:00','paid',NULL),
            ('block','2027-01-04','12:00','13:00','blocked',NULL);
        INSERT INTO pass_orders VALUES ('known');
        INSERT INTO accounting_payments VALUES ('known'),('missing');
        INSERT INTO bank_cash_receipts VALUES ('queued',''),('ISSUED','PENDING'),('uncertain',''),('ISSUED','uncertain'),('ISSUED','');
        """)
        before=c.total_changes
        current=datetime(2026,12,16,12,tzinfo=timezone(timedelta(hours=9)))
        self.assertEqual(operational_integrity(c,current),dict(overlapping_reservations=1,orphan_payments=1,pending_cash_receipts=2,uncertain_cash_receipts=2))
        self.assertEqual(c.total_changes,before)

if __name__=='__main__':
    unittest.main()
