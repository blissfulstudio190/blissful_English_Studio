import json
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch

from flask import Flask

import studio_lesson_prep as prep
from studio_vocab_review import init_vocab_review


class LessonPrepTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
          CREATE TABLE students(id TEXT PRIMARY KEY);
          CREATE TABLE studio_items(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,payload TEXT,created REAL);
          CREATE TABLE bookings(id TEXT PRIMARY KEY,student_id TEXT,date TEXT,start TEXT,end TEXT,duration INTEGER,status TEXT);
          CREATE TABLE learning_garden(owner TEXT,day TEXT,activity TEXT,item_hash TEXT,created REAL,PRIMARY KEY(owner,day,activity,item_hash));
          INSERT INTO students VALUES('a'),('b');
          INSERT INTO bookings VALUES('past','a','2026-12-16','12:00','12:50',50,'paid'),
            ('next','a','2026-12-18','12:00','12:50',50,'paid'),('later','a','2026-12-20','12:00','12:50',50,'paid'),
            ('cancelled','a','2026-12-18','15:00','15:50',50,'cancelled'),('other','b','2026-12-18','13:00','13:50',50,'paid');
          INSERT INTO learning_garden(owner,day,activity,item_hash) VALUES('a','2026-12-17','read','1'),('a','2026-12-17','recall','2'),
            ('a','2026-12-15','listen','3'),('a','2026-12-14','correct','4'),('a','2026-12-01','read','5'),('b','2026-12-16','read','6');
        """)
        init_vocab_review(self.c)
        self.now = datetime.fromisoformat('2026-12-18T09:00:00+09:00')
        self.teacher = True
        app = Flask(__name__)
        prep.register_routes(app)
        self.client = app.test_client()

        @contextmanager
        def db():
            yield self.c
        for target, value in (('db', db), ('auth', lambda: self.teacher), ('now', lambda: self.now)):
            patcher = patch.object(prep.context, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.c.close()

    def item(self, ident, kind, owner='a', created=1, **payload):
        self.c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?)', (ident, kind, owner, json.dumps(payload), created))

    def get(self, booking='next'):
        return self.client.get('/api/admin/lesson-prep?booking=' + booking)

    def test_only_the_teacher_and_only_a_real_confirmed_lesson(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual(self.get('cancelled').status_code, 404)
        self.assertEqual(self.get('missing').status_code, 404)
        self.teacher = False
        self.assertEqual(self.get().status_code, 403)

    def test_a_new_learner_gets_an_easy_start(self):
        brief = self.get('other').json
        self.assertEqual((brief['homework'], brief['expressions'], brief['last_note']), (None, [], None))
        self.assertIn('No earlier records yet', brief['start'])

    def test_missed_expressions_lead_and_practice_days_are_counted_once(self):
        for ident, created in (('new', 9), ('missed', 1), ('known', 2)):
            self.item(ident, 'vocab', created=created, expression=ident + ' words', meaning='x')
        self.item('foreign', 'vocab', 'b', expression='other learner')
        self.c.execute("INSERT INTO vocab_review_schedule VALUES('missed',0,'2026-12-18','2026-12-17'),('known',2,'2026-12-24','2026-12-17')")
        brief = self.get().json
        self.assertEqual([(r['expression'], r['missed']) for r in brief['expressions']], [('missed words', True), ('new words', False)])
        self.assertIn('missed words', brief['start'])
        self.assertEqual(brief['practice_days'], 2)

    def test_homework_comes_from_an_earlier_lesson_and_drafts_stay_private(self):
        self.item('n-past', 'note', booking='past', title='Travel', hw_today='<p>Write about a trip.</p>')
        self.item('n-next', 'note', created=5, booking='next', title='Prepared', hw_today='Not yet given')
        self.item('n-later', 'note', created=6, booking='later', title='Future', hw_today='Future work')
        brief = self.get().json
        self.assertEqual((brief['homework']['booking'], brief['homework']['text'], brief['homework']['status']), ('past', 'Write about a trip.', 'not_started'))
        self.assertEqual(brief['last_note']['title'], 'Travel')
        self.item('hw', 'student_homework', note_id='n-past', text='unfinished private draft')
        response = self.get()
        self.assertEqual(response.json['homework']['status'], 'in_progress')
        self.assertNotIn('private draft', response.get_data(as_text=True))
        self.c.execute("UPDATE studio_items SET payload=? WHERE id='hw'", (json.dumps(dict(note_id='n-past', text='edited later', submitted_text='I went by train.', completed_at='x')),))
        response = self.get()
        self.assertEqual(response.json['homework']['answer'], 'I went by train.')
        self.assertNotIn('edited later', response.get_data(as_text=True))
        self.assertIn('finished homework', response.json['start'])

    def test_private_learning_records_never_reach_the_brief(self):
        self.c.execute('CREATE TABLE private_diary(owner TEXT,day TEXT,original TEXT,corrected TEXT)')
        self.c.execute("INSERT INTO private_diary VALUES('a','2026-12-17','secret diary','secret diary')")
        self.item('m', 'mistake', before='secret before', after='secret after')
        self.item('n', 'note', booking='past', title='Travel', text='secret body', teacher_private='secret memo')
        self.item('t', 'teacher_lesson_note', text='secret teacher')
        before = self.c.total_changes
        self.assertNotIn('secret', self.get().get_data(as_text=True))
        self.assertEqual(self.c.total_changes, before)


if __name__ == '__main__':
    unittest.main()
