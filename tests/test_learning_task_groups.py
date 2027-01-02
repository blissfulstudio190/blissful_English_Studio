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

    def test_completed_history_is_bounded_and_private(self):
        group = self.call(action='group_add', name='Study', color='#ffffff').json['groups'][0]['id']
        for i in range(12):
            studio_save(self.c, 'learning_task', 'a', dict(text=f'Finished {i}', group_id=group, done=True,
                        completed_at=f'2026-12-01T12:{i:02d}:00+09:00'), f'finished-{i}')
        studio_save(self.c, 'learning_task', 'a', dict(text='Pending', group_id=group, done=False))
        studio_save(self.c, 'learning_task', 'b', dict(text='Private', done=True))
        self.c.commit()
        def get(query='', owner='a'):
            return self.client.get('/api/learning/tasks'+query, headers={'Member': owner})
        snapshot = get('?compact=1').json
        self.assertEqual(len(snapshot['items']), 6)
        self.assertEqual(snapshot['history'][group]['count'], 12)
        self.assertEqual(len(get().json['items']), 13)  # legacy callers unchanged
        version = snapshot['history'][group]['version']
        page = get(f'?history_group={group}&after=finished-7&version={version}').json
        self.assertEqual([r['id'] for r in page['items']], [f'finished-{i}' for i in range(6,1,-1)])
        self.assertFalse(page['reset'])
        tail = get(f'?history_group={group}&after=finished-2&version={version}').json
        self.assertEqual([r['id'] for r in tail['items']], ['finished-1','finished-0'])
        self.assertEqual(get(f'?history_group={group}', 'b').status_code, 404)
        self.assertEqual(get(f'?history_group={group}', '').status_code, 403)
        self.assertEqual(get('?compact=1&history_limits=bad').status_code, 400)
        # A stale cursor is restarted, never used to skip rows after a concurrent edit.
        self.call(action='reopen', id='finished-7')
        reset = get(f'?history_group={group}&after=finished-7&version={version}').json
        self.assertTrue(reset['reset'])
        self.assertEqual(reset['history']['count'], 11)
        self.assertEqual(len(reset['items']), 5)

    def test_reordering_pending_tasks_retains_completed_slots(self):
        tasks = []
        for i in range(3):
            ident = studio_save(self.c, 'learning_task', 'a', dict(text=f'Task {i}', position=i, done=i==1))
            tasks.append(ident)
        self.c.commit()
        result = self.call(action='reorder', ids=[tasks[2], tasks[0]])
        self.assertEqual(result.status_code, 200)
        result = self.call(action='reopen', id=tasks[1])
        rows = sorted(result.json['items'], key=lambda r:r['position'])
        self.assertEqual([r['id'] for r in rows], [tasks[2], tasks[1], tasks[0]])
        self.assertFalse(rows[1]['done'])
