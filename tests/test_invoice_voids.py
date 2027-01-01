"""Exercise request, delivery, cancellation, late payments and worker recovery offline."""
import os
import sys
import tempfile
import time
import types
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

from flask import Flask, session

import studio_order_items as order_items
import studio_card_invoices as invoices
import studio_invoice_queue as queue
import studio_invoice_voids as voids
import studio_invoice_cancel_notices as cancel_notices
import studio_order_requests as requests
import studio_payssam_attempt as attempt
import studio_payssam_browser as browser
import studio_request_context as context
import studio_settings as settings


class InvoiceVoids(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.multiple(settings, DB=folder + '/local.sqlite', PUBLIC=True, STAGING=False,
                                           REVIEW_MODE=False, REVIEW_ENABLED=False, SESSION_KEY='test-only',
                                           SOLAPI_READY=False))
        self.message = stack.enter_context(patch.object(cancel_notices, '_send', return_value=True))
        stack.enter_context(patch.dict(os.environ, PAYSSAM_PLAYWRIGHT_ENABLED='1'))
        os.environ.pop('PAYSSAM_VOID_ENABLED', None)
        stack.enter_context(patch.object(browser, 'configured', return_value=True))
        self.now = time.time()
        self.clock = lambda: self.now
        stack.enter_context(patch.object(invoices, 'time', types.SimpleNamespace(time=self.clock)))
        self.c = stack.enter_context(context.db())
        self.c.executescript("""
            CREATE TABLE students(id TEXT PRIMARY KEY, name, phone, verified);
            INSERT INTO students VALUES('owner','테스트','01000000000',1),('other','Other','01000000001',1);
            CREATE TABLE pass_orders(id TEXT PRIMARY KEY, display_number, status, student_id,
                payment_method, remaining, paymentKey, bank_reference, amount, duration, quantity, created);
            CREATE TABLE accounting_payments(order_id TEXT PRIMARY KEY, live);
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY, kind, owner, detail, created);
        """)
        queue.install(self.c)
        requests.install(self.c)
        order_items.install(self.c)
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY='fixture')
        requests.register_routes(app)
        dispatch = types.SimpleNamespace(attach_committed_teacher_notices=lambda response, keys: response)
        stack.enter_context(patch.dict(sys.modules, studio_notification_dispatch=dispatch))
        stack.enter_context(patch.object(context, 'student', lambda c: {'id': session['student_id']}))
        self.client = app.test_client()
        self.teacher = app.test_client()
        with self.teacher.session_transaction() as user:
            user['teacher'] = True
        self.push = stack.enter_context(patch.object(invoices, '_send_alerts'))
        self.sender = stack.enter_context(patch.object(attempt, 'send_isolated',
                                                       side_effect=lambda *args, **kw: kw['authorize']()))
        self.void = stack.enter_context(patch.object(attempt, 'void_isolated'))
        self.add_order('original')

    def add_order(self, ident):
        self.c.execute("""INSERT INTO pass_orders VALUES(?,?,'card_pending','owner','card',0,NULL,NULL,
                         190000,50,4,?)""", (ident, ident, self.now))
        owner = self.c.execute("SELECT * FROM students WHERE id='owner'").fetchone()
        with self.client.application.test_request_context('/'):
            invoices.prepare_alert(self.c, ident, owner, 50, 4, 190000, self.now, '01000001234')

    def request(self, kind='cancel', owner='owner', status=200):
        with self.client.session_transaction() as session_data:
            session_data['student_id'] = owner
        result = self.client.post('/api/student/order-request', json=dict(id='original', kind=kind))
        self.assertEqual(result.status_code, status, result.json)
        return result.json.get('request_id')

    def job(self):
        return self.c.execute('SELECT * FROM card_invoice_voids ORDER BY request_id DESC').fetchone()

    def state(self):
        return tuple(self.c.execute("""SELECT p.status,p.remaining,j.state,r.state FROM pass_orders p
            JOIN card_invoice_jobs j ON j.order_id=p.id JOIN pass_order_requests r ON r.order_id=p.id
            WHERE p.id='original' ORDER BY r.id DESC LIMIT 1""").fetchone())

    def decide(self, number, action='decline'):
        return self.teacher.post('/api/admin/order-request',
            json=dict(id='original', request_id=number, verified=True, action=action)).status_code

    def test_live_verified_void_and_duplicate_request_only_close_original(self):
        invoices._tick()
        self.request(owner='other', status=404)
        self.request(kind='refund', status=409)
        number = self.request()
        self.assertEqual(self.request(), number)
        self.add_order('replacement')
        self.now += 6
        def external(*args, authorize):
            self.assertEqual(args, self.sender.call_args.args)
            self.assertRegex(args[2], r' \[BES-[0-9A-F]{12}\]$')
            self.assertTrue(authorize())
            self.assertFalse(authorize())
            self.assertEqual(self.decide(number), 409)
            self.assertEqual(self.decide(number, 'cancel'), 409)
            invoices._tick()
            self.sender.assert_called_once()
            return True
        self.void.side_effect = external
        invoices._tick()
        self.assertEqual(self.state(), ('card_cancelled', 0, 'sent', 'completed'))
        self.assertEqual(self.job()['state'], 'completed')
        notice, = cancel_notices.rows(self.c, 'owner', set())
        self.assertNotIn('자동 취소', notice['detail'])
        self.assertEqual(cancel_notices.rows(self.c, 'other', set()), [])
        self.message.assert_not_called()
        self.assertEqual(self.push.call_args.args[0], ['system_error:invoice:cancelled:original'])
        self.request(status=409)
        invoices._tick()
        self.assertEqual(self.sender.call_count, 2)
        self.assertNotEqual(self.sender.call_args.args[2], self.void.call_args.args[2])
        self.void.assert_called_once()
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders WHERE id='replacement'").fetchone()[0],
                         'card_pending')
        self.assertFalse(self.c.execute('SELECT 1 FROM accounting_payments').fetchone())

    def test_request_during_send_waits_for_receipt(self):
        def send(*args, authorize, capacity):
            self.assertTrue(authorize())
            self.request()
            invoices._tick()
            self.void.assert_not_called()
            return True
        self.sender.side_effect = send
        self.void.side_effect = lambda *args, authorize: authorize()
        invoices._tick()
        invoices._tick()
        self.assertEqual(self.job()['state'], 'completed')

    def test_no_payment_or_refund_action_and_no_grant_if_settlement_arrives(self):
        invoices._tick()
        self.request()
        def external(*args, authorize):
            self.c.execute("INSERT INTO accounting_payments VALUES('original',1)")
            self.assertFalse(authorize())
            return True
        self.void.side_effect = external
        invoices._tick()
        self.assertEqual(self.state(), ('card_pending', 0, 'sent', 'pending'))
        self.assertEqual(self.job()['state'], 'review')

    def test_payment_after_grant_wins_over_void(self):
        invoices._tick()
        self.request()
        def external(*args, authorize):
            self.assertTrue(authorize())
            self.c.execute("UPDATE pass_orders SET status='paid',remaining=4,paymentKey='verified'")
            self.c.execute("INSERT INTO accounting_payments VALUES('original',1)")
            return True
        self.void.side_effect = external
        invoices._tick()
        self.assertEqual(self.job()['state'], 'uncertain')
        self.assertEqual(self.state()[:2], ('paid',4))
        self.request('refund')
        invoices._tick()
        self.assertEqual(self.state(), ('paid',4,'sent','pending'))
        self.void.assert_called_once()

    def test_review_legacy_and_opt_out_never_click(self):
        invoices._tick()
        saved = self.c.execute("SELECT invoice_code FROM card_invoice_jobs").fetchone()[0]
        for state, code, enabled in [('review',saved,'1'), ('sent',None,'1'), ('sent',saved,'0')]:
            self.c.execute("UPDATE card_invoice_jobs SET state=?,invoice_code=?", (state,code))
            with patch.dict(os.environ, PAYSSAM_VOID_ENABLED=enabled):
                number = self.request()
                invoices._tick()
            self.assertIsNone(self.job())
            self.assertEqual(self.decide(number), 200)
        self.void.assert_not_called()

    def test_changed_recipient_and_staging_never_open_browser(self):
        invoices._tick()
        self.request()
        with patch.object(settings, 'STAGING', True):
            invoices._tick()
        self.assertEqual(self.job()['state'], 'queued')
        self.c.execute("UPDATE card_invoice_jobs SET recipient_phone='01011111234'")
        invoices._tick()
        self.void.assert_not_called()
        self.assertEqual(self.job()['state'], 'review')

    def test_decline_revokes_stale_grant(self):
        invoices._tick()
        number = self.request()
        def external(*args, authorize):
            self.assertEqual(self.decide(number), 200)
            self.assertFalse(authorize())
            return False
        self.void.side_effect = external
        invoices._tick()
        self.assertEqual(self.state(), ('card_pending',0,'sent','declined'))
        self.assertEqual(self.job()['state'], 'stopped')

    def test_recover_expired_lease_before_but_never_after_grant(self):
        invoices._tick()
        number = self.request()
        claim, _, _ = voids._claim(settings.DB, self.now, invoices._void_details, [])
        self.now += 60
        invoices._tick()
        self.assertEqual(self.job()['state'], 'queued')
        self.now += 11
        def external(*args, authorize):
            self.assertNotEqual(claim, self.job()['claim'])
            self.assertTrue(authorize())
            self.now += 60
            invoices._tick()
            return True
        self.void.side_effect = external
        invoices._tick()
        self.assertEqual(self.job()['state'], 'uncertain')
        invoices._tick()
        self.void.assert_called_once()
        self.assertEqual(self.state(), ('card_pending',0,'sent','pending'))
        self.assertEqual(self.decide(number, 'cancel'), 200)
        self.assertEqual(self.state(), ('card_cancelled',0,'sent','completed'))

    def test_transient_pre_grant_retry_post_grant_loss_redaction(self):
        invoices._tick()
        self.request()
        def external(*args, authorize):
            if self.void.call_count > 1:
                self.assertTrue(authorize())
            raise browser.DeliveryRetryable('01000001234')
        self.void.side_effect = external
        for step in [0,9,1,1000]:
            self.now += step
            invoices._tick()
        self.assertEqual(self.job()['state'], 'uncertain')
        self.assertEqual(self.void.call_count, 2)
        self.assertNotIn('01000001234', str([r[0] for r in self.c.execute('SELECT detail FROM teacher_notice_events')]))

    def test_void_ipc_rejects_send_result(self):
        channel = Mock()
        channel.receive.side_effect = [{'event':'authorize'}, {'event':'result','status':'sent'}]
        with self.assertRaises(browser.DeliveryBlocked):
            attempt._exchange(channel, {'operation':'void'}, lambda: True, None, 10, 10)
