"""Give the teacher a separate web address, so a browser can hold a teacher and a student login.

Session cookies belong to one address. The teacher address never signs a student in, and
the usual address is unchanged, including its own teacher login. Off until configured.
"""
from urllib.parse import quote, urlsplit

from flask import redirect, request

import studio_settings as settings
from studio_request_context import auth, error


# Pages that belong to visitors and students. A teacher may still open them here.
# studio_search_pages.SEO_ENDPOINTS without robots.txt; a test keeps the two together.
VISITOR_ENDPOINTS = frozenset((
    'seo_sitemap', 'seo_rss', 'seo_archive', 'seo_article', 'seo_about', 'seo_journal',
    'index', 'mock_exam', 'review_policy', 'explore_student_screens', 'instructor_page'))
# Every request that starts or completes a non-teacher login. Reading, signing out and
# the teacher's own work on student records are not listed.
OTHER_LOGINS = ('/api/student/login', '/api/student/register', '/api/student/signup-',
                '/api/student/request-link', '/api/student/consume-link', '/api/student/social/',
                '/api/guest-trial/', '/api/instructor/login')


def active():
    """The Host header only selects the one configured address; it is never echoed."""
    return bool(settings.TEACHER_URL) and request.host.lower() == urlsplit(settings.TEACHER_URL).netloc.lower()


def teacher_origin():
    """Where links meant for the teacher should open."""
    return settings.TEACHER_URL or settings.BASE_URL


def separate_logins():
    if not active():
        return None
    if request.path.startswith(OTHER_LOGINS):
        return error('선생님 전용 주소입니다. 학생 로그인과 회원가입은 ' + settings.BASE_URL + ' 에서 해주세요.', 403)
    if request.method not in ('GET', 'HEAD') or request.endpoint not in VISITOR_ENDPOINTS or auth():
        return None
    if request.endpoint == 'index':
        if request.path == '/admin-login' or request.args.get('page') == 'admin':
            return None
        if not set(request.args) - {'shortcut'}:
            return redirect('/admin-login', code=302)
    # A shared link copied from the teacher's tab still opens for everyone else.
    query = request.query_string.decode('ascii', 'ignore')
    return redirect(settings.BASE_URL + quote(request.path) + ('?' + query if query else ''), code=302)
