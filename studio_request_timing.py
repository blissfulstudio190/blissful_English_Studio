"""Time API requests and AI calls. Logs endpoint names and durations, never members or content."""
import logging
import threading
import time
from collections import defaultdict
from contextlib import contextmanager

from flask import g, has_request_context, request

SLOW_SECONDS = .3
SUMMARY_SECONDS = 600
SERVER_THREADS = 8
MAX_SAMPLES = 20000

log = logging.getLogger('studio.timing')
log.setLevel(logging.INFO)


def percentile(ordered, share):
    return ordered[min(len(ordered) - 1, int(len(ordered) * share))]


def summary(samples):
    """One line for a period: all requests, then the endpoints with the slowest 95th percentile."""
    def figures(values):
        ordered = sorted(values)
        return (f'{len(ordered)} requests, p50 {percentile(ordered, .5) * 1000:.0f} ms, '
                f'p95 {percentile(ordered, .95) * 1000:.0f} ms, max {ordered[-1] * 1000:.0f} ms')
    slowest = sorted(samples, key=lambda name: -percentile(sorted(samples[name]), .95))[:3]
    return ('API timing: ' + figures([value for values in samples.values() for value in values])
            + ''.join(f' | {name}: {figures(samples[name])}' for name in slowest))


class RequestTimer:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples = defaultdict(list)
        self.count = 0
        self.transfer = defaultdict(lambda: [0, 0])
        self.since = time.monotonic()

    def start(self):
        g.studio_started = time.perf_counter()

    def finish(self, response):
        started = g.pop('studio_started', None)
        # An AI call has its own line. Its provider time would hide the studio's own speed.
        ai = g.pop('studio_ai_call', False)
        if started is None or not request.path.startswith('/api/'):
            return response
        seconds, endpoint = time.perf_counter() - started, request.endpoint or 'unknown'
        # Log assessment outcomes, including pre-provider failures, without user content.
        if endpoint == 'assess_pronunciation' and request.method == 'POST':
            log.info('Pronunciation assessment: HTTP %s %.0f ms', response.status_code, seconds * 1000)
        if ai:
            return response
        if seconds >= SLOW_SECONDS:
            log.info('Slow API request: %s %s %s %.0f ms', request.method, endpoint,
                     response.status_code, seconds * 1000)
        length = 0 if request.method == 'HEAD' or response.status_code in (204, 304) else response.content_length
        self.record(endpoint, seconds, length)
        return response

    def record(self, endpoint, seconds, length=None):
        with self.lock:
            if self.count < MAX_SAMPLES:
                self.samples[endpoint].append(seconds)
                self.count += 1
            if length is not None:
                self.transfer[endpoint][0] += max(0, length)
                self.transfer[endpoint][1] += 1
            if time.monotonic() - self.since < SUMMARY_SECONDS:
                return
            finished, self.samples = self.samples, defaultdict(list)
            transfers, self.transfer = self.transfer, defaultdict(lambda: [0, 0])
            self.count, self.since = 0, time.monotonic()
        log.info(summary(finished))
        if transfers:
            biggest = sorted(transfers, key=lambda key: transfers[key][0], reverse=True)[:8]
            log.info('API response bytes (known lengths, not billed egress): %s',
                     ' | '.join(f'{key}: {transfers[key][0]} bytes / {transfers[key][1]} responses' for key in biggest))


class AiCall(dict):
    """One provider call: its reply as `result`, and when its first text arrived."""
    def __init__(self):
        super().__init__()
        self.started, self.first = time.perf_counter(), None

    def watch(self, on_text):
        def seen(text, done):
            if self.first is None:
                self.first = time.perf_counter() - self.started
            on_text(text, done)
        return seen


@contextmanager
def ai_call(kind, model=''):
    """Log how long one provider call took. Put the reply in the yielded dict as `result`."""
    if has_request_context():
        g.studio_ai_call = True
    call, outcome = AiCall(), 'ok'
    try:
        yield call
    except Exception as exc:
        outcome = f'{type(exc).__name__} {getattr(exc, "code", "")}'.strip()
        raise
    finally:
        result = call.get('result')
        usage = result.get('usage') if isinstance(result, dict) else None
        tokens = usage.get('output_tokens') if isinstance(usage, dict) else None
        log.info('AI call: %s %s %.1f s%s, output tokens %s, %s', kind, model or '-',
                 time.perf_counter() - call.started,
                 '' if call.first is None else f' (first text {call.first:.1f} s)',
                 tokens if type(tokens) is int else '-', outcome)


def widen_server():
    """Let eight requests run together. One AI answer can hold a thread for up to 28 seconds.

    Waitress starts after importing the app, so its default can be set here. A --threads
    option in the start command still wins.
    """
    try:
        from waitress.adjustments import Adjustments
    except ImportError:
        return False
    Adjustments.threads = max(SERVER_THREADS, Adjustments.threads)
    return True


def register(app):
    timer = RequestTimer()
    app.before_request(timer.start)
    app.after_request(timer.finish)
    return timer
