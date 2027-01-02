import sqlite3
import unittest
from flask import Flask, jsonify, request, session
from studio_shadow_practice import register_shadow_practice
from studio_items import studio_save


class ShadowPracticeTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)')
        self.app = Flask(__name__)
        self.app.secret_key = 'synthetic-test-secret'
        register_shadow_practice(self.app, db=lambda: self.db, body=lambda: request.get_json(),
                                 error=lambda message, status=400: (jsonify(error=message), status),
                                 reader_library_owner=lambda: session.get('owner'))
        self.client = self.app.test_client()

    # Use a deferred getter; request is only available inside the route.
    def login(self, owner):
        with self.client.session_transaction() as s:
            s['owner'] = owner

    def post(self, account, **fields):
        return self.client.post('/api/studio/shadow-practice', json=dict(account=account, **fields))

    def test_isolation_duplicate_and_delete(self):
        self.assertEqual(self.client.get('/api/studio/shadow-practice').status_code, 403)
        self.login('student-a')
        entry = dict(action='add', text='We came across a garden.', title='A walk', source='Page 1')
        response = self.post('student:student-a', **entry)
        self.assertEqual(response.status_code, 200)
        ident = response.json['id']
        self.assertFalse(response.json['saved'])
        self.assertEqual(self.post('student:student-a', **entry).json, dict(id=ident, saved=True))
        self.assertEqual(len(self.client.get('/api/studio/shadow-practice').json['items']), 1)
        self.login('student-b')
        self.assertEqual(self.client.get('/api/studio/shadow-practice').json['items'], [])
        self.assertEqual(self.post('student:student-b', action='delete', id=ident).status_code, 404)
        self.assertEqual(self.post('student:student-a', **entry).status_code, 403)
        self.login('teacher')
        self.assertEqual(self.client.get('/api/studio/shadow-practice').json['items'], [])
        self.assertEqual(self.post('teacher', **entry).status_code, 200)
        self.login('student-a')
        self.assertEqual(self.post('student:student-a', action='delete', id=ident).status_code, 200)
        self.assertEqual(self.client.get('/api/studio/shadow-practice').json['items'], [])
        self.login('teacher')
        self.assertEqual(len(self.client.get('/api/studio/shadow-practice').json['items']), 1)

    def test_text_only_and_validation(self):
        self.login('student-a')
        for value in ('', '한글만', 'a'*6001):
            self.assertEqual(self.post('student:student-a', action='add', text=value).status_code, 400)
        response = self.post('student:student-a', action='add', text='Read this.', audio='ignored', transcript='ignored')
        self.assertEqual(response.status_code, 200)
        row = self.client.get('/api/studio/shadow-practice').json['items'][0]
        self.assertNotIn('audio', row)
        self.assertNotIn('transcript', row)
        studio_save(self.db, 'scrap', 'student-a', {'text':'Keep this'})
        self.db.commit()
        self.assertEqual(len(self.client.get('/api/studio/shadow-practice').json['items']), 1)
