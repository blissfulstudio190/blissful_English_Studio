"""Admin-only explanations must never authorize an unsafe invoice fallback."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class ManualInvoiceBlockReasonTest(unittest.TestCase):
    def setUp(self):
        queue = types.ModuleType('studio_invoice_queue')
        queue.MANUAL_WINDOW = 24 * 60 * 60
        receipts = types.ModuleType('studio_cash_receipts')
        receipts.SUMMARY_FIELDS = ('status',)
        policy = types.ModuleType('studio_order_policy')
        policy.UNPAID_CARD = '0'
        spec = importlib.util.spec_from_file_location('pass_history_under_test',
            Path(__file__).resolve().parents[1] / 'studio_pass_history.py')
        self.history = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {
            'studio_invoice_queue': queue,
            'studio_cash_receipts': receipts,
            'studio_order_policy': policy,
        }):
            spec.loader.exec_module(self.history)
        self.now = 200000
        self.order = dict(invoice_state='failed', invoice_provider='playwright',
                          invoice_sent_at=None, created=self.now-100,
                          request_state=None, request_kind=None)

    def reason(self, unpaid=True, **changes):
        return self.history.manual_invoice_block_reason(
            dict(self.order, **changes), unpaid, self.now)

    def test_eligible_failed_order(self):
        self.assertIsNone(self.reason())
        self.assertIsNone(self.reason(invoice_provider='macrodroid_fallback', invoice_code='ABCDEF123456'))
        self.assertEqual(self.reason(invoice_provider='macrodroid_fallback'), 'previous_provider')

    def test_explains_all_disqualifications(self):
        self.assertEqual(self.reason(False), 'not_unpaid')
        self.assertEqual(self.reason(invoice_provider='macrodroid'), 'previous_provider')
        self.assertEqual(self.reason(invoice_sent_at=self.now-25), 'sent_timestamp')
        self.assertEqual(self.reason(invoice_sent_at=0), 'sent_timestamp')
        self.assertEqual(self.reason(created=self.now-86401), 'outside_window')
        self.assertEqual(self.reason(created=self.now+1), 'outside_window')
        self.assertEqual(self.reason(request_state='pending', request_kind='cancel'),
                         'cancel_request')

    def test_other_states_do_not_expose_a_failure_explanation(self):
        for state in ('sent', 'review', 'sending', 'queued', 'stopped', None):
            with self.subTest(state=state):
                self.assertIsNone(self.reason(invoice_state=state))

    def test_exact_time_boundary(self):
        self.assertIsNone(self.reason(created=self.now-86400))
        self.assertIsNone(self.reason(created=self.now))


if __name__ == '__main__':
    unittest.main()
