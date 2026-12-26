"""One disposable browser process per lease, with the DB grant owned by the parent.

Only bounded control messages travel over private pipes; the process never
receives DB credentials or the authority to approve its own final click.
"""
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

from studio_invoice_timing import BROWSER_ATTEMPT_SECONDS, BROWSER_RESULT_SECONDS
from studio_payssam_browser import DeliveryBlocked, DeliveryRetryable

_LIMIT = 4096
_MEMORY_RESERVE = 48 * 1024 * 1024
_MEMORY = '서버 메모리가 부족해 결제선생 브라우저를 중단했습니다.'
_TEMPORARY = '결제선생 브라우저 응답이 중단되어 새 브라우저로 복구합니다.'
_PROTOCOL = '결제선생 브라우저 제어 응답을 확인할 수 없습니다.'
_ENV = ('PATH', 'HOME', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TZ', 'TMPDIR', 'TMP', 'TEMP',
        'PLAYWRIGHT_BROWSERS_PATH', 'LD_LIBRARY_PATH', 'XDG_CACHE_HOME',
        'FONTCONFIG_PATH', 'SSL_CERT_FILE', 'SSL_CERT_DIR', 'PAYSSAM_SESSION_FILE')


def _write(stream, message):
    data = json.dumps(message, ensure_ascii=True).encode('ascii') + b'\n'
    if len(data) > _LIMIT:
        raise DeliveryBlocked(_PROTOCOL)
    stream.write(data)
    stream.flush()


def _decode(line):
    try:
        message = json.loads(line)
    except (ValueError, UnicodeError):
        raise DeliveryBlocked(_PROTOCOL) from None
    if not isinstance(message, dict):
        raise DeliveryBlocked(_PROTOCOL)
    return message


def _memory_low():
    """True when the shared service is close to its limit, ignoring reclaimable cache."""
    try:
        root = Path('/sys/fs/cgroup')
        maximum = (root / 'memory.max').read_text().strip()
        if maximum == 'max':
            return False
        cache = re.search(r'^inactive_file ([0-9]+)$', (root / 'memory.stat').read_text(), re.M)
        used = int((root / 'memory.current').read_text()) - int(cache.group(1) if cache else 0)
        return int(maximum) - used < _MEMORY_RESERVE
    except (OSError, ValueError):
        return False


class _Channel:
    def __init__(self, process):
        self.process = process
        self.buffer = b''

    def send(self, message):
        try:
            _write(self.process.stdin, message)
        except OSError:
            raise DeliveryRetryable(_TEMPORARY) from None

    def receive(self, deadline, *, guard=False):
        while time.monotonic() < deadline:
            if b'\n' in self.buffer:
                line, self.buffer = self.buffer.split(b'\n', 1)
                return _decode(line)
            if len(self.buffer) >= _LIMIT:
                raise DeliveryBlocked(_PROTOCOL)
            remaining = max(0, deadline - time.monotonic())
            try:
                wait = min(remaining, .25) if guard else remaining
                if not select.select([self.process.stdout], [], [], wait)[0]:
                    # Losing one attempt is recoverable; losing the website is not.
                    if guard and _memory_low():
                        raise DeliveryRetryable(_MEMORY)
                    continue
                chunk = os.read(self.process.stdout.fileno(), _LIMIT - len(self.buffer))
            except OSError:
                raise DeliveryRetryable(_TEMPORARY) from None
            if not chunk:
                raise DeliveryRetryable(_TEMPORARY)
            self.buffer += chunk
        raise DeliveryRetryable(_TEMPORARY)


def _result(message, authorized, expected='sent'):
    status = message.get('status')
    reason = message.get('reason')
    if not isinstance(reason, str) or len(reason) > 200:
        reason = _PROTOCOL
    if status == expected and authorized:
        return True
    if status == 'retry':
        raise DeliveryRetryable(reason)
    raise DeliveryBlocked(reason)


def valid_payment(value):
    return (type(value) is dict and set(value) == {'paid_at', 'proof'}
            and type(value['paid_at']) is int and value['paid_at'] > 0
            and isinstance(value['proof'], str) and re.fullmatch(r'[0-9a-f]{64}', value['proof']) is not None)


def _exchange(channel, payload, authorize, capacity, attempt_seconds, result_seconds):
    deadline = time.monotonic() + attempt_seconds
    authorized = False
    channel.send(payload)
    while True:
        message = channel.receive(deadline, guard=not authorized)
        event = message.get('event')
        if payload.get('operation') == 'payment':
            # Read-only queries never get a capacity or final-click grant.
            if event != 'result':
                raise DeliveryBlocked(_PROTOCOL)
            if message.get('status') == 'unpaid':
                return None
            if message.get('status') == 'paid' and valid_payment(message.get('payment')):
                return message['payment']
            if message.get('status') == 'retry':
                raise DeliveryRetryable(_TEMPORARY)
            raise DeliveryBlocked('결제선생의 납부 내역을 확인해 주세요.')
        if payload.get('operation') == 'session':
            # A login check can never request a grant.
            if event != 'result':
                raise DeliveryBlocked(_PROTOCOL)
            return _result(message, True, 'active')
        if event == 'capacity' and capacity is not None and not authorized and type(message.get('low')) is bool:
            channel.send({'ok': bool(capacity(message['low']))})
        elif event == 'authorize' and not authorized:
            # The existing durable order transaction, not the browser, owns
            # permission. Once granted, any timeout or crash means review.
            authorized = bool(authorize())
            if authorized:
                deadline = time.monotonic() + result_seconds
            channel.send({'ok': authorized})
        elif event == 'result':
            return _result(message, authorized, 'voided' if payload.get('operation') == 'void' else 'sent')
        else:
            raise DeliveryBlocked(_PROTOCOL)


def _stop(process):
    # Render is Linux. Reap the private worker/process group and close the
    # grant channel before the retry. A stale attempt cannot obtain a grant.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    finally:
        for stream in (process.stdin, process.stdout):
            try:
                stream.close()
            except OSError:
                pass
        process.wait(timeout=3)


def _run(payload, authorize, capacity, command, attempt_seconds, result_seconds):
    env = {key: os.environ[key] for key in _ENV if key in os.environ}
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, start_new_session=True, env=env)
    except OSError:
        raise DeliveryRetryable(_TEMPORARY) from None
    try:
        return _exchange(_Channel(process), payload, authorize, capacity, attempt_seconds, result_seconds)
    finally:
        _stop(process)


def send_isolated(name, phone, item, amount, *, authorize, capacity):
    """Start fresh Chromium; abort a hung pre-grant attempt after 40 seconds."""
    payload = dict(name=name, phone=phone, item=item, amount=amount)
    return _run(payload, authorize, capacity, [sys.executable, str(Path(__file__).resolve())],
                BROWSER_ATTEMPT_SECONDS, BROWSER_RESULT_SECONDS)


def void_isolated(name, phone, item, amount, *, authorize):
    payload = dict(operation='void', name=name, phone=phone, item=item, amount=amount)
    return _run(payload, authorize, None, [sys.executable, str(Path(__file__).resolve())],
                BROWSER_ATTEMPT_SECONDS, BROWSER_RESULT_SECONDS)


def payment_isolated(name, phone, item, amount):
    payload = dict(operation='payment', name=name, phone=phone, item=item, amount=amount)
    return _run(payload, None, None, [sys.executable, str(Path(__file__).resolve())],
                BROWSER_ATTEMPT_SECONDS, BROWSER_RESULT_SECONDS)


def check_session_isolated():
    return _run(dict(operation='session'), None, None, [sys.executable, str(Path(__file__).resolve())],
                BROWSER_ATTEMPT_SECONDS, BROWSER_RESULT_SECONDS)


def _child_request(event, **fields):
    _write(sys.stdout.buffer, dict(event=event, **fields))
    reply = _decode(sys.stdin.buffer.readline(_LIMIT))
    return reply.get('ok') is True


def _temporary_exception(exc):
    from studio_payssam_browser import transient_browser_error
    try:
        return transient_browser_error(exc)
    except (ImportError, ValueError):
        return False


def _child():
    from studio_payssam_browser import send_invoice
    try:
        payload = _decode(sys.stdin.buffer.readline(_LIMIT))
        if payload.get('operation') == 'session':
            from studio_payssam_browser import check_session
            check_session()
            _write(sys.stdout.buffer, dict(event='result', status='active', reason=''))
            return
        args = payload['name'], payload['phone'], payload['item'], payload['amount']
        def authorize():
            return _child_request('authorize')
        if payload.get('operation') == 'payment':
            from studio_payssam_bills import check_payment
            evidence = check_payment(*args)
            if evidence is not None and not valid_payment(evidence):
                raise DeliveryBlocked(_PROTOCOL)
            _write(sys.stdout.buffer, dict(event='result', status='paid' if evidence else 'unpaid',
                                           payment=evidence))
            return
        if payload.get('operation') == 'void':
            from studio_payssam_void import void_invoice
            confirmed = void_invoice(*args, authorize=authorize)
            status = 'voided'
        elif 'operation' not in payload:
            confirmed = send_invoice(*args, capacity=lambda low: _child_request('capacity', low=low),
                                     authorize=authorize)
            status = 'sent'
        else:
            raise DeliveryBlocked(_PROTOCOL)
        if confirmed is not True:
            raise DeliveryBlocked(_PROTOCOL)
        result = dict(status=status, reason='')
    except DeliveryRetryable as exc:
        result = dict(status='retry', reason=str(exc))
    except DeliveryBlocked as exc:
        result = dict(status='blocked', reason=str(exc))
    except Exception as exc:
        result = (dict(status='retry', reason=_TEMPORARY) if _temporary_exception(exc)
                  else dict(status='blocked', reason=_PROTOCOL))
    _write(sys.stdout.buffer, dict(event='result', **result))


if __name__ == '__main__':
    _child()
