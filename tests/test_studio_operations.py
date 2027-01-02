import sqlite3
import unittest
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
from studio_operations import operational_integrity, health_diagnostics, record_health_alerts, financial_integrity, _valid_booking_allocation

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


    def test_financial_integrity_checks_without_mutating_records(self):
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.executescript("""
        CREATE TABLE pass_orders(id TEXT,student_id TEXT,duration INTEGER,status TEXT,amount INTEGER,paymentKey TEXT,payment_method TEXT,quantity INTEGER,remaining REAL);
        CREATE TABLE bookings(student_id TEXT,duration INTEGER,status TEXT,pass_order TEXT,pass_allocations TEXT);
        CREATE TABLE bank_cash_receipts(order_id TEXT,status TEXT);
        CREATE TABLE accounting_payments(order_id TEXT,live INTEGER);
        CREATE TABLE pass_refund_events(order_id TEXT,amount INTEGER,action TEXT);
        INSERT INTO pass_orders VALUES
            ('a','owner',50,'paid',100000,'duplicate','bank',4,0.5),
            ('b','owner',50,'paid',100000,'duplicate','card',4,0),
            ('c','other',50,'paid',0,NULL,NULL,4,0.25);
        INSERT INTO bookings VALUES
            ('owner',50,'paid','a','[["a",0.5],["b",0.5]]'),
            ('owner',50,'paid','a',NULL),
            ('owner',50,'paid','c',NULL),
            ('owner',50,'paid','a','bad json'),
            ('owner',50,'no_show','a','[["a",0.5]]'),
            ('owner',50,'cancelled','missing',NULL);
        INSERT INTO bank_cash_receipts VALUES ('a','waiting_payment'),('missing','queued');
        INSERT INTO accounting_payments VALUES ('a',1);
        INSERT INTO pass_refund_events VALUES ('a',60000,'complete'),('a',50000,'complete'),('b',0,'hold');
        """)
        before=c.total_changes
        self.assertEqual(financial_integrity(c),dict(
            duplicate_payment_reference=1,invalid_pass_units=1,orphan_receipt=1,
            receipt_not_queued=1,invalid_refund_total=1,invalid_booking_allocation=3))
        self.assertEqual(c.total_changes,before)

    def test_booking_allocation_contract(self):
        orders = {'a': ('owner', 50), 'b': ('owner', 50), 'c': ('other', 50)}
        for raw in (None, '', '[["a",1]]', '[["a",0.5],["b",0.5]]'):
            with self.subTest(raw=raw):
                self.assertTrue(_valid_booking_allocation(orders, 'owner', 50, 'a', raw))
        for raw in ('bad', '{}', '[]', '[["a",true]]', '[["a",0.5]]',
                    '[["a",0.5],["a",0.5]]', '[["b",1]]', '[["c",1]]',
                    '[[[],1]]', '[["a",1],["b",1]]', '[["a","1"]]'):
            with self.subTest(raw=raw):
                self.assertFalse(_valid_booking_allocation(orders, 'owner', 50, 'a', raw))
        self.assertFalse(_valid_booking_allocation(orders, 'owner', 25, 'a', None))
        self.assertFalse(_valid_booking_allocation(orders, 'owner', 50, None, '[["a",1]]'))

    def test_health_diagnostics_and_alerts(self):
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        current=datetime(2026,12,16,12,tzinfo=timezone(timedelta(hours=9)))
        stamp=current.timestamp()
        c.executescript("""
        CREATE TABLE bookings(id TEXT,date TEXT,start TEXT,end TEXT,status TEXT,expires REAL);
        CREATE TABLE pass_orders(id TEXT,status TEXT,amount INTEGER,paymentKey TEXT,payment_method TEXT,bank_reference TEXT,remaining INTEGER,quantity INTEGER,created REAL);
        CREATE TABLE accounting_payments(order_id TEXT);
        CREATE TABLE bank_cash_receipts(status TEXT,cancel_status TEXT,updated REAL);
        CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,detail TEXT,created REAL);
        CREATE TABLE calendar_outbox(synced INTEGER,revision INTEGER,touched REAL);
        CREATE TABLE backup_restore_evidence(name TEXT PRIMARY KEY,state TEXT,checked_at REAL);
        CREATE TABLE notification_log(state TEXT,claimed REAL);
        CREATE TABLE tts_usage(day TEXT,chars INTEGER);
        CREATE TABLE studio_openai_cost(month TEXT,nanodollars INTEGER);
        INSERT INTO pass_orders VALUES ('fully-used','paid',100000,'ref','card',NULL,0,4,0),
            ('missing','paid',100000,'ref2','card',NULL,4,4,0),
            ('free','paid',0,NULL,NULL,NULL,4,4,0),
            ('invalid','paid',0,NULL,NULL,NULL,5,4,0),
            ('review','review',100000,NULL,NULL,NULL,0,4,0);
        INSERT INTO accounting_payments VALUES ('fully-used'),('orphan');
        INSERT INTO bank_cash_receipts VALUES ('FAILED','',0),('PENDING','',0);
        INSERT INTO calendar_outbox VALUES (0,1,0);
        INSERT INTO tts_usage VALUES ('2026-12-16',90);
        INSERT INTO studio_openai_cost VALUES ('2026-12',9000000000);
        """)
        c.execute("INSERT INTO notification_log VALUES ('failed_or_uncertain',?)",(stamp-60,))
        before=c.total_changes
        def run(bank,latest,free=None):
            return health_diagnostics(c,current,latest_backup=latest,backup_configured=True,
                bank_sync=bank,bank_auto_enabled=True,calendar_enabled=True,
                configured={'email':True},tts_ceiling=100,openai_monthly_limit='10',disk_warning='normal',backup_free_bytes=free)
        statements = []
        c.set_trace_callback(statements.append)
        try:
            checks=run({'checked':stamp-60,'mode':'preview'},stamp-48*3600)
        finally:
            c.set_trace_callback(None)
        self.assertEqual(sum('sqlite_master' in sql for sql in statements), 1)
        self.assertEqual([check['key'] for check in checks], [
            'database', 'backup', 'disk', 'bank', 'overlap', 'orphan_payment',
            'missing_ledger', 'pass_balance', 'duplicate_payment_reference',
            'invalid_pass_units', 'orphan_receipt', 'receipt_not_queued',
            'invalid_refund_total', 'invalid_booking_allocation', 'restore_drill', 'offsite_backup',
            'payment_review', 'receipt_failure', 'receipt_delay', 'notification_failure',
            'calendar_delay', 'email', 'paysync', 'openai', 'azure', 'toss',
            'tts_budget', 'openai_budget',
        ])
        result={x['key']:x for x in checks}
        self.assertEqual(c.total_changes,before)
        self.assertEqual(result['missing_ledger']['detail'],'1 flagged')
        self.assertEqual(result['pass_balance']['state'],'critical')
        self.assertEqual(result['orphan_payment']['state'],'critical')
        self.assertEqual(result['backup']['state'],'critical')
        self.assertEqual(result['restore_drill']['state'],'warning')
        low={x['key']:x for x in run(None,stamp-60,1024)}
        self.assertEqual(low['backup']['state'],'critical')
        self.assertIn('backup requires',low['backup']['detail'])
        self.assertEqual(low['disk']['state'],'ok')
        c.execute('INSERT INTO backup_restore_evidence VALUES (?,?,?)',('attempt-2026-12-16','failed',stamp-5))
        failed={x['key']:x for x in run(None,stamp-60)}
        self.assertEqual(failed['backup']['state'],'critical')
        self.assertEqual(failed['restore_drill']['state'],'warning')
        c.execute("UPDATE backup_restore_evidence SET state='passed' WHERE name LIKE 'attempt-%'")
        self.assertEqual({x['key']:x['state'] for x in run(None,stamp-60)}['backup'],'ok')
        c.execute('INSERT INTO backup_restore_evidence VALUES (?,?,?)',('weekly','failed',stamp-60))
        self.assertEqual({x['key']:x['state'] for x in run(None,stamp-60)}['restore_drill'],'critical')
        with patch('studio_operations.offsite_enabled',return_value=True):
            outside=lambda:{x['key']:x['state'] for x in run(None,stamp-60)}['offsite_backup']
            self.assertEqual(outside(),'warning')
            c.execute('INSERT INTO backup_restore_evidence VALUES (?,?,?)',('offsite-2026-12-24','passed',stamp-3600))
            self.assertEqual(outside(),'ok')
            c.execute('UPDATE backup_restore_evidence SET checked_at=? WHERE name=?',(stamp-37*3600,'offsite-2026-12-24'))
            c.execute('INSERT INTO backup_restore_evidence VALUES (?,?,?)',('offsite-2026-12-25','failed',stamp-30))
            self.assertEqual(outside(),'critical')
            self.assertEqual({x['key']:x['state'] for x in run(None,stamp-60)}['restore_drill'],'critical')
        c.execute("DELETE FROM backup_restore_evidence WHERE name LIKE 'offsite-%'")
        c.execute("UPDATE backup_restore_evidence SET state='passed'")
        self.assertEqual({x['key']:x['state'] for x in run(None,stamp-60)}['restore_drill'],'ok')
        for key in ('bank','receipt_failure','receipt_delay','calendar_delay','notification_failure','tts_budget','openai_budget','payment_review'):
            self.assertEqual(result[key]['state'],'warning',key)
        self.assertEqual(result['email']['state'],'configured')
        self.assertEqual(result['toss']['state'],'not_configured')
        self.assertEqual(result['overlap']['state'],'ok')
        self.assertEqual({x['key']:x['state'] for x in run({'checked':stamp-60,'mode':'automatic'},stamp-60)}['bank'],'ok')
        record_health_alerts(c,checks,current)
        count=c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0]
        self.assertGreater(count,0)
        record_health_alerts(c,checks,current)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0],count)
        self.assertFalse(c.execute("SELECT 1 FROM teacher_notice_events WHERE detail LIKE '%ref2%' OR detail LIKE '%fully-used%'").fetchone())
        self.assertFalse(c.execute("SELECT 1 FROM teacher_notice_events WHERE id LIKE '%budget%'").fetchone())
        record_health_alerts(c,checks,current+timedelta(days=1))
        self.assertEqual(c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0],2*count)
        # Both thresholds alert even when crossed on the same day, without repeat spam.
        for severity in ('warning','critical','critical'):
            record_health_alerts(c,[dict(key='disk',label='Disk',state=severity,detail=severity)],current)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE id LIKE '%health:disk:%'").fetchone()[0],2)

if __name__=='__main__':
    unittest.main()
