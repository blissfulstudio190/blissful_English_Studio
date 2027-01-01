import hmac
import sqlite3
import time
from pathlib import Path

from flask import jsonify, request, session

import studio_request_context as context
import studio_review_pages as review_pages
import studio_search_pages as search_pages
import studio_settings as settings
import studio_site_content as site_content
from studio_request_context import body, error, review_request


def accept_policies():
    if body().get('version')!=settings.POLICY_VERSION: return error('Review the current policies.')
    with context.db() as c:
        r=context.student(c)
        if not r: return error('Sign in first.',401)
        c.execute('UPDATE students SET policy_version=?,consented_at=? WHERE id=?',(settings.POLICY_VERSION,time.time(),r['id']))
        return jsonify(student=dict(context.student(c)))


def staging_access():
    if not settings.STAGING or (request.path=='/healthz' and request.method in ('GET','HEAD')):
        return None
    if settings.REVIEW_MODE and request.method in ('GET','HEAD') and request.endpoint in search_pages.SEO_ENDPOINTS:
        return None
    if settings.REVIEW_MODE and request.method in ('GET','HEAD') and request.path in ('/','/analytics-client.js','/analytics-frame','/static/top-banner.webp','/static/teacher-karen.webp','/static/fonts/gelasio.css','/static/fonts/gelasio.woff2','/static/fonts/gelasio-italic.woff2','/static/blissful-icon-192.png','/review-policy/privacy','/review-policy/terms','/review-policy/refund','/policy/privacy','/policy/terms','/policy/refund'):
        return None
    # Only the existing public landing alias and fixed branding assets are public.
    # Keep the real studio, private APIs, test checkout and service worker protected.
    if settings.REVIEW_MODE and request.method in ('GET','HEAD'):
        if request.path in ('/home-screen','/blissful-studio.webmanifest') or request.path in review_pages.REVIEW_SHORTCUT_BRANDING_PATHS:
            return None
        if request.path.rstrip('/')=='/studio' and not request.args:
            return None
    if review_request(): return None
    credentials=request.authorization
    if credentials and credentials.type=='basic' and credentials.username=='studio' and hmac.compare_digest((credentials.password or '').encode(),settings.STAGING_KEY.encode()):
        return None
    return 'Private test site. Sign in to continue.', 401, {'WWW-Authenticate':'Basic realm="Blissful English Studio test"', 'Cache-Control':'no-store'}


def protect_posts():
    # Content Studio is retired. Keep existing published media and normal post editing intact.
    if request.path.startswith('/api/admin/content-studio/') or request.path in ('/api/admin/content-studio','/studio-advanced-editor') or request.path.startswith('/static/shotstack-editor/'):
        return error('Not found.',404)
    if request.method=='POST' and (not request.is_json or request.headers.get('X-Booking-Request')!='1'):
        return error('Invalid request.',403)


def restrict_trial_guest():
    if not str(session.get('student_id','')).startswith('trialguest_') or not request.path.startswith('/api/'): return None
    allowed={'/api/config','/api/policies','/api/slots','/api/student/me','/api/student/logout','/api/student/accept-policies','/api/student/passes','/api/student/history','/api/passes/purchase','/api/book','/api/student/change','/api/studio/reviews','/api/studio/lesson-reviews','/api/daily-beatitudes','/api/daily-beatitudes/view','/api/board','/api/studio/contact','/api/social-share/config'}
    if request.path=='/api/admin/login' and request.method=='POST': return None
    if request.path not in allowed or (request.path=='/api/studio/reviews' and request.method!='GET'): return error('비회원 체험 이용에는 제공되지 않는 기능입니다.',403)


def register_routes(app):
    @app.get('/api/policies')
    def policies():
        return jsonify(version=settings.POLICY_VERSION,approved=settings.PUBLIC and settings.POLICY_APPROVED,contact=settings.CONTACT,**{n:site_content.policy_text(n) for n in site_content.POLICY_TITLES})

    app.post('/api/student/accept-policies')(accept_policies)

    @app.get('/healthz')
    def staging_health():
        # Bounded, read-only readiness probe. Never create a new DB on a typo,
        # run migrations, write records or contact external providers here.
        connection=None
        try:
            connection=sqlite3.connect(Path(settings.DB).resolve().as_uri()+'?mode=ro',uri=True,timeout=1)
            connection.execute('PRAGMA busy_timeout=1000')
            for table in ('students','pass_orders','bookings'):
                connection.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone()
            return 'OK', 200, {'Cache-Control':'no-store'}
        except (sqlite3.Error,OSError,ValueError):
            return 'Service temporarily unavailable', 503, {'Cache-Control':'no-store'}
        finally:
            if connection is not None: connection.close()
