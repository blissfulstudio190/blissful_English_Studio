import os
import json
from io import BytesIO
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch
from flask import Flask, request
from studio_diary import register_diary


class DiaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = self.temp.name + '/test.sqlite'
        @contextmanager
        def db():
            c = sqlite3.connect(self.path, isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()
        self.db = db
        with db() as c:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            c.executemany('INSERT INTO students VALUES(?)',[('alice',),('bob',)])
        app = Flask(__name__)
        app.testing = True
        register_diary(app,db,lambda: request.headers.get('X-Test-Member'),lambda: datetime(2026,12,15,12), teacher_allowed=lambda: request.headers.get('X-Test-Teacher')=='1')
        self.client = app.test_client()
        self.env = patch.dict(os.environ, {'DIARY_AI_APPROVED':'0'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def get(self, owner='alice'):
        return self.client.get('/api/student/diary',headers={'X-Test-Member':owner})

    def post(self, owner='alice', **data):
        return self.client.post('/api/student/diary',json=data,headers={'X-Test-Member':owner})

    def test_private_and_delete(self):
        self.assertEqual(self.client.get('/api/student/diary').status_code,403)
        self.assertEqual(self.post(action='save',original='My private text').status_code,200)
        self.assertEqual(self.get().json['items'][0]['original'],'My private text')
        self.assertEqual(self.get('bob').json['items'],[])
        self.post('bob',action='delete')
        self.assertEqual(len(self.get().json['items']),1)
        self.assertEqual(self.get().headers['Cache-Control'],'private, no-store')
        with self.db() as c:
            c.execute("DELETE FROM students WHERE id='alice'")
            self.assertEqual(c.execute('SELECT COUNT(*) FROM private_diary').fetchone()[0],0)

    def test_validation_and_disabled_ai(self):
        for text in ('', 'x'*1201, None):
            self.assertEqual(self.post(action='save',original=text).status_code,400)
        for day in ('2026-02-30','2026-12-16'):
            self.assertEqual(self.post(action='save',day=day,original='Test').status_code,400)
        self.assertEqual(self.post(action='save',original='Hello').status_code,200)
        self.assertFalse(self.get().json['ai_enabled'])
        self.assertEqual(self.post(action='correct',consent=True).status_code,503)

    def test_reuses_proofread_settings_and_preserves_original(self):
        self.post(action='save', original='I has a book.')
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'I have a book.','feedback':'I와 have를 사용해요.'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key',
                                     'OPENAI_PROOFREAD_MODEL':'configured-proofread-model'}):
            with patch('studio_diary.urlopen', return_value=BytesIO(json.dumps(result).encode())) as send:
                self.assertEqual(self.post(action='correct').status_code,403)
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(self.post(action='correct',consent=True).status_code,200)
                self.assertEqual(send.call_count,1)
                req=send.call_args.args[0]
                self.assertEqual(req.full_url,'https://api.openai.com/v1/responses')
                payload=json.loads(req.data)
                self.assertEqual(payload['model'],'configured-proofread-model')
                self.assertEqual(payload['input'],'I has a book.')
                self.assertFalse(payload['store'])
        row=self.get().json['items'][0]
        self.assertEqual(row['original'],'I has a book.')
        self.assertEqual(row['corrected'],'I have a book.')
        self.post(action='save',original='New original.')
        self.assertEqual(self.get().json['items'][0]['corrected'],'')

    def test_daily_limit_and_provider_failure(self):
        result = {'status':'completed','output':[{'type':'message','content':[
            {'type':'output_text','text':json.dumps({'corrected':'Hello.','feedback':'OK'})}]}]}
        with patch.dict(os.environ, {'DIARY_AI_APPROVED':'1','OPENAI_API_KEY':'test-key'}):
            with patch('studio_diary.urlopen', side_effect=lambda *a, **k: BytesIO(json.dumps(result).encode())) as send:
                for day in ('2026-12-12','2026-12-13','2026-12-14'):
                    self.assertEqual(self.post(action='save',day=day,original='Hello').status_code,200)
                    self.assertEqual(self.post(action='correct',day=day,consent=True).status_code,200)
                self.post(action='save',original='Hello again')
                self.assertEqual(self.post(action='correct',consent=True).status_code,429)
                self.assertEqual(send.call_count,3)
                self.assertEqual(self.post(action='correct',day='2026-12-12',consent=True).status_code,200)
            self.post('bob',action='save',original='Hi')
            with patch('studio_diary.urlopen',side_effect=OSError('offline')):
                self.assertEqual(self.post('bob',action='correct',consent=True).status_code,502)
            self.assertEqual(self.get('bob').json['items'][0]['corrected'],'')
            self.assertEqual(self.get('bob').json['items'][0]['original'],'Hi')

    def test_daily_topics_teacher_only_scheduling_and_fallback(self):
        student_headers={'X-Test-Member':'alice'}
        teacher_headers={'X-Test-Teacher':'1'}
        path='/api/admin/diary/topic'
        student_path='/api/student/diary/topic'
        today=self.client.get(student_path,headers=student_headers).json['topic']
        yesterday=self.client.get(student_path+'?day=2026-12-14',headers=student_headers).json['topic']
        self.assertEqual(today['source'],'studio')
        self.assertNotEqual(today['topic'],yesterday['topic'])
        payload={'day':'2026-12-15','topic':'What made you happy?','hint':'오늘 기뻤던 일','example':'I enjoyed my lunch.'}
        self.assertEqual(self.client.post(path,json=payload,headers=student_headers).status_code,403)
        self.assertEqual(self.client.get(path,headers=student_headers).status_code,403)
        self.assertEqual(self.client.get(student_path).status_code,403)
        self.assertEqual(self.client.post(path,json=payload,headers=teacher_headers).status_code,200)
        for member in ('alice','bob'):
            topic=self.client.get(student_path,headers={'X-Test-Member':member}).json['topic']
            self.assertEqual(topic['source'],'teacher')
            self.assertEqual(topic['example'],payload['example'])
        future=dict(payload,day='2026-12-16')
        self.assertEqual(self.client.post(path,json=future,headers=teacher_headers).status_code,200)
        self.assertEqual(self.client.get(student_path+'?day=2026-12-16',headers=student_headers).status_code,400)
        self.assertEqual(self.client.get(path+'?day=2026-12-16',headers=teacher_headers).json['topic']['source'],'teacher')
        self.assertEqual(self.client.post(path,json=dict(payload,example=''),headers=teacher_headers).status_code,400)
        self.assertEqual(self.client.post(path,json=dict(payload,action='delete'),headers=teacher_headers).status_code,200)
        self.assertEqual(self.client.get(student_path,headers=student_headers).json['topic'],today)

    def test_save_and_delete(self):
        self.post(action='save',original='Hello')
        self.post(action='save',original='Changed')
        self.assertEqual([r['original'] for r in self.get().json['items']],['Changed'])
        self.assertEqual(self.post(action='delete').status_code,200)
        self.assertEqual(self.get().json['items'],[])


if __name__=='__main__':
    unittest.main()
