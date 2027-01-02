import sqlite3
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
import studio_accounting as a

class AccountingTest(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.c.row_factory=sqlite3.Row
        a.init(self.c)
        self.now=datetime(2026,12,14,12,tzinfo=ZoneInfo('Asia/Seoul'))
        self.c.executescript("""
        CREATE TABLE students(id TEXT, name TEXT);
        CREATE TABLE pass_orders(id TEXT, student_id TEXT,duration INTEGER,quantity INTEGER,remaining REAL,amount INTEGER,status TEXT,created REAL,expires_at REAL,paymentKey TEXT);
        CREATE TABLE pass_refund_events(order_id TEXT,action TEXT,amount INTEGER,created REAL,prior_status TEXT,id INTEGER);
        CREATE TABLE bookings(id TEXT,student_id TEXT,date TEXT,end TEXT,duration INTEGER,status TEXT,pass_order TEXT,pass_allocations TEXT);
        ALTER TABLE pass_orders ADD COLUMN payment_method TEXT;
        ALTER TABLE pass_orders ADD COLUMN bank_reference TEXT;
        CREATE TABLE bank_cash_receipts(status TEXT,cancel_status TEXT);
        INSERT INTO students VALUES ('s','Student');
        """)
    def tearDown(self):
        self.c.close()
    def test_periods(self):
        self.assertEqual(a.period('2026-12','quarter',self.now.date()),('2026-10-01','2026-12-31'))
        self.assertEqual(a.period('2024-02','month',self.now.date()),('2024-02-01','2024-02-29'))
    def test_money_and_passes(self):
        stamp=self.now.timestamp()
        for key,live in [('live',1),('test',0)]:
            self.c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at,paymentKey) VALUES (?,?,?,?,?,?,?,?,?,?)",(key,'s',50,4,2,190000,'paid',stamp-86400,stamp+86400*30,'payment'))
            self.c.execute("INSERT INTO accounting_payments VALUES (?,?,?,?)",(key,stamp,'Card',live))
        self.c.execute("INSERT INTO bookings VALUES ('b1','s','2026-12-13','10:00',50,'paid','live',NULL)")
        self.c.execute("INSERT INTO bookings VALUES ('b2','s','2026-12-15','10:00',50,'paid','live',NULL)")
        data=a.entry(dict(kind='expense',day='2026-12-14',category='Rent',description='Rent',amount=30000,vat=0,method='Bank transfer'),self.now.date())
        a.insert(self.c,'expense',data,stamp)
        data=a.entry(dict(kind='settlement',day='2026-12-14',description='Deposit',amount=185000,fees=5000,reference='batch',method='Bank transfer'),self.now.date())
        a.insert(self.c,'settle',data,stamp)
        t=a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)['totals']
        self.assertEqual(t['gross'],190000)
        self.assertEqual(t['cash_surplus'],155000)
        self.assertEqual(t['unused'],95000)
        self.assertEqual(t['reserved'],47500)
        self.assertEqual(t['ended'],47500)
        self.assertEqual(t['teaching_minutes'],50)
        self.assertEqual(t['settlements'],185000)
    def test_validation(self):
        base=dict(kind='expense',day='2026-12-14',category='Rent',description='Rent',amount=1000,method='Cash')
        for patch in (dict(amount=True),dict(vat=1001),dict(day='2026-12-15'),dict(receipt='PHNjcmlwdD4=',receipt_name='x.html')):
            with self.assertRaises(ValueError):
                a.entry(dict(base,**patch),self.now.date())

    def test_control_metrics_and_payment_exceptions(self):
        stamp=self.now.timestamp()
        for oid,amount,live,remaining in [('live',190000,1,2),('demo',190000,0,4),('bank-test',1,1,1)]:
            self.c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at,paymentKey) VALUES (?,?,?,?,?,?,?,?,?,?)",(oid,'s',50,4,remaining,amount,'paid',stamp-86400,stamp+86400*3,'ref'))
            self.c.execute("INSERT INTO accounting_payments VALUES (?,?,?,?)",(oid,stamp,'Card',live))
        self.c.execute("INSERT INTO bookings VALUES ('b1','s','2026-12-13','10:00',50,'paid','live',NULL)")
        self.c.execute("INSERT INTO bookings VALUES ('b2','s','2026-12-15','10:00',50,'paid','live',NULL)")
        self.c.execute("INSERT INTO bank_cash_receipts VALUES ('FAILED','')")
        self.c.execute("INSERT INTO accounting_payments VALUES ('orphan',?,'Card',1)",(stamp,))
        r=a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)
        self.assertEqual(r['totals']['gross'],190000)
        self.assertEqual(r['totals']['real_test_receipts'],1)
        self.assertEqual(r['performance']['outstanding_minutes'],150)
        self.assertEqual(r['performance']['expiring_value'],95000)
        self.assertEqual(r['performance']['delivered_value_per_hour'],57000)
        self.assertEqual(r['flow']['2026-12']['receipts'],190000)
        self.assertEqual(r['attention']['pass_adjustments'],0)
        self.assertEqual(a.control_exceptions(self.c,self.now)['orphan_payments'],1)
        self.assertEqual(a.control_exceptions(self.c,self.now)['failed_receipts'],1)
        cmp=a.monthly_comparison(self.c,'2026-12',self.now,r)
        self.assertEqual((cmp['start'],cmp['end']),('2026-11-01','2026-11-14'))
        self.assertTrue(cmp['partial'])

    def test_combined_month_matches_independent_period_with_adjustments(self):
        stamp = self.now.timestamp()
        for ident, day in [('legacy', 30), ('live', 4), ('test', 30)]:
            self.c.execute("INSERT INTO pass_orders VALUES (?,'s',50,3,1.5,190000,'paid',?,?,'payment','card','')",
                           (ident, stamp-day*86400, stamp-86400))
            if ident != 'legacy':
                self.c.execute("INSERT INTO accounting_payments VALUES (?,?,'Card',?)",
                               (ident, stamp-day*86400, int(ident == 'live')))
        self.c.execute("INSERT INTO bookings VALUES ('b','s','2026-11-07','10:00',50,'no_show','legacy',NULL)")
        self.c.execute("INSERT INTO pass_refund_events VALUES ('live','complete',12000,?,NULL,1)", (stamp,))
        self.c.execute('''INSERT INTO accounting_payment_adjustments
            (payment_id,action,day,amount,method,reason,created)
            VALUES ('refund:1','adjust','2026-11-10',15000,'Cash','fixture',?)''', (stamp,))
        for day in ('2026-11-02', '2026-11-03', '2026-11-20'):
            expense = a.entry(dict(kind='expense', day=day, category='Rent', description='Rent',
                                   amount=1234, vat=None, method='Cash'), self.now.date())
            a.insert(self.c, day, expense, stamp)
        self.c.execute("UPDATE accounting_entries SET voided=? WHERE day='2026-11-03'", (stamp,))
        args = (self.c, '2026-12-01', '2026-12-31', self.now)
        expected = a.snapshot(*args)
        prior = a.monthly_comparison(self.c, '2026-12', self.now, expected)
        statements = []
        self.c.set_trace_callback(statements.append)
        combined = a.snapshot(*args, compare_month='2026-12')
        self.assertEqual(combined.pop('comparison'), prior)
        self.assertEqual(combined, expected)
        self.assertEqual(prior['totals']['refund'], 15000)
        self.assertEqual(prior['totals']['expenses'], 1234)
        self.assertEqual(prior['totals']['ended'], 63333)
        self.assertEqual(sum('FROM bookings' in sql for sql in statements), 1)

    def test_monthly_close_requires_review_and_preserves_versions(self):
        checks={key:True for key in a.CLOSE_CHECKS}
        with self.assertRaises(ValueError):
            a.save_month_close(self.c,'2026-12',self.now,checks)
        with self.assertRaises(ValueError):
            a.save_month_close(self.c,'2026-11',self.now,{})
        self.assertEqual(a.save_month_close(self.c,'2026-11',self.now,checks),1)
        data=a.entry(dict(kind='expense',day='2026-11-15',category='Rent',description='Rent',amount=10000,method='Cash'),self.now.date())
        a.insert(self.c,'later-expense',data,self.now.timestamp())
        self.assertEqual(a.save_month_close(self.c,'2026-11',self.now,checks),2)
        history=a.monthly_closes(self.c,'2026-11')
        self.assertEqual([v['version'] for v in history],[2,1])
        self.assertEqual(history[0]['snapshot']['totals']['expenses'],10000)
        self.assertEqual(history[1]['snapshot']['totals']['expenses'],0)

    def test_student_manual_receipts_are_single_ledger_entries(self):
        data=a.entry(dict(kind='sale',day='2026-12-01',description='External tuition payment',amount=48000,method='Cash',student_id='s'),self.now.date())
        a.insert(self.c,'linked',data,self.now.timestamp())
        self.assertEqual(a.student_manual_entries(self.c,'s')[0]['amount'],48000)
        self.assertEqual(a.student_manual_entries(self.c,'another'),[])
        report=a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)
        self.assertEqual(report['totals']['manual_sales'],48000)
        self.assertEqual(report['entries'][0]['student_id'],'s')
        self.c.execute("UPDATE accounting_entries SET voided=? WHERE id='linked'",(self.now.timestamp(),))
        self.assertEqual(a.student_manual_entries(self.c,'s'),[])
        self.assertEqual(len(a.student_manual_entries(self.c,'s',True)),1)
        self.assertEqual(a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)['totals']['manual_sales'],0)

    def test_archive_unpaid_order_preserves_order_and_payment_totals(self):
        stamp=self.now.timestamp()
        for ident,status,key in [('rejected','bank_rejected',''),('card-cancelled','card_cancelled',''),('pending','bank_pending',''),('paid','paid','ref'),('rejected-recorded','bank_rejected','')]:
            self.c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at,paymentKey) VALUES (?,?,?,?,?,?,?,?,?,?)",(ident,'s',50,4,0,190000,status,stamp,stamp,key))
        self.c.execute("INSERT INTO accounting_payments VALUES ('paid',?,'Card',1)",(stamp,))
        self.c.execute("INSERT INTO accounting_payments VALUES ('rejected-recorded',?,'Bank transfer',1)",(stamp,))
        report=lambda:a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)
        before=report()['totals'].copy()
        self.assertTrue(a.archive_unpaid_order(self.c,'rejected',self.now))
        self.assertTrue(a.archive_unpaid_order(self.c,'card-cancelled',self.now))
        for ident in ('rejected','pending','paid','rejected-recorded','missing'):
            self.assertFalse(a.archive_unpaid_order(self.c,ident,self.now))
        self.assertEqual(set(report()['excluded_order_ids']),{'rejected','card-cancelled'})
        self.assertEqual(report()['totals'],before)
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders WHERE id='rejected'").fetchone()[0],'bank_rejected')
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM accounting_payment_adjustments WHERE action='exclude'").fetchone()[0],2)

    def test_adjustable_payment_matches_report_and_limits_queries(self):
        stamp = self.now.timestamp()
        for ident, amount, live in [('active',190000,1),('legacy',190000,None),
                                    ('excluded',100000,1),('test',1,1),('demo',190000,0)]:
            self.c.execute("INSERT INTO pass_orders VALUES (?,'s',50,4,2,?,'paid',?,?,'payment','card','')",
                           (ident,amount,stamp,stamp+86400))
            if live is not None:
                self.c.execute("INSERT INTO accounting_payments VALUES (?,?,'Card',?)",(ident,stamp,live))
        self.c.execute("INSERT INTO pass_refund_events VALUES ('active','complete',20000,?,NULL,1)",(stamp,))
        self.c.execute("INSERT INTO pass_refund_events VALUES ('active','hold',20000,?,'paid',2)",(stamp,))
        for key, action, amount in [('purchase:active','edit',180000),('refund:1','edit',15000),
                                    ('purchase:excluded','exclude',100000)]:
            self.c.execute("""INSERT INTO accounting_payment_adjustments
                (payment_id,action,day,amount,method,reason,created) VALUES
                (?,?, '2026-12-13',?,'Cash','fixture',?)""",(key,action,amount,stamp))
        expected = {p['id']:p for p in a.snapshot(self.c,'0001-01-01','9999-12-31',self.now)['payments']}
        self.assertEqual(set(expected), {'purchase:active','purchase:legacy','refund:1'})
        for key in (*expected,'purchase:excluded','purchase:test','purchase:demo',
                    'purchase:absent','refund:01','refund:2','refund:9999999999999999999','invalid'):
            statements = []
            self.c.set_trace_callback(statements.append)
            try:
                result = a.adjustable_payment(self.c,key,self.now)
            finally:
                self.c.set_trace_callback(None)
            self.assertEqual(result, expected.get(key), key)
            self.assertLessEqual(len(statements),3)
            self.assertFalse(any('FROM bookings' in sql or 'FROM accounting_entries' in sql for sql in statements))
        # A second adjustment reads the prior effective value, not the historical amount.
        from studio_accounting_routes import record_payment_adjustment
        self.assertTrue(record_payment_adjustment(self.c,dict(id='refund:1'), 'exclude_payment', self.now))
        self.assertIsNone(a.adjustable_payment(self.c,'refund:1',self.now))
        self.assertFalse(record_payment_adjustment(self.c,dict(id='refund:1'), 'exclude_payment', self.now))
        self.assertEqual(self.c.execute("SELECT amount FROM accounting_payment_adjustments WHERE payment_id='refund:1' ORDER BY id DESC LIMIT 1").fetchone()[0],15000)

    def test_scoped_transactions_match_full_ledger_without_booking_scan(self):
        stamp=self.now.timestamp()
        self.c.execute("INSERT INTO students VALUES ('other','Other')")
        for ident,owner,amount,live in [('p','s',190000,1),('excluded','s',100000,1),('test','s',1,1),('other','other',370000,1)]:
            self.c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at,paymentKey) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (ident,owner,50,4,2,amount,'paid',stamp,stamp+86400,'payment'))
            self.c.execute("INSERT INTO accounting_payments VALUES (?,?,?,?)",(ident,stamp,'Card',live))
        self.c.execute("INSERT INTO pass_refund_events VALUES ('p','complete',20000,?,NULL,1)",(stamp,))
        self.c.execute("INSERT INTO pass_refund_events VALUES ('other','complete',30000,?,NULL,2)",(stamp,))
        for key,action,amount in [('purchase:p','adjust',180000),('purchase:excluded','exclude',100000),('refund:1','adjust',15000),('purchase:other','adjust',350000)]:
            self.c.execute("INSERT INTO accounting_payment_adjustments(payment_id,action,day,amount,method,reason,created) VALUES (?,?,?,?,?,?,?)",
                           (key,action,'2026-12-13',amount,'Cash','test',stamp))
        for owner in ('s','other'):
            data=a.entry(dict(kind='sale',day='2026-12-14',amount=48000,method='Cash',student_id=owner),self.now.date())
            a.insert(self.c,'manual-'+owner,data,stamp)
        self.c.execute("UPDATE accounting_entries SET voided=? WHERE id='manual-s'",(stamp,))
        full=a.snapshot(self.c,'0001-01-01','9999-12-31',self.now)
        expected={key:[row for row in full[key] if row['student_id']=='s'] for key in ('payments','excluded_payments','entries')}
        expected['categories']=full['categories']
        sql=[]
        self.c.set_trace_callback(sql.append)
        try:
            scoped=a.student_transactions(self.c,'s',self.now)
        finally:
            self.c.set_trace_callback(None)
        self.assertEqual(scoped,expected)
        self.assertEqual({row['id'] for row in scoped['payments']},{'purchase:p','refund:1'})
        self.assertEqual([row['id'] for row in scoped['excluded_payments']],['purchase:excluded'])
        self.assertIsNotNone(scoped['entries'][0]['voided'])
        self.assertFalse(any('FROM bookings' in query for query in sql))
        self.assertFalse(any("kind='expense' AND recurring=1" in query for query in sql))
        self.assertTrue(any("p.student_id='s'" in query for query in sql))


class ReconciliationTest(unittest.TestCase):
    setUp = AccountingTest.setUp
    tearDown = AccountingTest.tearDown
    def test_read_only_preview_link_and_funding(self):
        import studio_accounting_reconcile as store
        import studio_accounting_reconcile_report as reports
        self.c.execute("INSERT INTO pass_orders VALUES ('grant_example','s',50,4,3,0,'paid',?,? ,NULL,NULL,NULL)",
                       (self.now.timestamp(),self.now.timestamp()+86400))
        sale = a.entry(dict(kind='sale', day='2026-12-14', amount=190000, student_id='s', method='Card'),self.now.date())
        a.insert(self.c,'receipt',sale,self.now.timestamp())
        raw = dict(source='payssam',reference='opaque-example',day='2026-12-14',
                   kind='purchase',amount=190000,method='Card',buyer='Student')
        before=a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)['totals']
        self.assertEqual(before['manual_sales'],190000)
        row=store.import_rows(self.c,[raw],self.now)[0]
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM accounting_external_evidence").fetchone()[0],0)
        self.assertFalse(row['recorded'])
        store.import_rows(self.c,[raw,raw],self.now,save=True)
        self.assertTrue(store.import_rows(self.c,[raw],self.now,save=True)[0]['recorded'])
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM accounting_external_evidence").fetchone()[0],1)
        self.assertNotIn(raw['reference'],str(list(self.c.execute("SELECT * FROM accounting_external_evidence"))))
        with self.assertRaises(ValueError):
            store.import_rows(self.c,[dict(raw,amount=200000)],self.now,save=True)
        reports.link_evidence(self.c,dict(subject=row['id'],target='entry:receipt',amount=190000,reason='Verified'),self.now)
        store.link_grant(self.c,dict(subject='grant_example',target='receipt',amount=190000,units=4,reason='Verified'),self.now)
        report=reports.report(self.c,'2026-12-01','2026-12-31',self.now)
        self.assertEqual(report['evidence'][0]['allocated'],190000)
        self.assertEqual(report['grants'][0]['funded'],190000)
        after=a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)['totals']
        self.assertEqual(after['net_receipts'],before['net_receipts'])
        self.assertEqual(after['unused'],142500)
        self.assertEqual(self.c.execute("SELECT amount,remaining FROM pass_orders WHERE id='grant_example'").fetchone()[:],(0,3))
        store.link_grant(self.c,dict(subject='grant_example',target='receipt',action='unlink',reason='Correction'),self.now)
        self.assertEqual(store.grant_funding(self.c),{})
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM accounting_reconcile_events WHERE scope='grant'").fetchone()[0],2)

    def test_wrong_owner_overallocation_and_classification(self):
        import studio_accounting_reconcile as store
        stamp=self.now.timestamp()
        self.c.executemany("INSERT INTO pass_orders VALUES (?,'s',50,4,4,0,'paid',?,NULL,NULL,NULL,NULL)",
                           [('grant_one',stamp),('grant_two',stamp)])
        self.c.execute("INSERT INTO students VALUES ('other','Other')")
        for key, owner in [('sale','s'),('wrong','other')]:
            data=a.entry(dict(kind='sale',day='2026-12-14',amount=190000,student_id=owner,method='Cash'),self.now.date())
            a.insert(self.c,key,data,stamp)
        with self.assertRaises(ValueError):
            store.link_grant(self.c,dict(subject='grant_one',target='wrong',amount=190000,units=4,reason='Checked'),self.now)
        store.link_grant(self.c,dict(subject='grant_one',target='sale',amount=100000,units=4,reason='Part one'),self.now)
        with self.assertRaises(ValueError):
            store.link_grant(self.c,dict(subject='grant_two',target='sale',amount=100000,units=4,reason='Too much'),self.now)
        store.link_grant(self.c,dict(subject='grant_two',target='sale',amount=90000,units=4,reason='Part two'),self.now)
        self.assertEqual(store.grant_funding(self.c),{'grant_one':100000,'grant_two':90000})
        with self.assertRaises(ValueError):
            store.classify_grant(self.c,dict(subject='grant_one',state='complimentary',reason='Invalid'),self.now)
        self.c.execute("UPDATE accounting_entries SET voided=? WHERE id='sale'",(stamp,))
        self.assertEqual(store.grant_funding(self.c),{})

    def test_record_missing_is_idempotent_and_does_not_grant(self):
        import studio_accounting_reconcile as store
        import studio_accounting_reconcile_report as reports
        raw=dict(source='payssam',reference='example-only',day='2026-12-14',kind='purchase',
                 amount=190000,method='Card',buyer='Student')
        ident=store.import_rows(self.c,[raw],self.now,save=True)[0]['id']
        data=dict(subject=ident,student_id='s',reason='Reviewed source; not previously recorded')
        self.c.execute("INSERT INTO pass_orders VALUES ('pending','s',50,4,0,190000,'card_pending',?,NULL,NULL,NULL,NULL)",
                       (self.now.timestamp(),))
        with self.assertRaisesRegex(ValueError,'outstanding'):
            reports.record_missing(self.c,data,self.now)
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='pending'")
        reports.record_missing(self.c,data,self.now)
        with self.assertRaises(ValueError):
            reports.record_missing(self.c,data,self.now)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM accounting_entries").fetchone()[0],1)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM pass_orders").fetchone()[0],1)
        self.assertEqual(a.snapshot(self.c,'2026-12-01','2026-12-31',self.now)['totals']['net_receipts'],190000)

    def test_reconcile_endpoint_requires_admin_and_confirmation(self):
        from contextlib import nullcontext
        from flask import Flask,jsonify,request
        from studio_accounting_reconcile_routes import register
        app=Flask(__name__)
        register(app,connect=lambda:nullcontext(self.c),
                 auth=lambda:request.headers.get('X-Test-Admin')=='yes',
                 error=lambda message,status:(jsonify(error=message),status),
                 body=lambda:request.get_json(),now=lambda:self.now)
        client=app.test_client()
        self.assertEqual(client.get('/api/admin/accounting/reconcile').status_code,403)
        self.assertEqual(client.post('/api/admin/accounting/reconcile/import',json={'rows':[]}).status_code,403)
        admin={'X-Test-Admin':'yes'}
        self.assertEqual(client.post('/api/admin/accounting/reconcile/link-grant',json={},headers=admin).status_code,400)
        self.c.commit()
        response=client.get('/api/admin/accounting/reconcile?month=2026-12',headers=admin)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['evidence'],[])

    def test_exact_provider_tag_automatically_matches_already_paid_parts(self):
        import studio_accounting_reconcile as store
        import studio_accounting_reconcile_report as reports
        c=self.c
        c.execute('CREATE TABLE card_invoice_payments(order_id TEXT,state TEXT,proof TEXT)')
        c.execute("INSERT INTO card_invoice_payments VALUES('bundle','matched','synthetic-proof')")
        for key,ref,amount in [('bundle','payssam:ABCDEF123456',100000),('bundle_2','payssam:ABCDEF123456#2',190000)]:
            c.execute("INSERT INTO pass_orders VALUES (?,'s',50,4,4,?,'paid',?,NULL,?,'card',NULL)",
                      (key,amount,self.now.timestamp(),ref))
            c.execute("INSERT INTO accounting_payments VALUES (?,?, 'Card',1)",(key,self.now.timestamp()))
        row=dict(source='payssam',reference='BES-ABCDEF123456',day='2026-12-14',kind='purchase',
                 amount=290000,method='Card',buyer='Student')
        rows=store.import_rows(c,[row],self.now,save=True)
        reports.automatically_match_tagged(c,rows,self.now)
        reports.automatically_match_tagged(c,rows,self.now)
        self.assertEqual(sum(e['amount'] for e in store.active_events(c,'evidence')),290000)
        self.assertEqual(len(store.active_events(c,'evidence')),2)
        self.assertEqual(c.execute('SELECT COUNT(*) FROM accounting_entries').fetchone()[0],0)
        self.assertEqual(a.snapshot(c,'2026-12-01','2026-12-31',self.now)['totals']['net_receipts'],290000)


class GeneralLedgerTest(unittest.TestCase):
    """Use the same isolated fixtures; no external payment or actual student data."""
    setUp=AccountingTest.setUp
    tearDown=AccountingTest.tearDown

    def purchase(self, day='2026-11-01',amount=190000):
        stamp=datetime.fromisoformat(day+'T08:00:00').replace(tzinfo=self.now.tzinfo).timestamp()
        self.c.execute("INSERT INTO pass_orders VALUES ('p','s',50,4,3,?,'paid',?,?,'payment','card','')",
                       (amount,stamp,self.now.timestamp()+86400))
        self.c.execute("INSERT INTO accounting_payments VALUES ('p',?,'Card',1)",(stamp,))
        self.c.execute("INSERT INTO bookings VALUES ('b','s','2026-11-05','10:00',50,'paid','p',NULL)")

    def test_gl_balanced_receipt_lesson_settlement_refund(self):
        import studio_accounting_gl as gl
        from studio_accounting_gl_store import revision
        self.purchase()
        for key,data in [('settle',dict(kind='settlement',amount=185000,fees=5000,reference='payout')),
                         ('rent',dict(kind='expense',amount=11000,vat=1000,category='Rent'))]:
            a.insert(self.c,key,a.entry(dict(day='2026-11-09',description=key,method='Bank transfer',**data),self.now.date()),self.now.timestamp())
        stamp=datetime(2026,11,10,tzinfo=self.now.tzinfo).timestamp()
        self.c.execute("INSERT INTO pass_refund_events VALUES ('p','complete',60000,?,NULL,1)",(stamp,))
        self.assertEqual(gl.sync(self.c,self.now)['posted'],5)
        r=gl.month_report(self.c,'2026-11',self.now)
        amounts={x['account']:x['closing'] for x in r['accounts']}
        self.assertEqual(amounts['2000'],-82500)
        self.assertEqual(amounts['4000'],-47500)
        self.assertEqual(amounts['5100'],5000)
        self.assertEqual(amounts['1300'],1000)
        self.assertEqual(r['totals']['profit'],32500)
        self.assertEqual(r['totals']['trial_difference'],0)
        self.assertEqual(r['totals']['assets'],r['totals']['liabilities']+r['totals']['equity'])
        before=revision(self.c)
        self.assertEqual(gl.sync(self.c,self.now)['posted'],0)
        self.assertEqual(revision(self.c),before)

    def test_gl_manual_grant_does_not_create_second_receipt(self):
        import studio_accounting_gl as gl
        import studio_accounting_reconcile as recon
        stamp=self.now.timestamp()-86400*10
        self.c.execute("INSERT INTO pass_orders VALUES ('grant_a','s',50,4,3,0,'paid',?,?,'','','')",
                       (stamp,self.now.timestamp()+86400))
        a.insert(self.c,'sale',a.entry(dict(kind='sale',day='2026-12-04',description='Tuition',amount=110000,vat=10000,
                                          method='Bank transfer',student_id='s'),self.now.date()),stamp)
        self.c.execute("INSERT INTO bookings VALUES ('b','s','2026-12-06','10:00',50,'paid','grant_a',NULL)")
        recon.link_grant(self.c,dict(subject='grant_a',target='sale',amount=110000,units=4,reason='Verified'),self.now)
        self.assertEqual(gl.sync(self.c,self.now)['posted'],2)
        r=gl.month_report(self.c,'2026-12',self.now)
        balances={x['account']:x['closing'] for x in r['accounts']}
        self.assertEqual(balances['1010'],110000)
        self.assertEqual(balances['2200'],-10000)
        self.assertEqual(balances['2000'],-75000)
        self.assertEqual(balances['4000'],-25000)

    def test_gl_strict_close_and_late_source_adjustment(self):
        import studio_accounting_gl as gl
        import studio_accounting_gl_store as store
        from studio_accounting_closing import CLOSE_CHECKS
        self.purchase()
        gl.sync(self.c,self.now)
        def request(month):
            return dict(month=month,revision=store.revision(self.c),checks=dict.fromkeys(CLOSE_CHECKS,True),
                        confirmed=True,reason='Verified historical evidence',review_token=gl.sync_status(self.c)['review_token'])
        with self.assertRaises(ValueError): gl.close(self.c,request('2026-12'),self.now)
        gl.close(self.c,request('2026-11'),self.now)
        closed=gl.month_report(self.c,'2026-11',self.now)
        with self.assertRaises(ValueError): gl.close(self.c,request('2026-11'),self.now)
        with self.assertRaises(ValueError):
            a.insert(self.c,'late',a.entry(dict(kind='sale',day='2026-11-20',amount=100,method='Cash',
                                               description='Late'),self.now.date()),self.now.timestamp())
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute("UPDATE accounting_gl_journal SET memo='tampered'")
        with self.assertRaises(sqlite3.IntegrityError): self.c.execute("DELETE FROM accounting_gl_closes")
        # Operational booking correction never rewrites the locked month.
        self.c.execute("UPDATE bookings SET status='cancelled' WHERE id='b'")
        self.assertEqual(gl.sync(self.c,self.now)['posted'],1)
        after=gl.month_report(self.c,'2026-11',self.now)
        self.assertEqual(closed['totals'],after['totals'])
        current=gl.month_report(self.c,'2026-12',self.now)
        self.assertEqual(current['totals']['profit'],-47500)
        self.assertEqual(current['entries'][0]['origin_day'],'2026-11-05')
        self.assertEqual(current['entries'][0]['day'],'2026-12-14')

    def test_gl_manual_idempotency_and_reversal(self):
        import studio_accounting_gl as gl
        import studio_accounting_gl_store as store
        x=dict(key='capital',day='2026-12-01',memo='Opening bank',confirmed=True,
               lines=store.pair('1010','3000',100000))
        ident=gl.manual(self.c,x,self.now)
        self.assertEqual(gl.manual(self.c,x,self.now),ident)
        with self.assertRaises(ValueError): gl.manual(self.c,dict(x,memo='Changed'),self.now)
        with self.assertRaises(ValueError): gl.manual(self.c,dict(x,key='bad',lines=store.pair('1010','3000',1000)[:1]),self.now)
        with self.assertRaises(sqlite3.IntegrityError):
            store.post(self.c,'invalid','2026-12-01','2026-12-01','Bad',
                       [store.line('1010',debit=1000),store.line('3000',credit=999)],self.now)
        gl.reverse_manual(self.c,dict(id=ident,day='2026-12-02',reason='Correction'),self.now)
        with self.assertRaises(ValueError): gl.reverse_manual(self.c,dict(id=ident,day='2026-12-02',reason='Again'),self.now)
        self.assertEqual(gl.month_report(self.c,'2026-12',self.now)['totals']['assets'],0)

    def test_gl_stale_review_and_admin_permissions(self):
        import studio_accounting_gl as gl
        import studio_accounting_reconcile as recon
        from studio_accounting_closing import CLOSE_CHECKS
        from studio_accounting_gl_routes import register
        from contextlib import nullcontext
        from flask import Flask,jsonify,request
        self.purchase()
        gl.sync(self.c,self.now)
        reviewed=gl.month_report(self.c,'2026-11',self.now)
        request_data=dict(month='2026-11',revision=reviewed['revision'],review_token=reviewed['review_token'],
                          checks=dict.fromkeys(CLOSE_CHECKS,True),confirmed=True,reason='Reviewed')
        recon.import_rows(self.c,[dict(source='bank',reference='new',day='2026-11-12',kind='purchase',
                                        amount=2000,method='Bank transfer',buyer='Student')],self.now,save=True)
        with self.assertRaisesRegex(ValueError,'changed'):
            gl.close(self.c,request_data,self.now)
        self.c.commit()
        app=Flask(__name__)
        register(app,connect=lambda:nullcontext(self.c),auth=lambda:request.headers.get('X-Test-Admin')=='yes',
                 error=lambda message,status:(jsonify(error=message),status),body=lambda:request.get_json(),now=lambda:self.now)
        client=app.test_client()
        for path in ('sync','close','manual','reverse'):
            self.assertEqual(client.post('/api/admin/accounting/journal/'+path,json={}).status_code,403)
        self.assertEqual(client.get('/api/admin/accounting/journal').status_code,403)
        response=client.get('/api/admin/accounting/journal?month=2026-11',headers={'X-Test-Admin':'yes'})
        self.assertEqual(response.status_code,200)
        self.assertIn('no-store',response.headers['Cache-Control'])

    def test_gl_late_reconciled_evidence_posts_open_period(self):
        import studio_accounting_gl as gl
        import studio_accounting_reconcile as recon
        import studio_accounting_reconcile_report as reports
        from studio_accounting_closing import CLOSE_CHECKS
        self.purchase()
        gl.sync(self.c,self.now)
        reviewed=gl.month_report(self.c,'2026-11',self.now)
        gl.close(self.c,dict(month='2026-11',revision=reviewed['revision'],review_token=reviewed['review_token'],
                            confirmed=True,reason='Reviewed',checks=dict.fromkeys(CLOSE_CHECKS,True)),self.now)
        raw=dict(source='bank',reference='late-fixture',day='2026-11-13',kind='purchase',
                 amount=23000,method='Bank transfer',buyer='Student')
        evidence=recon.import_rows(self.c,[raw],self.now,save=True)[0]
        reports.record_missing(self.c,dict(subject=evidence['id'],student_id='s',reason='Late verified receipt'),self.now)
        gl.sync(self.c,self.now)
        late=gl.month_report(self.c,'2026-12',self.now)['entries'][0]
        self.assertEqual(late['day'],'2026-12-14')
        self.assertEqual(late['origin_day'],'2026-11-13')
        self.assertEqual(reports.report(self.c,'2026-11-01','2026-11-30',self.now)['evidence'][0]['allocated'],23000)
        self.assertEqual(gl.sync_status(self.c)['unresolved_days'],[])

    def test_gl_close_blocks_unreconciled_evidence_and_clearing(self):
        import studio_accounting_gl as gl
        import studio_accounting_gl_store as store
        import studio_accounting_reconcile as recon
        from studio_accounting_closing import CLOSE_CHECKS
        self.purchase()
        recon.import_rows(self.c,[dict(source='bank',reference='unmatched',day='2026-11-08',kind='purchase',
            amount=100,method='Bank transfer',buyer='Student')],self.now,save=True)
        gl.manual(self.c,dict(key='clearing',day='2026-11-01',memo='Unclassified',confirmed=True,
                              lines=store.pair('1190','3000',1000)),self.now)
        gl.sync(self.c,self.now)
        report=gl.month_report(self.c,'2026-11',self.now)
        self.assertEqual(len(report['blockers']),2)
        with self.assertRaisesRegex(ValueError,'reconciled to zero'):
            gl.close(self.c,dict(month='2026-11',revision=report['revision'],review_token=report['review_token'],
                checks=dict.fromkeys(CLOSE_CHECKS,True),confirmed=True,reason='Reviewed'),self.now)

    def test_gl_lock_flags_and_opportunistic_sync(self):
        import studio_accounting_gl as gl
        from studio_accounting_gl_store import mark_period_locks
        from studio_accounting_gl_routes import sync_if_due
        from studio_accounting_closing import CLOSE_CHECKS
        self.purchase()
        self.assertTrue(sync_if_due(self.c,self.now)['skipped'])
        gl.sync(self.c,self.now)
        self.assertTrue(sync_if_due(self.c,self.now)['skipped'])
        report=gl.month_report(self.c,'2026-11',self.now)
        gl.close(self.c,dict(month='2026-11',revision=report['revision'],review_token=report['review_token'],
            checks=dict.fromkeys(CLOSE_CHECKS,True),confirmed=True,reason='Verified'),self.now)
        raw=a.snapshot(self.c,'2026-11-01','2026-12-31',self.now)
        self.assertTrue(mark_period_locks(self.c,raw)['payments'][0]['locked'])
