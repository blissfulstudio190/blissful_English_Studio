"""Let the teacher sign in to Payssam from the website, in a browser on this server.

The teacher types into Payssam's own page. The name, password and codes only pass
through one private pipe to that page: they are never stored, logged or returned.
Only the resulting provider session is kept, in the same private file that
invoice delivery already renews.
"""
import base64
import json
import os
import secrets
import select
import subprocess
import sys
import threading
import time
from pathlib import Path

import studio_payssam_browser as browser
from scripts.payssam_browser_login import DASHBOARD, MERCHANTS, ORIGIN, _at, provider_state, verify_merchant
from studio_payssam_attempt import _ENV, _stop

WIDTH, HEIGHT = 1040, 900
IDLE_SECONDS = 5 * 60
TOTAL_SECONDS = 12 * 60
REPLY_SECONDS = 75
_LINE_LIMIT = 3_000_000
KEYS = ('Enter', 'Backspace')
FAILED = '결제선생 화면을 열지 못했어요. 다시 연결을 눌러 주세요.'
ENDED = '연결 시간이 지나 화면을 닫았어요. 다시 연결을 눌러 주세요.'
OTHER_MERCHANT = '로그인은 됐지만 블리스풀 영어 스튜디오 사업장을 확인하지 못했어요.'
NOT_KEPT = '로그인을 저장하지 못했어요. 다시 연결을 눌러 주세요.'


class ConnectError(Exception):
    """A fixed message that is safe to show. Never a browser error."""


class SignIn:
    """The provider page inside the child process."""

    def __init__(self, runtime_browser, context, prepare=lambda context: None):
        self.browser, self.context, self.prepare = runtime_browser, context, prepare
        self.notice, self.connected, self.checked = '', False, ''
        context.on('page', self._watch)
        self._watch(context.new_page())

    def _watch(self, page):
        page.set_default_timeout(6_000)
        page.on('dialog', self._dialog)

    def _dialog(self, dialog):
        # An alert would otherwise freeze the page. Its text tells the teacher what went wrong.
        self.notice = dialog.message[:200]
        dialog.accept() if dialog.type == 'alert' else dialog.dismiss()

    @property
    def page(self):
        # The identity check may open its own window.
        return self.context.pages[-1]

    def open(self):
        self.page.goto(ORIGIN, wait_until='domcontentloaded', timeout=25_000)
        try:
            self._password().wait_for(state='visible', timeout=10_000)
        except Exception:
            pass  # A changed page is still shown as it is.

    def _password(self):
        return self.page.locator('input[type=password]').filter(visible=True).first

    def _name(self):
        return self.page.locator('input:not([type=password]):not([type=checkbox]):not([type=hidden])').filter(
            visible=True).first

    def _asks_password(self):
        return _at(self.page.url, ORIGIN) and self._password().count() == 1 and self._name().count() == 1

    def login(self, name, password):
        if not self._asks_password():
            return
        self._name().fill(name)
        self._password().fill(password)
        self.page.get_by_role('button', name='로그인', exact=True).filter(visible=True).first.click()
        self.page.wait_for_timeout(2_000)

    def tap(self, x, y):
        self.page.mouse.click(x * WIDTH, y * HEIGHT)
        self.page.wait_for_timeout(700)

    def type(self, text):
        # One box on the website writes to the field the teacher tapped, or to the first empty one.
        kind = self.page.evaluate("""() => {
            const usable = e => e && e.matches('input,textarea') && !e.disabled && !e.readOnly;
            let field = document.activeElement;
            if (!usable(field)) {
                field = [...document.querySelectorAll('input:not([type=checkbox]):not([type=radio]),textarea')]
                    .find(e => usable(e) && !e.value && e.getClientRects().length);
                field?.focus();
            }
            return !field ? '' : field.maxLength === 1 ? 'digit' : 'field';
        }""")
        if not kind:
            self.notice = '입력할 칸을 화면에서 먼저 눌러 주세요.'
            return
        if kind == 'field':
            self.page.keyboard.press('Control+A')
        self.page.keyboard.type(text, delay=25)
        self.page.wait_for_timeout(300)

    def key(self, name):
        self.page.keyboard.press(name)
        self.page.wait_for_timeout(500)

    def scroll(self, down):
        self.page.mouse.move(WIDTH * .75, HEIGHT / 2)
        self.page.mouse.wheel(0, 500 if down else -500)
        self.page.wait_for_timeout(300)

    def _signed_in(self):
        return _at(self.page.url, DASHBOARD) or _at(self.page.url, MERCHANTS)

    def finish(self):
        """Confirm the exact business, try the saved state alone, then keep it."""
        page = self.page
        page.set_viewport_size(dict(width=1366, height=HEIGHT))
        if not verify_merchant(page):
            raise ConnectError(OTHER_MERCHANT)
        state = provider_state(self.context.storage_state())
        alone = self.browser.new_context(storage_state=state, viewport=dict(width=1366, height=HEIGHT))
        try:
            self.prepare(alone)
            check = alone.new_page()
            check.set_default_timeout(8_000)
            check.goto(DASHBOARD, wait_until='domcontentloaded', timeout=20_000)
            if not verify_merchant(check):
                raise ConnectError(NOT_KEPT)
            browser.save_session(provider_state(alone.storage_state()))
        finally:
            alone.close()
        self.connected = True

    def state(self):
        if not self.connected and self._signed_in() and self.checked != self.page.url:
            # Try once for each arrival; the teacher may still need to choose something.
            self.checked = self.page.url
            try:
                self.finish()
            except ConnectError as exc:
                self.notice = str(exc)
            except Exception:
                self.notice = OTHER_MERCHANT
            if not self.connected:
                self.page.set_viewport_size(dict(width=WIDTH, height=HEIGHT))
        elif not self._signed_in():
            self.checked = ''
        notice, self.notice = self.notice, ''
        if self.connected:
            return dict(step='connected', notice='')
        if self._asks_password():
            return dict(step='login', notice=notice)
        picture = self.page.screenshot(type='jpeg', quality=60, timeout=10_000)
        return dict(step='screen', notice=notice, image=base64.b64encode(picture).decode('ascii'))


def handle(signin, command):
    action = command.get('action')
    if action == 'start':
        signin.open()
    elif action == 'login':
        signin.login(command['name'], command['password'])
    elif action == 'tap':
        signin.tap(command['x'], command['y'])
    elif action == 'type':
        signin.type(command['text'])
    elif action == 'key':
        signin.key(command['key'])
    elif action == 'scroll':
        signin.scroll(command['down'])
    else:
        signin.page.wait_for_timeout(200)
    return signin.state()


def _child(prepare=lambda context: None):
    from playwright.sync_api import sync_playwright
    deadline = time.monotonic() + TOTAL_SECONDS
    with sync_playwright() as runtime:
        # The sign-in page needs its pictures, so only the memory options are shared.
        chromium = runtime.chromium.launch(headless=True, timeout=15_000, args=[
            flag for flag in browser._LIGHT_BROWSER if 'imagesEnabled' not in flag])
        context = chromium.new_context(viewport=dict(width=WIDTH, height=HEIGHT), locale='ko-KR',
                                       timezone_id='Asia/Seoul', accept_downloads=False)
        prepare(context)
        signin = SignIn(chromium, context, prepare)
        while time.monotonic() < deadline:
            if not select.select([sys.stdin], [], [], IDLE_SECONDS)[0]:
                break
            line = sys.stdin.readline()
            if not line:
                break
            try:
                reply = handle(signin, json.loads(line))
            except ConnectError as exc:
                reply = dict(step='failed', notice=str(exc))
            except Exception:
                # A slow page is not the end. Browser errors may quote the page, so none is passed on.
                try:
                    reply = signin.state()
                except Exception:
                    reply = dict(step='failed', notice=FAILED)
            sys.stdout.write(json.dumps(reply) + '\n')
            sys.stdout.flush()
            if reply['step'] in ('connected', 'failed'):
                break


class Connection:
    """The one sign-in open at a time. A new one replaces it."""

    def __init__(self, command):
        env = {key: os.environ[key] for key in _ENV if key in os.environ}
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, start_new_session=True, env=env)
        # The browser must not outlive an abandoned page, whatever it is doing.
        self.timer = threading.Timer(TOTAL_SECONDS + 60, self.close)
        self.timer.daemon = True
        self.timer.start()

    def ask(self, command):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps(command).encode('ascii') + b'\n')
                self.process.stdin.flush()
                return self._reply(time.monotonic() + REPLY_SECONDS)
            except (OSError, ValueError):
                raise ConnectError(ENDED) from None

    def _reply(self, deadline):
        data = b''
        while not data.endswith(b'\n'):
            left = deadline - time.monotonic()
            if left <= 0 or len(data) > _LINE_LIMIT:
                raise ConnectError(FAILED)
            if not select.select([self.process.stdout], [], [], left)[0]:
                continue
            chunk = os.read(self.process.stdout.fileno(), 65_536)
            if not chunk:
                raise ConnectError(ENDED)
            data += chunk
        return json.loads(data)

    def close(self):
        self.timer.cancel()
        try:
            _stop(self.process)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass


_guard = threading.Lock()
_current = None


def available():
    return browser.requested() and bool(browser._session_file()) and browser.STATE_FILE.is_file()


def close():
    global _current
    with _guard:
        old, _current = _current, None
    if old:
        old.close()


def start(command=None):
    """Open the sign-in page. Returns its token and first state."""
    global _current
    close()
    if not browser.memory_available():
        raise ConnectError('서버가 바빠요. 잠시 뒤 다시 눌러 주세요.')
    try:
        connection = Connection(command or [sys.executable, str(Path(__file__).resolve())])
    except OSError:
        raise ConnectError(FAILED) from None
    with _guard:
        replaced, _current = _current, connection
    if replaced:
        replaced.close()
    return dict(ask(connection.token, dict(action='start')), token=connection.token)


def ask(token, command):
    connection = _current
    if not connection or not secrets.compare_digest(connection.token.encode(), str(token).encode()):
        raise ConnectError(ENDED)
    try:
        reply = connection.ask(command)
    except ConnectError:
        _drop(connection)
        raise
    if reply.get('step') in ('connected', 'failed'):
        _drop(connection)
    return reply


def _drop(connection):
    global _current
    with _guard:
        if _current is connection:
            _current = None
    connection.close()


def command_from(data):
    """Accept only the few things a person can do on the sign-in page."""
    action = data.get('action')
    if action == 'look':
        return dict(action='look')
    if action == 'login':
        name, password = data.get('name'), data.get('password')
        if (isinstance(name, str) and 0 < len(name.strip()) <= 100
                and isinstance(password, str) and 0 < len(password) <= 200):
            return dict(action='login', name=name.strip(), password=password)
        raise ValueError('아이디와 비밀번호를 입력해 주세요.')
    if action == 'tap':
        x, y = data.get('x'), data.get('y')
        if all(type(v) in (int, float) and 0 <= v <= 1 for v in (x, y)):
            return dict(action='tap', x=x, y=y)
    if action == 'type' and isinstance(data.get('text'), str) and 0 < len(data['text']) <= 100:
        return dict(action='type', text=data['text'])
    if action == 'key' and data.get('key') in KEYS:
        return dict(action='key', key=data['key'])
    if action == 'scroll' and type(data.get('down')) is bool:
        return dict(action='scroll', down=data['down'])
    raise ValueError('요청을 확인해 주세요.')


if __name__ == '__main__':
    _child()
