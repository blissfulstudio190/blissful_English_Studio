import json
import sqlite3
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from flask import Flask, jsonify, request, session
from studio_instructor_routes import register_instructors
from studio_speaking_results import register_results


class InstructorScope(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.secret_key = 'test-fixture-only'
        self.db = db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript("""
        CREATE TABLE students(id TEXT PRIMARY KEY,name TEXT,email TEXT NOT NULL DEFAULT '',phone TEXT,
            guest_contact_email TEXT,enrollment_status TEXT NOT NULL DEFAULT 'active');
        CREATE TABLE student_invitations(student_id TEXT,email TEXT,delivery_state TEXT,activated_at REAL);
        INSERT INTO students(id,name) VALUES('a','Student A'),('b','Student B');
        CREATE TABLE bookings(id TEXT,date TEXT,start TEXT,student_id TEXT,status TEXT,duration INTEGER);
        INSERT INTO bookings VALUES('bk','2026-12-11','13:00','a','no_show',50);
        CREATE TABLE pass_orders(id TEXT,student_id TEXT,duration INTEGER,amount INTEGER,remaining REAL,
            status TEXT,expires_at REAL,validity_start_at REAL,validity_weeks INTEGER,created REAL);
        INSERT INTO pass_orders VALUES('p1','a',50,190000,2.5,'paid',NULL,NULL,NULL,1),
            ('p2','a',50,190000,3,'paid',1,NULL,NULL,1),('p3','b',25,50000,4,'paid',NULL,NULL,NULL,1);
        CREATE TABLE studio_items(id TEXT,owner TEXT,kind TEXT,payload TEXT,created REAL);
        INSERT INTO studio_items VALUES ('1','a','note','{"text":"lesson"}',1),
        ('2','a','teacher_profile_note','{"text":"private"}',1),
        ('3','b','note','{"text":"other"}',1),
        ('4','a','learning_goal','{"text":"Presentation"}',1),
        ('5','a','teacher_level_history','{"level":"B1","text":"private"}',1);
        """)
        context=SimpleNamespace(db=lambda:nullcontext(db),auth=lambda:session.get('teacher') is True,
            error=lambda message,status=400:(jsonify(error=message),status),
            review_request=lambda:False,throttled=lambda *args, **options: False,body=lambda:request.json,
            student=lambda c:dict(id=session['student_id'],guest_trial=False) if 'student_id' in session else None,
            now=lambda:SimpleNamespace(timestamp=lambda:1234))
        register_instructors(app,context,jsonify,lambda:True)
        register_results(app,context,jsonify)
        self.admin=app.test_client()
        self.teacher=app.test_client()
        self.student=app.test_client()
        with self.admin.session_transaction() as s:
            s['teacher']=True
        with self.student.session_transaction() as s:
            s['student_id']='a'
        self.manage='/api/admin/instructors'
        self.route='/api/instructor/classroom'
        self.results='/api/studio/speaking-results'
        credentials=dict(login='reader',password='Fictional!87Blue')
        self.assertEqual(self.admin.post(self.manage,json=dict(credentials,action='create',owners=['a'])).status_code,200)
        self.assertEqual(self.teacher.post('/api/instructor/login',json=credentials).status_code,200)

    def test_directory_drops_withdrawn_students_but_never_an_existing_assignment(self):
        self.db.execute("INSERT INTO students(id,name) VALUES('c','Student C')")
        self.db.execute("UPDATE students SET enrollment_status='withdrawn' WHERE id IN ('a','b')")
        shown=self.admin.get(self.manage).json['students']
        self.assertEqual([s['id'] for s in shown],['a','c'])

    def test_scoped_access_and_revocation(self):
        self.assertEqual(self.teacher.get(self.manage).status_code,403)
        self.assertEqual(self.student.get(self.manage).status_code,403)
        self.assertEqual(self.teacher.get(self.results+'?owner=b').status_code,403)
        self.assertEqual(self.teacher.get(self.route+'?owner=b').status_code,403)
        self.assertEqual(self.teacher.post(self.route,json=dict(action='note',owner='b')).status_code,403)
        self.assertEqual(self.teacher.post(self.route,json=dict(action='adjust',owner='a')).status_code,403)
        row=self.teacher.get(self.route+'?owner=a').json
        self.assertEqual([v['text'] for v in row['items']],['lesson'])
        self.assertEqual(row['profile'],dict(goal='Presentation',level='B1',balances=[dict(minutes=50,remaining=2.5)]))
        self.assertEqual(row['meetings'][0]['state'],'결석')
        self.assertNotIn('private',json.dumps(row))
        self.assertNotIn('190000',json.dumps(row))
        with self.teacher.session_transaction() as s:
            self.assertNotIn('teacher',s)
        self.admin.post(self.manage,json=dict(login='reader',action='assign',owners=['b']))
        self.assertEqual(self.teacher.get(self.route+'?owner=a').status_code,403)
        self.admin.post(self.manage,json=dict(login='reader',action='disable'))
        self.assertEqual(self.teacher.get(self.route).status_code,401)

    def test_saved_results_visible_without_sharing(self):
        payload=dict(seconds=20,words=30,distinct=18,fillers=1,wpm=90,pauses=1,samples=1,audioSamples=1,
                     action='save',account='a',attempt='fixture-1',exam='opic',mode='practice',goal='IH',
                     tasks=[dict(task='Routine',recorded=True,assessed=True,issues=['grammar'])],
                     transcript='never-store-this')
        self.assertEqual(self.student.post(self.results,json=payload).status_code,200)
        self.assertNotIn('never-store-this',json.dumps(self.admin.get(self.results+'?owner=a').json))
        self.assertEqual(len(self.admin.get(self.results+'?owner=a').json['rows']),1)
        self.assertEqual(len(self.teacher.get(self.route+'?owner=a').json['rows']),1)
        self.assertEqual(self.admin.get(self.results+'?owner=b').json['rows'],[])
        self.assertEqual(self.student.post(self.results,json=dict(payload,account='b')).status_code,403)
        self.student.post(self.results,json=dict(payload,action='delete'))
        self.assertEqual(self.admin.get(self.results+'?owner=a').json['rows'],[])

    def test_full_mock_only(self):
        from studio_speaking_estimate import full_mock, parse_estimate
        from studio_speaking_results import TASKS
        rows = [dict(task=task, question='Prompt', context='', transcript='Sample answer')
                for task,n in zip(TASKS['toss'],(2,2,3,3,1)) for _ in range(n)]
        valid = full_mock(dict(exam='toss',items=rows))
        invalid = dict(output=[dict(content=[dict(type='output_text',text='{"band":"999"}')])])
        with self.assertRaises(ValueError):
            parse_estimate(invalid,valid)
        with self.assertRaises(ValueError):
            full_mock(dict(exam='toss',items=rows[:-1]))
        rows[2]['transcript']=''
        with self.assertRaises(ValueError):
            full_mock(dict(exam='toss',items=rows))

    def test_private_recording_requires_current_lead_and_roster(self):
        import base64
        import io
        import wave
        stream = io.BytesIO()
        with wave.open(stream, 'wb') as audio:
            audio.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
            audio.writeframes(bytes(32000))
        raw = stream.getvalue()
        key = 'opic:topic:home:1#1'
        answer = dict(id=key, question='Tell me about your routine.', transcript='private transcript',
                      corrected='private correction', suggested='private suggestion', feedback='private feedback',
                      mime='audio/wav', audio=base64.b64encode(raw).decode())
        payload = dict(action='save', archive=True, account='a', attempt='private-1', exam='opic',
                       mode='practice', goal='IH', seconds=1, words=2, distinct=2, fillers=0,
                       wpm=120, pauses=0, samples=1, audioSamples=1, answers=[answer],
                       tasks=[dict(task='Routine', id=key, recorded=True, assessed=True, issues=['grammar'])])
        path = '/api/studio/speaking-answers?owner=a&attempt=private-1'
        play = path + '&audio=0'
        self.assertEqual(self.student.post(self.results, json=dict(payload,archive=False)).status_code,400)
        answer['before'] = dict(transcript='first take', mime='audio/wav', audio=answer['audio'])
        saved = self.student.post(self.results, json=payload)
        self.assertTrue(saved.json['rows'][0]['archived'])
        self.assertNotIn('private transcript', saved.text)
        self.assertEqual(self.student.get(path).json['answers'][0]['transcript'], 'private transcript')
        self.assertEqual(self.student.get(play).data, raw)
        self.assertEqual(self.student.get(play+'&before=1').data, raw)
        self.assertEqual(self.student.get(path).json['answers'][0]['before']['transcript'], 'first take')
        self.assertEqual(self.student.get(path.replace('owner=a','owner=b')).status_code,403)
        for client in (self.admin, self.teacher):
            self.assertEqual(client.get(path).status_code,403)
            self.assertEqual(client.get(play).status_code,403)
        assignment = dict(login='reader',action='assign',owners=['a'],lead=True)
        self.assertEqual(self.admin.post(self.manage,json=assignment).status_code,200)
        self.assertTrue(self.teacher.get(self.route+'?owner=a').json['reviewAnswers'])
        self.assertEqual(self.teacher.get(path).json['answers'][0]['corrected'],'private correction')
        self.assertEqual(self.teacher.get(play,headers={'Range':'bytes=0-3'}).data, b'RIFF')
        self.assertIn('no-store',self.teacher.get(play).headers['Cache-Control'])
        self.assertNotIn('private transcript',self.admin.get(self.results+'?owner=a').text)
        broken = dict(payload,answers=[dict(answer,audio='bad')])
        self.assertEqual(self.student.post(self.results,json=broken).status_code,400)
        self.assertEqual(self.teacher.get(play).data,raw)
        self.admin.post(self.manage,json=dict(assignment,owners=[]))
        self.assertEqual(self.teacher.get(play).status_code,403)
        self.admin.post(self.manage,json=dict(assignment,lead=False))
        self.assertEqual(self.teacher.get(path).status_code,403)
        self.admin.post(self.manage,json=assignment)
        self.student.post(self.results,json=dict(account='a',action='delete',attempt='private-1'))
        self.assertEqual(self.teacher.get(play).status_code,404)
        self.assertEqual(self.student.get(play+'&before=1').status_code,404)
        self.assertFalse(self.student.get(path).json['answers'])
