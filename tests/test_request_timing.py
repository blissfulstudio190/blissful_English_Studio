"""Request and AI timing logs, and the number of server threads."""
import sys
import types
import unittest
from unittest.mock import patch

from flask import Flask, jsonify

import studio_request_timing as timing


class RequestTimingTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask('timing-test')
        self.timer = timing.register(self.app)

        @self.app.get('/api/fast')
        def fast(): return jsonify(ok=True)

        @self.app.get('/api/ai')
        def ai():
            with timing.ai_call('example', 'model-a') as call:
                call['result'] = {'usage': {'output_tokens': 12}, 'output': 'private words'}
            return jsonify(ok=True)

        @self.app.post('/api/studio/pronunciation')
        def assess_pronunciation():
            with timing.ai_call('pronunciation'):
                pass
            return jsonify(error='private words'), 422

        @self.app.get('/page')
        def page(): return 'page'

    def test_api_requests_are_counted_by_endpoint_only(self):
        client = self.app.test_client()
        client.get('/api/fast?name=private')
        client.get('/page')
        self.assertEqual({name: len(rows) for name, rows in self.timer.samples.items()}, {'fast': 1})

    def test_slow_request_and_summary_leave_out_the_query(self):
        with patch.object(timing, 'SLOW_SECONDS', 0), patch.object(timing, 'SUMMARY_SECONDS', 0), \
                self.assertLogs('studio.timing', 'INFO') as logs:
            self.app.test_client().get('/api/fast?name=private')
        self.assertIn('Slow API request: GET fast 200', logs.output[0])
        self.assertIn('API timing: 1 requests', logs.output[1])
        self.assertNotIn('private', ''.join(logs.output))
        self.assertEqual(self.timer.count, 0)

    def test_response_byte_summary_excludes_head_and_query(self):
        client = self.app.test_client()
        with patch.object(timing, 'SUMMARY_SECONDS', 0), self.assertLogs('studio.timing', 'INFO') as logs:
            result = client.get('/api/fast?name=private')
            client.head('/api/fast')
        self.assertIn(f'fast: {len(result.data)} bytes / 1 responses', '\n'.join(logs.output))
        self.assertIn('fast: 0 bytes / 1 responses', '\n'.join(logs.output))
        self.assertNotIn('private', '\n'.join(logs.output))

    def test_ai_call_has_its_own_line_without_content(self):
        with self.assertLogs('studio.timing', 'INFO') as logs:
            self.app.test_client().get('/api/ai')
        self.assertRegex(logs.output[0], r'AI call: example model-a \d+\.\d s, output tokens 12, ok')
        self.assertNotIn('private', logs.output[0])
        self.assertFalse(self.timer.samples)

    def test_pronunciation_logs_status_without_content_or_slow_sample(self):
        with self.assertLogs('studio.timing', 'INFO') as logs:
            response = self.app.test_client().post('/api/studio/pronunciation?name=private', json={'audio': 'secret'})
        self.assertEqual(response.status_code, 422)
        self.assertRegex(logs.output[-1], r'Pronunciation assessment: HTTP 422 \d+ ms')
        self.assertNotIn('private', ''.join(logs.output))
        self.assertNotIn('secret', ''.join(logs.output))
        self.assertFalse(self.timer.samples)

    def test_ai_failure_keeps_its_exception_and_logs_the_kind(self):
        with self.assertLogs('studio.timing', 'INFO') as logs, self.assertRaises(TimeoutError):
            with timing.ai_call('example'):
                raise TimeoutError('private detail')
        self.assertIn('TimeoutError', logs.output[0])
        self.assertNotIn('private', logs.output[0])

    def test_server_default_is_eight_threads_and_never_lowered(self):
        for before, after in ((4, 8), (12, 12)):
            adjustments = types.ModuleType('waitress.adjustments')
            adjustments.Adjustments = type('Adjustments', (), {'threads': before})
            package = types.ModuleType('waitress')
            with patch.dict(sys.modules, {'waitress': package, 'waitress.adjustments': adjustments}):
                self.assertTrue(timing.widen_server())
            self.assertEqual(adjustments.Adjustments.threads, after)

    def test_installed_server_uses_the_new_default(self):
        try:
            from waitress.adjustments import Adjustments
        except ImportError:
            self.skipTest('waitress is not installed here')
        with patch.object(Adjustments, 'threads', 4):
            timing.widen_server()
            self.assertEqual(Adjustments().threads, 8)
            self.assertEqual(Adjustments(threads=3).threads, 3)


if __name__ == '__main__':
    unittest.main()
