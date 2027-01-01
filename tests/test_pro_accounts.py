"""Pro accounts on a disposable database. No provider calls: python -m unittest discover -s tests -p test_pro_accounts.py."""
import base64
import os
import tempfile
import time
import unittest
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

DAY = 86400


def reader_book_pdf():
    """A small file with more than 100,000 characters of real embedded text."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    resources = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
    line = 'The morning sun filled the classroom and we opened our books together.'
    pages = ['\n'.join([line] * 50 + [f'End of page {i}.']) for i in range(1, 31)]
    for text in pages:
        page = writer.add_blank_page(width=600, height=800)
        page[NameObject('/Resources')] = resources
        stream = DecodedStreamObject()
        lines = text.replace('\n', ') Tj T* (')
        stream.set_data(f'BT /F1 10 Tf 14 TL 25 770 Td ({lines}) Tj ET'.encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue(), pages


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

    def test_code_removes_personal_limits_but_keeps_the_monthly_cost_limit(self):
        import studio_paid_services as paid
        s = self.studio
        code = self.code()['code']
        joined = self.post(self.member(), '/api/student/pro', dict(code=code.lower()))
        self.assertEqual((joined.status_code, joined.json['pro']), (200, True))
        s.tts_reserve('free', s.TTS_MONTHLY_TOTAL-1200)
        s.tts_reserve('free', 1000)
        self.assertEqual(self.member().get('/api/student/reader/usage').json['voice_remaining'], 200)
        # The owner's monthly Azure limit is shared by Pro and free members alike.
        for owner in ('free', 'other'):
            with self.assertRaisesRegex(ValueError, '이번 달'):
                s.tts_reserve(owner, 201)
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

    def grant_code(self, owner):
        result = self.post(self.member(owner), '/api/student/pro', dict(code=self.code()['code']))
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json['pro'])

    def test_existing_and_new_passes_do_not_grant_pro(self):
        # A pre-existing paid pass, a pending payment and a later renewal.
        self.add_pass(remaining=3)
        self.add_pass('other', status='card_pending')
        self.studio.init_schema(self.studio.settings.DB)
        self.assertFalse(self.pro())
        self.add_pass(expires=60*DAY)
        with self.studio.db() as c:
            c.execute("UPDATE pass_orders SET status='paid',remaining=4 WHERE student_id='other'")
        self.studio.init_schema(self.studio.settings.DB)
        for owner in ('free', 'other'):
            account = self.member(owner)
            self.assertFalse(self.pro(owner))
            self.assertFalse(account.get('/api/student/reader/usage').json['pro'])
            self.assertEqual(account.get('/api/reader/library').json['limit'], 50)
        with self.studio.db() as c:
            self.assertEqual(tuple(c.execute("SELECT COUNT(*),SUM(remaining) FROM pass_orders WHERE status='paid'").fetchone()), (3, 7))
        self.grant_code('other')
        self.assertTrue(self.pro('other'))
        self.assertFalse(self.pro())

    def test_no_lesson_pass_type_grants_pro(self):
        for values in (dict(), dict(amount=0), dict(expires=None, remaining=4), dict(expires=-1),
                       dict(quantity=1, amount=24000), dict(amount=1), dict(status='refunded'), dict(status='card_pending')):
            with self.studio.db() as c:
                c.execute('DELETE FROM pass_orders')
            self.add_pass(**values)
            self.assertFalse(self.pro(), values)

    def test_former_pass_pro_documents_get_the_full_free_period(self):
        from studio_documents import reader_library_store, reader_library_prune
        import studio_pro
        self.add_pass(remaining=4)
        self.add_pass('other')
        self.grant_code('other')
        stamp = time.time()
        with self.studio.db() as c:
            for owner in ('free', 'other', 'teacher'):
                reader_library_store(c, owner, 'a.txt', b'abc', [dict(page=1,text='abc')], stamp)
            # Simulate documents held without expiry before the change.
            c.execute('UPDATE reader_library SET expires=NULL, accessed=?', (stamp-120*DAY,))
            reader_library_prune(c, stamp)
            self.assertEqual(dict(c.execute('SELECT owner,expires FROM reader_library')),
                             {'free':stamp+90*DAY, 'other':None, 'teacher':None})
            self.assertEqual(set(studio_pro.pro_members(c)), {'other'})
            reader_library_prune(c, stamp+DAY)
            self.assertEqual(c.execute("SELECT expires FROM reader_library WHERE owner='free'").fetchone()[0],stamp+90*DAY)

    def test_reader_file_sizes_follow_the_current_account(self):
        from pypdf import PdfWriter

        # Pad the PDF before startxref so object offsets and the trailer remain valid.
        output = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=400)
        writer.write(output)
        pdf = output.getvalue()
        def payload(size):
            raw = pdf.replace(b'startxref', b' ' * (size - len(pdf)) + b'startxref')
            return dict(name='수업 자료.pdf', data=base64.b64encode(raw).decode(), save=True)

        mb = 1024 * 1024
        student, teacher = '/api/student/reader/document', '/api/admin/reader/document'
        library = '/api/reader/library'
        free, pro, admin = self.member(), self.member('other'), self.client(teacher=True)
        self.grant_code('other')
        self.assertEqual(self.post(free, teacher, {}).status_code, 403)
        for client, path, maximum in ((free, student, 3), (pro, student, 6), (admin, teacher, 6)):
            with self.subTest(path=path, maximum=maximum):
                limit = maximum * mb
                # Reject before extraction, daily usage or storage, even for an unsaved import.
                with patch('studio_reader_uploads.reserve_reader_document') as reserve:
                    rejected = self.post(client, path, dict(payload(limit + 1), save=False, pro=True))
                    self.assertEqual(rejected.status_code, 400)
                    self.assertIn(f'{maximum}MB', rejected.json['error'])
                    reserve.assert_not_called()
                data = payload(limit)
                saved = self.post(client, path, data)
                self.assertEqual(saved.status_code, 200, saved.json)
                ident = saved.json['id']
                shelf = client.get(library).json
                self.assertEqual(shelf['max_bytes'], shelf['limit'] * limit)
                self.assertEqual([x['size'] for x in shelf['items']], [limit])
                opened = self.post(client, library, dict(action='open', id=ident))
                self.assertTrue(opened.json['data'] == data['data'])
                if client is pro:
                    pro_id = ident

        # The same session loses the larger upload allowance but keeps its saved original.
        with self.studio.db() as c:
            c.execute("UPDATE pro_codes SET until=? WHERE owner='other'", (time.time()-1,))
            c.commit()
        rejected = self.post(pro, student, payload(6 * mb))
        self.assertEqual(rejected.status_code, 413)
        self.assertIn('3MB', rejected.json['error'])
        self.assertEqual(self.post(free, library, dict(action='open', id=pro_id)).status_code, 404)
        original = self.post(pro, library, dict(action='download', id=pro_id))
        self.assertEqual(len(base64.b64decode(original.json['data'])), 6 * mb)

    def test_reader_long_uploads_preserve_all_text_for_pro_and_teacher(self):
        from zipfile import ZipFile, ZIP_DEFLATED

        pdf, pages = reader_book_pdf()
        text = 'a' * 100000 + '끝'
        docx = BytesIO()
        with ZipFile(docx, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
        free, pro, admin = self.member(), self.member('other'), self.client(teacher=True)
        self.grant_code('other')
        student, teacher = '/api/student/reader/document', '/api/admin/reader/document'
        library = '/api/reader/library'
        for name, raw, expected in (('book.pdf', pdf, pages), ('book.docx', docx.getvalue(), [text]),
                                    ('book.txt', text.encode(), [text])):
            with self.subTest(name=name):
                self.assertLess(len(raw), 3 * 1024 * 1024)
                self.assertGreater(sum(map(len, expected)), 100000)
                payload = dict(name=name, data=base64.b64encode(raw).decode(), save=True)
                rejected = self.post(free, student, dict(payload, pro=True, teacher=True))
                self.assertEqual(rejected.status_code, 400)
                self.assertIn('10만', rejected.json['error'])
                for client, path in ((pro, student), (admin, teacher)):
                    with self.subTest(path=path):
                        saved = self.post(client, path, payload)
                        self.assertEqual(saved.status_code, 200, saved.json.get('error'))
                        self.assertEqual([p['text'] for p in saved.json['pages']], expected)
                        opened = self.post(client, library, dict(action='open', id=saved.json['id'], metadata_only=True))
                        self.assertEqual(opened.status_code, 200)
                        self.assertEqual([p['text'] for p in opened.json['pages']], expected)
        self.assertEqual(free.get(library).json['items'], [])

    def test_reader_batch_returns_only_location_and_keeps_all_pages(self):
        raw, pages = reader_book_pdf()
        payload = dict(name='Long.pdf', data=base64.b64encode(raw).decode(), save=True, save_only=True)
        url = '/api/student/reader/document'
        self.assertEqual(self.post(self.member(), url, payload).status_code, 400)
        self.grant_code('other')
        pro = self.member('other')
        saved = self.post(pro, url, payload)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json, dict(id=saved.json['id'], folder=''))
        self.assertTrue(saved.json['id'])
        self.assertEqual(self.post(pro, url, payload).json, saved.json)
        opened = self.post(pro, '/api/reader/library', dict(action='open', id=saved.json['id'], metadata_only=True))
        self.assertEqual([page['text'] for page in opened.json['pages']], pages)
        self.assertEqual(self.member().get('/api/reader/library').json['items'], [])

    def test_reader_long_pdf_page_and_scans_are_not_cut_off(self):
        from unittest.mock import MagicMock
        from studio_documents import pdf_page_text
        from studio_reader_uploads import update_reader_scan
        from studio_reader_library import reader_library_store
        import hashlib
        import json

        page = MagicMock()
        embedded = 'a' * 100001 + 'Last line.'
        source = page.get_textpage.return_value
        source.count_chars.return_value = len(embedded)
        source.get_text_range.side_effect = lambda start, count: embedded[start:start+count]
        self.assertEqual(pdf_page_text(page, False), (embedded, 'embedded'))

        self.grant_code('other')
        pdf = b'%PDF-scan'
        digest = hashlib.sha256(pdf).hexdigest()
        before = [dict(page=1, text='a'*100000), dict(page=2, text='', source='scan')]
        scan = [dict(page=2, text='End of book.', source='ocr')]
        with self.studio.db() as c:
            for owner in ('free', 'other', 'teacher'):
                ident = reader_library_store(c, owner, 'book.pdf', pdf, before, time.time())
                if owner == 'free':
                    with self.assertRaisesRegex(ValueError, '10만'):
                        update_reader_scan(c, owner, digest, 2, scan)
                else:
                    self.assertEqual(update_reader_scan(c, owner, digest, 2, scan), ident)
                stored = c.execute('SELECT pages FROM reader_library WHERE id=?', (ident,)).fetchone()
                self.assertEqual(json.loads(stored[0])[-1], before[-1] if owner=='free' else scan[0])

    def test_reader_free_boundary_and_pro_expiry_keep_the_saved_original(self):
        client = self.member()
        upload, library = '/api/student/reader/document', '/api/reader/library'

        def payload(size):
            return dict(name='book.txt', data=base64.b64encode(b'x' * size).decode(), save=True)

        self.assertEqual(self.post(client, upload, payload(100000)).status_code, 200)
        long_file = payload(100001)
        self.assertEqual(self.post(client, upload, dict(long_file, save=False)).status_code, 400)
        joined = self.post(client, '/api/student/pro', dict(code=self.code()['code']))
        self.assertTrue(joined.json['pro'])
        saved = self.post(client, upload, long_file)
        self.assertEqual(saved.status_code, 200)
        ident = saved.json['id']
        with self.studio.db() as c:
            c.execute("UPDATE pro_codes SET until=1 WHERE owner='free'")
            c.commit()
        # A matching digest must not grant Pro upload rights after expiry.
        rejected = self.post(client, upload, long_file)
        self.assertEqual(rejected.status_code, 400)
        self.assertIn('10만', rejected.json['error'])
        original = self.post(client, library, dict(action='open', id=ident))
        self.assertEqual(original.json['data'], long_file['data'])
        self.assertEqual(len(original.json['pages'][0]['text']), 100001)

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
            c.execute('UPDATE reader_library SET expires=?,accessed=? WHERE id=?', (stamp+3*DAY, stamp-87*DAY, old))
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

    def test_regular_free_use_keeps_documents_and_has_room_for_fifty(self):
        from studio_documents import reader_library_has_capacity, reader_library_prune, reader_library_store
        from studio_reader_library import reader_library_init
        pages, stamp = [dict(page=1, text='Hello', source='text')], time.time()
        with self.studio.db() as c:
            used, unused = (reader_library_store(c, 'free', name, name.encode(), pages, stamp-80*DAY) for name in ('used.txt', 'unused.txt'))
            c.commit()
        self.assertEqual(self.post(self.member(), '/api/reader/library', dict(action='open', id=used)).status_code, 200)
        with self.studio.db() as c:
            reader_library_prune(c, stamp+11*DAY)
            self.assertEqual([r[0] for r in c.execute("SELECT id FROM reader_library WHERE owner='free'")], [used])
            for i in range(49):
                reader_library_store(c, 'free', f'{i}.txt', str(i).encode(), pages, stamp)
            self.assertFalse(reader_library_has_capacity(c, 'free', 1))
            c.commit()
        self.assertEqual(self.member().get('/api/reader/library').json['limit'], 50)
        self.post(self.client(teacher=True), '/api/admin/student-pro', dict(student_id='free', pro=True))
        self.assertEqual(self.member().get('/api/reader/library').json['limit'], 100)
        with self.studio.db() as c:
            self.assertTrue(reader_library_has_capacity(c, 'free', 1))
            # The former default is raised once. A later choice of 30 stays.
            limit = lambda: c.execute('SELECT student_limit FROM reader_library_policy').fetchone()[0]
            c.execute('DROP TABLE reader_library_policy')
            c.execute('CREATE TABLE reader_library_policy(id INTEGER PRIMARY KEY CHECK(id=1),student_limit INTEGER NOT NULL,teacher_limit INTEGER NOT NULL)')
            c.execute('INSERT INTO reader_library_policy VALUES(1,30,200)')
            reader_library_init(c)
            self.assertEqual(limit(), 50)
            c.execute('UPDATE reader_library_policy SET student_limit=30')
            reader_library_init(c)
            self.assertEqual(limit(), 30)
            c.execute('UPDATE reader_library_policy SET student_limit=50')
            c.commit()

    def test_teacher_switches_a_member_on_and_off(self):
        teacher, path = self.client(teacher=True), '/api/admin/student-pro'
        on = self.post(teacher, path, dict(student_id='free', pro=True))
        self.assertEqual(on.json['pro'], dict(granted=True, until=None, lesson=False))
        self.post(teacher, path, dict(student_id='free', pro=True))
        self.assertTrue(self.pro())
        self.assertEqual(teacher.get('/api/admin/pro-codes').json['codes'], [])
        self.add_pass()
        roster = {r['id']: r['pro'] for r in teacher.get('/api/admin/student-roster').json['students']}
        self.assertEqual(roster, dict(free=dict(granted=True, until=None, lesson=False), other=None))
        off = self.post(teacher, path, dict(student_id='free', pro=False))
        self.assertIsNone(off.json['pro'])
        self.assertFalse(self.pro())
        self.assertEqual(self.post(self.member(), path, dict(student_id='free', pro=True)).status_code, 403)
        self.assertEqual(self.post(teacher, path, dict(student_id='missing', pro=True)).status_code, 404)
        self.assertEqual(self.post(teacher, path, dict(student_id='free', pro=1)).status_code, 400)

    def test_used_up_voice_tells_the_player_to_use_the_device(self):
        with self.studio.db() as c:
            c.execute("INSERT INTO tts_usage VALUES('free','2027-02-05',100000)")
            c.commit()
        with patch('studio_speech_service.SPEECH_READY', True), patch('studio_speech_service.tts_audio_timed') as provider:
            answer = self.post(self.member(), '/api/studio/tts', dict(text='Hello there.', voice='jenny', consent=True))
        self.assertEqual((answer.status_code, answer.json.get('reason')), (429, 'free_voice_used'), answer.json)
        provider.assert_not_called()

    def test_withdrawal_ends_the_code(self):
        self.post(self.member(), '/api/student/pro', dict(code=self.code()['code']))
        left = self.post(self.member(), '/api/student/withdraw', dict(password='Synthetic-pass-84!', confirm=True))
        self.assertEqual(left.status_code, 200, left.json)
        row = self.client(teacher=True).get('/api/admin/pro-codes').json['codes'][0]
        self.assertEqual((row['state'], row['member']), ('revoked', '탈퇴 회원'))


if __name__ == '__main__':
    unittest.main()
