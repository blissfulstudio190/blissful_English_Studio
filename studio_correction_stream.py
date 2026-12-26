"""Show a correction while the provider is still writing it.

The provider call and the save run on their own thread, so leaving the page does not lose
a correction that was already paid for.
"""
import json
import queue
import re
import threading
import time

from flask import Response

MAX_STREAM_BYTES = 4_000_000
SEND_SECONDS = .08
CORRECTED = re.compile(r'\s*\{\s*"corrected"\s*:\s*"((?:[^"\\]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*)')


def written_text(output):
    """The corrected text so far, and whether it is finished, from unfinished JSON."""
    match = CORRECTED.match(output)
    if not match:
        return '', False
    start = output.index('"', output.index(':')) + 1
    text = json.loads('"' + output[start:match.end()] + '"', strict=False)
    if text and '\ud800' <= text[-1] <= '\udbff':
        text = text[:-1]  # The second half of an emoji has not arrived.
    return text, output[match.end():match.end() + 1] == '"'


def read_events(response, on_text, seconds, read=written_text):
    """Read a Responses API event stream and return its final response object.

    `read` turns the unfinished output into the text to show and whether that text is finished.
    """
    deadline, size, output, sent, last, finished = time.monotonic() + seconds, 0, '', 0, 0, False
    for line in response:
        size += len(line)
        if size > MAX_STREAM_BYTES:
            raise ValueError('Oversized correction stream')
        if time.monotonic() > deadline:
            raise TimeoutError('Correction stream timed out')
        if not line.startswith(b'data:') or line[5:].strip() == b'[DONE]':
            continue
        event = json.loads(line[5:])
        kind = event.get('type')
        if kind in ('response.completed', 'response.incomplete', 'response.failed'):
            return event['response']
        if kind == 'error':
            raise OSError('Correction stream failed')
        if kind != 'response.output_text.delta' or finished:
            continue
        output += event['delta']
        text, finished = read(output)
        if finished or len(text) > sent and time.monotonic() - last >= SEND_SECONDS:
            on_text(text[sent:], finished)
            sent, last = len(text), time.monotonic()
    raise ValueError('Correction stream ended early')


def stream_reply(app, work, *, event=lambda text, done: {'text': text, 'done': done},
                 failure='문장을 다듬지 못했어요. 다시 시도해 주세요.'):
    """Run `work(on_text)`, which returns (response, status), and pass its text on as it arrives.

    Nothing is sent before the first text, so an early failure keeps its own HTTP status.
    Each line is a JSON object: the `event` while writing, then {"status", "result"}.
    """
    items = queue.SimpleQueue()

    def run():
        try:
            with app.app_context():
                reply, status = work(lambda *written: items.put(event(*written)))
                items.put({'status': status, 'result': reply.get_json()})
        except Exception:
            app.logger.exception('Streamed AI reply failed')
            items.put({'status': 500, 'result': {'error': failure}})

    threading.Thread(target=run, daemon=True).start()
    first = items.get()
    if 'status' in first:
        return app.json.response(first['result']), first['status']

    def lines():
        item = first
        while True:
            yield json.dumps(item) + '\n'
            if 'status' in item:
                return
            while True:
                try:
                    item = items.get(timeout=10)
                    break
                except queue.Empty:
                    yield '\n'  # Keeps the connection open.
    return Response(lines(), mimetype='application/x-ndjson', headers={
        'Cache-Control': 'no-store, private, no-transform', 'X-Accel-Buffering': 'no'})
