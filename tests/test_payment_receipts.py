"""Real SQLite and Flask, synthetic orders, no external settlements or delivery."""
import io
import json
import tempfile
import time
import unittest
from contextlib import ExitStack
from datetime import datetime
from unittest.mock import patch

from flask import Flask, session

import studio_bank_reconciliation as bank
import studio_cash_receipts as cash
import studio_checkout_policy as checkout
import studio_order_receipts as receipts
import studio_pass_adjustments as adjustments
import studio_pass_history as history
import studio_payment_results as payments
import studio_request_context as context
import studio_schema_orders as schema
import studio_settings as settings


class PaymentReceiptTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.multiple(settings, DB=directory + '/test.sqlite3', PUBLIC=False,
                                           STAGING=False, REVIEW_MODE=False, REVIEW_ENABLED=False))
        self.db = stack.enter_context(context.db())
        self.db.executescript("""
            CREATE TABLE students(id TEXT PRIMARY KEY, name TEXT, email TEXT, guest_contact_email TEXT,
                username TEXT, english_first_name TEXT, english_last_name TEXT);
            INSERT INTO students(id,name) VALUES('owner','Original Buyer'),('other','Other Buyer');
            CREATE TABLE bookings(student_id TEXT, status TEXT, date TEXT, end TEXT);
            CREATE TABLE accounting_payments(order_id TEXT PRIMARY KEY, paid_at REAL, method TEXT, live INTEGER);
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind,owner,detail,created);
        """)
        schema.pass_orders(self.db, None)
        schema.payment_receipts(self.db)
        cash.init(self.db)
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY='fixture-only')
        receipts.register_routes(app)
        adjustments.register_routes(app)
        payments.register_routes(app)
        self.admin = app.test_client()
        self.owner = app.test_client()
        self.other = app.test_client()
        self.visitor = app.test_client()
        for client, identity in ((self.admin, {'teacher': True}), (self.owner, {'student_id': 'owner'}),
                                 (self.other, {'student_id': 'other'})):
            with client.session_transaction() as user:
                user.update(identity)

        def student(c):
            return c.execute("SELECT id,name FROM students WHERE id=?", (session.get('student_id'),)).fetchone()

        stack.enter_context(patch.object(context, 'student', student))
        stack.enter_context(patch.object(adjustments.notice_visibility, 'queue_content_notification'))
        stack.enter_context(patch.object(checkout, 'process_cash_receipt_queue'))
        stack.enter_context(patch.object(receipts, 'receipt_issuer_json', return_value='[]'))
        self.order = 'bundle_' + 'a' * 32
        self.amount = 190000
        self.db.execute("""INSERT INTO pass_orders(id,student_id,status,created,duration,quantity,amount,
                         remaining,payment_method,display_number) VALUES(?,'owner','pending',?,50,4,?,0,'card','ORDER-1')""",
                        (self.order, time.time() - 60, self.amount))

    def pay(self, *, live=True, confirmed=True):
        mode = 'live_' if live else 'test_'
        args = dict(orderId=self.order, amount=self.amount, paymentKey='private-payment-key')
        result = dict(args, totalAmount=self.amount, method='Card', status='DONE' if confirmed else 'ABORTED')
        with patch.multiple(settings, DEMO=False, CLIENT=mode+'fixture', SECRET=mode+'fixture'), \
                patch.object(payments, 'urlopen', return_value=io.BytesIO(json.dumps(result).encode())) as provider:
            for _ in range(2):
                response = self.owner.get('/payment/success', query_string=args)
                self.assertIn('result='+('paid' if confirmed else 'review'), response.location)
            provider.assert_called_once()

    def counts(self):
        return tuple(self.db.execute("""SELECT (SELECT count(*) FROM manual_payment_receipts),
                                     (SELECT count(*) FROM refund_receipts)""").fetchone())

    def refund(self, action, expected=200, **options):
        data = dict(id=self.order, action=action, verified=True, amount=95000, reference='private-ref')
        data.update(options)
        result = self.admin.post('/api/admin/pass-refund', json=data)
        self.assertEqual(result.status_code, expected, result.json)

    def read(self, client, status=200, **extra):
        result = client.post('/api/student/order-receipts', json=dict(id=self.order, **extra))
        self.assertEqual(result.status_code, status, result.json)
        if status == 200:
            self.assertIn('no-store', result.headers['Cache-Control'])
            self.assertNotIn('private-', result.get_data(as_text=True))
            return result.json['receipt']

    def test_live_card_and_partial_refund_archive_before_view_and_reuse(self):
        self.pay()
        self.assertEqual(self.counts(), (1, 0))
        original = self.read(self.owner)
        self.assertEqual((original['amount'], original['buyer']), (self.amount, 'Original Buyer'))
        self.db.execute('BEGIN IMMEDIATE')
        self.assertIsNone(receipts.issue_paid_receipt(self.db, self.order, 'other'))
        self.assertEqual(receipts.issue_paid_receipt(self.db, self.order, 'owner')['id'], original['id'])
        self.db.commit()
        self.db.execute("UPDATE students SET name='Renamed' WHERE id='owner'")
        self.refund('hold')
        self.refund('complete')
        self.assertEqual(self.counts(), (1, 1))
        self.refund('complete', 409)
        schema.payment_receipts(self.db)
        data = self.read(self.owner, kind='refund')
        self.assertEqual(data['kind'], 'refund')
        self.assertEqual(data['original_receipt_id'], original['id'])
        self.assertNotEqual(data['id'], original['id'])
        self.assertEqual((data['amount'], data['original_amount']), (95000, self.amount))
        for field in ('buyer', 'item', 'order_number', 'paid_on', 'method'):
            self.assertEqual(data[field], original[field])
        event = self.db.execute("SELECT id,created FROM pass_refund_events WHERE action='complete'").fetchone()
        self.assertEqual(data['refunded_on'], datetime.fromtimestamp(event['created'], settings.KST).date().isoformat())
        self.db.execute('BEGIN IMMEDIATE')
        duplicate = receipts.issue_refund_receipt(self.db, self.order, 'owner', event['id'])
        self.assertEqual(duplicate['id'], data['id'])
        self.db.commit()
        self.assertEqual(self.read(self.owner, kind='refund', amount=1), data)
        self.assertEqual(self.read(self.owner), original)
        self.assertEqual(self.counts(), (1, 1))
        row, = history.order_rows(self.db, 'owner', include_receipts=True)
        self.assertTrue(row['has_refund_receipt'])
        self.assertEqual((row['status'], row['remaining'], row['amount']), ('refunded', 0, self.amount))
        self.assertEqual(self.db.execute('SELECT count(*) FROM accounting_payments').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM pass_refund_events').fetchone()[0], 2)

    def test_refund_requires_verified_completion(self):
        self.pay()
        self.refund('complete', 409)
        self.refund('hold')
        self.refund('complete', 400, verified=False)
        self.refund('complete', 400, amount=self.amount + 1)
        for reference in ('', '   ', None, True, False):
            with self.subTest(reference=reference):
                self.refund('complete', 400, reference=reference)
        self.read(self.owner, 404, kind='refund')
        self.refund('release')
        self.read(self.owner, 404, kind='refund')
        self.assertEqual(self.counts(), (1, 0))
        row, = history.order_rows(self.db, 'owner', include_receipts=True)
        self.assertFalse(row['has_refund_receipt'])
        self.assertEqual((row['status'], row['remaining']), ('paid', 4))

    def test_admin_and_owner_only(self):
        self.pay()
        self.assertEqual(self.owner.post('/api/admin/pass-refund',
                         json=dict(id=self.order, action='hold')).status_code, 403)
        self.refund('hold')
        self.refund('complete', amount=self.amount)
        for kind in ({}, {'kind': 'refund'}):
            self.read(self.visitor, 401, **kind)
            self.read(self.other, 404, **kind)
        path = '/api/admin/manual-receipts?owner=owner'
        self.assertEqual(self.owner.get(path).status_code, 403)
        rows = self.admin.get(path).json['receipts']
        self.assertEqual({r['id'] for r in rows},
                         {self.read(self.owner)['id'], self.read(self.owner, kind='refund')['id']})
        self.assertEqual(self.admin.get('/api/admin/manual-receipts?owner=other').json['receipts'], [])
        self.assertEqual(receipts.manual_receipt_rows(self.db, 'owner'), [])
        refund = self.read(self.owner, kind='refund')
        found, = self.admin.get('/api/admin/manual-receipts', query_string={'search': refund['id']}).json['receipts']
        self.assertEqual((found['kind'], found['amount']), ('refund', self.amount))
        for row in rows:
            result = self.admin.post('/api/admin/manual-receipts',
                                     json=dict(action='void', owner='owner', id=row['id']))
            self.assertEqual(result.status_code, 404)
        self.assertEqual(self.read(self.owner, kind='refund'), refund)

    def test_bank_reconciliation_and_full_refund(self):
        self.db.execute("""UPDATE pass_orders SET payment_method='bank', status='bank_pending',
                        bank_auto=1, bank_depositor='Synthetic'""")
        deposit = time.time() - 15
        candidate = self.db.execute('SELECT * FROM pass_orders').fetchone()
        with patch.object(bank, 'bank_candidates', return_value=[(candidate, 'private-bank-ref', deposit)]):
            self.db.execute('BEGIN IMMEDIATE')
            self.assertEqual(bank.reconcile_deposits(self.db, time.time(), [], 'fixture', 'preview')[1], 0)
            self.assertEqual(self.counts(), (0, 0))
            self.assertEqual(bank.reconcile_deposits(self.db, time.time(), [], 'fixture', 'reconcile')[1], 1)
            self.db.commit()
        self.assertEqual(self.counts(), (1, 0))
        self.refund('hold')
        self.refund('complete', amount=self.amount)
        self.assertEqual(self.counts(), (1, 1))
        data = self.read(self.owner, kind='refund')
        self.assertEqual((data['amount'], data['method']), (self.amount, '계좌이체'))
        self.assertEqual(data['paid_on'], datetime.fromtimestamp(deposit, settings.KST).date().isoformat())

    def test_unconfirmed_payment_does_not_issue(self):
        self.pay(confirmed=False)
        self.assertEqual(self.counts(), (0, 0))
        self.read(self.owner, 404)

    def test_nonlive_payment_and_refund_do_not_issue(self):
        self.pay(live=False)
        self.refund('hold')
        self.refund('complete')
        self.assertEqual(self.counts(), (0, 0))
        self.read(self.owner, 404, kind='refund')

    def test_demo_refund_does_not_issue(self):
        self.db.execute("UPDATE pass_orders SET status='demo',remaining=4")
        self.refund('hold')
        self.refund('complete')
        self.assertEqual(self.counts(), (0, 0))
        self.read(self.owner, 404, kind='refund')

    def test_legacy_payment_not_previously_viewed_is_archived_on_refund(self):
        self.db.execute("UPDATE pass_orders SET status='paid',paymentKey='private-legacy',remaining=2")
        self.refund('hold')
        self.assertEqual(self.counts(), (0, 0))
        self.refund('complete')
        self.assertEqual(self.counts(), (1, 1))
        self.assertEqual(self.read(self.owner, kind='refund')['original_receipt_id'], self.read(self.owner)['id'])

    def test_refund_and_receipt_are_atomic(self):
        self.pay()
        self.refund('hold')
        with patch.object(adjustments.notice_visibility, 'queue_content_notification',
                          side_effect=ValueError('synthetic failure after receipt creation')):
            self.refund('complete', 400)
        self.assertEqual(self.counts(), (1, 0))
        row, = history.order_rows(self.db, 'owner', include_receipts=True)
        self.assertEqual((row['status'], row['remaining'], row['refunded_amount']), ('refund_pending', 4, None))
        self.refund('complete')
        self.assertEqual(self.counts(), (1, 1))

    def test_one_won_verification_order_is_not_auto_issued(self):
        self.db.execute("UPDATE pass_orders SET amount=1")
        self.amount = 1
        self.pay()
        self.assertEqual(self.counts(), (0, 0))
        self.refund('hold')
        self.refund('complete', amount=1)
        self.assertEqual(self.counts(), (0, 0))

    def test_grant_revocation_does_not_issue(self):
        self.db.execute("UPDATE pass_orders SET status='paid',amount=0,remaining=4")
        self.refund('revoke')
        self.assertEqual(self.counts(), (0, 0))
