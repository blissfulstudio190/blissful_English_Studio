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
        routes.register_routes(app)
        self.client = app.test_client()
        conn = sqlite3.connect(':memory:', isolation_level=None)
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
