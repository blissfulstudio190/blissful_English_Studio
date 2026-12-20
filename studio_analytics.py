"""Consent-gated, isolated analytics delivery. Never expose the application DOM to GA."""
from pathlib import Path

from flask import Response, abort, request

from studio_http import PRIVATE_CACHE, private_response
import studio_request_context as context
import studio_settings as settings
from studio_request_context import auth


GA_SOURCE = Path(__file__).resolve().parent / 'frontend' / 'analytics'
GA_SHARED_JS = (GA_SOURCE / 'shared.js').read_text(encoding='utf-8')
GA_CLIENT_JS = "(function(){'use strict';\nif(location.protocol!=='https:'||location.pathname.startsWith('/review')||window.parent!==window)return;\n" + GA_SHARED_JS + (GA_SOURCE / 'client.js').read_text(encoding='utf-8')
GA_FRAME_JS = "(function(){'use strict';\n" + GA_SHARED_JS + (GA_SOURCE / 'frame.js').read_text(encoding='utf-8')
GA_FRAME_HTML = (GA_SOURCE / 'frame.html').read_text(encoding='utf-8').replace('__ANALYTICS_SCRIPT__', GA_FRAME_JS)
EXCLUSION_COOKIE = 'blissful_analytics_excluded'


def analytics_enabled():
    return not settings.CORE_LAUNCH and context.is_live_member_environment()


def analytics_response(body, mimetype):
    # These endpoints depend on the current visitor's session and exclusion flag.
    return Response(body, mimetype=mimetype, headers={'Cache-Control':PRIVATE_CACHE, 'Vary':'Cookie'})


def analytics_client():
    script = GA_CLIENT_JS if analytics_enabled() else ''
    if script and auth():
        script += '\nwindow.blissfulAnalytics?.excludeTeacher();'
    return analytics_response(script, 'application/javascript')


def analytics_frame():
    if not analytics_enabled() or auth() or request.cookies.get(EXCLUSION_COOKIE) == '1':
        abort(404)
    return analytics_response(GA_FRAME_HTML, 'text/html')


def persist_manual_exclusion(response):
    # Set the first-party flag before any analytics client executes, including
    # deep links and subsequent reloads. Never set it on unrelated API calls.
    if (request.method == 'GET' and request.args.get('analytics') == 'off'
            and response.mimetype == 'text/html' and analytics_enabled()):
        response.set_cookie(EXCLUSION_COOKIE, '1', max_age=31536000, secure=True, samesite='Lax')
        private_response(response)
        response.vary.add('Cookie')
    return response


def register_routes(app):
    app.get('/analytics-client.js')(analytics_client)
    app.get('/analytics-frame')(analytics_frame)
    app.after_request(persist_manual_exclusion)
