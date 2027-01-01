"""Synthetic checkout → delivery → settlement → receipts with real SQLite transactions."""
from contextlib import ExitStack
from datetime import datetime
import os
import re
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

from flask import Flask

import studio_accounting_entries as ledger
import studio_card_invoices as invoices
import studio_cash_receipts as cash
import studio_invoice_payments as monitor
import studio_invoice_cancel_notices as cancel_notices
import studio_invoice_queue as queue
import studio_notification_state as notices
import studio_order_requests as requests
import studio_order_items as order_items
from studio_payssam_void import PAID_BEFORE_VOID
import studio_pass_adjustments as adjustments
import studio_pass_checkout as checkout
import studio_pass_history as history
import studio_payssam_attempt as attempts
import studio_payssam_browser as browser
import studio_request_context as context
import studio_schema_orders as schema
import studio_settings as settings


class InvoicePayments(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.multiple(settings, DB=directory+'/fixture.db', PUBLIC=True, STAGING=False,
                                           REVIEW_MODE=False, REVIEW_ENABLED=False, SESSION_KEY='synthetic-only',
                                           SOLAPI_READY=False))
        self.message = stack.enter_context(patch.object(cancel_notices, '_send', return_value=True))
        stack.enter_context(patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1'))
        os.environ.pop('PAYSSAM_PAYMENT_ENABLED', None)
        self.now = time.time()
        self.clock = types.SimpleNamespace(time=lambda: self.now)
        for module in (invoices, monitor.paid_orders):
            stack.enter_context(patch.object(module, 'time', self.clock))
        # Orders must use the same clock: a slow machine otherwise dates them after the check.
        stack.enter_context(patch.object(context, 'now', lambda: datetime.fromtimestamp(self.now, settings.KST)))
        self.c = stack.enter_context(context.db())
        self.c.executescript("""
            CREATE TABLE bookings(student_id, status, date, end);
            CREATE TABLE students(id TEXT PRIMARY KEY, name, phone, email, guest_contact_email, username,
                english_first_name, english_last_name, verified, payment_notice, refund_notice);
            INSERT INTO students VALUES('owner','테스트','01000000000','test@example.org',NULL,NULL,'Test','Buyer',1,1,1);
            CREATE TABLE content_notification_events(id TEXT PRIMARY KEY,kind,student_id,object_id,created);
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind,owner,detail,created);
        """)
        ledger.init(self.c)
        schema.pass_orders(self.c, None)
        schema.payment_receipts(self.c)
        cash.init(self.c)
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True, SECRET_KEY='offline-only')
        adjustments.register_routes(self.app)
        self.teacher = self.app.test_client()
        with self.teacher.session_transaction() as s:
            s['teacher'] = True
        dispatch = types.SimpleNamespace(attach_committed_teacher_notices=lambda response, keys: response)
        stack.enter_context(patch.dict(sys.modules, studio_notification_dispatch=dispatch))
        stack.enter_context(patch.object(browser, 'configured', return_value=True))
        stack.enter_context(patch.object(adjustments.checkout_policy, 'process_cash_receipt_queue'))
        self.push = stack.enter_context(patch.object(invoices, '_send_alerts'))
        self.send = stack.enter_context(patch.object(attempts, 'send_isolated',
                                                  side_effect=lambda *args, **kw: kw['authorize']()))
        self.read = stack.enter_context(patch.object(attempts, 'payment_isolated'))
        self.void = stack.enter_context(patch.object(attempts, 'void_isolated'))
        self.ident = self.create()
        self.now += 1
        invoices._tick()
        self.read.assert_not_called()
        self.assertEqual(self.state(), ('card_pending',0,'watching'))
        self.now += 16
        self.paid = dict(paid_at=int(self.now)-2, proof='a'*64)
        self.read.return_value = self.paid

    def create(self, duration=50, quantity=4, *, single=False, items=()):
        owner = self.c.execute("SELECT * FROM students").fetchone()
        with self.app.test_request_context('/'):
            self.c.execute('BEGIN IMMEDIATE')
            return checkout.place_order(self.c, owner, dict(invoice_phone='01000001234'),
                                        'card', duration, quantity, False, '', single=single, items=items).json['id']

    def state(self):
        return tuple(self.c.execute("""SELECT p.status,p.remaining,m.state FROM pass_orders p
            JOIN card_invoice_payments m ON m.order_id=p.id WHERE p.id=?""", (self.ident,)).fetchone())

    def test_new_payment_is_atomic_visible_once_and_refundable(self):
        self.assertEqual(self.create(), self.ident)
        self.c.rollback()  # Resuming an existing checkout exits the request transaction.
        row, = history.order_rows(self.c, 'owner', include_receipts=True)
        self.assertTrue(row['watch_payment'])
        self.assertFalse({'invoice_code','invoice_payment_state','proof','paymentKey'} & set(row))
        invoices._tick()
        self.assertEqual(self.send.call_args.args, self.read.call_args.args)
        self.assertEqual(self.state(), ('paid',4,'matched'))
        self.assertEqual(self.push.call_args.args[0], ['purchase:'+self.ident])
        self.assertTrue(notices.teacher_notice_dispatchable(self.c, {'id':'purchase:'+self.ident}))
        invoices._tick()
        self.read.assert_called_once()
        self.send.assert_called_once()
        self.void.assert_not_called()
        self.assertEqual(tuple(self.c.execute('SELECT order_id,paid_at,method,live FROM accounting_payments').fetchone()),
                         (self.ident, self.paid['paid_at'], 'Card', 1))
        row, = history.order_rows(self.c, 'owner', include_receipts=True)
        self.assertEqual((row['remaining'],row['payment_live'],row['validity_weeks']), (4,1,6))
        self.assertEqual(row['validity_start_at'],self.paid['paid_at']+7*86400)
        self.assertNotIn('watch_payment',row)
        self.assertEqual(self.c.execute('SELECT count(*) FROM manual_payment_receipts').fetchone()[0], 1)
        for action in ('hold','complete'):
            result=self.teacher.post('/api/admin/pass-refund', json=dict(id=self.ident, action=action,
                    amount=80000, verified=True, reference='fictional-refund'))
            self.assertEqual(result.status_code,200,result.json)
        invoices._tick()
        self.assertEqual(self.state(), ('refunded',0,'matched'))
        self.assertEqual(self.c.execute('SELECT amount FROM refund_receipts').fetchone()[0],80000)
        self.assertEqual([r[0] for r in self.c.execute('SELECT kind FROM content_notification_events')],
                         ['payment_notice','refund_notice'])
        self.assertTrue(history.order_rows(self.c,'owner',include_receipts=True)[0]['has_refund_receipt'])

    def expiration(self):
        sent = self.c.execute('SELECT sent_at FROM card_invoice_jobs WHERE order_id=?',
                              (self.ident,)).fetchone()[0]
        return sent + monitor.UNPAID_EXPIRY_SECONDS

    def expiry_request(self):
        return self.c.execute("""SELECT v.*,r.state request_state FROM card_invoice_voids v
            JOIN pass_order_requests r ON r.id=v.request_id WHERE v.order_id=?""",
            (self.ident,)).fetchone()

    def test_7_days_from_send_and_verified_void_closes_site_history(self):
        self.read.return_value = None
        deadline = self.expiration()
        self.now = deadline - 1
        invoices._tick()
        self.assertIsNone(self.expiry_request())
        self.assertEqual(self.c.execute('SELECT deadline FROM card_invoice_payments').fetchone()[0], deadline)
        self.void.assert_not_called()
        self.now = deadline
        invoices._tick()
        self.assertEqual(self.state(), ('card_pending', 0, 'watching'))
        self.assertEqual(self.expiry_request()['automatic'], 1)
        self.assertEqual(self.expiry_request()['state'], 'queued')
        self.assertEqual(cancel_notices.rows(self.c, 'owner', set()), [])
        self.assertTrue(history.order_rows(self.c, 'owner')[0]['watch_payment'])
        def verified(*args, authorize):
            self.assertEqual(args, self.send.call_args.args)
            self.assertTrue(authorize())
            self.assertFalse(authorize())
            self.assertEqual(self.state()[0], 'card_pending')
            return True
        self.void.side_effect = verified
        invoices._tick()
        self.assertEqual(self.state(), ('card_cancelled', 0, 'stopped'))
        self.assertEqual(self.expiry_request()['request_state'], 'completed')
        self.assertEqual(self.expiry_request()['state'], 'completed')
        notice, = cancel_notices.rows(self.c, 'owner', set())
        self.assertIn('자동 취소', notice['detail'])
        self.assertEqual(notice['target'], 'profile')
        self.assertFalse(notice['read'])
        self.assertTrue(cancel_notices.rows(self.c, 'owner', {notice['id']})[0]['read'])
        self.assertEqual(cancel_notices.rows(self.c, 'another-owner', set()), [])
        self.message.assert_not_called()
        row, = history.order_rows(self.c, 'owner', include_receipts=True)
        self.assertEqual(row['status'], 'card_cancelled')
        self.assertEqual(row['remaining'], 0)
        self.assertFalse(row['has_payment_receipt'])
        self.assertFalse(row['has_refund_receipt'])
        self.assertEqual(history.admin_order_rows(self.c)[0]['status'], 'card_cancelled')
        self.assertFalse(self.c.execute('SELECT 1 FROM accounting_payments').fetchone())
        invoices._tick()
        self.void.assert_called_once()
        self.send.assert_called_once()

    def test_paid_at_deadline_is_settled_instead_of_cancelled(self):
        self.now = self.expiration()
        invoices._tick()
        self.assertEqual(self.state(), ('paid', 4, 'matched'))
        self.assertEqual(cancel_notices.rows(self.c, 'owner', set()), [])
        self.assertIsNone(self.expiry_request())
        self.void.assert_not_called()

    def test_payment_racing_expiry_recovers_without_void_or_double_credit(self):
        self.now = self.expiration()
        self.read.return_value = None
        invoices._tick()
        self.void.side_effect = browser.DeliveryBlocked(PAID_BEFORE_VOID)
        self.read.return_value = self.paid
        invoices._tick()
        self.assertEqual(self.expiry_request()['state'], 'stopped')
        self.assertEqual(self.expiry_request()['request_state'], 'declined')
        self.assertEqual(self.state(), ('card_pending', 0, 'watching'))
        invoices._tick()
        self.assertEqual(self.state(), ('paid', 4, 'matched'))
        self.void.assert_called_once()
        self.assertEqual(self.c.execute('SELECT count(*) FROM accounting_payments').fetchone()[0], 1)

    def test_uncertain_lookup_or_void_never_cancels_site_order(self):
        self.now = self.expiration()
        self.read.side_effect = browser.DeliveryBlocked('payment status unknown')
        invoices._tick()
        self.assertIsNone(self.expiry_request())
        self.assertEqual(self.state(), ('card_pending', 0, 'review'))
        self.void.assert_not_called()
        self.c.execute("UPDATE card_invoice_payments SET state='watching',deadline=?", (self.now,))
        self.read.side_effect = None
        self.read.return_value = None
        invoices._tick()
        def lost(*args, authorize):
            self.assertTrue(authorize())
            raise browser.DeliveryRetryable('lost result')
        self.void.side_effect = lost
        invoices._tick()
        self.assertEqual(self.expiry_request()['state'], 'uncertain')
        self.assertEqual(cancel_notices.rows(self.c, 'owner', set()), [])
        self.message.assert_not_called()
        self.assertEqual(self.state()[:2], ('card_pending', 0))
        self.now += 3600
        invoices._tick()
        self.void.assert_called_once()

    def test_void_opt_out_no_automatic_request(self):
        self.now = self.expiration()
        self.read.return_value = None
        with patch.dict(os.environ, PAYSSAM_VOID_ENABLED='0'):
            invoices._tick()
            self.assertIsNone(self.expiry_request())
            self.void.assert_not_called()
            self.assertEqual(self.state(), ('card_pending', 0, 'watching'))

    def test_single_and_combined_orders_keep_exact_invoice_and_total_at_expiry(self):
        # Dispose of the initial synthetic waiting order without provider I/O.
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id=?", (self.ident,))
        mixed = order_items.requested([
            {'duration': 25, 'quantity': 2}, {'duration': 50, 'quantity': 1}])
        self.read.return_value = None
        self.void.side_effect = lambda *args, authorize: authorize()
        for duration, quantity, items, expected, amount in [
                (25, 1, [], '25분 × 1회', 30000),
                (50, 1, [], '50분 × 1회', 50000),
                (25, 2, mixed, '25분 × 2회 + 50분 × 1회', 110000)]:
            self.now += 60
            self.ident = self.create(duration, quantity, single=True, items=items)
            self.now += 1
            invoices._tick()
            sent = self.send.call_args.args
            self.assertRegex(sent[2], '^영어 수강권 '+re.escape(expected)+r' \[BES-[A-F0-9]{12}\]$')
            self.assertEqual(sent[3], amount)
            self.now = self.expiration()
            invoices._tick()
            invoices._tick()
            self.assertEqual(self.void.call_args.args, sent)
            self.assertEqual(self.state(), ('card_cancelled', 0, 'stopped'))
            row = next(r for r in history.order_rows(self.c, 'owner') if r['id'] == self.ident)
            self.assertEqual(row['amount'], amount)
            self.assertEqual(row['status'], 'card_cancelled')
            self.assertEqual(sum(i['amount'] for i in row.get('items', [])), sum(i['amount'] for i in items))
        self.assertFalse(self.c.execute('SELECT 1 FROM accounting_payments').fetchone())

    def _cancel_for_message(self):
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id=?", (self.ident,))
        self.now += 60
        self.ident = self.create(25, 1, single=True)
        self.now += 1
        invoices._tick()
        self.assertEqual(self.send.call_args.args[-1], 30000)
        self.now = self.expiration()
        self.read.return_value = None
        self.void.side_effect = lambda *args, authorize: authorize()
        invoices._tick()
        invoices._tick()
        self.assertEqual(self.state(), ('card_cancelled', 0, 'stopped'))

    def test_cancellation_message_registered_once_with_kakao_sms_fallback(self):
        self._cancel_for_message()
        with patch.object(settings, 'SOLAPI_READY', True), patch.dict(os.environ,
                SOLAPI_KAKAO_PF_ID='synthetic-channel', SOLAPI_CANCEL_TEMPLATE_ID='synthetic-template'):
            for _ in range(3):
                cancel_notices.dispatch(settings.DB, self.clock.time, invoices._cancel_notice_destination, [])
        self.message.assert_called_once_with('01000001234', dict(
            pfId='synthetic-channel', templateId='synthetic-template', disableSms=False))
        self.assertEqual(self.c.execute('SELECT state FROM card_invoice_cancel_notices').fetchone()[0], 'accepted')
        self.assertEqual(len(cancel_notices.rows(self.c, 'owner', set())), 1)

    def test_unconfigured_kakao_uses_sms_and_uncertain_registration_never_retries(self):
        self._cancel_for_message()
        self.message.side_effect = TimeoutError()
        with patch.object(settings, 'SOLAPI_READY', True), patch.dict(os.environ,
                SOLAPI_KAKAO_PF_ID='', SOLAPI_CANCEL_TEMPLATE_ID=''):
            for _ in range(3):
                cancel_notices.dispatch(settings.DB, self.clock.time, invoices._cancel_notice_destination, [])
        self.message.assert_called_once_with('01000001234', None)
        self.assertEqual(self.c.execute('SELECT state FROM card_invoice_cancel_notices').fetchone()[0], 'review')
        self.assertEqual(len(cancel_notices.rows(self.c, 'owner', set())), 1)

    def test_stale_attempt_is_not_retried(self):
        self._cancel_for_message()
        self.c.execute("UPDATE card_invoice_cancel_notices SET state='sending',attempted=?", (self.now-61,))
        with patch.object(settings, 'SOLAPI_READY', True):
            cancel_notices.dispatch(settings.DB, self.clock.time, invoices._cancel_notice_destination, [])
        self.message.assert_not_called()
        self.assertEqual(self.c.execute('SELECT state FROM card_invoice_cancel_notices').fetchone()[0], 'review')

    def test_changed_recipient_is_not_sent(self):
        self._cancel_for_message()
        self.c.execute("UPDATE card_invoice_jobs SET recipient_phone='01000001235' WHERE order_id=?", (self.ident,))
        with patch.object(settings, 'SOLAPI_READY', True):
            cancel_notices.dispatch(settings.DB, self.clock.time, invoices._cancel_notice_destination, [])
        self.message.assert_not_called()
        self.assertEqual(self.c.execute('SELECT state FROM card_invoice_cancel_notices').fetchone()[0], 'review')

    def test_sms_payload_is_short_and_kakao_fallback_is_provider_owned(self):
        self.assertLessEqual(len(cancel_notices.MESSAGE.encode()), 90)
        sms = cancel_notices._payload('01000001234', None)['messages'][0]
        self.assertEqual(sms['type'], 'SMS')
        self.assertNotIn('kakaoOptions', sms)
        opts = {'pfId': 'test-channel', 'templateId': 'test-template', 'disableSms': False}
        kakao = cancel_notices._payload('01000001234', opts)['messages'][0]
        self.assertEqual(kakao['type'], 'ATA')
        self.assertEqual(kakao['kakaoOptions'], opts)
        self.assertEqual(kakao['text'], sms['text'])

    def test_recovery_and_unpaid_backoff(self):
        self.read.side_effect = [None, browser.DeliveryRetryable('offline'), self.paid]
        invoices._tick()
        self.assertEqual(self.state(), ('card_pending',0,'watching'))
        self.now+=29
        invoices._tick()
        self.read.assert_called_once()
        self.now+=1
        invoices._tick()
        self.assertIn('payment-retry',self.push.call_args.args[0][0])
        self.now+=10
        invoices._tick()
        self.assertEqual(self.state(), ('paid',4,'matched'))

    def test_crash_invalidates_lease_and_excludes_concurrent_worker(self):
        job, claim, _ = monitor._claim(settings.DB,self.now,invoices._sent_details,[])
        self.assertEqual(job['order_id'],self.ident)
        self.assertTrue(claim)
        invoices._tick()
        self.read.assert_not_called()
        self.now+=46
        invoices._tick()
        self.assertEqual(self.state(),('card_pending',0,'watching'))
        self.now+=10
        invoices._tick()
        self.assertEqual(self.state(),('paid',4,'matched'))

    def test_cancel_during_lookup_prevents_grant_and_second_browser(self):
        def cancel(*args):
            request_id=self.c.execute("""INSERT INTO pass_order_requests(order_id,kind,created)
                                   VALUES(?,'cancel',?)""",(self.ident,self.now)).lastrowid
            self.assertTrue(requests.invoice_voids.enqueue(self.c,self.ident,request_id))
            invoices._tick()
            self.void.assert_not_called()
            return self.paid
        self.read.side_effect=cancel
        invoices._tick()
        self.assertEqual(self.state(),('card_pending',0,'watching'))
        self.void.side_effect=browser.DeliveryBlocked('already paid')
        invoices._tick()
        self.void.assert_called_once()
        self.read.assert_called_once()
        self.assertFalse(self.c.execute('SELECT 1 FROM accounting_payments').fetchone())
        self.assertFalse(self.c.execute('SELECT 1 FROM manual_payment_receipts').fetchone())

    def test_observed_order_must_still_match_signed_snapshot(self):
        def changed(*args):
            self.c.execute("UPDATE card_invoice_jobs SET recipient_phone='01000005678'")
            return self.paid
        self.read.side_effect=changed
        invoices._tick()
        self.assertEqual(self.state(),('card_pending',0,'review'))
        self.assertIn('payment-review',self.push.call_args.args[0][0])
        self.assertEqual(history.admin_order_rows(self.c)[0]['invoice_payment_state'],'review')
        self.assertFalse(history.order_rows(self.c,'owner')[0]['watch_payment'])

    def test_disabled_and_non_production_do_not_read(self):
        with patch.dict(os.environ,PAYSSAM_PAYMENT_ENABLED='0'):
            invoices._tick()
        for env in (dict(STAGING=True),dict(REVIEW_MODE=True),dict(PUBLIC=False)):
            with patch.multiple(settings,**env):
                invoices._tick()
        self.read.assert_not_called()

    def test_failure_within_settlement_rolls_back_all_writes(self):
        with patch.object(monitor.paid_orders,'issue_paid_receipt',side_effect=ValueError('sensitive')):
            invoices._tick()
        self.assertEqual(self.state(), ('card_pending',0,'review'))
        for table in ('accounting_payments','manual_payment_receipts','content_notification_events'):
            self.assertFalse(self.c.execute('SELECT 1 FROM '+table).fetchone())
        self.assertNotIn('sensitive',str([r[0] for r in self.c.execute('SELECT detail FROM teacher_notice_events')]))

    def test_duplicate_approval_stops_another_order(self):
        self.c.execute("""INSERT INTO card_invoice_payments(order_id,state,deadline,proof)
                       VALUES('previous','matched',0,?)""",(self.paid['proof'],))
        invoices._tick()
        self.assertEqual(self.state(),('card_pending',0,'review'))
        self.assertFalse(self.c.execute('SELECT 1 FROM accounting_payments').fetchone())

    def test_untrusted_or_partial_child_response_cannot_grant(self):
        for event in (dict(event='authorize'),dict(event='result',status='sent'),
                      dict(event='result',status='paid',payment={'paid_at':1234567890}),
                      dict(event='result',status='paid',payment={**self.paid,'card':'secret'})):
            chan=Mock()
            chan.receive.return_value=event
            with self.assertRaises(browser.DeliveryBlocked):
                attempts._exchange(chan,{'operation':'payment'},None,None,5,5)
            chan.send.assert_called_once_with({'operation':'payment'})
        chan.receive.return_value=dict(event='result',status='paid',payment=self.paid)
        self.assertEqual(attempts._exchange(chan,{'operation':'payment'},None,None,5,5),self.paid)
