"""Administrator session revocation and sign-in limits: python -m unittest discover -s tests -p test_admin_sessions.py."""
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

JSON = {'X-Booking-Request': '1'}
PASSWORD = 'local-regression-only-password'
PRIVATE = '/api/admin/student-preview-options'


class AdminSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0',
            'STAGING_MODE': '0', 'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '',
            'TOSS_SECRET_KEY': '', 'ADMIN_KEY': PASSWORD,
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'}, clear=True)
        env.start()
        cls.addClassCleanup(env.stop)
        import app as studio
        cls.s = studio
        with studio.db() as c:
            for key in ('limit-a', 'limit-b'):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (key, key, key + '@example.invalid', '', studio.password_hash('Synthetic-pass-81!'),
                           time.time(), 1, studio.POLICY_VERSION))

    def setUp(self):
        self.enterContext(patch.object(self.s.settings, 'PUBLIC', True))
        self.enterContext(patch.object(self.s.settings, 'ADMIN', PASSWORD))
        self.s.settings.ATTEMPTS.clear()
        self.addCleanup(self.s.settings.ATTEMPTS.clear)

    def post(self, client, path, data=None, **headers):
        return client.post(path, json=data or {}, headers={**JSON, **headers}, base_url='https://studio.example')

    def status(self, client):
        return client.get(PRIVATE, base_url='https://studio.example').status_code

    def signed_in(self):
        client = self.s.app.test_client()
        self.assertEqual(self.post(client, '/api/admin/login', {'password': PASSWORD}).status_code, 200)
        self.assertEqual(self.status(client), 200)
        return client

    def copy_of(self, client):
        name = self.s.app.config['SESSION_COOKIE_NAME']
        stolen = self.s.app.test_client()
        stolen.set_cookie(name, client.get_cookie(name, domain='studio.example').value,
                          domain='studio.example', secure=True)
        return stolen

    def test_sign_out_ends_a_copied_cookie_but_not_another_device(self):
        client, other = self.signed_in(), self.signed_in()
        stolen = self.copy_of(client)
        self.assertEqual(self.status(stolen), 200)
        replay = self.copy_of(client)
        self.assertEqual(self.post(client, '/api/admin/logout').status_code, 200)
        self.assertEqual([self.status(x) for x in (client, stolen, replay, other)], [403, 403, 403, 200])

    def test_changing_the_password_ends_every_earlier_session(self):
        client = self.signed_in()
        with patch.object(self.s.settings, 'ADMIN', 'another-synthetic-password'):
            self.assertEqual(self.status(client), 403)

    def test_a_session_kept_busy_still_ends(self):
        client = self.signed_in()
        with self.s.db() as c:
            c.execute('UPDATE admin_sessions SET expires=?', (time.time() - 1,))
        self.assertEqual(self.status(client), 403)

    def test_a_public_cookie_without_a_recorded_sign_in_is_refused(self):
        client = self.s.app.test_client()
        with client.session_transaction(base_url='https://studio.example') as session:
            session['teacher'] = True
        self.assertEqual(self.status(client), 403)
        self.assertFalse(client.get('/api/student/me', base_url='https://studio.example').get_json()['teacher'])

    def test_unavailable_records_refuse_access_and_keep_the_sign_in(self):
        client = self.signed_in()
        with patch('studio_admin_session.context.db', side_effect=sqlite3.OperationalError('locked')):
            self.assertEqual(self.status(client), 503)
            self.assertEqual(self.post(client, '/api/admin/logout').status_code, 503)
        self.assertEqual(self.status(client), 200)

    def test_database_keeps_no_usable_ticket(self):
        client = self.signed_in()
        with client.session_transaction(base_url='https://studio.example') as session:
            ticket = session['teacher_ticket']
        with self.s.db() as c:
            saved = [row[0] for row in c.execute('SELECT digest FROM admin_sessions')]
        self.assertTrue(saved)
        self.assertNotIn(ticket, saved)

    def wrong(self, client, address, email=None):
        path, data = ('/api/student/login', {'email': email, 'password': 'wrong'}) if email else (
            '/api/admin/login', {'password': 'wrong'})
        return self.post(client, path, data, **({'CF-Connecting-IP': address} if address else {})).status_code

    def test_one_visitor_cannot_lock_out_everyone_behind_the_hosting_proxy(self):
        client = self.s.app.test_client()
        with patch.object(self.s.settings, 'BEHIND_RENDER', True):
            self.assertEqual([self.wrong(client, '203.0.113.7') for _ in range(13)], [401] * 12 + [429])
            self.assertEqual(self.wrong(client, '203.0.113.8'), 401)
            # Addresses inside one IPv6 /64 belong to one customer.
            self.assertEqual([self.wrong(client, f'2001:db8:1:2::{n:x}') for n in range(1, 14)], [401] * 12 + [429])
            self.assertEqual(self.wrong(client, '2001:db8:1:3::1'), 401)

    def test_client_headers_are_ignored_where_they_can_be_forged(self):
        client = self.s.app.test_client()
        self.assertEqual([self.wrong(client, f'203.0.113.{n}') for n in range(13)], [401] * 12 + [429])
        self.s.settings.ATTEMPTS.clear()
        with patch.object(self.s.settings, 'BEHIND_RENDER', True):
            self.assertEqual([self.wrong(client, f'not-an-address-{n}') for n in range(13)], [401] * 12 + [429])
            self.s.settings.ATTEMPTS.clear()
            forged = [self.post(client, '/api/admin/login', {'password': 'wrong'},
                                **{'X-Forwarded-For': f'203.0.113.{n}'}).status_code for n in range(13)]
            self.assertEqual(forged, [401] * 12 + [429])

    def test_one_account_is_limited_across_many_networks(self):
        client = self.s.app.test_client()
        with patch.object(self.s.settings, 'BEHIND_RENDER', True), \
                patch.object(self.s.settings, 'ACCOUNT_ATTEMPT_LIMIT', 3):
            tries = [self.wrong(client, f'203.0.113.{n}', 'limit-a@example.invalid') for n in range(4)]
            self.assertEqual(tries, [401, 401, 401, 429])
            self.assertEqual(self.wrong(client, '203.0.113.9', 'limit-b@example.invalid'), 401)
            self.assertEqual([self.wrong(client, f'198.51.100.{n}') for n in range(4)], [401, 401, 401, 429])


if __name__ == '__main__':
    unittest.main()
