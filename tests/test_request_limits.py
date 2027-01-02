"""Process-local request quotas stay bounded and preserve the existing window."""
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
import unittest

from studio_security import rate_limited


class RequestLimitTests(unittest.TestCase):
    def setUp(self):
        self.buckets = defaultdict(deque)
        self.now = 1000

    def limited(self, key, limit=2, capacity=3):
        return rate_limited(self.buckets, key, limit, clock=lambda: self.now, capacity=capacity)

    def test_window_boundary_and_isolation(self):
        self.assertFalse(self.limited(('login', 'one')))
        self.assertFalse(self.limited(('login', 'one')))
        self.assertTrue(self.limited(('login', 'one')))
        self.assertFalse(self.limited(('signup', 'one')))
        self.assertFalse(self.limited(('login', 'two')))
        self.now += 300
        self.assertTrue(self.limited(('login', 'one')))
        self.now += 0.01
        self.assertFalse(self.limited(('login', 'one')))
        self.assertEqual(list(self.buckets), [('login', 'one')])

    def test_capacity_preserves_active_quota_and_reclaims_idle_keys(self):
        self.assertFalse(self.limited('old', limit=1, capacity=2))
        self.now += 100
        self.assertFalse(self.limited('later', limit=1, capacity=2))
        for i in range(1000):
            self.assertTrue(self.limited('new'+str(i), capacity=2))
        self.assertEqual(len(self.buckets), 2)
        self.assertTrue(self.limited('old', limit=1, capacity=2))
        self.now += 201
        self.assertFalse(self.limited('fresh', capacity=2))
        self.assertEqual(list(self.buckets), ['later', 'fresh'])
        self.assertTrue(self.limited('later', limit=1, capacity=2))

    def test_recent_accepted_attempt_moves_bucket_to_end(self):
        self.assertFalse(self.limited('active'))
        self.now += 100
        self.assertFalse(self.limited('idle'))
        self.now += 100
        self.assertFalse(self.limited('active'))
        self.now += 201
        self.assertFalse(self.limited('new'))
        self.assertEqual(list(self.buckets), ['active', 'new'])
        self.assertFalse(self.limited('active'))

    def test_concurrent_attempts_have_one_atomic_quota(self):
        with ThreadPoolExecutor(max_workers=16) as pool:
            limited = list(pool.map(lambda _: self.limited('same', limit=12), range(100)))
        self.assertEqual(limited.count(False), 12)
        self.assertEqual(len(self.buckets['same']), 12)
