"""The separate teacher address: python -m unittest discover -s tests -p test_teacher_address.py."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MAIN, TEACHER = 'https://studio.example', 'https://teacher.studio.example'
JSON = {'X-Booking-Request': '1'}


class TeacherAddress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0',
            'STAGING_MODE': '0', 'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '',
            'TOSS_SECRET_KEY': '', 'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'}, clear=True)
        env.start()
        cls.addClassCleanup(env.stop)
        import app as studio
        cls.s = studio
        with studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('tab-student', 'Tab', 'tab@example.invalid', '', studio.password_hash('Synthetic-pass-81!'),
                       time.time(), 1, studio.POLICY_VERSION))

    def setUp(self):
        for name, value in (('BASE_URL', MAIN), ('TEACHER_URL', TEACHER)):
            change = patch.object(self.s.settings, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.s.settings.ATTEMPTS.clear()
        self.browser = self.s.app.test_client()

    def post(self, path, data, base):
        return self.browser.post(path, json=data, headers=JSON, base_url=base)

    def me(self, base):
        return self.browser.get('/api/student/me', base_url=base).get_json()

    def sign_in_both(self, remember=True):
        r = self.post('/api/student/login', dict(email='tab@example.invalid', password='Synthetic-pass-81!',
                                                 remember_login=remember), MAIN)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.post('/api/admin/login', dict(password=self.s.settings.ADMIN), TEACHER)
        self.assertEqual((r.status_code, r.get_json()['switched_student']), (200, False))

    def test_one_browser_keeps_both_logins_and_signs_out_separately(self):
        for remember in (True, False):
            with self.subTest(remember=remember):
                self.sign_in_both(remember)
                for _ in range(2):
                    self.assertEqual(self.me(MAIN)['student']['id'], 'tab-student')
                    self.assertFalse(self.me(MAIN)['teacher'])
                    self.assertTrue(self.me(TEACHER)['teacher'])
                    self.assertIsNone(self.me(TEACHER)['student'])
                self.assertEqual(self.browser.get('/api/admin/student-preview-options', base_url=TEACHER).status_code, 200)
                self.assertEqual(self.browser.get('/api/admin/student-preview-options', base_url=MAIN).status_code, 403)
                self.post('/api/admin/logout', {}, TEACHER)
                self.assertFalse(self.me(TEACHER)['teacher'])
                self.assertEqual(self.me(MAIN)['student']['id'], 'tab-student')
                self.sign_in_both(remember)
                self.post('/api/student/logout', {}, MAIN)
                self.assertIsNone(self.me(MAIN)['student'])
                self.assertTrue(self.me(TEACHER)['teacher'])

    def test_no_other_login_can_start_at_the_teacher_address(self):
        self.sign_in_both()
        paths = {rule.rule.replace('<provider>', 'google') for rule in self.s.app.url_map.iter_rules()
                 if 'POST' in rule.methods and rule.rule.startswith(('/api/student/log', '/api/student/reg', '/api/student/signup',
                     '/api/student/request-link', '/api/student/consume', '/api/student/social/', '/api/guest-trial/', '/api/instructor/login'))}
        paths.discard('/api/student/logout')
        self.assertGreater(len(paths), 10)
        for path in sorted(paths):
            with self.subTest(path=path):
                r = self.post(path, dict(email='tab@example.invalid', password='Synthetic-pass-81!'), TEACHER)
                self.assertEqual(r.status_code, 403)
                self.assertIn(MAIN, r.get_json()['error'])
        self.assertEqual(self.browser.get('/api/student/social/google/callback', base_url=TEACHER).status_code, 403)
        self.assertTrue(self.me(TEACHER)['teacher'])

    def test_visitors_reach_the_login_or_the_usual_address(self):
        import studio_search_pages as search
        import studio_teacher_address as address
        self.assertLessEqual(search.SEO_ENDPOINTS - {'seo_robots'}, address.VISITOR_ENDPOINTS)
        self.assertLessEqual(address.VISITOR_ENDPOINTS, set(self.s.app.view_functions))

        def go(path):
            r = self.browser.get(path, base_url=TEACHER)
            return r.status_code, r.headers.get('Location')
        for path in ('/', '/home-screen', '/?shortcut=1'):
            self.assertEqual(go(path), (302, '/admin-login'))
        for path in ('/admin-login', '/?page=admin&messages=1'):
            self.assertEqual(go(path), (200, None))
        for path in ('/?page=home', '/?page=login&next=a%26b', '/public/about', '/public/beatitudes/%ED%95%9C?utm_source=x',
                     '/explore', '/instructor', '/policy/privacy', '/sitemap.xml'):
            self.assertEqual(go(path), (302, MAIN + path))
        for path in ('/healthz', '/robots.txt', '/service-worker.js'):
            self.assertEqual(go(path)[0], 200)
        self.sign_in_both()
        for path in ('/', '/?page=home', '/public/about'):
            self.assertEqual(go(path), (200, None))

    def test_teacher_address_stays_out_of_search_and_shares_usual_links(self):
        for path in ('/admin-login', '/robots.txt', '/favicon.ico'):
            self.assertEqual(self.browser.get(path, base_url=TEACHER).headers['X-Robots-Tag'], 'noindex, nofollow')
        self.assertNotIn('X-Robots-Tag', self.browser.get('/', base_url=MAIN).headers)
        self.assertEqual(self.browser.get('/api/config', base_url=TEACHER).get_json()['shareOrigin'], MAIN)
        self.assertEqual(self.browser.get('/api/config', base_url=MAIN).get_json()['shareOrigin'], '')

    def test_usual_and_unknown_addresses_are_unchanged(self):
        self.assertEqual(self.post('/api/admin/login', dict(password=self.s.settings.ADMIN), MAIN).status_code, 200)
        self.assertTrue(self.me(MAIN)['teacher'])
        self.browser = self.s.app.test_client()
        for base in (MAIN, TEACHER + '.evil.test'):
            self.assertEqual(self.browser.get('/', base_url=base).status_code, 200)
        with patch.object(self.s.settings, 'TEACHER_URL', ''):
            self.assertEqual(self.browser.get('/', base_url=TEACHER).status_code, 200)

    def test_teacher_mail_opens_where_the_teacher_signs_in(self):
        import studio_notification_dispatch as dispatch
        from collections import Counter
        sent = []

        def send(teacher_path, key):
            with self.s.db() as c, patch.object(self.s.settings, 'MAIL_FROM', 'a@example.invalid'), \
                    patch.object(dispatch.account_mail, 'deliver_email', lambda m: sent.append(m.get_content()) or True):
                c.execute('CREATE TABLE IF NOT EXISTS notification_log(event_key TEXT PRIMARY KEY,claimed REAL NOT NULL,state TEXT NOT NULL)')
                dispatch.deliver_channels(c, Counter(), 5, time.time(), key, 'tab-student', 'a@example.invalid',
                                          False, 'T', 'C', teacher_path=teacher_path)
            return sent[-1]
        self.assertIn(TEACHER + '/?page=admin', send('/?page=admin', 'teacher-mail'))
        self.assertNotIn(TEACHER, send('', 'student-mail'))
        with patch.object(self.s.settings, 'TEACHER_URL', ''):
            self.assertIn(MAIN + '/?page=admin', send('/?page=admin', 'teacher-mail-off'))

    def test_a_mistyped_address_stops_the_deploy(self):
        env = dict(PATH=os.environ.get('PATH', os.defpath), PUBLIC_DEPLOYMENT='1', BOOKING_DB=str(Path(self.temp.name) / 'live.sqlite3'),
                   ADMIN_KEY='synthetic-admin-key-long-enough', SESSION_SECRET='s' * 40, PUBLIC_BASE_URL=MAIN,
                   TOSS_CLIENT_KEY='test_ck_x', TOSS_SECRET_KEY='test_sk_x', MAIL_FROM='a@example.invalid', BREVO_API_KEY='x',
                   POLICY_VERSION='2026', POLICIES_APPROVED='1', STUDIO_CONTACT='a@example.invalid', POLICY_DIR=self.temp.name)
        for name in ('privacy', 'terms', 'refund'):
            (Path(self.temp.name) / (name + '.txt')).write_text('Synthetic policy', encoding='utf-8')
        for value, ok in ((TEACHER, True), (TEACHER + '/', True), ('', True), (MAIN, False),
                          ('http://teacher.studio.example', False), ('teacher.studio.example', False), (TEACHER + '/x', False)):
            with self.subTest(value=value):
                r = subprocess.run([sys.executable, '-c', 'import studio_settings as s;print(s.TEACHER_URL)'], cwd=ROOT,
                                   env=dict(env, PUBLIC_TEACHER_URL=value), capture_output=True, text=True)
                self.assertEqual(r.returncode == 0, ok, r.stderr)
                if ok:
                    self.assertEqual(r.stdout.strip(), value.rstrip('/'))
                else:
                    self.assertIn('PUBLIC_TEACHER_URL', r.stderr)


if __name__ == '__main__':
    unittest.main()
