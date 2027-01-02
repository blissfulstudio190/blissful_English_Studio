"""The practice notebook's route: session owner, private responses and the shared source check."""
import contextlib
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, jsonify, request, session
from studio_shadow_practice import register_shadow_practice

URL = '/api/studio/shadow-practice'


class ShadowPracticeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'practice.db'

        @contextlib.contextmanager
        def db():
            c = sqlite3.connect(path, timeout=15, isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()
        with db() as c:
            c.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)')
            c.execute('CREATE TABLE reader_library(id TEXT, owner TEXT, expires REAL)')
            c.execute("INSERT INTO reader_library VALUES('doc','student-a',NULL)")
        self.db = db
        self.app = Flask(__name__)
        self.app.secret_key = 'synthetic-test-secret'
        # Use a deferred getter; request is only available inside the route.
        register_shadow_practice(self.app, db=db, body=lambda: request.get_json(),
                                 error=lambda message, status=400: (jsonify(error=message), status),
                                 reader_library_owner=lambda: session.get('owner'),
                                 now=lambda: datetime.now(timezone(timedelta(hours=9))))
        self.client = self.app.test_client()
        self.entry = dict(action='add', text='We came across a garden.', source_title='A walk',
                          source_kind='reader', source_id='doc', source_page=1)

    def login(self, owner, client=None):
        with (client or self.client).session_transaction() as s:
            s['owner'] = owner

    def post(self, account, **fields):
        return self.client.post(URL, json=dict(account=account, **fields))

    def items(self, query=''):
        return self.client.get(URL + query).json['items']

    def test_isolation_duplicate_progress_and_delete(self):
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertEqual(self.post('student:student-a', **self.entry).status_code, 403)
        self.login('student-a')
        response = self.post('student:student-a', **self.entry)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        ident = response.json['id']
        self.assertEqual(self.post('student:student-a', **dict(self.entry, source_title='New name')).json, dict(id=ident, saved=True))
        self.assertEqual(self.post('student:student-a', action='progress', id=ident, practiced=True).json['item']['status'], 'active')
        # The same account on a second device reads the saved state.
        other = self.app.test_client()
        self.login('student-a', other)
        self.assertEqual(other.get(URL).json['items'][0]['status'], 'active')
        self.assertEqual(len(self.items('?period=today')), 1)
        self.assertEqual(self.client.get(URL + '?period=never').status_code, 400)
        self.login('student-b')
        self.assertEqual(self.items(), [])
        self.assertEqual(self.post('student:student-b', action='delete', id=ident).status_code, 404)
        self.assertEqual(self.post('student:student-a', **self.entry).status_code, 403)
        # Another account's document cannot be named as a source.
        self.assertEqual(self.post('student:student-b', **self.entry).status_code, 404)
        self.login('teacher')
        self.assertEqual(self.items(), [])
        self.assertEqual(self.post('teacher', action='add', text='A teacher reads aloud.').status_code, 200)
        self.login('student-a')
        with self.db() as c:
            c.execute('DELETE FROM reader_library')
        row, = self.items()
        self.assertEqual((row['text'], row['source_title']), (self.entry['text'], 'A walk'))
        self.assertEqual(self.post('student:student-a', action='delete', id=ident).status_code, 200)
        self.assertEqual(self.items(), [])

    def test_simultaneous_adds_keep_one_copy(self):
        start, results = threading.Barrier(6), []

        def add():
            client = self.app.test_client()
            self.login('student-a', client)
            start.wait()
            results.append(client.post(URL, json=dict(self.entry, account='student:student-a')))
        threads = [threading.Thread(target=add) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual({r.status_code for r in results}, {200})
        self.assertEqual(len({r.json['id'] for r in results}), 1)
        self.login('student-a')
        self.assertEqual(len(self.items()), 1)

    def test_invalid_input(self):
        self.login('student-a')
        for data in (dict(text=''), dict(text='한글만'), dict(text='a' * 6001), dict(text='Fine.', source_kind='elsewhere')):
            self.assertEqual(self.post('student:student-a', action='add', **data).status_code, 400)
        self.assertEqual(self.items(), [])


if __name__ == '__main__':
    unittest.main()
