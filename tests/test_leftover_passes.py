import json
import sqlite3
import unittest
from datetime import datetime, timedelta

import studio_certificates as certificates
import studio_operations as operations
import studio_passes as passes


class LeftoverPasses(unittest.TestCase):
    """A returned part of a longer pass books one shorter lesson. Whole passes are never split."""

    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE pass_orders(id TEXT,student_id TEXT,duration INTEGER,quantity INTEGER,remaining INTEGER,
                amount INTEGER,status TEXT,created REAL,validity_weeks INTEGER,validity_start_at REAL,
                expires_at REAL,validity_deadline REAL);
            CREATE TABLE bookings(id TEXT,student_id TEXT,status TEXT,date TEXT,start TEXT,end TEXT,
                duration INTEGER,pass_order TEXT,pass_allocations TEXT);""")

    def add(self, ident, duration, remaining, quantity=8, expires=None):
        self.c.execute('INSERT INTO pass_orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (ident, 'owner', duration, quantity, remaining, 100000, 'paid', 1, None, None, expires, None))

    def left(self, ident):
        return self.c.execute('SELECT remaining FROM pass_orders WHERE id=?', (ident,)).fetchone()[0]

    def booking(self, duration, alloc):
        return dict(student_id='owner', duration=duration, pass_order=alloc[0][0], pass_allocations=json.dumps(alloc))

    def valid(self, row):
        orders = {r[0]: (r[1], r[2]) for r in self.c.execute('SELECT id,student_id,duration FROM pass_orders')}
        return operations._valid_booking_allocation(orders, 'owner', row['duration'], row['pass_order'], row['pass_allocations'])

    def test_half_of_a_50_minute_pass_books_one_25_minute_lesson(self):
        self.add('fifty', 50, 4.5)
        alloc = passes.debit_pass(self.c, 'owner', 25, 'paid')
        self.assertEqual((alloc, self.left('fifty')), ([['fifty', 0.5]], 4))
        row = self.booking(25, alloc)
        self.assertTrue(self.valid(row))
        self.assertEqual(certificates.allocation_share(row, {'fifty'}), 1)
        self.assertEqual(certificates.allocation_share(row, {'other'}), 0)
        with self.assertRaises(ValueError):
            passes.debit_pass(self.c, 'owner', 25, 'paid')
        self.assertEqual((passes.refund_pass(self.c, row, 1), self.left('fifty')), (0.5, 4.5))

    def test_half_of_a_100_minute_pass_books_50_and_is_never_split_further(self):
        self.add('hundred', 100, 0.5)
        with self.assertRaises(ValueError):
            passes.debit_pass(self.c, 'owner', 25, 'paid')
        alloc = passes.debit_pass(self.c, 'owner', 50, 'paid')
        self.assertEqual(alloc, [['hundred', 0.5]])
        # A late cancellation of that lesson has no smaller unit to return.
        self.assertEqual((passes.refund_pass(self.c, self.booking(50, alloc), 0.5), self.left('hundred')), (0, 0))
        self.assertEqual((passes.refund_pass(self.c, self.booking(50, alloc), 1), self.left('hundred')), (0.5, 0.5))

    def test_matching_passes_go_first_and_halves_still_combine(self):
        self.add('fifty', 50, 0.5)
        self.add('short', 25, 1)
        self.assertEqual(passes.debit_pass(self.c, 'owner', 25, 'paid'), [['short', 1]])
        self.add('second', 50, 0.5)
        self.assertEqual(passes.debit_pass(self.c, 'owner', 50, 'paid'), [['fifty', 0.5], ['second', 0.5]])

    def test_whichever_expires_first_is_used_first(self):
        now = datetime.now()
        soon, later = ((now + timedelta(days=d)).timestamp() for d in (5, 40))
        self.add('fifty', 50, 2.5, expires=soon)
        self.add('short', 25, 1, expires=later)
        self.assertEqual(passes.debit_pass(self.c, 'owner', 25, 'paid'), [['fifty', 0.5]])
        self.assertEqual(passes.debit_pass(self.c, 'owner', 25, 'paid'), [['short', 1]])
        self.c.execute("UPDATE pass_orders SET remaining=CASE id WHEN 'fifty' THEN 2.5 ELSE 1 END,expires_at=CASE id WHEN 'fifty' THEN ? ELSE ? END", (later, soon))
        self.assertEqual(passes.debit_pass(self.c, 'owner', 25, 'paid'), [['short', 1]])
        # A pass that has not started yet has no end date, so a dated half goes first.
        self.c.execute("UPDATE pass_orders SET remaining=1,expires_at=NULL WHERE id='short'")
        self.assertEqual(passes.debit_pass(self.c, 'owner', 25, 'paid'), [['fifty', 0.5]])

    def test_the_student_can_choose_another_usable_pass(self):
        now = datetime.now()
        soon, later = ((now + timedelta(days=d)).timestamp() for d in (5, 40))
        self.add('fifty', 50, 2.5, expires=soon)
        self.add('short', 25, 1, expires=later)
        debit = lambda chosen, n=25: passes.debit_pass(self.c, 'owner', n, 'paid', None, chosen)
        self.assertEqual(debit('short'), [['short', 1]])
        self.assertEqual(debit('fifty'), [['fifty', 0.5]])
        for spent in ('short', 'fifty', 'missing'):
            with self.assertRaises(ValueError):
                debit(spent)
        self.assertEqual((self.left('fifty'), self.left('short')), (2, 0))

    def test_expiry_and_invalid_allocations(self):
        soon = (datetime.now() + timedelta(days=2)).timestamp()
        self.add('fifty', 50, 0.5, expires=soon)
        self.assertTrue(passes.lesson_orders(self.c, 'owner', 25, 'paid', soon)[0])
        self.assertFalse(passes.lesson_orders(self.c, 'owner', 25, 'paid', soon + 60)[0])
        self.assertFalse(self.valid(self.booking(25, [['fifty', 1]])))
        self.assertFalse(self.valid(self.booking(50, [['fifty', 0.5]])))
        self.assertFalse(self.valid(self.booking(100, [['fifty', 1]])))


if __name__ == '__main__':
    unittest.main()
