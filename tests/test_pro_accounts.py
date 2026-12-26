"""Pro accounts on a disposable database. No provider calls: python -m unittest discover -s tests -p test_pro_accounts.py."""
import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

DAY = 86400


class ProAccounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.enterClassContext(patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name)/'pro.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'}, clear=True))
        import app
        cls.studio = app
        cls.enterClassContext(patch.object(app.settings, 'DB', os.environ['BOOKING_DB']))
        app.init_schema(app.settings.DB)
        app.init_workspace(app.settings.DB)
        app.install_teacher_notice_triggers(app.settings.DB)

    def setUp(self):
        from studio_reader_usage import ensure_speech_usage, reader_document_count
        self.studio.settings.ATTEMPTS.clear()
        with self.studio.db() as c:
            ensure_speech_usage(c)
            reader_document_count(c, 'free', '2027-02-10')
            for table in ('pro_codes', 'pro_voice_usage', 'tts_usage', 'reader_document_usage', 'reader_library', 'pass_orders', 'students'):
                c.execute(f'DELETE FROM {table}')
            for owner in ('free', 'other'):
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          (owner, owner.title(), owner+'@example.invalid', '', self.studio.password_hash('Synthetic-pass-84!'), time.time(), 1, self.studio.POLICY_VERSION))
            c.commit()
        self.enterContext(patch('studio_request_context.now', return_value=datetime(2027, 2, 10, 12, tzinfo=self.studio.KST)))

    def client(self, **data):
        client = self.studio.app.test_client()
        with client.session_transaction() as session:
            session.update(data)
        return client

    def member(self, owner='free'):
        return self.client(student_id=owner, student_version=0, review_scope=False)

    def post(self, client, path, data):
        return client.post(path, json=data, headers={'X-Booking-Request': '1'})

    def code(self, days=30):
        made = self.post(self.client(teacher=True), '/api/admin/pro-codes', dict(action='create', days=days))
        self.assertEqual(made.status_code, 200, made.json)
        return made.json['codes'][0]

    def add_pass(self, owner='free', *, amount=100000, quantity=4, status='paid', expires=30*DAY, remaining=0):
        with self.studio.db() as c:
            c.execute("""INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at)
                         VALUES(?,?,25,?,?,?,?,?,?)""", (os.urandom(8).hex(), owner, quantity, remaining, amount, status, time.time(),
                                                       None if expires is None else time.time()+expires))
            c.commit()

    def pro(self, owner='free'):
        return self.member(owner).get('/api/student/pro').json['pro']

    def test_free_allowance_is_used_once_and_never_resets(self):
        s = self.studio
        s.tts_reserve('free', 60000)
        s.tts_reserve('free', 39999)
        self.assertEqual(self.member().get('/api/student/pro').json['free_voice_remaining'], 1)
        s.tts_reserve('free', 1200)
        for day in (datetime(2027, 2, 10), datetime(2027, 6, 1)):
            with patch('studio_request_context.now', return_value=day.replace(tzinfo=s.KST)), self.assertRaisesRegex(ValueError, '무료 음성'):
                s.tts_reserve('free', 1)
        s.tts_reserve('other', 1)

    def test_code_gives_unlimited_voice_past_the_monthly_limit(self):
        import studio_paid_services as paid
        s = self.studio
        code = self.code()['code']
        joined = self.post(self.member(), '/api/student/pro', dict(code=code.lower()))
        self.assertEqual((joined.status_code, joined.json['pro']), (200, True))
        s.tts_reserve('free', s.TTS_MONTHLY_TOTAL+1)
        s.tts_reserve('free', 1200)
        # Pro use does not take the free members' share of the monthly limit.
        s.tts_reserve('other', 1200)
        usage = self.member().get('/api/student/reader/usage').json
        self.assertTrue(usage['pro'] and usage['introductory_unlimited'])
        self.assertIsNone(usage['document_remaining'])
        for _ in range(s.READER_DAILY_DOCUMENTS+2):
            self.assertTrue(s.reserve_reader_document('free'))
        with s.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE id LIKE 'system_error:pro-voice:free:%'").fetchone()[0], 1)
            paid.save_limit(c, 'azure_voice', 0, time.time())
            c.commit()
        try:
            with self.assertRaises(ValueError):
                s.tts_reserve('free', 1)
        finally:
            with s.db() as c:
                c.execute('DELETE FROM studio_service_limits')
                c.commit()
        # Voices made as Pro never use up the free allowance.
        with s.db() as c:
            c.execute('UPDATE pro_codes SET until=1')
            c.commit()
        self.assertEqual(self.member().get('/api/student/pro').json['free_voice_remaining'], 100000)

    def test_codes_work_once_and_can_be_stopped(self):
        teacher, row = self.client(teacher=True), self.code()
        self.assertRegex(row['code'], r'^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$')
        self.assertEqual(self.post(self.member(), '/api/student/pro', dict(code=row['code'])).status_code, 200)
        for bad in (row['code'], 'ABCD-EFGH-JKLM', '', None, 7, 'A'*41):
            self.assertEqual(self.post(self.member('other'), '/api/student/pro', dict(code=bad)).status_code, 400, bad)
        self.assertFalse(self.pro('other'))
        first = self.member().get('/api/student/pro').json['until']
        self.assertAlmostEqual(first, time.time()+30*DAY, delta=5)
        self.post(self.member(), '/api/student/pro', dict(code=self.code(90)['code']))
        self.assertAlmostEqual(self.member().get('/api/student/pro').json['until'], first+90*DAY, delta=5)
        rows = teacher.get('/api/admin/pro-codes').json['codes']
        for item in rows:
            self.assertEqual(item['state'], 'active')
            self.post(teacher, '/api/admin/pro-codes', dict(action='revoke', id=item['id']))
        self.assertFalse(self.pro())
        self.assertIsNone(self.post(self.member(), '/api/student/pro', dict(code=self.code(None)['code'])).json['until'])
        self.assertTrue(self.pro())

    def test_only_the_teacher_manages_codes(self):
        for client in (self.member(), self.studio.app.test_client()):
            self.assertEqual(client.get('/api/admin/pro-codes').status_code, 403)
            self.assertEqual(self.post(client, '/api/admin/pro-codes', dict(action='create', days=30)).status_code, 403)
        self.assertEqual(self.studio.app.test_client().get('/api/student/pro').status_code, 403)
        for bad in (dict(action='create'), dict(action='create', days=31), dict(action='create', days=30.0), dict(action='revoke', id='1'), {}):
            self.assertEqual(self.post(self.client(teacher=True), '/api/admin/pro-codes', bad).status_code, 400, bad)

    def test_lesson_passes_include_pro_while_active(self):
        for values, expected in ((dict(), True), (dict(amount=0), True), (dict(expires=None, remaining=4), True),
                                 (dict(expires=-1), False), (dict(quantity=1, amount=24000), False), (dict(amount=1), False),
                                 (dict(status='refunded'), False), (dict(status='card_pending'), False)):
            with self.studio.db() as c:
                c.execute('DELETE FROM pass_orders')
                c.commit()
            self.add_pass(**values)
            self.assertEqual(self.pro(), expected, values)

    def test_documents_do_not_expire_as_pro_and_free_documents_keep_90_days(self):
        from studio_documents import reader_library_expiring, reader_library_prune, reader_library_store
        pages, stamp = [dict(page=1, text='Hello', source='text')], time.time()
        def expiry(c, ident):
            row = c.execute('SELECT expires FROM reader_library WHERE id=?', (ident,)).fetchone()
            return row and row[0]
        with self.studio.db() as c:
            old = reader_library_store(c, 'free', 'old.txt', b'old', pages, stamp)
            self.assertAlmostEqual(expiry(c, old), stamp+90*DAY, delta=1)
            # A document saved under the earlier rule keeps its 180 days.
            c.execute('UPDATE reader_library SET expires=? WHERE id=?', (stamp+180*DAY, old))
            reader_library_prune(c, stamp+120*DAY)
            self.assertAlmostEqual(expiry(c, old), stamp+180*DAY, delta=1)
            c.execute('UPDATE reader_library SET expires=? WHERE id=?', (stamp+3*DAY, old))
            self.assertEqual(len(reader_library_expiring(c, 'free', stamp)), 1)
            c.commit()
        self.post(self.member(), '/api/student/pro', dict(code=self.code()['code']))
        library = self.member().get('/api/reader/library').json
        self.assertTrue(library['pro'])
        self.assertEqual(library['expiring'], [])
        self.assertIsNone(library['items'][0]['expires'])
        with self.studio.db() as c:
            new = reader_library_store(c, 'free', 'new.txt', b'new', pages, stamp)
            self.assertIsNone(expiry(c, new))
            teacher = reader_library_store(c, 'teacher', 'mine.txt', b'mine', pages, stamp)
            ended = stamp+31*DAY
            reader_library_prune(c, ended)
            for ident in (old, new):
                self.assertAlmostEqual(expiry(c, ident), ended+90*DAY, delta=1)
            reader_library_prune(c, ended+91*DAY)
            self.assertIsNone(c.execute('SELECT 1 FROM reader_library WHERE owner=?', ('free',)).fetchone())
            self.assertIsNone(expiry(c, teacher))

    def test_withdrawal_ends_the_code(self):
        self.post(self.member(), '/api/student/pro', dict(code=self.code()['code']))
        left = self.post(self.member(), '/api/student/withdraw', dict(password='Synthetic-pass-84!', confirm=True))
        self.assertEqual(left.status_code, 200, left.json)
        row = self.client(teacher=True).get('/api/admin/pro-codes').json['codes'][0]
        self.assertEqual((row['state'], row['member']), ('revoked', '탈퇴 회원'))


if __name__ == '__main__':
    unittest.main()
