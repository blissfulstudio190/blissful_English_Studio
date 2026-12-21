import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from unittest.mock import patch

from flask import Flask, request
from studio_diary import register_diary
from studio_diary_schema import ensure_diary_schema
from studio_items import studio_read, studio_save
from studio_vocab_practice import init_vocab_practice


ORIGINAL = 'I made a progress.'
CORRECTED = 'I made progress.'
FEEDBACK = '[필수 교정] made a progress → made progress\nprogress는 셀 수 없는 명사예요.\n\n[표현 제안] I made → I made'


def provider_response():
    return BytesIO(json.dumps(dict(status='completed', output=[dict(type='message', content=[
        dict(type='output_text', text=json.dumps(dict(corrected=CORRECTED,feedback=FEEDBACK)))])])).encode())


class VocabPracticeTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=td.name+'/test.sqlite'
        @contextmanager
        def db():
            c=sqlite3.connect(self.path,isolation_level=None)
            c.row_factory=sqlite3.Row
            try: yield c
            finally: c.close()
        self.db=db
        with db() as c:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY,english_first_name TEXT,english_last_name TEXT,english_middle_initial TEXT)')
            c.executemany('INSERT INTO students(id) VALUES(?)',[('alice',),('bob',)])
            c.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,payload TEXT,created REAL)')
            ensure_diary_schema(c);init_vocab_practice(c)
            studio_save(c,'vocab','alice',{'expression':'Make progress','meaning':'발전하다'},'a-vocab')
            studio_save(c,'vocab','bob',{'expression':'Other private expression'},'b-vocab')
        app=Flask(__name__);app.testing=True
        register_diary(app,db,lambda:request.headers.get('X-Test-Member'),lambda:datetime(2026,12,19,6))
        self.client=app.test_client()
        env=patch.dict(os.environ,{'DIARY_AI_APPROVED':'0','VOCAB_AI_APPROVED':'0','OPENAI_API_KEY':'mock'})
        env.start();self.addCleanup(env.stop)
        limits=patch('studio_diary.learning_intro_active',return_value=False)
        limits.start();self.addCleanup(limits.stop)

    def get(self, ident='a-vocab', owner='alice', **fields):
        return self.client.get('/api/learning/vocab-practice',query_string={'id':ident,**fields},headers={'X-Test-Member':owner})
    def post(self, action, revision=0, ident='a-vocab', owner='alice', **fields):
        return self.client.post('/api/learning/vocab-practice',json=dict(action=action,id=ident,revision=revision,**fields),headers={'X-Test-Member':owner})

    def test_private_draft_no_provider_and_cleanup(self):
        self.assertEqual(self.get(owner='bob').status_code,404)
        self.assertEqual(self.get(owner='').status_code,403)
        self.assertEqual(self.post('save',owner='bob',original=ORIGINAL).status_code,404)
        self.assertFalse(self.get().json['ai_enabled'])
        saved=self.post('save',original=ORIGINAL)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(saved.json['practice']['original'],ORIGINAL)
        self.assertEqual(self.post('correct',1,original=ORIGINAL,consent=True).status_code,503)
        self.assertEqual(self.post('save',0,original='changed').status_code,409)
        self.assertEqual(self.post('save',1,original='x'*501).status_code,400)
        with self.db() as c:
            self.assertNotIn('original',studio_read(c,'vocab','alice')[0])
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_ai_usage').fetchone()[0],0)
            c.execute("DELETE FROM studio_items WHERE id='a-vocab'")
            self.assertEqual(c.execute('SELECT COUNT(*) FROM vocab_writing_practice').fetchone()[0],0)

    def test_explicit_correction_and_link_only_selected_errors(self):
        with patch.dict(os.environ,{'VOCAB_AI_APPROVED':'1'}), patch('studio_diary.urlopen',return_value=provider_response()) as send:
            self.assertTrue(self.get().json['ai_enabled'])
            self.assertEqual(self.post('correct',original=ORIGINAL,consent=False).status_code,403)
            send.assert_not_called()
            corrected=self.post('correct', original=ORIGINAL,consent=True)
            self.assertEqual(corrected.status_code,200,corrected.json)
            self.assertEqual(corrected.json['practice']['corrected'],CORRECTED)
            payload=json.loads(send.call_args.args[0].data)
            self.assertEqual(json.loads(payload['input']),{'sentence':ORIGINAL,'target_expression':'Make progress'})
            self.assertFalse(payload['store'])
            self.assertEqual(corrected.json['mistakes'],[])
            revision=corrected.json['practice']['revision']
            # Repeated same correction uses saved result, not another provider call.
            self.assertEqual(self.post('correct',revision,original=ORIGINAL,consent=True).status_code,200)
            send.assert_called_once()
            key=corrected.json['candidates'][0]['key']
            for keys in ([],['forged']):
                self.assertEqual(self.post('save_mistakes',revision,keys=keys).status_code,400)
            self.assertEqual(self.post('save_mistakes',revision,keys=[key]).json['saved'],1)
            self.assertEqual(self.post('save_mistakes',revision,keys=[key]).json['saved'],0)
            item,=self.get().json['mistakes']
            self.assertEqual(item['source_vocab_ids'],['a-vocab'])
            self.assertEqual(item['source_kind'],'vocab')
            self.assertEqual(self.get('b-vocab','bob').json['mistakes'],[])
            # Product approval is independent of journal AI.
            self.assertFalse(self.client.get('/api/student/diary',headers={'X-Test-Member':'alice'}).json['ai_enabled'])
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM private_diary').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage WHERE owner=?',('alice',)).fetchone()[0],1)
            self.assertEqual(len(studio_read(c,'mistake','alice')),1)

    def test_mistake_writing_uses_shared_private_pipeline_without_advancing_review(self):
        with self.db() as c:
            studio_save(c,'mistake','alice',dict(before='I learn progress',after='Make progress',key='parent-key',review_stage=1,next_review='2099-01-01',archived=True),'a-mistake')
        target=dict(ident='a-mistake',kind='mistake')
        self.assertEqual(self.get('a-mistake').status_code,404)
        self.assertEqual(self.get('a-mistake','bob',kind='mistake').status_code,404)
        self.assertEqual(self.get('a-mistake',kind='other').status_code,400)
        self.assertEqual(self.post('save',owner='bob',original=ORIGINAL,**target).status_code,404)
        with patch.dict(os.environ,{'VOCAB_AI_APPROVED':'1'}),patch('studio_diary.urlopen',return_value=provider_response()) as send:
            self.assertEqual(self.post('correct',original=ORIGINAL,consent=False,**target).status_code,403)
            send.assert_not_called()
            corrected=self.post('correct',original=ORIGINAL,consent=True,**target)
            self.assertEqual(corrected.status_code,200,corrected.json)
            self.assertEqual(corrected.json['practice']['corrected'],CORRECTED)
            self.assertEqual(json.loads(json.loads(send.call_args.args[0].data)['input']),{'sentence':ORIGINAL,'target_expression':'Make progress'})
            revision=corrected.json['practice']['revision'];key=corrected.json['candidates'][0]['key']
            self.assertEqual(self.post('save_mistakes',revision,keys=[key],**target).json['saved'],1)
            self.assertEqual(self.post('save_mistakes',revision,keys=[key],**target).json['saved'],0)
            linked,=self.get('a-mistake',kind='mistake').json['mistakes']
            self.assertEqual(linked['source_kind'],'mistake')
            self.assertEqual(linked['source_mistake_ids'],['a-mistake'])
            self.assertEqual(self.get().json['practice']['original'],'')
            send.assert_called_once()
        with self.db() as c:
            parent=next(r for r in studio_read(c,'mistake','alice') if r['id']=='a-mistake')
            self.assertEqual((parent['review_stage'],parent['next_review']),(1,'2099-01-01'))
            self.assertNotIn('original',parent)
            self.assertEqual(len(studio_read(c,'vocab','alice')),1)
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage WHERE owner=?',('alice',)).fetchone()[0],1)
            c.execute("DELETE FROM studio_items WHERE id='a-mistake'")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM vocab_writing_practice WHERE item_id='a-mistake'").fetchone()[0],0)

    def test_failure_releases_budget_and_draft_survives(self):
        with patch.dict(os.environ,{'VOCAB_AI_APPROVED':'1'}), patch('studio_diary.urlopen',side_effect=OSError('mock offline')):
            self.assertEqual(self.post('correct',original=ORIGINAL,consent=True).status_code,502)
            self.assertEqual(self.get().json['practice']['original'],ORIGINAL)
        with self.db() as c:
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_usage').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_correction_requests').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT uses FROM diary_ai_failed_calls').fetchone()[0],1)
            c.execute("UPDATE diary_ai_usage SET uses=10 WHERE owner='alice'")
        with patch.dict(os.environ,{'VOCAB_AI_APPROVED':'1'}), patch('studio_diary.urlopen') as send:
            self.assertEqual(self.post('correct',1,original=ORIGINAL,consent=True).status_code,429)
            send.assert_not_called()

    def test_late_result_does_not_overwrite_edits(self):
        def edit(req,timeout):
            with self.client.application.test_client() as other:
                resp=other.post('/api/learning/vocab-practice',headers={'X-Test-Member':'alice'},
                    json=dict(id='a-vocab',action='save',revision=1,original='I study daily.'))
                self.assertEqual(resp.status_code,200)
            return provider_response()
        with patch.dict(os.environ,{'VOCAB_AI_APPROVED':'1'}),patch('studio_diary.urlopen',side_effect=edit):
            self.assertEqual(self.post('correct',original=ORIGINAL,consent=True).status_code,409)
        self.assertEqual(self.get().json['practice']['original'],'I study daily.')
        self.assertEqual(self.get().json['practice']['corrected'],'')
