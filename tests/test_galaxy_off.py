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

    def test_auth_and_order_isolation(self):
        self.assertEqual(self.send(Authorization='Bearer wrong'), 401)
        self.assertEqual(self.send(**{'X-Order-Id': '123'}), 400)
        with patch.object(invoices.settings, 'STAGING', True):
            self.assertEqual(self.send(), 404)
        self.assertFalse(self.c.execute('SELECT 1 FROM teacher_notice_events').fetchone())
        self.push.assert_not_called()

    def test_immediate_manager_only_and_no_replay(self):
        self.assertEqual(self.send(), 204)
        self.assertEqual(self.send(), 204)
        rows = self.c.execute('SELECT * FROM teacher_notice_events').fetchall()
        self.assertEqual(len(rows), 1)
        stamp = rows[0]['created']
        dispatch.dispatch_teacher_events(self.c, {'claimed': 0}, stamp + 1, None)
        self.push.assert_called_once()
        self.assertEqual(self.push.call_args.args[1]['student_id'], TEACHER_PUSH_OWNER)
        self.assertIn('화면 꺼짐', self.push.call_args.args[2])
        dispatch.record_screen_off(stamp + 31)
        self.assertEqual(self.push.call_count, 2)

    def test_push_opt_out_preserves_inbox(self):
        self.c.execute('UPDATE teacher_notice_preferences SET push=0')
        self.assertEqual(self.send(), 204)
        self.assertEqual(self.c.execute('SELECT kind FROM teacher_notice_events').fetchone()[0], 'system_error')
        self.push.assert_not_called()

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
        self.assertFalse(self.c.execute('SELECT 1 FROM teacher_notice_events').fetchone())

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
