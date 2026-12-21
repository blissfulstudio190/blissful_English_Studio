"""Durable queue tests with a disposable SQLite database and no real providers."""
import importlib.util
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

# Load only the queue, not the production application or its credentials.
spec = importlib.util.spec_from_file_location("invoice_queue_under_test",
    Path(__file__).resolve().parents[1] / "studio_invoice_queue.py")
queue = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"studio_request_context": types.ModuleType("studio_request_context")}):
    spec.loader.exec_module(queue)


class ProviderQueueTest(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:", isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE pass_orders(id TEXT PRIMARY KEY, display_number TEXT, status TEXT);
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY, kind TEXT, source TEXT, message TEXT, created REAL);
        """)
        queue.install(self.c)
        self.now = 10_000

    def tearDown(self):
        self.c.close()

    def add(self, order_id, provider):
        self.c.execute("INSERT INTO pass_orders VALUES(?,?,?)", (order_id, order_id, 'card_pending'))
        queue.enqueue(self.c, order_id, order_id+'_binding', self.now, '01000000000', provider=provider)

    def eligible(self, c, job, now):
        status = c.execute("SELECT status FROM pass_orders WHERE id=?", (job['order_id'],)).fetchone()[0]
        return 'valid' if status == 'card_pending' else 'stopped'

    def state(self, order_id):
        return self.c.execute("SELECT state FROM card_invoice_jobs WHERE order_id=?", (order_id,)).fetchone()[0]

    def event(self, event, delivery, claim='', provider='playwright'):
        result = queue.transition(self.c, event, delivery, claim, self.now+2, self.eligible, provider=provider)
        if self.c.in_transaction:
            self.c.rollback()
        return result

    def test_only_selected_provider_can_claim_or_send(self):
        self.add("old", "macrodroid")
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        self.assertEqual(self.state('old'), 'queued')
        self.assertIsNone(self.event('claim', delivery, provider='macrodroid'))
        claim = self.event('claim', delivery)
        self.assertTrue(claim)
        self.assertIsNone(self.event('authorize', delivery, claim, provider='macrodroid'))
        self.assertTrue(self.event('authorize', delivery, claim))
        self.assertIsNone(self.event('authorize', delivery, claim))
        self.assertTrue(self.event('sent', delivery, claim))
        self.assertTrue(self.event('sent', delivery, claim))
        self.assertEqual(self.state('new'), 'sent')
        self.assertEqual(self.state('old'), 'queued')

    def test_cancel_between_claim_and_authorize(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.c.execute("UPDATE pass_orders SET status='cancelled' WHERE id='new'")
        self.assertIsNone(self.event('authorize', delivery, claim))
        self.assertEqual(self.state("new"), "stopped")

    def test_preflight_failure_is_terminal(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.assertTrue(self.event('failed', delivery, claim))
        self.assertEqual(self.state("new"), "failed")
        self.assertIsNone(queue._next(self.c, self.now+50, self.eligible, provider='playwright'))

    def test_post_authorization_ambiguity_never_retries(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.assertTrue(self.event('authorize', delivery, claim))
        self.assertIsNone(self.event('failed', delivery, claim))
        self.assertTrue(self.event('review', delivery, claim))
        self.assertEqual(self.state("new"), "review")
        self.assertIsNone(queue._next(self.c, self.now+1000, self.eligible, provider='playwright'))
        self.assertTrue(self.event('sent', delivery, claim))

    def test_old_database_defaults_to_macro(self):
        self.c.execute("DROP TABLE card_invoice_jobs")
        self.c.execute("""CREATE TABLE card_invoice_jobs(order_id TEXT PRIMARY KEY, binding TEXT NOT NULL UNIQUE,
            created REAL NOT NULL, state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
            delivery TEXT UNIQUE, claim TEXT, deadline REAL NOT NULL DEFAULT 0, sent_at REAL, recipient_phone TEXT)""")
        self.c.execute("INSERT INTO card_invoice_jobs(order_id,binding,created) VALUES('a','b',1)")
        queue.install(self.c)
        self.assertEqual(self.c.execute("SELECT provider FROM card_invoice_jobs").fetchone()[0], 'macrodroid')


if __name__ == "__main__":
    unittest.main()
