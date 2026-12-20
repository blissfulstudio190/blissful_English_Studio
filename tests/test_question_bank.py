from contextlib import nullcontext
from datetime import datetime
import json
import sqlite3
from types import SimpleNamespace
import unittest

from flask import Flask, jsonify, request
from studio_question_bank import bank, change, report, tables
from studio_question_routes import register_bank
from studio_speaking_results import task_rows


class QuestionBank(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        tables(self.db)
        self.now = datetime(2027, 2, 10)
        self.key = 'toss:read:1#0'

    def test_reports_and_permissions(self):
        app = Flask(__name__)
        ctx = SimpleNamespace(auth=lambda: False, review_request=lambda: False,
                              student=lambda db: dict(id='a', guest_trial=False),
                              db=lambda: nullcontext(self.db), body=lambda: request.json,
                              error=lambda msg, code=400: (msg, code), now=lambda: self.now)
        register_bank(app, ctx, jsonify, lambda: False, None, None, None)
        client = app.test_client()
        self.assertEqual(client.get('/api/admin/question-bank').status_code, 403)
        self.assertEqual(client.post('/api/admin/question-bank', json={}).status_code, 403)
        path = '/api/studio/speaking-report'
        data = dict(id=self.key, reason='facts')
        self.assertEqual(client.post(path, json=dict(data, account='b')).status_code, 403)
        self.assertEqual(client.post(path, json=dict(data, account='a')).status_code, 200)
        self.assertNotIn('reports', bank(self.db, self.now))
        ctx.auth = lambda: True
        self.assertEqual(client.get('/api/admin/question-bank').json['reports'][self.key], {'facts': 1})
        self.assertEqual(client.post(path, json=dict(data, account='a')).status_code, 403)

    def test_review_and_versions(self):
        with self.assertRaises(ValueError):
            change(self.db, dict(id=self.key))
        draft = dict(new='toss:read', reviewed=True, prompt='Please return your books before the library closes.')
        key = change(self.db, draft)
        self.assertEqual(key, 'toss:read:500#0')
        report(self.db, 'a', dict(id=key, reason='duplicate'))
        edit = dict(id=key, prompt=draft['prompt'], reviewed=True, disabled=True, version=1, resolve=True)
        change(self.db, edit)
        with self.assertRaises(RuntimeError):
            change(self.db, edit)
        current = bank(self.db, self.now, True)
        self.assertFalse(current['reports'])
        self.assertEqual(current['edition'], 2)
        self.assertTrue(current['changes'][0]['disabled'])

    def test_distinct_learners_and_privacy(self):
        task = dict(id=self.key, task='Read aloud', recorded=True, assessed=True,
                    issues=['transcript_match'], transcript='private', audio='private')
        rows = task_rows([task], 'toss')
        summary = json.dumps(dict(mode='exam', tasks=rows))
        self.assertNotIn('private', summary)
        for i in range(10):
            self.db.execute('INSERT INTO speaking_results VALUES (?,?,?,?)', (str(i), 'one', 1, summary))
        self.db.execute('INSERT INTO speaking_results VALUES (?,?,?,?)', ('1', 'two', 2, summary))
        self.assertEqual(bank(self.db, self.now, True)['stats'][self.key]['count'], 10)
        self.assertEqual(bank(self.db, self.now)['levels'][self.key], 3)
        self.db.execute('DELETE FROM speaking_results WHERE owner="2"')
        self.assertEqual(bank(self.db, self.now)['levels'], {})
