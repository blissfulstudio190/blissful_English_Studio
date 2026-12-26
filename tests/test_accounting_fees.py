"""Card fee estimates and their replacement by real payouts, with synthetic payments only."""
import sqlite3
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

import studio_accounting as a
import studio_accounting_fees as fees
import studio_accounting_import as imports
from test_accounting_import import workbook


class CardFees(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        a.init(self.c)
        self.now = datetime(2027, 1, 20, 12, tzinfo=ZoneInfo('Asia/Seoul'))
        self.c.executescript("""
        CREATE TABLE students(id TEXT, name TEXT);
        INSERT INTO students VALUES ('s','Kim Sample');
        CREATE TABLE pass_orders(id TEXT, student_id TEXT,duration INTEGER,quantity INTEGER,remaining REAL,amount INTEGER,status TEXT,created REAL,expires_at REAL,paymentKey TEXT,payment_method TEXT,bank_reference TEXT);
        CREATE TABLE pass_refund_events(order_id TEXT,action TEXT,amount INTEGER,created REAL,prior_status TEXT,id INTEGER);
        CREATE TABLE bookings(id TEXT,student_id TEXT,date TEXT,end TEXT,duration INTEGER,status TEXT,pass_order TEXT,pass_allocations TEXT);
        """)

    def pay(self, ident, day, amount, method='Card'):
        stamp = datetime.fromisoformat(day + 'T12:00').replace(tzinfo=self.now.tzinfo).timestamp()
        self.c.execute("INSERT INTO pass_orders VALUES(?,'s',50,4,4,?,'paid',?,?,'key',NULL,NULL)", (ident, amount, stamp, stamp+9e6))
        self.c.execute('INSERT INTO accounting_payments VALUES(?,?,?,1)', (ident, stamp, method))

    def totals(self, month='2026-12'):
        start, end = a.period(month, 'month', self.now.date())
        report = a.snapshot(self.c, start, end, self.now)
        self.assertEqual(report['monthly'].get(month, 0), report['totals']['cash_surplus'])
        return report['totals']

    def payout(self, day, amount, reference, **extra):
        entry = a.entry(dict(kind='settlement', day=day, amount=amount, reference=reference, **extra), self.now.date())
        a.record_entry(self.c, reference, entry, self.now)
        return entry['fees']

    def test_estimates_follow_the_dated_rate_and_only_card_payments(self):
        self.pay('early', '2026-12-10', 100000)
        self.pay('one', '2026-12-16', 360000)
        self.pay('bank', '2026-12-17', 500000, 'Bank transfer')
        self.pay('next', '2027-01-10', 100000)
        self.assertEqual(self.totals()['estimated_fees'], 8280)
        self.assertEqual(self.totals()['cash_surplus'], 960000 - 8280)
        fees.change_rate(self.c, dict(start='2027-01-01', rate=40))
        self.assertEqual((self.totals()['fees'], self.totals('2027-01')['fees']), (8280, 400))
        fees.change_rate(self.c, dict(start='2027-01-01', remove=True))
        self.assertEqual(self.totals('2027-01')['fees'], 2300)
        for bad in (dict(start='2027-01-01', rate=1001), dict(start='2027-1-1', rate=1), dict(start='2027-01-01', rate=2.3)):
            with self.assertRaises(ValueError):
                fees.change_rate(self.c, bad)

    def test_deleted_starting_rate_does_not_come_back_on_restart(self):
        fees.change_rate(self.c, dict(start='2026-12-14', remove=True))
        a.init(self.c)
        self.assertEqual(fees.rates(self.c), [])

    def test_payout_replaces_the_estimate_and_deleting_it_restores_the_estimate(self):
        self.pay('one', '2026-12-16', 360000)
        self.pay('two', '2026-12-21', 24000)
        self.pay('three', '2026-12-21', 370000)
        self.assertEqual(self.payout('2026-12-18', 351792, 'bc'), 8208)
        self.assertEqual(self.payout('2026-12-23', 384938, 'hyundai'), 9062)
        totals = self.totals()
        self.assertEqual((totals['fees'], totals['estimated_fees'], totals['net_receipts']), (17270, 0, 754000))
        self.c.execute("UPDATE accounting_entries SET voided=1 WHERE id='bc'")
        self.assertEqual(self.totals()['estimated_fees'], 8280)

    def test_unmatched_payout_never_links_and_a_typed_fee_is_not_counted_twice(self):
        self.pay('one', '2026-12-16', 360000)
        self.assertEqual(self.payout('2026-12-18', 200000, 'other'), 0)
        self.assertEqual(self.totals()['fees'], 8280)
        self.assertEqual(self.payout('2026-12-19', 100000, 'typed', fees=8000), 8000)
        self.assertEqual((self.totals()['fees'], self.totals()['estimated_fees']), (8280, 280))

    def test_fee_refund_lowers_fees_and_is_not_income(self):
        self.pay('next', '2027-01-10', 100000)
        self.assertEqual(self.payout('2027-01-15', 6768, 'refund', description='비씨카드 수수료 환급'), -6768)
        totals = self.totals('2027-01')
        self.assertEqual((totals['fees'], totals['net_receipts'], totals['cash_surplus']), (2300-6768, 100000, 104468))
        with self.assertRaises(ValueError):
            a.entry(dict(kind='settlement', day='2027-01-15', amount=10, reference='x', fees=-5), self.now.date())

    def test_upload_shows_and_saves_the_real_fee(self):
        self.pay('one', '2026-12-16', 360000)
        rows = imports.preview(self.c, workbook([[date(2026, 12, 18), None, 351792, '비씨카드']]), self.now)['rows']
        self.assertEqual((rows[0]['kind'], rows[0]['fees']), ('settlement', 8208))
        imports.save(self.c, dict(import_id='a'*32, entries=rows), self.now)
        self.assertEqual((self.totals()['fees'], self.totals()['estimated_fees']), (8208, 0))
        imports.undo(self.c, dict(import_id='a'*32), self.now)
        self.assertEqual(self.totals()['fees'], 8280)


if __name__ == '__main__':
    unittest.main()
