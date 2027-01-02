"""Synthetic task group behavior and access contracts without touching production."""
import sqlite3
import unittest
from contextlib import contextmanager

from flask import Flask, request, jsonify
from studio_items import studio_save, studio_read
from studio_learning_tasks import register_learning_task_routes


class TaskGroups(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        self.c.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)')
        @contextmanager
        def db():
            with self.c:
                yield self.c
        app = Flask(__name__)
        register_learning_task_routes(app, db=db, member_id=lambda: request.headers.get('Member'),
                                      body=lambda: request.get_json(), error=lambda msg, status: (jsonify(error=msg), status))
        self.client = app.test_client()

    def tearDown(self):
        self.c.close()

    def call(self, owner='a', **data):
        return self.client.open('/api/learning/tasks', headers={'Member': owner},
                                method='POST' if data else 'GET', json=data or None)

    def test_group_lifecycle_preserves_original_tasks_and_owner(self):
        legacy = studio_save(self.c, 'learning_task', 'a', dict(text='Old task', done=True, category='read', urgent=True))
        self.c.commit()
        group = self.call(action='group_add', name='English', color='#ABC123').json['groups'][0]
        ident = group['id']
        self.assertEqual(group['color'], '#abc123')
        self.assertEqual(self.call('b').json['groups'], [])
        self.assertEqual(self.call('').status_code, 403)
        self.assertEqual(self.call('b', action='add', text='Unauthorized', group_id=ident).status_code, 404)
        self.assertEqual(self.call('b', action='group_delete', id=ident).status_code, 404)
        self.assertEqual(self.call(action='group_edit', id=ident, name='Invalid', color='url(evil)').status_code, 400)
        self.assertEqual(self.call(action='group_edit', id=ident, name='Study', color='#112233').json['groups'][0]['name'], 'Study')
        second = self.call(action='group_add', name='Personal', color='#aabbcc').json['groups'][1]['id']
        self.assertEqual([g['id'] for g in self.call(action='group_move', id=second, step=-1).json['groups']], [second, ident])
        result = self.call(action='add', text='Read', group_id=ident, color='#654321', important=True)
        task = next(t for t in result.json['items'] if t['text']=='Read')
        self.assertEqual(task['group_id'], ident)
        self.assertEqual(task['color'], '#654321')
        self.assertTrue(task['important'])
        self.assertEqual(self.call(action='settings', id=task['id'], color='bad').status_code, 400)
        self.assertEqual(self.call(action='settings', id=task['id'], color=None).status_code, 200)
        self.assertEqual(self.call(action='move_group', id=legacy, group_id=ident).status_code, 200)
        self.call(action='delete', id=task['id'], undoable=True)
        self.assertEqual(self.call(action='group_delete', id=ident).status_code, 200)
        self.assertEqual(self.call(action='restore', id=task['id']).status_code, 200)
        items = {t['id']: t for t in self.call().json['items']}
        self.assertIsNone(items[task['id']]['group_id'])
        self.assertIsNone(items[task['id']]['color'])
        self.assertTrue(items[task['id']]['important'])
        self.assertTrue(items[legacy]['done'])
        self.assertTrue(items[legacy]['urgent'])
        self.assertEqual(items[legacy]['category'], 'read')
        self.assertIsNone(items[legacy]['group_id'])
        self.assertEqual(len(studio_read(self.c, 'learning_task', 'a')), 2)
