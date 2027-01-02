"""Regression tests for private-profile record transfer without importing the live app."""
import ast
import json
import logging
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest

import studio_order_policy as order_policy


def merge_function():
    tree = ast.parse((Path(__file__).resolve().parents[1] / 'studio_member_merge.py').read_text(encoding='utf-8'))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'merge_private_student_records')
    def studio_read(c, kind=None, owner=None):
        return [dict(json.loads(r['payload']), id=r['id'], kind=r['kind'], owner=r['owner'], created=r['created'])
                for r in c.execute('SELECT * FROM studio_items WHERE kind=? AND (? IS NULL OR owner=?)',(kind,owner,owner))]
    def studio_save(c, kind, owner, payload, ident):
        c.execute('UPDATE studio_items SET payload=? WHERE id=? AND owner=? AND kind=?',(json.dumps(payload),ident,owner,kind))
    ns = dict(order_policy=order_policy,studio_read=studio_read,studio_save=studio_save,app=SimpleNamespace(logger=logging.getLogger(__name__)))
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<merge>','exec'),ns)
    return ns['merge_private_student_records']


class PrivateStudentMergeTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE students(id TEXT PRIMARY KEY,name TEXT,email TEXT,phone TEXT,birth_date TEXT,password_hash TEXT);
            CREATE TABLE bookings(id TEXT PRIMARY KEY,student_id TEXT,name TEXT,email TEXT,phone TEXT,status TEXT);
            CREATE TABLE pass_orders(id TEXT PRIMARY KEY,student_id TEXT,status TEXT,remaining INTEGER);
            CREATE TABLE pass_adjustments(id TEXT PRIMARY KEY,student_id TEXT,delta INTEGER);
            CREATE TABLE studio_items(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,payload TEXT,created REAL);
            CREATE TABLE lesson_note_drafts(id TEXT PRIMARY KEY,owner TEXT,booking TEXT);
            CREATE TABLE account_tokens(student_id TEXT);
            CREATE TABLE student_remember_sessions(student_id TEXT);
            CREATE TABLE app_link_codes(student_id TEXT);
            CREATE TABLE app_devices(student_id TEXT);
            CREATE TABLE student_invitations(student_id TEXT);
            INSERT INTO students VALUES('private','Old','old.invalid','','2000-01-01','placeholder');
            INSERT INTO students VALUES('member','Current','member@example.com','123',NULL,'member-password');
            INSERT INTO pass_orders VALUES('old-pass','private','paid',3),('new-pass','member','paid',2);
            INSERT INTO bookings VALUES('old-booking','private','Old','old.invalid','','paid');
            INSERT INTO studio_items VALUES('private-note','teacher_profile_note','private','{"text":"private"}',1);
            INSERT INTO studio_items VALUES('public-note','note','private','{"text":"lesson"}',2);
            INSERT INTO studio_items VALUES('existing-note','note','member','{"text":"existing"}',3);
            INSERT INTO lesson_note_drafts VALUES('draft','private','old-booking');
            INSERT INTO student_invitations VALUES('private');
        """)
        self.merge = merge_function()

    def tearDown(self):
        self.c.close()

    def apply(self):
        self.merge(self.c,*[self.c.execute('SELECT * FROM students WHERE id=?',(i,)).fetchone() for i in ('private','member')])

    def test_transfer_preserves_balances_kinds_and_login(self):
        with self.c:
            self.apply()
        self.assertEqual(self.c.execute('SELECT SUM(remaining) FROM pass_orders WHERE student_id="member"').fetchone()[0],5)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM studio_items WHERE owner="member"').fetchone()[0],3)
        self.assertEqual(self.c.execute('SELECT kind FROM studio_items WHERE id="private-note"').fetchone()[0],'teacher_profile_note')
        self.assertEqual(self.c.execute('SELECT password_hash,birth_date FROM students WHERE id="member"').fetchone()[:],('member-password','2000-01-01'))
        self.assertEqual(self.c.execute('SELECT student_id,email FROM bookings').fetchone()[:],('member','member@example.com'))
        self.assertEqual(self.c.execute('SELECT owner FROM lesson_note_drafts').fetchone()[0],'member')
        self.assertIsNone(self.c.execute('SELECT * FROM students WHERE id="private"').fetchone())

    def test_pending_payment_does_not_transfer(self):
        self.c.execute('UPDATE pass_orders SET status="processing" WHERE id="old-pass"')
        self.c.commit()
        with self.assertRaises(ValueError), self.c:
            self.apply()
        self.assertEqual(self.c.execute('SELECT student_id FROM pass_orders WHERE id="old-pass"').fetchone()[0],'private')

    def test_unsettled_card_and_booking_keep_their_original_owner(self):
        for table, ident, status in [('pass_orders','old-pass','card_pending'),
                                     ('bookings','old-booking','review')]:
            with self.subTest(status=status), self.assertRaises(ValueError), self.c:
                self.c.execute(f'UPDATE {table} SET status=? WHERE id=?', (status,ident))
                self.apply()
            self.assertEqual(self.c.execute(f'SELECT student_id FROM {table} WHERE id=?',(ident,)).fetchone()[0],'private')

    def test_unhandled_records_roll_back_everything(self):
        self.c.execute('CREATE TABLE future_records(owner TEXT)')
        self.c.execute('INSERT INTO future_records VALUES("private")')
        self.c.commit()
        with self.assertRaises(ValueError), self.c:
            self.apply()
        self.assertEqual(self.c.execute('SELECT student_id FROM pass_orders WHERE id="old-pass"').fetchone()[0],'private')
        self.assertEqual(self.c.execute('SELECT owner FROM studio_items WHERE id="private-note"').fetchone()[0],'private')
        self.assertIsNotNone(self.c.execute('SELECT * FROM students WHERE id="private"').fetchone())


if __name__ == '__main__':
    unittest.main()
