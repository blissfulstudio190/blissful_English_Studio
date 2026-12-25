"""Send visitors and search engines from the original studio address to the current one."""
from urllib.parse import quote, urlsplit

from flask import redirect, request, session

import studio_settings as settings
from studio_search_pages import SEO_ENDPOINTS
from studio_social_providers import LEGACY_ORIGIN


# Pages a person or crawler opens. APIs, sign-in callbacks, payment returns, calendar
# feeds, health checks and icons keep answering on the original address, because
# their callers may not follow a redirect. robots.txt must stay readable per host.
MOVED_ENDPOINTS = (SEO_ENDPOINTS - {'seo_robots'}) | {'index', 'mock_exam', 'review_policy'}
# Search Console rereads its ownership tag at the original address during a move.
OWNERSHIP_CHECK = 'Google-Site-Verification'


def redirect_original_address():
    """Cookies belong to one address, so an existing sign-in finishes where it began."""
    current = urlsplit(settings.BASE_URL)
    original = urlsplit(LEGACY_ORIGIN).netloc
    if (request.method not in ('GET', 'HEAD') or request.endpoint not in MOVED_ENDPOINTS
            or request.host.lower() != original
            or current.scheme != 'https' or current.netloc.lower() in ('', original)
            or settings.STAGING or settings.REVIEW_MODE
            or session or OWNERSHIP_CHECK in request.user_agent.string):
        return None
    query = request.query_string.decode('ascii', 'ignore')
    return redirect(settings.BASE_URL + quote(request.path) + ('?' + query if query else ''), code=301)


def moved(status):
    return status == 301 and request.endpoint in MOVED_ENDPOINTS
