"""An unsubscribed device is cleaned up quietly; a real delivery failure still alerts."""
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import studio_native_push as native
import studio_notification_dispatch as dispatch
import studio_push_delivery as push


class RejectedPush(Exception):
    def __init__(self, status):
        self.response = SimpleNamespace(status_code=status) if status else None


class ExpiredPushDeviceTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.execute('CREATE TABLE push_subscriptions(endpoint,student_id,p256dh,auth_key,created)')
        self.c.execute("INSERT INTO push_subscriptions VALUES('https://fcm.googleapis.com/fixture','owner','p','a',1)")
        dispatch.ensure_notification_log(self.c)

    def deliver(self, status):
        tally = dict(sent=0, failed_or_uncertain=0, claimed=0)
        with patch.object(push, 'push_ready', return_value=True), \
                patch.object(dispatch, 'native_push_ready', return_value=False), \
                patch.object(push, 'WebPushException', RejectedPush, create=True), \
                patch.object(push, 'requests', SimpleNamespace(Session=type('Session', (), {
                    '__enter__': lambda s: s, '__exit__': lambda s, *a: None})), create=True), \
                patch.object(push, 'webpush', side_effect=RejectedPush(status)):
            dispatch.deliver_channels(self.c, tally, 5, 100, 'event', 'owner', None, True, 't', 'b')
        state = self.c.execute('SELECT state FROM notification_log').fetchone()[0]
        devices = self.c.execute('SELECT COUNT(*) FROM push_subscriptions').fetchone()[0]
        return state, devices, tally['failed_or_uncertain']

    def test_unsubscribed_device_is_removed_without_a_failure(self):
        for status in (404, 410):
            with self.subTest(status=status):
                self.setUp()
                self.assertEqual(self.deliver(status), ('expired', 0, 0))

    def test_real_failure_is_counted_and_logs_only_its_code(self):
        for status in (403, 500, None):
            with self.subTest(status=status):
                self.setUp()
                with self.assertLogs('studio_push_delivery', 'WARNING') as logs:
                    self.assertEqual(self.deliver(status), ('failed_or_uncertain', 1, 1))
                self.assertIn(str(status or 'no response'), logs.output[0])
                self.assertNotIn('googleapis', logs.output[0])

    def test_unregistered_app_is_removed_without_a_failure(self):
        self.c.execute('CREATE TABLE native_push_devices(installation,owner,token,refreshed)')
        token = 'ExponentPushToken[fixture_token]'
        self.c.execute('INSERT INTO native_push_devices VALUES(?,?,?,?)', ('i', 'owner', token, 1))
        reply = Mock(status_code=200)
        reply.json.return_value = {'data': {'status': 'error', 'details': {'error': 'DeviceNotRegistered'}}}
        self.assertIsNone(native.send_native_push(self.c, dict(installation='i', token=token), ready=True,
                                                  transport=Mock(return_value=reply)))
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM native_push_devices').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
