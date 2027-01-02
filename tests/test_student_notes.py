"""Private notes: ownership, revisions, sanitizing, files, sharing, import and AI gating."""
import base64
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager, suppress
from datetime import datetime
from secrets import token_hex
from unittest.mock import patch

from flask import Flask, request

from studio_diary import register_diary
from studio_learning_insights import search_learning
from studio_notes import clean_note

A, B = 'a' * 32, 'b' * 32


class StudentNotes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        @contextmanager
        def db():
            c = sqlite3.connect(temp.name + '/t.sqlite', isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()
        self.db = db
        with db() as c:
            c.executescript("""CREATE TABLE students(id TEXT PRIMARY KEY,english_first_name TEXT,english_last_name TEXT,english_middle_initial TEXT,name TEXT,nickname TEXT,nickname_key TEXT);
                INSERT INTO students(id) VALUES('alice'),('bob');
                CREATE TABLE bookings(id TEXT,student_id TEXT,date TEXT);
                CREATE TABLE studio_items(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,payload TEXT,created REAL);
                CREATE TABLE reader_library(id TEXT,owner TEXT,name TEXT,filename TEXT,pages TEXT,folder TEXT,tags TEXT,expires REAL,accessed REAL);""")
        app = Flask(__name__)
        register_diary(app, db, lambda: request.headers.get('X-Test-Member'), lambda: datetime(2026, 12, 25, 9),
                       teacher_allowed=lambda: request.headers.get('X-Test-Teacher') == '1')
        self.client = app.test_client()

    def get(self, query='', owner='alice'):
        return self.client.get('/api/student/notes' + query, headers={'X-Test-Member': owner} if owner else {})

    def post(self, owner='alice', path='', **data):
        return self.client.post('/api/student/notes' + path, json=data, headers={'X-Test-Member': owner} if owner else {})

    def teacher(self, query):
        return self.client.get('/api/admin/student-notes' + query, headers={'X-Test-Teacher': '1'})

    def save(self, owner='alice', id=A, revision=0, **data):
        return self.post(owner, action='save', id=id, revision=revision, **{'text': 'It depends', 'rich': 'It depends', **data})

    def test_untitled_note_saves_once_and_rejects_stale_edits(self):
        first = self.save()
        self.assertEqual((first.status_code, first.json['item']['title'], first.json['item']['revision']), (200, '', 1))
        # A retried first save is the same note, not a duplicate.
        self.assertEqual(self.save().json['item']['revision'], 1)
        self.assertEqual(self.save(revision=1, text='New', rich='New').json['item']['revision'], 2)
        self.assertEqual(self.save(revision=1, text='Stale', rich='Stale').status_code, 409)
        self.assertEqual(self.get('?id=' + A).json['item']['text'], 'New')
        self.assertEqual(len(self.get().json['items']), 1)
        self.assertEqual(self.save(id=B, text=' ', rich='').status_code, 400)

    def test_every_action_is_owner_scoped(self):
        self.save()
        self.post(action='file_add', id=A, name='a.txt', data=base64.b64encode(b'hi').decode())
        file = self.get('?id=' + A).json['item']['files'][0]['id']
        self.assertEqual(self.get(owner=None).status_code, 403)
        self.assertEqual(self.get('?id=' + A, 'bob').status_code, 404)
        self.assertEqual(self.get('/file?id=' + file, 'bob').status_code, 404)
        self.assertEqual(self.save('bob', revision=1).status_code, 404)
        self.assertEqual(self.post('bob', action='organize', id=A, favorite=True).status_code, 404)
        self.assertEqual(self.post('bob', action='file_add', id=A, name='a.txt', data='aGk=').status_code, 404)
        self.post('bob', action='delete', id=A)
        self.post('bob', action='file_delete', id=A, file=file)
        self.assertEqual(self.get('/file?id=' + file).data, b'hi')
        mine = self.get().json['folders'][1]['id']
        self.get(owner='bob')
        self.assertEqual(self.save('bob', id=B, folder=mine).status_code, 404)
        self.assertEqual(self.post('bob', action='folder_delete', folder=mine).status_code, 404)

    def test_starter_folders_and_their_marker_are_saved_together(self):
        """Opening the notebook twice at once must never show it without its folders, and a failure must not lose them."""
        seen = []

        def other_visit(size):
            with self.db() as c:
                seen.append(c.execute('SELECT COUNT(*) FROM student_note_setup').fetchone()[0])
            return token_hex(size)
        with patch('studio_notes.secrets.token_hex', side_effect=other_visit):
            self.assertEqual(len(self.get().json['folders']), 3)
        self.assertEqual(seen, [0, 0])
        with patch('studio_notes.secrets.token_hex', side_effect=sqlite3.OperationalError('disk I/O error')):
            with suppress(sqlite3.OperationalError):
                self.get(owner='bob')
        self.assertEqual([f['name'] for f in self.get(owner='bob').json['folders']], ['수업 필기', '영어 표현', '문법'])

    def test_folders_favorites_and_search(self):
        names = [f['name'] for f in self.get().json['folders']]
        self.assertEqual(names, ['수업 필기', '영어 표현', '문법'])
        folder = self.post(action='folder_save', name='여행 영어').json['folder']
        self.assertEqual(self.post(action='folder_save', name='여행 영어').status_code, 409)
        self.save(folder=folder, title='Trip')
        self.save(id=B, text='Present perfect')
        self.post(action='organize', id=A, favorite=True)
        self.assertEqual([n['id'] for n in self.get('?q=trip depends').json['items']], [A])
        self.assertTrue(self.get('?q=trip').json['items'][0]['favorite'])
        self.assertNotIn('rich', self.get().json['items'][0])
        # Deleting a folder keeps its notes.
        self.post(action='folder_delete', folder=folder)
        self.assertEqual(self.get('?id=' + A).json['item']['folder'], '')
        # Deleted starter folders do not come back.
        for f in self.get().json['folders']:
            status = self.post(action='folder_delete', folder=f['id']).status_code
            self.assertEqual(status, 409 if f['id'] == 'lessons' else 200)
        self.assertEqual([f['id'] for f in self.get().json['folders']], ['lessons'])
        self.assertEqual(self.post(action='folder_save', folder='lessons', name='X').status_code, 409)
        self.assertEqual(self.post(action='folder_save', name='수업 필기').status_code, 409)
        with self.db() as c:
            found = search_learning(c, 'alice', 'perfect', 0)
            self.assertEqual([(r['kind'], r['id']) for r in found], [('my_note', B)])
            self.assertEqual(search_learning(c, 'bob', 'perfect', 0), [])

    def test_formatting_keeps_tables_but_no_scripts(self):
        html = ('<table onclick="x()"><tbody><tr><td style="color:red;position:fixed">A</td></tr></tbody></table>'
                '<ul id="x"><li>Done</li></ul>'
                '<script>alert(1)</script><a href="javascript:x">L</a><img src=x onerror=y>')
        clean = clean_note(html)
        self.assertIn('<table><tbody><tr><td>A</td></tr></tbody></table>', clean)
        self.assertIn('<ul><li>Done</li></ul>', clean)
        for unsafe in ('onclick', 'script>', 'javascript', 'onerror', 'position', 'id='):
            self.assertNotIn(unsafe, clean)

    def test_attachments_are_bounded_and_removed_with_the_note(self):
        self.save()
        data = base64.b64encode(b'%PDF-1.4').decode()
        for i in range(5):
            self.assertEqual(self.post(action='file_add', id=A, name=f'{i}.pdf', data=data).status_code, 200)
        self.assertEqual(self.post(action='file_add', id=A, name='6.pdf', data=data).status_code, 409)
        self.assertEqual(self.post(action='file_add', id=A, name='x.html', data=data).status_code, 400)
        big = base64.b64encode(b'x' * (3 * 1024 * 1024 + 1)).decode()
        self.assertEqual(self.post(action='file_add', id=A, name='x.pdf', data=big).status_code, 400)
        file = self.get('?id=' + A).json['item']['files'][0]
        response = self.get('/file?id=' + file['id'])
        self.assertIn('attachment', response.headers['Content-Disposition'])
        self.post(action='delete', id=A)
        self.assertEqual(self.get('/file?id=' + file['id']).status_code, 404)

    def test_teacher_sees_only_notes_shared_with_consent(self):
        self.save(title='Mine')
        self.save(id=B, title='Shared')
        self.post(action='file_add', id=A, name='a.txt', data='aGk=')
        file = self.get('?id=' + A).json['item']['files'][0]['id']
        self.assertEqual(self.post(action='organize', id=B, visibility='teacher').status_code, 403)
        self.post(action='organize', id=B, visibility='teacher', share_consent=True)
        self.assertEqual([n['title'] for n in self.teacher('?owner=alice').json['items']], ['Shared'])
        self.assertEqual(self.teacher('?owner=alice&id=' + A).status_code, 404)
        self.assertEqual(self.teacher('?owner=alice&file=' + file).status_code, 404)
        self.assertEqual(self.teacher('?owner=alice&id=' + B).json['item']['title'], 'Shared')
        self.assertEqual(self.client.get('/api/admin/student-notes?owner=alice', headers={'X-Test-Member': 'bob'}).status_code, 403)
        self.post(action='organize', id=B, visibility='private')
        self.assertEqual(self.teacher('?owner=alice').json['items'], [])

    def test_import_reads_own_student_visible_fields(self):
        note = dict(title='Lesson 1', text='Body', hw_today='Write', teacher_memo='secret')
        material = dict(title='Sheet', text='', attachment=dict(name='s.pdf', data=base64.b64encode(b'%PDF').decode()))
        with self.db() as c:
            c.execute('INSERT INTO studio_items VALUES(?,?,?,?,1)', ('n1', 'note', 'alice', json.dumps(note)))
            c.execute('INSERT INTO studio_items VALUES(?,?,?,?,1)', ('m1', 'lesson_material', 'alice', json.dumps(material)))
        self.save()
        self.assertEqual(self.get('/sources?kind=note').json['items'][0]['title'], 'Lesson 1')
        item = self.get('/sources?kind=note&id=n1').json['item']
        self.assertEqual(item['text'], 'Body\n\nHomework\nWrite')
        self.assertNotIn('secret', json.dumps(item))
        self.assertEqual(self.get('/sources?kind=note&id=n1', 'bob').status_code, 404)
        self.assertEqual(self.get('/sources?kind=private').status_code, 400)
        self.assertEqual(self.get('/sources?kind=lesson_material').json['items'][0]['file'], 's.pdf')
        self.assertEqual(self.post(action='file_add', id=A, material='m1').json['files'][0]['name'], 's.pdf')
        self.save('bob', id=B)
        self.assertEqual(self.post('bob', action='file_add', id=B, material='m1').status_code, 404)
        self.assertEqual(self.get('/sources?kind=speaking').json['items'], [])

    def test_edited_lesson_notes_are_listed_live_and_preferred_for_import(self):
        def put(ident, kind, owner, **payload):
            with self.db() as c:
                c.execute('INSERT OR REPLACE INTO studio_items VALUES(?,?,?,?,1766620800)', (ident, kind, owner, json.dumps(payload)))
        put('n1', 'note', 'alice', title='Travel', text='Original', rich='<b>Original</b>', booking='b1', lesson_date='2026-12-22')
        put('n2', 'note', 'alice', title='Unedited', text='Only original')
        put('e1', 'student_lesson_note_edit', 'alice', note_id='n1', text='My version', hw_today='', updated=1766620800)
        lessons = [n for n in self.get().json['items'] if n.get('kind') == 'lesson']
        self.assertEqual([(n['id'], n['booking'], n['folder'], n['title'], n['preview']) for n in lessons],
                         [('n1', 'b1', 'lessons', 'Travel', 'My version')])
        put('e1', 'student_lesson_note_edit', 'alice', note_id='n1', text='Changed again', updated=1766620900)
        self.assertEqual(self.get('?q=changed').json['items'][0]['preview'], 'Changed again')
        self.assertEqual(self.get('?q=original').json['items'], [])
        self.assertEqual(self.get(owner='bob').json['items'], [])
        item = self.get('/sources?kind=note&id=n1').json['item']
        self.assertEqual((item['text'], item['rich']), ('Changed again', ''))
        self.assertEqual(self.get('/sources?kind=note&id=n2').json['item']['text'], 'Only original')
        # Nothing was copied, and the teacher's shared-notes view has no trace of it.
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM student_notes').fetchone()[0], 0)
        self.assertEqual(self.teacher('?owner=alice').json['items'], [])

    def test_speaking_answers_can_be_imported(self):
        with self.db() as c:
            c.executescript("""CREATE TABLE speaking_results(owner TEXT,attempt TEXT,created INTEGER,summary TEXT);
                CREATE TABLE speaking_answers(owner TEXT,attempt TEXT,position INTEGER,details TEXT,mime TEXT,recording BLOB);""")
            c.execute("INSERT INTO speaking_results VALUES('alice','t1',1766620800,?)", (json.dumps(dict(exam='opic')),))
            c.execute("INSERT INTO speaking_answers VALUES('alice','t1',0,?,NULL,NULL)",
                      (json.dumps(dict(question='Describe your home.', transcript='I live', feedback='x')),))
        row = self.get('/sources?kind=speaking').json['items'][0]
        self.assertEqual((row['id'], row['title']), ('t1:0', 'OPIc · 1번'))
        self.assertEqual(self.get('/sources?kind=speaking&id=t1:0').json['item']['text'],
                         'Describe your home.\n\nMy Answer\nI live')
        self.assertEqual(self.get('/sources?kind=speaking&id=t1:0', 'bob').status_code, 404)

    def test_account_deletion_removes_everything(self):
        self.get()
        self.save()
        self.post(action='file_add', id=A, name='a.txt', data='aGk=')
        with self.db() as c:
            c.execute("DELETE FROM students WHERE id='alice'")
            for table in ('student_notes', 'student_note_files', 'student_note_folders', 'student_note_setup'):
                self.assertEqual(c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0, table)

    def test_ai_needs_operator_approval_and_consent_and_reuses_answers(self):
        ask = dict(path='/ai', kind='meaning', text='depends', sentence='It depends on the situation.')
        with patch.dict(os.environ, {'NOTE_AI_APPROVED': '', 'OPENAI_API_KEY': 'k', 'DIARY_AI_APPROVED': '1'}):
            self.assertEqual(self.post(consent=True, **ask).status_code, 503)
            self.assertFalse(self.get().json['ai_enabled'])
        answer = dict(meaning='~에 달려 있다', part_of_speech='동사', explanation='상황에 따라 달라요.', example='It depends.', example_ko='때에 따라 달라.')
        body = json.dumps(dict(status='completed', output=[dict(type='message', content=[dict(type='output_text', text=json.dumps(answer))])])).encode()
        with patch.dict(os.environ, {'NOTE_AI_APPROVED': '1', 'OPENAI_API_KEY': 'k'}), \
                patch('studio_writing_correction.urlopen') as call:
            call.return_value.__enter__.return_value.read.return_value = body
            self.assertEqual(self.post(**ask).status_code, 403)
            self.assertEqual(call.call_count, 0)
            result = self.post(consent=True, **ask)
            self.assertEqual((result.status_code, result.json['meaning']), (200, answer['meaning']))
            self.assertNotIn(b'alice', call.call_args[0][0].data)
            self.post(consent=True, **ask)
            self.assertEqual(call.call_count, 1)
            # The studio-wide monthly OpenAI limit stops new lookups before any request.
            with patch('studio_writing_correction.openai_allowed', return_value=False):
                blocked = self.post(consent=True, **{**ask, 'text': 'on'})
            self.assertEqual((blocked.status_code, blocked.json['code'], call.call_count), (429, 'openai_monthly_limit', 1))
            call.side_effect = OSError()
            self.assertEqual(self.post(consent=True, **{**ask, 'text': 'situation'}).status_code, 502)
            with self.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
