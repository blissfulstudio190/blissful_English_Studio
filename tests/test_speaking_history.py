import sqlite3
from datetime import datetime
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from flask import Flask, request

import studio_speaking_routes as routes


class SpeakingHistoryTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.secret_key = 'fixture'
        routes.register_routes(app)
        self.client = app.test_client()
        conn = sqlite3.connect(':memory:', isolation_level=None)
        self.db = conn
        self.addCleanup(conn.close)
        conn.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        conn.execute("INSERT INTO students VALUES ('a'),('b')")
        self.identity = {'id': 'a', 'guest_trial': False}
        mocks = patch.multiple(routes.context, db=lambda: nullcontext(conn),
                               auth=lambda: False, review_request=lambda: False, now=lambda: datetime(2026,12,20),
                               student=lambda c: self.identity, body=lambda: request.json,
                               error=lambda message, status=400: (message, status))
        mocks.start()
        self.addCleanup(mocks.stop)

    def sync(self, **fields):
        return self.client.post('/api/studio/speaking-history',
                                json={'account': 'a', 'exam': 'toss', **fields})

    def test_merge_and_isolation(self):
        one, two = 'toss:read:0', 'toss:picture:set0-01'
        self.assertEqual(self.sync(seed=[one], pending=[two]).json['keys'], [one, two])
        self.assertEqual(self.sync(seed=[two, one]).json['keys'], [one, two])
        self.assertEqual(self.sync(pending=[one]).json['keys'], [two, one])
        self.assertEqual(self.sync().json['keys'], [two, one])
        self.assertEqual(self.sync(exam='opic').json['keys'], [])
        self.identity['id'] = 'b'
        self.assertEqual(self.sync().status_code, 403)
        self.assertEqual(self.sync(account='b').json['keys'], [])

    def test_validation(self):
        for keys in (['opic:role:0'], ['transcript'], [None], ['toss:read:0'] * 1025):
            self.assertEqual(self.sync(pending=keys).status_code, 400)
        self.identity['guest_trial'] = True
        self.assertEqual(self.sync().status_code, 403)


    def test_survey_is_private_and_requires_a_complete_current_revision(self):
        path = '/api/studio/opic-survey'
        answers = [[3], [2], [0], [0, 1], [4], [1, 2], [0, 2]]
        data = dict(account='a', version=1, revision=0, answers=answers)
        self.assertIsNone(self.client.get(path).json['answers'])
        response = self.client.post(path, json=dict(data, transcript='never save', goal='AL'))
        self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
        self.assertEqual(response.json, dict(data, revision=1))
        self.assertEqual(self.client.get(path).json, response.json)
        self.identity['id'] = 'b'
        self.assertIsNone(self.client.get(path+'?owner=a').json['answers'])
        self.assertEqual(self.client.post(path, json=data).status_code, 403)
        self.identity['id'] = 'a'
        changed = [[0], *answers[1:]]
        self.assertEqual(self.client.post(path, json=dict(data, answers=changed)).status_code, 409)
        self.assertEqual(self.client.get(path).json['answers'], answers)
        saved = self.client.post(path, json=dict(data, answers=changed, revision=1)).json
        self.assertEqual(saved, dict(data, answers=changed, revision=2))
        self.assertEqual(self.client.post(path, json=saved).json, saved)
        self.db.execute("DELETE FROM students WHERE id='a'")
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM speaking_surveys').fetchone()[0], 0)

    def test_survey_rejects_unusable_data_and_other_roles(self):
        path = '/api/studio/opic-survey'
        valid = [[0]] * 7
        data = dict(account='a', version=1, revision=0, answers=valid)
        for invalid in (None, [], valid[:-1], [[0,1], *valid[1:]], [[True], *valid[1:]],
                        [*valid[:3], [5,1], *valid[4:]], [*valid[:-1], [5]], [*valid[:-1], [1,1]]):
            self.assertEqual(self.client.post(path, json=dict(data, answers=invalid)).status_code, 400)
        self.assertEqual(self.client.post(path, json=dict(data, version=2)).status_code, 400)
        self.assertIsNone(self.client.get(path).json['answers'])
        for role in ('instructor', 'review_scope'):
            with self.client.session_transaction() as sess:
                sess[role] = True
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(path, json=data).status_code, 403)
            with self.client.session_transaction() as sess:
                sess.clear()
        for flag in ('auth','review_request'):
            with patch.object(routes.context, flag, return_value=True):
                self.assertEqual(self.client.get(path).status_code, 403)
                self.assertEqual(self.client.post(path, json=data).status_code, 403)
        self.identity['guest_trial'] = True
        self.assertEqual(self.client.get(path).status_code, 403)
        self.identity = None
        self.assertEqual(self.client.post(path, json=data).status_code, 403)

    def test_intro_and_linked_role_play_remain_valid_through_estimation(self):
        from studio_speaking_estimate import full_mock
        from studio_speaking_results import TASKS, exercise
        from studio_question_rules import fields_for
        with self.assertRaises(ValueError):
            fields_for(dict(reviewed=True, prompt='Describe your school.'), 'opic:intro#0')
        for key in ('opic:topic:recycling:0#2', 'opic:role:0#2'):
            self.assertEqual(exercise(dict(id=key), 'opic')['id'], key)
        intro, desc, routine, past, ask, solve, related, compare, opinion = TASKS['opic']
        roles = [ask, solve, related, compare, opinion]
        regular = [intro] + [desc, routine, past]*3 + roles
        legacy = [intro] + [desc, routine, past]*2 + roles
        def check(tasks):
            return full_mock(dict(exam='opic', items=[
                dict(task=t, question='Practice question', transcript='Answer', context='') for t in tasks]))
        for form in (regular, regular[:12], legacy):
            self.assertEqual(len(check(form)['items']), len(form))
        with self.assertRaises(ValueError):
            check(regular[:10]+[solve, ask])
