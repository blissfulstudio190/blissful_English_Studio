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
