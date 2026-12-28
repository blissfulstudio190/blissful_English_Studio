"""The Favbread app connection: a one-time code, one key per device, and nothing else opened by it."""
import hashlib
import time

from tests.test_launch_readiness import LaunchReadiness as Fixture


class AppDevices(Fixture):
    def setUp(self):
        super().setUp()
        import studio_settings as settings
        self.settings = settings
        settings.ATTEMPTS.clear()
        settings.FAVBREAD_APP_LINK = True
        self.addCleanup(setattr, settings, 'FAVBREAD_APP_LINK', False)
        with self.studio.db() as c:
            c.execute('DELETE FROM app_devices')
            c.execute('DELETE FROM app_link_codes')
            self.version = c.execute("SELECT session_version FROM students WHERE id='student_a'").fetchone()[0]
        self.a = self.member()

    def app(self, method, path, key='', **data):
        client = self.studio.app.test_client()
        headers = {'X-Booking-Request': '1', **({'Authorization': 'Bearer ' + key} if key else {})}
        return client.open(path, method=method, headers=headers, json=data if method == 'POST' else None)

    def code(self, client=None):
        response = self.post(client or self.a, '/api/student/app-code', {})
        self.assertEqual(response.status_code, 200, response.data)
        return response.json['code']

    def link(self, name='Pixel 9'):
        response = self.app('POST', '/api/app/v1/connect', code=self.code(), device=name)
        self.assertEqual(response.status_code, 200, response.data)
        return response.json

    def test_a_code_works_once_and_the_key_names_only_its_owner(self):
        first = self.code()
        second = self.code()
        self.assertRegex(second, r'^[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}$')
        connect = lambda code: self.app('POST', '/api/app/v1/connect', code=code, device=' Pixel\n 9 ')
        self.assertEqual(connect(first).status_code, 400)
        made = connect(second.lower().replace('-', ' '))
        self.assertEqual(made.status_code, 200, made.data)
        self.assertIn('no-store', made.headers['Cache-Control'])
        self.assertNotIn('Set-Cookie', made.headers)
        self.assertEqual(connect(second).status_code, 400)
        self.assertEqual(set(made.json['member']), {'name', 'avatar'})
        key = made.json['key']
        self.assertEqual(self.app('GET', '/api/app/v1/me', key).json['member'], made.json['member'])
        with self.studio.db() as c:
            private = c.execute("SELECT email,name,phone FROM students WHERE id='student_a'").fetchone()
            stored = [tuple(row) for row in c.execute('SELECT digest,name FROM app_devices')]
        for value in filter(None, private):
            self.assertNotIn(str(value).encode(), made.data)
        # The database keeps no key or code that could be used.
        self.assertEqual(stored[0][1], 'Pixel 9')
        self.assertNotIn(key, stored[0][0])
        for bad in ('', 'x' * 43, key[:-1], key + 'A'):
            self.assertEqual(self.app('GET', '/api/app/v1/me', bad).status_code, 401)
        for body in (dict(), dict(code=None), dict(code=['A']), dict(code='AAAA-AAAA')):
            self.assertEqual(self.app('POST', '/api/app/v1/connect', **body).status_code, 400)

    def test_one_press_binds_the_code_to_the_app_that_asked(self):
        secret = 's' * 43
        challenge = hashlib.sha256(secret.encode()).hexdigest()
        connect = lambda code, **extra: self.app('POST', '/api/app/v1/connect', code=code, **extra).status_code
        ask = lambda value: self.post(self.a, '/api/student/app-code', {'challenge': value})
        for bad in ('x', challenge.upper(), challenge + 'a', None, [challenge]):
            self.assertEqual(ask(bad).status_code, 400, bad)
        code = ask(challenge).json['code']
        # Someone who only sees the code on its way back cannot use it, and trying does not spend it.
        self.assertEqual([connect(code), connect(code, verifier='t' * 43), connect(code, verifier=['s'])], [400, 400, 400])
        self.assertEqual(connect(code, verifier=secret), 200)
        self.assertEqual(connect(code, verifier=secret), 400)
        # A typed code never passes as one the app asked for, so a link cannot sign a phone in to someone else's account.
        self.assertEqual(connect(self.code(), verifier=secret), 400)

    def test_an_app_key_never_opens_the_website_and_a_cookie_never_opens_the_app(self):
        key = self.link()['key']
        for path in ('/api/student/passes', '/api/student/history', '/api/student/diary', '/api/studio/garden', '/api/student/app-devices',
                     '/api/admin/students', '/api/student/social/accounts'):
            response = self.app('GET', path, key)
            self.assertIn(response.status_code, (401, 403, 404, 405), path)
        self.assertIsNone(self.app('GET', '/api/student/me', key).json['student'])
        for path in ('/api/book', '/api/passes/purchase', '/api/student/app-code', '/api/friends', '/api/student/withdraw'):
            self.assertGreaterEqual(self.app('POST', path, key, action='list').status_code, 400, path)
        self.assertEqual(self.a.get('/api/app/v1/me').status_code, 401)
        self.assertEqual(self.teacher().get('/api/app/v1/me').status_code, 401)
        for client in (self.teacher(), self.studio.app.test_client()):
            self.assertEqual(self.post(client, '/api/student/app-code', {}).status_code, 403)

    def test_a_connection_ends_when_its_owner_or_the_account_says_so(self):
        phone, tablet = self.link('Phone')['key'], self.link('Tablet')['key']
        ok = lambda key: self.app('GET', '/api/app/v1/me', key).status_code
        listed = {d['name']: d['id'] for d in self.a.get('/api/student/app-devices').json['devices']}
        self.assertEqual(set(listed), {'Phone', 'Tablet'})
        # Another member cannot see or end it.
        other = self.member('student_b')
        self.assertEqual(other.get('/api/student/app-devices').json['devices'], [])
        self.post(other, '/api/student/app-devices/remove', {'id': listed['Phone']})
        self.assertEqual(ok(phone), 200)
        self.post(self.a, '/api/student/app-devices/remove', {'id': listed['Phone']})
        self.assertEqual((ok(phone), ok(tablet)), (401, 200))
        self.assertEqual(self.app('POST', '/api/app/v1/disconnect', tablet).status_code, 200)
        self.assertEqual(ok(tablet), 401)
        # A new password raises the version. Old keys and unused codes stop with it.
        key, waiting = self.link()['key'], self.code()

        def version(value):
            with self.studio.db() as c:
                c.execute("UPDATE students SET session_version=? WHERE id='student_a'", (value,))
        self.addCleanup(version, self.version)
        version(self.version + 1)
        self.assertEqual(ok(key), 401)
        self.assertEqual(self.app('POST', '/api/app/v1/connect', code=waiting).status_code, 400)
        version(self.version)
        key = self.link()['key']
        with self.studio.db() as c:
            c.execute('UPDATE app_devices SET seen=?', (time.time() - 181 * 86400,))
        self.assertEqual(ok(key), 401)
        code = self.code()
        with self.studio.db() as c:
            c.execute('UPDATE app_link_codes SET expires=?', (time.time() - 1,))
        self.assertEqual(self.app('POST', '/api/app/v1/connect', code=code).status_code, 400)

    def test_five_devices_guessing_limits_deletion_and_the_switch(self):
        keys = []
        for n in range(6):
            self.settings.ATTEMPTS.clear()
            keys.append(self.link(f'Device {n}')['key'])
            with self.studio.db() as c:
                c.execute('UPDATE app_devices SET seen=seen-1')
        ok = lambda key: self.app('GET', '/api/app/v1/me', key).status_code
        self.assertEqual([ok(key) for key in keys], [401, 200, 200, 200, 200, 200])
        self.settings.ATTEMPTS.clear()
        tries = [self.app('POST', '/api/app/v1/connect', code='AAAAAAAA').status_code for _ in range(13)]
        self.assertEqual((tries[0], tries[-1]), (400, 429))
        self.settings.FAVBREAD_APP_LINK = False
        self.assertEqual(ok(keys[-1]), 404)
        self.assertEqual(self.a.get('/api/student/app-devices').status_code, 404)
        self.assertFalse(self.a.get('/api/config').json['favbreadApp'])
        self.settings.FAVBREAD_APP_LINK = True
        with self.studio.db() as c:
            c.execute("INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES('leaver','L','leaver@example.invalid','','x',1,1)")
            c.execute("INSERT INTO app_devices VALUES('gone','gone','leaver',0,'Phone',1,1)")
            c.execute("DELETE FROM students WHERE id='leaver'")
            self.assertIsNone(c.execute("SELECT 1 FROM app_devices WHERE student_id='leaver'").fetchone())


# Only the shared fixture is reused here; its own tests run in their file.
for name in [n for n in dir(Fixture) if n.startswith('test_')]:
    setattr(AppDevices, name, None)
del Fixture
