"""Public mock exam links. A visitor enters a name and becomes a teacher-visible student record."""
from studio_support import contact_support
from html import escape
from pathlib import Path
import secrets
import time

from flask import Response, abort, jsonify, request, session

import studio_mock_guests as guests
import studio_mock_limits as limits
import studio_public_config as public_config
import studio_request_context as context
import studio_settings as settings
import studio_site_content as site_content
from studio_assets import startup_shell
from studio_http import private_response
from studio_page import select_initial_studio_view
from studio_security import password_hash

TEMPLATE = Path(__file__).resolve().parent / 'templates' / 'mock_exam.html'


def available():
    return not (settings.REVIEW_MODE or context.in_review_scope())


def entry_page(exam, state):
    link = guests.LINKS[exam]
    boot = dict(exam=exam, state=state)
    page = (TEMPLATE.read_text(encoding='utf-8').replace('{{label}}', link['label'])
            .replace('{{boot}}', site_content.seo_json(boot)))
    response = Response(page, status=410 if state == 'expired' else 200, mimetype='text/html')
    return private_response(response)


def exam_page(exam, account):
    """Serve the existing member exam with only the exam section available."""
    fields = tuple((item['label'], item['value']) for item in site_content.public_business_details())
    page = startup_shell(context.now().date(), fields, 'member')
    page = page.replace('<script src="/analytics-client.js"></script>', '', 1)
    page = select_initial_studio_view(page, 'myLessons')
    payload = dict(config=public_config.config().get_json(), me=dict(student=dict(account), teacher=False))
    link = guests.LINKS[exam]
    mock = dict(exam=exam, expires=int(link['expires'].timestamp() * 1000))
    head = ('<link rel="stylesheet" href="/static/mock-exam.css"><script>window.studioMockExam=Object.freeze(' + site_content.seo_json(mock) + ')</script>'
            '<script type="application/json" id="studioBootstrap">' + site_content.seo_json(payload) + '</script>')
    page = page.replace('</head>', head + '</head>', 1).replace('<body>', '<body class="mock-exam-page">', 1)
    # Startup code still reads these controls, so keep them in the document but out of reach.
    for tag in ('header', 'footer'):
        page = page.replace(f'<{tag}>', f'<{tag} style="display:none!important">', 1)
    bar = ('<p class="mock-exam-bar"><strong>' + escape(account['name']) + '</strong>'
           '<a href="/mock/' + exam + '?new=1">다른 이름으로 시작</a></p>')
    page = page.replace('<main', bar + '<main', 1)
    response = Response(page, mimetype='text/html')
    return private_response(response)


def create_guest(c, exam, name):
    ident = guests.PREFIX + secrets.token_hex(16)
    now = time.time()
    c.execute('BEGIN IMMEDIATE')
    count = c.execute('SELECT COUNT(*) FROM students WHERE substr(id,1,?)=?',
                      (len(guests.PREFIX), guests.PREFIX)).fetchone()[0]
    if count >= limits.MAX_GUESTS:
        c.rollback()
        return None
    # No usable email or password. The signup trigger tells the teacher about the new student.
    c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,
                 consented_at,email_notifications,guest_contact_email,guest_focus) VALUES(?,?,?,'',?,?,1,?,?,0,'',?)""",
              (ident, name, ident + '@mock.blissful.invalid', password_hash(secrets.token_urlsafe(32)), now,
               settings.POLICY_VERSION, now, '비회원 모의고사 · ' + guests.LINKS[exam]['label']))
    c.commit()
    return ident


def register_routes(app):
    @app.get('/mock/<exam>')
    def mock_exam(exam):
        if exam not in guests.LINKS or not available():
            abort(404)
        if not guests.is_open(exam, context.now()):
            return entry_page(exam, 'expired')
        if context.auth() or session.get('instructor'):
            return entry_page(exam, 'teacher')
        if session.get('student_id'):
            return entry_page(exam, 'member')
        owner = guests.cookie_guest()
        if owner and request.args.get('new') != '1':
            with context.db() as c:
                account = context.student_row(c, owner)
            if account:
                return exam_page(exam, account)
        return entry_page(exam, 'name')

    @app.post('/api/mock/<exam>/start')
    def start_mock_exam(exam):
        if exam not in guests.LINKS or not available():
            return context.error('Not found.', 404)
        if not guests.is_open(exam, context.now()):
            return context.error('이 링크의 이용 기간이 끝났어요.', 410)
        if context.auth() or session.get('instructor') or session.get('student_id'):
            return context.error('이미 로그인되어 있어요. 새로고침해 주세요.', 409)
        if context.throttled('mock_exam'):
            return context.error('잠시 후 다시 시도해 주세요.', 429)
        try:
            data = context.body()
        except ValueError:
            return context.error('이름을 입력해 주세요.')
        name = ' '.join(str(data.get('name') or '').split())
        if not 1 <= len(name) <= 40 or not name.isprintable():
            return context.error('이름을 40자 이내로 입력해 주세요.')
        if data.get('consent') is not True:
            return context.error('안내 내용에 동의해 주세요.', 403)
        with context.db() as c:
            owner = create_guest(c, exam, name)
        if not owner:
            return context.error(contact_support('참여 인원이 모두 찼어요.'), 429)
        response = jsonify(ok=True)
        response.set_cookie(guests.COOKIE, guests.serializer().dumps(owner), max_age=30 * 86400,
                            httponly=True, samesite='Lax', secure=bool(settings.PUBLIC or settings.STAGING))
        return response
