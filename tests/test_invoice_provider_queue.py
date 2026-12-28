"""Durable queue tests with a disposable SQLite database and no real providers."""
from contextlib import contextmanager
import importlib.util
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from studio_notification_state import (invoice_notice_key, record_teacher_notice,
    record_order_notice, teacher_notice_dispatchable, teacher_event_title)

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
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, detail TEXT, created REAL);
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

    def test_student_resend_only_follows_a_failure_before_the_final_click(self):
        self.add("new", "playwright")
        self.c.execute("UPDATE card_invoice_jobs SET invoice_code='CODE'")
        def resend(now=self.now+60):
            return queue.resend(self.c, 'new', now, self.eligible, 'playwright')
        for state in ('queued', 'offered', 'claimed', 'sending', 'sent', 'review', 'stopped'):
            self.c.execute("UPDATE card_invoice_jobs SET state=?", (state,))
            self.assertFalse(resend(), state)
        self.c.execute("UPDATE card_invoice_jobs SET state='failed',provider='manual'")
        self.assertFalse(resend())
        self.c.execute("UPDATE card_invoice_jobs SET provider='playwright',attempts=4")
        self.assertFalse(resend(self.now+queue.ORDER_WINDOW-60))
        self.assertTrue(resend())
        delivery = queue._next(self.c, self.now+61, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.assertTrue(self.event('failed', delivery, claim))
        self.assertIsNotNone(self.c.execute("SELECT 1 FROM teacher_notice_events WHERE id=?",
                                            (invoice_notice_key('failed', 'new'),)).fetchone())
        self.assertFalse(resend())

    def test_cancel_between_claim_and_authorize(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.c.execute("UPDATE pass_orders SET status='cancelled' WHERE id='new'")
        self.assertIsNone(self.event('authorize', delivery, claim))
        self.assertEqual(self.state("new"), "stopped")

    def test_shared_cancellation_policy_and_replacement(self):
        for phase in ('queued', 'offered', 'claimed', 'failed', 'stopped', 'sending', 'review', 'sent'):
            direct = phase in ('queued', 'offered', 'claimed', 'failed', 'stopped')
            actions = queue.student_checkout_fields(phase)
            self.assertEqual(actions['can_cancel_card'], direct)
            self.assertEqual(actions['can_request_card_cancel'], not direct)
            blocked = queue.student_checkout_fields(phase, unpaid=False)
            self.assertFalse(blocked['can_cancel_card'] or blocked['can_request_card_cancel'])
            self.assertEqual(queue.can_request_cancel(phase), not direct)
            self.assertEqual(queue.can_resolve_cancel(phase), phase in ('review', 'sent'))
        self.assertTrue(queue.student_checkout_fields(None)['can_cancel_card'])
        self.assertFalse(queue.student_checkout_fields(None, unpaid=False)['can_cancel_card'])
        self.assertTrue(queue.stop_before_cancel(self.c, 'legacy', None))
        for provider in ('macrodroid', 'playwright'):
            ident = provider + '-old'
            self.add(ident, provider)
            delivery = queue._next(self.c, self.now+1, self.eligible, provider=provider)
            claim = self.event('claim', delivery, provider=provider)
            self.assertTrue(queue.stop_before_cancel(self.c, ident, 'claimed'))
            self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id=?", (ident,))
            self.assertIsNone(self.event('authorize', delivery, claim, provider=provider))
            self.assertEqual(self.state(ident), 'stopped')
            replacement = provider + '-new'
            self.add(replacement, provider)
            new_delivery = queue._next(self.c, self.now+2, self.eligible, provider=provider)
            self.assertNotEqual(delivery, new_delivery)
            new_claim = queue.transition(self.c, 'claim', new_delivery, '', self.now+3,
                                         self.eligible, provider=provider)
            self.assertTrue(queue.transition(self.c, 'authorize', new_delivery, new_claim, self.now+4,
                                             self.eligible, provider=provider))
            self.assertFalse(queue.stop_before_cancel(self.c, replacement, 'sending'))
            self.assertTrue(queue.transition(self.c, 'sent', new_delivery, new_claim, self.now+5,
                                             self.eligible, provider=provider))

    def test_completed_or_superseded_retry_notice_stays_history_not_push(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.assertTrue(self.event('retry', delivery, claim))
        key = invoice_notice_key('browser-retry-1', 'new')
        self.assertTrue(teacher_notice_dispatchable(self.c, {'id':key}))
        self.c.execute("UPDATE card_invoice_jobs SET attempts=2 WHERE order_id='new'")
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':key}))
        self.c.execute("UPDATE card_invoice_jobs SET attempts=1 WHERE order_id='new'")
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='new'")
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':key}))
        self.assertIsNotNone(self.c.execute("SELECT 1 FROM teacher_notice_events WHERE id=?", (key,)).fetchone())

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

    def test_transient_failure_retries_three_times_and_notifies_each_failure(self):
        self.add("new", "playwright")
        now = self.now + 1
        for attempt, delay in enumerate((10, 20, 30, None), 1):
            delivery = queue._next(self.c, now, self.eligible, provider='playwright')
            self.assertTrue(delivery)
            claim = queue.transition(self.c, 'claim', delivery, '', now+1, self.eligible, provider='playwright')
            alerts = []
            self.assertTrue(queue.transition(self.c, 'retry', delivery, claim, now+2, self.eligible,
                            provider='playwright', failure_message='temporary', alerts=alerts))
            self.assertEqual(len(alerts), 1)
            if delay is None:
                self.assertEqual(self.state('new'), 'failed')
                self.assertIn(':failed:', alerts[0])
                self.assertIsNone(queue._next(self.c, now+500, self.eligible, provider='playwright'))
                break
            self.assertIn(f'browser-retry-{attempt}', alerts[0])
            self.assertEqual(self.state('new'), 'queued')
            due = now+2+delay
            self.assertEqual(self.c.execute("SELECT deadline FROM card_invoice_jobs WHERE order_id='new'").fetchone()[0], due)
            self.assertIsNone(queue._next(self.c, due-1, self.eligible, provider='playwright'))
            self.assertIsNone(queue.transition(self.c, 'authorize', delivery, claim, now+3, self.eligible, provider='playwright'))
            if self.c.in_transaction:
                self.c.rollback()
            now = due

    def exhaust_browser(self, ident='new', *, tagged=True):
        self.add(ident, 'playwright')
        if tagged:
            self.c.execute("UPDATE card_invoice_jobs SET invoice_code='ABCDEF123456' WHERE order_id=?", (ident,))
        now = self.now + 1
        for delay in (10, 20, 30, None):
            delivery = queue._next(self.c, now, self.eligible, provider='playwright', fallback_enabled=True)
            claim = queue.transition(self.c, 'claim', delivery, '', now+1, self.eligible, provider='playwright')
            self.assertTrue(queue.transition(self.c, 'retry', delivery, claim, now+2, self.eligible,
                                             provider='playwright', fallback_enabled=True))
            if delay is not None:
                now += 2 + delay
        return now + 2, delivery, claim

    def test_tagged_pre_grant_exhaustion_switches_once_with_new_claim_and_shared_lock(self):
        self.add('legacy', 'macrodroid')
        now, browser_delivery, browser_claim = self.exhaust_browser()
        job = self.c.execute("SELECT * FROM card_invoice_jobs WHERE order_id='new'").fetchone()
        self.assertEqual((job['provider'], job['state'], job['attempts'], job['delivery'], job['claim']),
                         (queue.DEVICE_FALLBACK, 'queued', 0, None, None))
        self.assertEqual(job['binding'], 'new_binding')
        self.assertEqual(job['invoice_code'], 'ABCDEF123456')
        self.assertIsNone(queue.manual_fallback_job(self.c, 'new', now))
        key = invoice_notice_key('device-fallback', 'new')
        self.assertTrue(teacher_notice_dispatchable(self.c, {'id':key}))
        self.assertIsNone(queue.transition(self.c, 'authorize', browser_delivery, browser_claim, now+1,
                                          self.eligible, provider='playwright'))
        self.c.rollback()
        selected = []
        delivery = queue._next(self.c, now+1, self.eligible, provider='playwright',
                               fallback_enabled=True, selected=selected)
        self.assertEqual(selected, [queue.DEVICE_FALLBACK])
        self.assertNotEqual(delivery, browser_delivery)
        self.assertIsNone(self.event('claim', delivery, provider='macrodroid'))
        claim = queue.transition(self.c, 'claim', delivery, '', now+2, self.eligible,
                                 provider=queue.DEVICE_FALLBACK)
        self.add('other', 'playwright')
        self.assertIsNone(queue._next(self.c, now+3, self.eligible, provider='playwright', fallback_enabled=True))
        self.assertTrue(queue.transition(self.c, 'authorize', delivery, claim, now+3, self.eligible,
                                         provider=queue.DEVICE_FALLBACK))
        self.assertIsNone(queue.transition(self.c, 'authorize', delivery, claim, now+4, self.eligible,
                                          provider=queue.DEVICE_FALLBACK))
        self.c.rollback()
        alerts = []
        for stamp in (now+4, now+5):
            self.assertTrue(queue.transition(self.c, 'sent', delivery, claim, stamp, self.eligible,
                                             provider=queue.DEVICE_FALLBACK, alerts=alerts))
        self.assertEqual(alerts, [invoice_notice_key('device-fallback-success', 'new')])
        self.assertEqual(self.state('legacy'), 'queued')
        self.assertEqual(self.state('new'), 'sent')
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders WHERE id='new'").fetchone()[0], 'card_pending')
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':key}))

    def fail_claimed(self, order_id, *, code='ABCDEF123456', reason=None):
        self.add(order_id, 'playwright')
        self.c.execute('UPDATE card_invoice_jobs SET invoice_code=? WHERE order_id=?', (code, order_id))
        delivery = queue._next(self.c, self.now+200, self.eligible, provider='playwright', fallback_enabled=True)
        claim = queue.transition(self.c, 'claim', delivery, '', self.now+201, self.eligible, provider='playwright')
        self.assertTrue(queue.transition(self.c, 'failed', delivery, claim, self.now+202, self.eligible,
                                         provider='playwright', fallback_enabled=True, failure_message=reason))
        # The old browser lease can neither authorize nor fail the order again.
        for event in ('authorize', 'failed'):
            self.assertIsNone(queue.transition(self.c, event, delivery, claim, self.now+203, self.eligible,
                                               provider='playwright', fallback_enabled=True))
            if self.c.in_transaction:
                self.c.rollback()

    def test_pre_grant_failure_uses_phone_but_untagged_or_no_points_does_not(self):
        self.exhaust_browser('untagged', tagged=False)
        self.assertEqual(self.state('untagged'), 'failed')
        self.fail_claimed('historical', code=None)
        self.assertEqual(self.state('historical'), 'failed')
        self.fail_claimed('points', code='ABCDEF123457', reason=queue.browser.NO_POINTS)
        self.assertEqual(self.state('points'), 'failed')
        self.fail_claimed('blocked')
        self.assertEqual(tuple(self.c.execute(
            "SELECT provider,state,attempts FROM card_invoice_jobs WHERE order_id='blocked'").fetchone()),
            (queue.DEVICE_FALLBACK, 'queued', 0))

    def test_fallback_expired_pre_grant_is_manual_candidate_not_automatic_retry(self):
        now, _, _ = self.exhaust_browser()
        delivery = queue._next(self.c, now+1, self.eligible, provider='playwright', fallback_enabled=True)
        claim = queue.transition(self.c, 'claim', delivery, '', now+2, self.eligible, provider=queue.DEVICE_FALLBACK)
        self.assertIsNone(queue._next(self.c, now+92, self.eligible, provider='playwright', fallback_enabled=True))
        self.assertEqual(self.state('new'), 'failed')
        self.assertIsNotNone(queue.manual_fallback_job(self.c, 'new', now+93))
        self.assertIsNone(queue.transition(self.c, 'authorize', delivery, claim, now+93, self.eligible,
                                          provider=queue.DEVICE_FALLBACK))
        self.c.rollback()
        self.assertTrue(queue.grant_manual(self.c, 'new', 'new_binding', now+94, self.eligible))

    def test_fallback_granted_but_lost_result_can_never_be_manual_or_reoffered(self):
        now, _, _ = self.exhaust_browser()
        delivery = queue._next(self.c, now+1, self.eligible, provider='playwright', fallback_enabled=True)
        claim = queue.transition(self.c, 'claim', delivery, '', now+2, self.eligible, provider=queue.DEVICE_FALLBACK)
        self.assertTrue(queue.transition(self.c, 'authorize', delivery, claim, now+3, self.eligible,
                                         provider=queue.DEVICE_FALLBACK))
        self.assertIsNone(queue._next(self.c, now+93, self.eligible, provider='playwright', fallback_enabled=True))
        self.assertEqual(self.state('new'), 'review')
        self.assertIsNone(queue.manual_fallback_job(self.c, 'new', now+94))
        self.assertIsNone(queue.grant_manual(self.c, 'new', 'new_binding', now+94, self.eligible))
        self.assertTrue(queue.transition(self.c, 'sent', delivery, claim, now+95, self.eligible,
                                         provider=queue.DEVICE_FALLBACK))

    def test_fallback_disable_or_cancel_before_offer_stops_without_device(self):
        now, _, _ = self.exhaust_browser()
        self.assertIsNone(queue._next(self.c, now+1, self.eligible, provider='playwright', fallback_enabled=False))
        self.assertEqual(self.state('new'), 'failed')
        self.assertIsNotNone(queue.manual_fallback_job(self.c, 'new', now+1))
        # Re-create a distinct synthetic order, not a retry of the failed one.
        self.c.execute("DELETE FROM pass_orders WHERE id='new'")
        now, _, _ = self.exhaust_browser('cancel')
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='cancel'")
        self.assertIsNone(queue._next(self.c, now+1, self.eligible, provider='playwright', fallback_enabled=True))
        self.assertEqual(self.state('cancel'), 'stopped')

    def test_waiting_retry_does_not_block_other_order_and_success_alert(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        self.assertTrue(self.event('retry', delivery, claim))
        self.add("other", "playwright")
        other = queue._next(self.c, self.now+3, self.eligible, provider='playwright')
        self.assertTrue(other)
        other_claim = queue.transition(self.c, 'claim', other, '', self.now+4, self.eligible, provider='playwright')
        queue.transition(self.c, 'failed', other, other_claim, self.now+5, self.eligible, provider='playwright')
        delivery = queue._next(self.c, self.now+32, self.eligible, provider='playwright')
        claim = queue.transition(self.c, 'claim', delivery, '', self.now+33, self.eligible, provider='playwright')
        queue.transition(self.c, 'authorize', delivery, claim, self.now+34, self.eligible, provider='playwright')
        alerts = []
        self.assertTrue(queue.transition(self.c, 'sent', delivery, claim, self.now+35, self.eligible, provider='playwright', alerts=alerts))
        self.assertEqual(alerts, ['system_error:invoice:retry-success:new'])

    def test_expired_pre_send_lease_recovers_but_granted_lease_does_not(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        alerts = []
        deadline = self.c.execute("SELECT deadline FROM card_invoice_jobs WHERE order_id='new'").fetchone()[0]
        self.assertEqual(deadline, self.now+47)  # 45s claimed lease
        self.assertIsNone(queue._next(self.c, deadline-1, self.eligible, alerts=alerts, provider='playwright'))
        self.assertEqual(self.state('new'), 'claimed')
        self.assertIsNone(queue._next(self.c, deadline, self.eligible, alerts=alerts, provider='playwright'))
        self.assertEqual(self.state('new'), 'queued')
        self.assertEqual(alerts, ['system_error:invoice:browser-retry-1:new'])
        self.assertIsNone(queue._next(self.c, deadline+9, self.eligible, provider='playwright'))
        delivery = queue._next(self.c, deadline+10, self.eligible, provider='playwright')
        claim = queue.transition(self.c, 'claim', delivery, '', deadline+11, self.eligible, provider='playwright')
        queue.transition(self.c, 'authorize', delivery, claim, deadline+12, self.eligible, provider='playwright')
        alerts = []
        self.assertIsNone(queue._next(self.c, deadline+103, self.eligible, alerts=alerts, provider='playwright'))
        self.assertEqual(self.state('new'), 'review')
        self.assertEqual(alerts, ['system_error:invoice:review:new'])
        self.assertIsNone(queue._next(self.c, self.now+300, self.eligible, provider='playwright'))

    def test_startup_recovery_reports_pending_orders_without_releasing_lease(self):
        self.add("new", "playwright")
        self.add("old", "macrodroid")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)

        @contextmanager
        def db(_):
            yield self.c

        alerts = []
        with patch.object(queue.context, 'db', db, create=True):
            queue.recover_pending('test', self.now+3, alerts=alerts)
            queue.recover_pending('test', self.now+4, alerts=alerts)
        self.assertEqual(alerts, ['system_error:invoice:recovery:new'])
        self.assertEqual(self.state('new'), 'claimed')
        self.assertTrue(self.event('authorize', delivery, claim))

    def test_mismatch_is_immediate_terminal_notice(self):
        self.add("new", "playwright")
        delivery = queue._next(self.c, self.now+1, self.eligible, provider='playwright')
        claim = self.event('claim', delivery)
        alerts = []
        self.assertTrue(queue.transition(self.c, 'failed', delivery, claim, self.now+3, self.eligible,
                         provider='playwright', failure_message='청구서 연락처 불일치', alerts=alerts))
        self.assertEqual(alerts, ['system_error:invoice:failed:new'])
        self.assertIn('연락처 불일치', self.c.execute("SELECT detail FROM teacher_notice_events WHERE id=?", (alerts[0],)).fetchone()[0])
        self.assertIsNone(queue._next(self.c, self.now+500, self.eligible, provider='playwright'))

    def test_shared_store_is_atomic_and_idempotent_across_notice_kinds(self):
        events = [
            ('signup:x', 'signup', 'x', ''),
            ('direct_message:x', 'direct_message', 'x', ''),
            ('system_error:ai-budget:x', 'system_error', '__system__', 'quota'),
        ]
        for key, kind, owner, detail in events:
            self.c.execute('BEGIN IMMEDIATE')
            self.assertTrue(record_teacher_notice(self.c, key, kind, owner, detail, self.now))
            self.assertFalse(record_teacher_notice(self.c, key, kind, owner, 'duplicate', self.now+1))
            self.c.rollback()
            self.assertIsNone(self.c.execute('SELECT 1 FROM teacher_notice_events WHERE id=?',(key,)).fetchone())
            self.assertTrue(record_teacher_notice(self.c, key, kind, owner, detail, self.now))
            self.assertFalse(record_teacher_notice(self.c, key, kind, owner, 'duplicate', self.now+1))
        self.assertEqual(self.c.execute('SELECT count(*) FROM teacher_notice_events').fetchone()[0], 3)

    def test_cancel_request_delivery_gated_by_current_order_and_request(self):
        self.c.execute("INSERT INTO pass_orders VALUES('new','Number','card_pending')")
        self.c.execute("""CREATE TABLE pass_order_requests(id INTEGER PRIMARY KEY, order_id TEXT,
                       kind TEXT,state TEXT)""")
        self.c.execute("INSERT INTO pass_order_requests VALUES(1,'new','cancel','pending')")
        key = record_order_notice(self.c,'new','cancel-request','request',self.now,identity=1)
        self.assertEqual(key, invoice_notice_key('cancel-request',1))
        self.assertTrue(teacher_notice_dispatchable(self.c, {'id':key}))
        self.assertEqual(teacher_event_title({'id':key,'kind':'system_error'}), '카드 주문 취소 요청')
        self.c.execute("UPDATE pass_orders SET status='paid' WHERE id='new'")
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':key}))
        self.c.execute("UPDATE pass_orders SET status='card_pending' WHERE id='new'")
        self.c.execute("UPDATE pass_order_requests SET state='declined' WHERE id=1")
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':key}))
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':invoice_notice_key('cancel-request','9999999999999999999')}))

    def test_bank_and_card_notices_share_keys_and_titles_without_duplicate_writes(self):
        self.c.execute("INSERT INTO pass_orders VALUES('bank','Bank Number','bank_pending')")
        alerts = []
        key = record_order_notice(self.c,'bank','bank-cancel-request','request',self.now,alerts=alerts)
        record_order_notice(self.c,'bank','bank-cancel-request','request',self.now+1,alerts=alerts)
        self.assertEqual(alerts, [key])
        self.assertEqual(teacher_event_title({'id':key,'kind':'system_error'}), '계좌이체 주문 취소 요청')
        key = record_order_notice(self.c,'bank','bank-cancelled','cancelled',self.now,alerts=alerts)
        self.assertEqual(teacher_event_title({'id':key,'kind':'system_error'}), '계좌이체 주문 취소 완료')
        self.c.execute("INSERT INTO pass_orders VALUES('card','Card Number','card_pending')")
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='card'")
        self.assertEqual(teacher_event_title({'id':invoice_notice_key('cancelled','card'),'kind':'system_error'}), '카드 주문 취소 완료')
        self.assertEqual(self.c.execute('SELECT count(*) FROM teacher_notice_events').fetchone()[0],3)

    def test_configuration_failure_creates_immediate_notice(self):
        self.c.execute("INSERT INTO pass_orders VALUES('new','new','card_pending')")
        alerts = []
        queue.record_configuration_failure(self.c, 'new', self.now, alerts=alerts)
        self.assertEqual(alerts, ['system_error:invoice:configuration:new'])

    def test_cancel_notice_is_atomic_and_deduplicated(self):
        self.add("new", "playwright")
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='new'")
        key = 'system_error:invoice:cancelled:new'
        self.assertEqual(self.c.execute("SELECT count(*) FROM teacher_notice_events WHERE id=?", (key,)).fetchone()[0], 1)
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='new'")
        self.assertEqual(self.c.execute("SELECT count(*) FROM teacher_notice_events WHERE id=?", (key,)).fetchone()[0], 1)
        self.assertIsNone(queue._next(self.c, self.now+1, self.eligible, provider='playwright'))
        self.assertEqual(self.state('new'), 'stopped')

    def fail_before_click(self, ident, provider='playwright'):
        self.add(ident, provider)
        delivery = queue._next(self.c, self.now+1, self.eligible, provider=provider)
        claim = self.event('claim', delivery, provider=provider)
        self.assertTrue(self.event('failed', delivery, claim, provider=provider))
        return delivery, claim

    def test_manual_grant_is_exclusive_one_shot_and_not_paid(self):
        old_delivery, old_claim = self.fail_before_click('order')
        stamp = self.now+3600  # after automatic 30-minute window
        self.assertIsNotNone(queue.manual_fallback_job(self.c, 'order', stamp))
        alerts = []
        self.assertIsNone(queue.grant_manual(self.c, 'order', 'wrong', stamp, self.eligible))
        delivery, claim, deadline = queue.grant_manual(
            self.c, 'order', 'order_binding', stamp, self.eligible, alerts=alerts)
        self.assertEqual(deadline, stamp+90)
        self.assertEqual(self.state('order'), 'sending')
        self.assertIsNone(queue.grant_manual(self.c, 'order', 'order_binding', stamp, self.eligible))
        self.assertFalse(queue.stop_before_cancel(self.c, 'order', 'sending'))
        self.assertIsNone(self.event('authorize', old_delivery, old_claim))
        self.add('next', 'playwright')
        self.assertIsNone(queue._next(self.c, stamp+1, self.eligible, provider='playwright'))
        self.assertTrue(queue.transition(self.c, 'sent', delivery, claim, stamp+25,
                                         self.eligible, provider='manual', alerts=alerts))
        self.assertEqual(self.state('order'), 'sent')
        self.assertEqual(self.c.execute("SELECT status FROM pass_orders WHERE id='order'").fetchone()[0], 'card_pending')
        self.assertTrue(queue.transition(self.c,'sent',delivery,claim,stamp+30,self.eligible,
                                         provider='manual',alerts=alerts))
        self.assertEqual(self.c.execute("SELECT sent_at FROM card_invoice_jobs WHERE order_id='order'").fetchone()[0],stamp+25)
        key = invoice_notice_key('manual-success','order')
        self.assertEqual(alerts.count(key), 1)
        notice = self.c.execute("SELECT detail FROM teacher_notice_events WHERE id=?", (key,)).fetchone()[0]
        self.assertIn('최종 실패 후 60분 23초', notice)
        self.assertFalse(teacher_notice_dispatchable(self.c, {'id':invoice_notice_key('manual-granted','order')}))
        self.assertEqual(teacher_event_title({'id':key}), '청구서 직접 발송 완료')

    def test_manual_grant_refuses_cancelled_expired_or_busy(self):
        self.fail_before_click('order')
        self.assertIsNone(queue.manual_fallback_job(self.c,'order',self.now+queue.MANUAL_WINDOW+1))
        self.add('active','playwright')
        active = queue._next(self.c,self.now+3,self.eligible,provider='playwright')
        self.assertIsNotNone(active)
        self.assertIsNone(queue.grant_manual(self.c,'order','order_binding',self.now+3,self.eligible))
        self.assertTrue(queue.stop_before_cancel(self.c,'active','offered'))
        self.c.execute("UPDATE pass_orders SET status='card_cancelled' WHERE id='order'")
        self.assertIsNone(queue.grant_manual(self.c,'order','order_binding',self.now+4,self.eligible))
        self.assertEqual(self.state('order'),'failed')
        self.assertIsNone(queue.grant_manual(self.c,'order','order_binding',self.now+4,
                                            lambda c,j,n:'mismatch'))

    def test_manual_grant_ambiguity_never_reopens(self):
        self.fail_before_click('order')
        delivery,claim,deadline=queue.grant_manual(self.c,'order','order_binding',self.now+3,self.eligible)
        queue._next(self.c,deadline,self.eligible,provider='playwright')
        self.assertEqual(self.state('order'),'review')
        self.assertIsNone(queue.manual_fallback_job(self.c,'order',deadline))
        self.assertIsNone(queue.grant_manual(self.c,'order','order_binding',deadline,self.eligible))
        self.assertTrue(queue.transition(self.c,'review',delivery,claim,deadline+1,self.eligible,provider='manual'))
        self.assertTrue(queue.transition(self.c,'sent',delivery,claim,deadline+2,self.eligible,provider='manual'))
        self.assertEqual(self.state('order'),'sent')

    def test_playwright_review_and_legacy_are_not_manual_candidates(self):
        self.add('granted','playwright')
        delivery=queue._next(self.c,self.now+1,self.eligible,provider='playwright')
        claim=self.event('claim',delivery)
        self.assertTrue(self.event('authorize',delivery,claim))
        self.assertTrue(self.event('review',delivery,claim))
        self.assertIsNone(queue.manual_fallback_job(self.c,'granted',self.now+3))
        self.fail_before_click('legacy','macrodroid')
        self.assertIsNone(queue.manual_fallback_job(self.c,'legacy',self.now+3))

    def test_manual_handler_requires_verification_and_records_only_result(self):
        self.fail_before_click('order')
        modules = {name: types.ModuleType(name) for name in (
            'flask', 'studio_card_invoices', 'studio_checkout_policy',
            'studio_invoice_queue', 'studio_payssam_browser', 'studio_request_context',
            'studio_settings')}
        modules['studio_invoice_queue'] = queue
        req = Mock()
        modules['flask'].request = req
        modules['flask'].jsonify = lambda **values: values
        ctx = modules['studio_request_context']
        @contextmanager
        def db():
            yield self.c
        ctx.db = db
        ctx.error = lambda message, status: (message, status)
        settings = modules['studio_settings']
        settings.PUBLIC, settings.STAGING, settings.REVIEW_MODE = True, False, False
        modules['studio_checkout_policy'].card_request_enabled = lambda: True
        modules['studio_payssam_browser'].requested = lambda: True
        invoices = modules['studio_card_invoices']
        invoices._eligible = lambda c,j,n,**kw: self.eligible(c,j,n)
        invoices._send_alerts = Mock()
        invoices._wake = Mock()
        spec = importlib.util.spec_from_file_location('manual_handler_under_test',
            Path(__file__).resolve().parents[1] / 'studio_manual_invoices.py')
        handler = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(handler)
        # Real bindings are opaque hexadecimal tokens; fixtures use readable names elsewhere.
        binding = 'a'*32
        self.c.execute("UPDATE card_invoice_jobs SET binding=? WHERE order_id='order'", (binding,))
        with patch.object(handler.time, 'time', return_value=self.now+3):
            req.get_json.return_value = {'binding':binding}
            self.assertEqual(handler.handle('order','grant')[1],400)
            self.assertEqual(self.state('order'),'failed')
            req.get_json.return_value = {'binding':binding,'verified':True}
            grant = handler.handle('order','grant')
            self.assertEqual(self.state('order'),'sending')
            self.assertEqual(handler.handle('order','grant')[1],409)
            req.get_json.return_value = grant
            self.assertEqual(handler.handle('order','sent')[1],400)
            req.get_json.return_value = dict(grant,verified=True)
            self.assertEqual(handler.handle('other','sent')[1],409)
            self.assertEqual(handler.handle('order','sent'),{'ok':True})
            self.assertEqual(self.state('order'),'sent')
            settings.STAGING = True
            self.assertEqual(handler.handle('order','inspect')[1],403)

    def test_old_database_defaults_to_macro(self):
        self.c.execute("DROP TABLE card_invoice_jobs")
        self.c.execute("""CREATE TABLE card_invoice_jobs(order_id TEXT PRIMARY KEY, binding TEXT NOT NULL UNIQUE,
            created REAL NOT NULL, state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
            delivery TEXT UNIQUE, claim TEXT, deadline REAL NOT NULL DEFAULT 0, sent_at REAL, recipient_phone TEXT)""")
        self.c.execute("INSERT INTO card_invoice_jobs(order_id,binding,created) VALUES('a','b',1)")
        queue.install(self.c)
        self.assertEqual(self.c.execute("SELECT provider FROM card_invoice_jobs").fetchone()[0], 'macrodroid')


class SharedTeacherPushTest(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:', isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE teacher_notice_events(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,detail TEXT,created REAL);
            CREATE TABLE teacher_notice_preferences(kind TEXT,email INTEGER,push INTEGER,web INTEGER);
            INSERT INTO teacher_notice_preferences VALUES('system_error',0,1,1);
            CREATE TABLE push_subscriptions(student_id TEXT,endpoint TEXT);
            INSERT INTO push_subscriptions VALUES('__teacher_questions__','https://example.invalid/push');
            CREATE TABLE pass_orders(id TEXT PRIMARY KEY,display_number TEXT,status TEXT);
            CREATE TABLE pass_order_requests(id INTEGER PRIMARY KEY,order_id TEXT,kind TEXT,state TEXT);
        """)
        self.addCleanup(self.c.close)
        @contextmanager
        def db(_=None):
            yield self.c
        modules = {name: types.ModuleType(name) for name in (
            'studio_account_mail','studio_checkout_policy','studio_health_routes',
            'studio_notice_feed','studio_notice_visibility','studio_notification_events',
            'studio_push_delivery','studio_request_context','studio_settings',
            'studio_items','studio_native_push','flask')}
        modules['flask'].jsonify = Mock()
        modules['flask'].request = Mock()
        modules['studio_request_context'].db = db
        modules['studio_request_context'].error = Mock()
        modules['studio_settings'].DB = 'isolated'
        modules['studio_items'].studio_read = Mock()
        modules['studio_native_push'].native_push_devices = Mock(return_value=[])
        modules['studio_native_push'].native_push_ready = Mock(return_value=False)
        modules['studio_native_push'].send_native_push = Mock()
        push = modules['studio_push_delivery']
        push.notification_ready = Mock(return_value=True)
        push.push_ready = Mock(return_value=True)
        push.send_push = self.send = Mock(return_value=True)
        spec = importlib.util.spec_from_file_location('dispatch_under_test',
             Path(__file__).resolve().parents[1] / 'studio_notification_dispatch.py')
        self.dispatch = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.dispatch)

    def test_persisted_event_uses_shared_delivery_claim_and_redacts_details(self):
        key = 'system_error:invoice:failed:order'
        record_teacher_notice(self.c,key,'system_error','','private contact detail',100)
        self.dispatch.push_committed_teacher_notices([key,key,'missing'], 100)
        self.dispatch.push_committed_teacher_notices([key], 101)
        self.assertEqual(self.send.call_count, 1)
        self.assertNotIn('private contact detail', str(self.send.call_args))
        self.assertEqual(self.c.execute('SELECT state FROM notification_log').fetchone()[0], 'sent')

    def test_scheduled_payment_fallback_excludes_test_and_nonlive_orders(self):
        self.c.executescript("""
            ALTER TABLE pass_orders ADD COLUMN amount INTEGER;
            CREATE TABLE accounting_payments(order_id TEXT PRIMARY KEY,live INTEGER);
            INSERT INTO teacher_notice_preferences VALUES('purchase',0,1,1);
        """)
        for key, amount, live in [('bank_test',1,1), ('bundle_test',190000,0), ('bank_paid',190000,1)]:
            self.c.execute("INSERT INTO pass_orders VALUES(?,NULL,'paid',?)",(key,amount))
            self.c.execute("INSERT INTO accounting_payments VALUES(?,?)",(key,live))
            record_teacher_notice(self.c,'purchase:'+key,'purchase','owner','private',100)
        self.dispatch.ensure_notification_log(self.c)
        tally = dict(sent=0,failed_or_uncertain=0,claimed=0)
        self.dispatch.dispatch_teacher_events(self.c,tally,101,None)
        self.dispatch.push_committed_teacher_notices(['purchase:bank_paid'],102)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[2],'수강권 결제 완료')
        self.assertTrue(self.c.execute("SELECT event_key FROM notification_log").fetchone()[0]
                        .startswith('teacher-event:purchase:bank_paid:push:'))

    def test_closed_cancel_request_is_not_pushed(self):
        self.c.execute("INSERT INTO pass_orders VALUES('order','No.1','card_pending')")
        self.c.execute("INSERT INTO pass_order_requests VALUES(1,'order','cancel','declined')")
        key = record_order_notice(self.c,'order','cancel-request','private details',100,identity=1)
        self.dispatch.push_committed_teacher_notices([key], 100)
        self.send.assert_not_called()
        self.c.execute("UPDATE pass_order_requests SET state='pending' WHERE id=1")
        self.dispatch.push_committed_teacher_notices([key],101)
        self.assertEqual(self.send.call_count,1)

    def test_disabled_push_keeps_web_event_and_does_not_claim(self):
        key = 'system_error:invoice:failed:order'
        record_teacher_notice(self.c,key,'system_error','','notice',100)
        self.c.execute("UPDATE teacher_notice_preferences SET push=0")
        self.dispatch.push_committed_teacher_notices([key],100)
        self.send.assert_not_called()
        self.assertEqual(self.c.execute('SELECT count(*) FROM teacher_notice_events').fetchone()[0],1)


class BrowserWatchdogTest(unittest.TestCase):
    """Real private-pipe child processes, synthetic data, no external service."""
    def run_child(self, code, *, authorize=None, capacity=None, seconds=1):
        from studio_payssam_attempt import _run
        return _run({'name':'Fixture','phone':'01000000000','item':'Fixture','amount':1},
                    authorize or Mock(return_value=True), capacity or Mock(return_value=True),
                    [sys.executable, '-c', code], seconds, seconds)

    def test_child_success_requires_a_durable_parent_grant(self):
        authorize, capacity = Mock(return_value=True), Mock(return_value=True)
        code = """
import json, sys
data=json.loads(sys.stdin.readline())
assert data['amount']==1
print(json.dumps({'event':'capacity','low':False}),flush=True)
assert json.loads(sys.stdin.readline())['ok']
print(json.dumps({'event':'authorize'}),flush=True)
assert json.loads(sys.stdin.readline())['ok']
print(json.dumps({'event':'result','status':'sent','reason':''}),flush=True)
"""
        self.assertTrue(self.run_child(code, authorize=authorize, capacity=capacity))
        authorize.assert_called_once_with()
        capacity.assert_called_once_with(False)

    def test_pre_grant_hang_and_crash_are_safe_recovery_signals(self):
        from studio_payssam_browser import DeliveryRetryable
        authorize = Mock(return_value=True)
        with self.assertRaises(DeliveryRetryable):
            self.run_child("import time; time.sleep(60)", authorize=authorize, seconds=0.2)
        with self.assertRaises(DeliveryRetryable):
            self.run_child("import os; os._exit(7)", authorize=authorize)
        authorize.assert_not_called()

    def test_after_grant_hang_retains_parent_authorization(self):
        from studio_payssam_browser import DeliveryRetryable
        authorize = Mock(return_value=True)
        code = """
import json, sys, time
sys.stdin.readline()
print(json.dumps({'event':'authorize'}),flush=True)
assert json.loads(sys.stdin.readline())['ok']
time.sleep(60)
"""
        with self.assertRaises(DeliveryRetryable):
            self.run_child(code, authorize=authorize, seconds=0.5)
        # The delivery controller must now report review, never retry.
        authorize.assert_called_once_with()

    def test_missing_grant_cannot_be_reported_as_sent(self):
        from studio_payssam_browser import DeliveryBlocked
        authorize = Mock(return_value=False)
        code = """
import json, sys
sys.stdin.readline()
print(json.dumps({'event':'authorize'}),flush=True)
assert not json.loads(sys.stdin.readline())['ok']
print(json.dumps({'event':'result','status':'sent','reason':''}),flush=True)
"""
        with self.assertRaises(DeliveryBlocked):
            self.run_child(code, authorize=authorize)
        authorize.assert_called_once_with()

    def test_login_check_never_receives_a_grant(self):
        from studio_payssam_attempt import _run
        from studio_payssam_browser import DeliveryBlocked
        def run(message):
            return _run({'operation':'session'}, None, None, [sys.executable, '-c',
                f"import sys;sys.stdin.readline();print('{message}',flush=True)"], 5, 5)
        self.assertTrue(run('{"event":"result","status":"active","reason":""}'))
        for message in ('{"event":"authorize"}', '{"event":"result","status":"sent","reason":""}'):
            with self.assertRaises(DeliveryBlocked):
                run(message)

    def test_timing_budget_and_unrelated_secrets_are_not_inherited(self):
        import os
        from studio_invoice_timing import (BROWSER_ATTEMPT_SECONDS, BROWSER_FORM_LEASE_SECONDS,
                                           BROWSER_RETRY_SECONDS, WORKER_POLL_SECONDS)
        from studio_payssam_browser import DeliveryBlocked
        self.assertLess(BROWSER_ATTEMPT_SECONDS, BROWSER_FORM_LEASE_SECONDS)
        self.assertLessEqual(BROWSER_FORM_LEASE_SECONDS+BROWSER_RETRY_SECONDS[0]+WORKER_POLL_SECONDS,60)
        self.assertEqual(sum(BROWSER_RETRY_SECONDS),60)
        code = """
import json, os, sys
sys.stdin.readline()
assert 'BLISSFUL_UNRELATED_SECRET' not in os.environ
print(json.dumps({'event':'result','status':'blocked','reason':'fixture'}),flush=True)
"""
        with patch.dict(os.environ, {'BLISSFUL_UNRELATED_SECRET':'fixture'}):
            with self.assertRaisesRegex(DeliveryBlocked, 'fixture'):
                self.run_child(code)


if __name__ == "__main__":
    unittest.main()
