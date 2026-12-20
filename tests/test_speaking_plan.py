"""Two roles and a real To-do write, using synthetic accounts only."""
from contextlib import nullcontext
from datetime import datetime
import sqlite3
from types import SimpleNamespace
import time
import unittest

from flask import Flask, jsonify, request, session
import studio_instructors
from studio_speaking_plan_routes import register_plan


class SpeakingPlan(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE students(id TEXT PRIMARY KEY,name TEXT);
        INSERT INTO students VALUES ('a','A'),('b','B');
        CREATE TABLE studio_items(id TEXT PRIMARY KEY,owner TEXT,kind TEXT,payload TEXT,created REAL);
        """)
        studio_instructors.install(db)
        db.execute("INSERT INTO instructors(login,credential,ticket) VALUES ('coach','test','ticket')")
        db.execute("INSERT INTO instructor_roster VALUES ('coach','a')")
        app = Flask(__name__)
        app.secret_key = 'testing-only'
        ctx = SimpleNamespace(db=lambda: nullcontext(db), auth=lambda: False, review_request=lambda: False,
                              now=lambda: datetime(2026,12,20), body=lambda: request.json,
                              error=lambda text, status=400: (text,status),
                              student=lambda c: dict(id=session.get('student_id'),guest_trial=False))
        register_plan(app,ctx,jsonify)
        self.owner,self.staff = app.test_client(),app.test_client()
        with self.owner.session_transaction() as s:
            s['student_id']='a'
        with self.staff.session_transaction() as s:
            s.update(instructor='coach',instructor_ticket='ticket',instructor_until=time.time()+500)
        self.url='/api/studio/speaking-plan'

    def test_acceptance(self):
        task=dict(owner='a',exam='opic',task='Routine',action='assign',text='Record three answers',due='2026-12-24')
        self.assertEqual(self.owner.post(self.url,json=task).status_code,403)
        self.assertEqual(self.staff.post(self.url,json=dict(task,owner='b')).status_code,403)
        for _ in range(2):
            result=self.staff.post(self.url,json=task).json
            self.assertEqual(len(result['homework']),1)
        count=lambda:self.db.execute("SELECT count(*) FROM studio_items WHERE kind='learning_task'").fetchone()[0]
        self.assertEqual(count(),0)
        accept=dict(owner='a',action='accept',id=result['homework'][0]['id'])
        self.assertEqual(self.staff.post(self.url,json=accept).status_code,403)
        for _ in range(2):
            self.assertTrue(self.owner.post(self.url,json=accept).json['homework'][0]['accepted'])
        self.assertEqual(count(),1)
        self.assertIn(task['due'],self.db.execute('SELECT payload FROM studio_items').fetchone()[0])
        self.db.execute('DELETE FROM instructor_roster')
        self.assertEqual(self.staff.get(self.url+'?owner=a').status_code,403)

    def test_dates_and_stars(self):
        payload=dict(owner='a',action='date',exam='toss',day='2027-01-12')
        self.assertEqual(self.owner.post(self.url,json=payload).json['dates'],dict(toss='2027-01-12'))
        self.assertEqual(self.owner.post(self.url,json=dict(payload,day='2027-02-30')).status_code,400)
        self.assertEqual(self.owner.get(self.url+'?owner=b').status_code,403)
        self.db.execute("INSERT INTO speaking_results VALUES('a','abc',1,'{}')")
        self.db.execute("INSERT INTO speaking_answers VALUES('a','abc',0,'{}','audio/webm',x'01')")
        star=dict(action='star',selected=True,position=0,attempt='abc',owner='a')
        self.assertEqual(self.staff.post(self.url,json=star).status_code,403)
        self.assertEqual(len(self.owner.post(self.url,json=star).json['stars']),1)
        self.assertNotIn('stars',self.staff.get(self.url+'?owner=a').json)
        self.db.execute('DELETE FROM speaking_results')
        self.assertEqual(self.owner.get(self.url+'?owner=a').json['stars'],[])
