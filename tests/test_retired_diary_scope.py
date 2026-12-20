import sqlite3
import unittest
from datetime import datetime

from studio_diary_entries import journal_entries
from studio_diary_schema import ensure_diary_schema
from studio_diary_sharing import set_visibility


class JournalAudienceTests(unittest.TestCase):
    def test_old_direct_grant_never_makes_an_entry_public(self):
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            db.execute('CREATE TABLE diary_teacher_sharing(owner TEXT,day TEXT,shared_at TEXT)')
            day = '2026-12-12'
            db.execute("INSERT INTO diary_teacher_sharing VALUES('alice',?,?)", (day,day))
            ensure_diary_schema(db)
            db.execute("INSERT INTO private_diary(owner,day,original,updated) VALUES('alice',?,'My entry',?)", (day,day))
            entry = next(journal_entries(db, 'alice', day))
            self.assertEqual(entry['visibility'], 'private')
            self.assertEqual(entry['original'], 'My entry')
            self.assertEqual(list(journal_entries(db,'bob',day)), [])
            with self.assertRaises(ValueError):
                set_visibility(db, 'alice', day, 'teacher_only', False, datetime.now)
            for scope in ('member_only', 'public', 'private'):
                set_visibility(db, 'alice', day, scope, False, datetime.now)
                self.assertEqual(next(journal_entries(db,'alice',day))['visibility'],scope)
