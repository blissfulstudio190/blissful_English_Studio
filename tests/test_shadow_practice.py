"""Dependency-free contracts for the private practice notebook."""
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio_items import StudioActionError, studio_save
from studio_shadow_practice import LIMIT, practice_items, practice_review_cohorts, update_practice

KST = timezone(timedelta(hours=9))
TABLE = 'CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)'


def origin(db, owner, data, restricted):
    return {k: data[k] for k in ('source_kind', 'source_id') if k in data}


class ShadowPracticeContracts(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute(TABLE)
        self.today = datetime.now(KST)
        self.entry = dict(action='add', text='Read this sentence. Then read it again.', source_title='A walk',
                          source_kind='reader', source_id='doc')

    def update(self, owner='a', account=None, days=0, **fields):
        with self.db:
            return update_practice(self.db, owner, dict(account=account or 'student:' + owner, **fields),
                                   self.today + timedelta(days=days), origin)

    def only(self, owner='a'):
        row, = practice_items(self.db, owner)
        return row

    def test_same_passage_is_saved_once_whatever_its_title_source_or_spacing(self):
        first = self.update(**self.entry)
        self.assertFalse(first['saved'])
        for change in (dict(), dict(source_title='Renamed document'), dict(source_kind='toofish', source_id='post'),
                       dict(text='  READ this\nsentence.  Then read it again. ')):
            self.assertEqual(self.update(**{**self.entry, **change}), dict(id=first['id'], saved=True))
        self.assertEqual(self.only()['source_title'], 'A walk')
        quoted = self.update(action='add', text='It’s a quiet day.')
        self.assertEqual(self.update(action='add', text="It's a quiet day.")['id'], quoted['id'])
        self.assertFalse(self.update(action='add', text='It is a quiet day.')['saved'])

    def test_accounts_never_reach_each_other(self):
        with self.assertRaises(StudioActionError):
            practice_items(self.db, None)
        ident = self.update(**self.entry)['id']
        self.assertEqual(practice_items(self.db, 'b'), [])
        for change in (dict(action='delete'), dict(action='rename', title='x'), dict(action='status', status='done'),
                       dict(action='progress', offset=1)):
            with self.assertRaises(StudioActionError) as caught:
                self.update('b', id=ident, **change)
            self.assertEqual(caught.exception.status, 404)
        # A page left open after another account signed in must not write.
        with self.assertRaises(StudioActionError) as caught:
            self.update('b', account='student:a', **self.entry)
        self.assertEqual(caught.exception.status, 403)
        self.update('teacher', account='teacher', **self.entry)
        self.update(action='delete', id=ident)
        self.assertEqual(practice_items(self.db, 'a'), [])
        self.assertEqual(len(practice_items(self.db, 'teacher')), 1)

    def test_progress_and_completion_from_two_devices(self):
        ident = self.update(**self.entry)['id']
        self.assertEqual((self.only()['status'], self.only()['offset']), ('new', 0))
        self.assertEqual(self.update(action='progress', id=ident, offset=20)['item']['status'], 'active')
        self.assertEqual(self.only()['offset'], 20)
        self.assertEqual(self.update(action='status', id=ident, status='done')['item']['offset'], 0)
        # A late position does not reopen a passage finished on the other device.
        self.assertEqual(self.update(action='progress', id=ident, offset=20, practiced=True)['item']['status'], 'done')
        self.assertEqual(self.update(action='status', id=ident, status='active')['item']['status'], 'active')
        self.update(action='rename', id=ident, title='My title')
        row = self.only()
        self.assertEqual((row['title'], row['source_title'], row['text']), ('My title', 'A walk', self.entry['text']))

    def test_validation(self):
        for value in ('', '한글만', 'a' * 6001, None, 3):
            with self.assertRaises(ValueError):
                self.update(action='add', text=value)
        ident = self.update(**self.entry, audio='ignored', transcript='ignored')['id']
        self.assertFalse({'audio', 'transcript'} & set(self.only()))
        for change in (dict(action='progress', offset=-1), dict(action='progress', offset=6000), dict(action='progress', offset=True),
                       dict(action='progress', practiced='yes'), dict(action='status', status='new'),
                       dict(action='rename', title='x' * 256), dict(action='other'), dict()):
            with self.assertRaises(ValueError):
                self.update(id=ident, **change)
        # Browser offsets count UTF-16 units, so a passage with emoji keeps its last position.
        emoji = self.update(action='add', text='🙂🙂🙂 Go on. Stop.')['id']
        self.assertEqual(self.update(action='progress', id=emoji, offset=14)['item']['offset'], 14)
        studio_save(self.db, 'scrap', 'a', {'text': 'Keep this'})
        self.assertEqual(len(practice_items(self.db, 'a')), 2)

    def test_full_notebook_still_finds_a_saved_passage(self):
        for i in range(LIMIT):
            self.update(action='add', text=f'Sentence number {i}.')
        with self.assertRaises(StudioActionError) as caught:
            self.update(action='add', text='One more.')
        self.assertEqual(caught.exception.status, 409)
        self.assertTrue(self.update(action='add', text='Sentence number 0.')['saved'])

    def test_review_path_counts_one_step_on_its_day(self):
        ident = self.update(**self.entry)['id']
        practise = lambda day: self.update(action='progress', id=ident, practiced=True, days=day)['item']['review_stage']
        # The day it was saved, and a second practice on the review day, add nothing.
        self.assertEqual([practise(day) for day in (0, 0, 1, 1, 5, 8, 8, 29, 59, 90)], [0, 0, 1, 1, 1, 2, 2, 3, 4, 4])
        cohorts = practice_review_cohorts(practice_items(self.db, 'a'), self.today.date())
        self.assertEqual(cohorts['all'], [0, 0, 0, 0, 1])
        self.assertEqual(len(practice_items(self.db, 'a', 'today', self.today.date())), sum(cohorts['today']))

    def test_simultaneous_requests_save_one_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'practice.db'
            with sqlite3.connect(path) as db:
                db.execute(TABLE)
            db.close()
            start, results = threading.Barrier(8), []

            def add():
                c = sqlite3.connect(path, timeout=15, isolation_level=None)
                c.row_factory = sqlite3.Row
                try:
                    start.wait()
                    c.execute('BEGIN IMMEDIATE')
                    results.append(update_practice(c, 'a', dict(self.entry, account='student:a'), self.today, origin))
                    c.execute('COMMIT')
                finally:
                    c.close()
            threads = [threading.Thread(target=add) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(len(results), 8)
            self.assertEqual(len({r['id'] for r in results}), 1)
            self.assertEqual(sum(not r['saved'] for r in results), 1)


if __name__ == '__main__':
    unittest.main()
