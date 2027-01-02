"""Dependency-free contracts for the private practice notebook."""
import sqlite3
import unittest
from studio_items import StudioActionError, studio_save
from studio_shadow_practice import practice_items, update_practice


class ShadowPracticeContracts(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)')
        self.entry = dict(action='add', text='Read this sentence.', title='A walk', source='Page 1')

    def update(self, owner, account, **fields):
        with self.db:
            return update_practice(self.db, owner, dict(account=account, **fields))

    def test_owner_dedup_and_delete(self):
        with self.assertRaises(StudioActionError):
            practice_items(self.db, None)
        first = self.update('a', 'student:a', **self.entry)
        self.assertFalse(first['saved'])
        self.assertEqual(self.update('a', 'student:a', **self.entry), dict(id=first['id'], saved=True))
        self.assertEqual(practice_items(self.db, 'b'), [])
        with self.assertRaises(StudioActionError):
            self.update('b', 'student:b', action='delete', id=first['id'])
        with self.assertRaises(StudioActionError):
            self.update('b', 'student:a', **self.entry)
        self.update('teacher', 'teacher', **self.entry)
        self.update('a', 'student:a', action='delete', id=first['id'])
        self.assertEqual(practice_items(self.db, 'a'), [])
        self.assertEqual(len(practice_items(self.db, 'teacher')), 1)

    def test_text_only_and_existing_records(self):
        for value in ('', '한글만', 'a'*6001):
            with self.assertRaises(ValueError):
                self.update('a', 'student:a', action='add', text=value)
        self.update('a','student:a',**self.entry,audio='ignored',transcript='ignored')
        row=practice_items(self.db,'a')[0]
        self.assertNotIn('audio',row)
        self.assertNotIn('transcript',row)
        studio_save(self.db,'scrap','a',{'text':'Keep this'})
        self.db.commit()
        self.assertEqual(len(practice_items(self.db,'a')),1)
