"""No production data or external calls. Exercise the real SQLite claim and Flask handler."""
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from flask import Flask

import studio_card_invoices as invoices
import studio_notification_dispatch as dispatch
from studio_notification_state import TEACHER_PUSH_OWNER


class GalaxyAlertTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        database = directory + '/test.sqlite'
        stack.enter_context(patch.multiple(invoices.settings, DB=database, PUBLIC=True,
                                           STAGING=False, REVIEW_MODE=False, REVIEW_ENABLED=False))
        self.token = 't' * 40
        stack.enter_context(patch.object(invoices, '_device', return_value=('/unused', self.token)))
        stack.enter_context(patch.object(invoices, '_queue_enabled', return_value=True))
        stack.enter_context(patch.object(dispatch.push_delivery, 'notification_ready', return_value=True))
        stack.enter_context(patch.object(dispatch.push_delivery, 'push_ready', return_value=True))
        stack.enter_context(patch.object(dispatch, 'native_push_ready', return_value=False))
        self.push = stack.enter_context(patch.object(dispatch.push_delivery, 'send_push', return_value=True))
        self.c = stack.enter_context(invoices.context.db(database))
        self.c.executescript("""
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind,owner,detail,created);
            CREATE TABLE teacher_notice_preferences(kind,email,push,web);
            INSERT INTO teacher_notice_preferences VALUES('system_error',0,1,1);
            CREATE TABLE push_subscriptions(student_id,endpoint);
            INSERT INTO push_subscriptions VALUES('student','not-a-recipient');
        """)
        self.c.execute('INSERT INTO push_subscriptions VALUES(?,?)', (TEACHER_PUSH_OWNER, 'device'))
        app = Flask(__name__)
        app.testing = True
        app.post('/api/macrodroid/invoice/<event>')(invoices.device_event)
        self.client = app.test_client()

    def send(self, **headers):
        return self.client.post('/api/macrodroid/invoice/screen-off', json={},
                                headers={'Authorization': 'Bearer ' + self.token,
                                         'X-Booking-Request': '1', **headers}).status_code

    def test_retired_screen_event_never_creates_or_sends_a_notice(self):
        for headers in ({}, {'Authorization': 'Bearer wrong'}, {'X-Order-Id': '123'}):
            self.assertEqual(self.send(**headers), 404)
        with patch.object(invoices.payssam_browser, 'requested', return_value=True):
            self.assertEqual(self.send(), 404)
        self.assertFalse(self.c.execute('SELECT 1 FROM teacher_notice_events').fetchone())
        self.push.assert_not_called()

    def test_old_screen_event_is_not_pushed_but_real_invoice_failure_is(self):
        stamp = 100.0
        old = 'system_error:galaxy-off:100000'
        current = 'system_error:invoice:failed:job'
        self.c.executemany('INSERT INTO teacher_notice_events VALUES(?,?,?,?,?)',
            [(old, 'system_error', '__system__', 'old phone alert', stamp),
             (current, 'system_error', '', 'invoice failure', stamp)])
        dispatch.push_committed_teacher_notices((old,), stamp)
        self.push.assert_not_called()
        tally = dict(claimed=0, sent=0, failed_or_uncertain=0)
        dispatch.dispatch_teacher_events(self.c, tally, stamp, None)
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[1]['student_id'], TEACHER_PUSH_OWNER)
        self.assertIn('청구서', self.push.call_args.args[2])
        dispatch.push_committed_teacher_notices((old, current), stamp)
        self.push.assert_called_once()
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM teacher_notice_events').fetchone()[0], 2)

    def test_playwright_mode_never_contacts_phone_even_if_unconfigured(self):
        with self.client.application.test_request_context('/api/passes/purchase'), \
                patch.object(invoices.payssam_browser, 'requested', return_value=True), \
                patch.object(invoices.payssam_browser, 'configured', return_value=False), \
                patch.object(invoices, '_notify') as webhook:
            self.assertFalse(invoices.automatic())
            self.assertIsNone(invoices._configuration())
            self.assertEqual(self.send(), 404)
            self.prepare_job()
            with patch.object(invoices, '_send_alerts') as admin_alert:
                callback = invoices.prepare_alert(self.c, 'job', {}, 50, 4, 190000, 100, '01000000000')
                callback()
                admin_alert.assert_called_once_with(['system_error:invoice:configuration:job'])
            with patch.object(invoices.queue, 'dispatch', side_effect=lambda db, now, eligible, notify, **kw: notify('reference')) as route, \
                    patch.object(invoices, '_browser_deliver', return_value=False) as browser:
                invoices._tick()
                self.assertEqual(route.call_args.kwargs['provider'], 'playwright')
                browser.assert_called_once()
            webhook.assert_not_called()

    def prepare_job(self):
        self.c.execute('CREATE TABLE pass_orders(id TEXT PRIMARY KEY, display_number TEXT,status TEXT)')
        self.c.execute("INSERT INTO pass_orders VALUES('job','private-number','card_pending')")
        invoices.queue.install(self.c)
        invoices.queue.enqueue(self.c, 'job', 'binding', 100, 'phone')

    def tick(self, stamp, accepted=True, status='valid'):
        with patch.object(invoices.time, 'time', return_value=stamp), \
                patch.object(invoices, '_eligible', return_value=status), \
                patch.object(invoices, '_notify', return_value=accepted):
            invoices._tick()
        return self.c.execute('SELECT * FROM card_invoice_jobs').fetchone()

    def test_webhook_failure_push_before_retry_and_clear_on_success(self):
        self.prepare_job()
        first = self.tick(100, False)
        self.push.assert_called_once()
        self.assertIn('재시도', self.push.call_args.args[2])
        self.assertNotIn('private-number', str(self.push.call_args))
        self.assertEqual(first['state'], 'offered')
        second = self.tick(130, False)
        self.assertEqual(second['attempts'], 2)
        self.push.assert_called_once()
        ref = second['delivery']
        valid = lambda *_: 'valid'
        token = invoices.queue.transition(self.c, 'claim', ref, '', 131, valid)
        self.assertTrue(invoices.queue.transition(self.c, 'authorize', ref, token, 132, valid))
        self.assertTrue(invoices.queue.transition(self.c, 'sent', ref, token, 133, valid))
        self.assertFalse(self.c.execute('SELECT 1 FROM teacher_notice_events').fetchone())
        self.assertEqual(self.tick(300)['state'], 'sent')

    def test_missing_ack_once_then_terminal_failure(self):
        self.prepare_job()
        self.tick(100)
        self.tick(129)
        self.push.assert_not_called()
        self.tick(130)
        self.push.assert_called_once()
        self.tick(190)
        self.push.assert_called_once()
        self.assertEqual(self.tick(1900, status='failed')['state'], 'failed')
        self.assertEqual(self.push.call_count, 2)
        self.assertEqual([r[0] for r in self.c.execute('SELECT id FROM teacher_notice_events')],
                         ['system_error:invoice:failed:job'])

    def test_form_timeout_and_cancellation(self):
        self.prepare_job()
        ref = self.tick(100)['delivery']
        invoices.queue.transition(self.c, 'claim', ref, '', 101, lambda *_: 'valid')
        self.tick(190)
        self.push.assert_not_called()
        self.tick(191)
        self.push.assert_called_once()
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='job'")
        # Cancellation replaces the stale retry with a durable, separate alert.
        self.assertEqual([row[0] for row in self.c.execute('SELECT id FROM teacher_notice_events')],
                         ['system_error:invoice:cancelled:job'])

    def test_uncertain_result_no_resend(self):
        self.prepare_job()
        ref = self.tick(100)['delivery']
        valid = lambda *_: 'valid'
        token = invoices.queue.transition(self.c, 'claim', ref, '', 101, valid)
        invoices.queue.transition(self.c, 'authorize', ref, token, 102, valid)
        self.assertEqual(self.tick(192)['state'], 'review')
        self.push.assert_called_once()
        self.assertEqual(self.tick(300)['attempts'], 1)
        self.assertTrue(invoices.queue.transition(self.c, 'sent', ref, token, 301, valid))
        self.assertFalse(self.c.execute('SELECT 1 FROM teacher_notice_events').fetchone())
