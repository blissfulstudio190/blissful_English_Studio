from flask import request

import studio_canonical_address as canonical_address
import studio_search_pages as search_pages
import studio_settings as settings
import studio_teacher_address as teacher_address


def public_cache_policy(status):
    if settings.STAGING or request.method not in ('GET', 'HEAD') or status not in (200, 304):
        return 'no-store'
    if request.endpoint in ('studio_asset', 'studio_module'):
        return 'public, max-age=31536000, immutable'
    if request.endpoint in ('studio_shortcut_icon','studio_apple_touch_icon','studio_favicon','studio_push_badge','studio_footer_wordmark','studio_footer_wordmark_mobile'):
        return 'public, max-age=86400'
    if request.endpoint == 'post_thumbnail':
        return 'private, no-cache'  # recheck publication before reusing a thumbnail
    if request.endpoint == 'static' and request.view_args.get('filename') in (
        'home-banner-1900x140.webp', 'top-banner.webp', 'top-banner-1024.webp', 'top-banner-1536.webp', 'teacher-karen.webp', 'teacher-karen-240.webp', 'garden-growth-preview.webp', 'blissful-icon-192.png', 'blissful-icon-512.png',
        'blissful-home-v3-180.png', 'blissful-home-v3-192.png', 'blissful-home-v3-512.png',
        'blissful-home-v3-512-maskable.png'
    ):
        return 'public, max-age=86400'
    if request.endpoint == 'static' and request.args.get('v') and (request.view_args.get('filename') or '').startswith('garden/'):
        return 'public, max-age=2592000'  # a repainted Greenhouse picture gets a new ?v=
    if request.endpoint == 'static':
        return static_cache_policy(request.view_args.get('filename') or '')
    return 'no-store'


def static_cache_policy(filename):
    """Shipped, account-independent files only; index.html embeds session data."""
    suffix = filename.rpartition('.')[2].lower()
    if suffix in ('webp', 'png', 'jpg', 'jpeg', 'svg', 'mp3'):
        return 'public, max-age=86400'
    if suffix == 'woff2' or filename.startswith('spelling/en-'):
        return 'public, max-age=31536000, immutable'  # a new file gets a new name or ?v=
    # Unversioned code must match the page: keep a copy, but revalidate every use.
    return 'no-cache' if suffix in ('js', 'css') else 'no-store'


def robots_policy(status):
    if teacher_address.active():
        return 'noindex, nofollow'
    # A noindex on the move itself would drop the page instead of transferring it.
    if canonical_address.moved(status):
        return None
    if request.endpoint in search_pages.SEO_ENDPOINTS:
        return 'noindex' if status != 200 or not search_pages.seo_enabled() else None
    # Googlebot-Image may crawl only these fixed public favicon assets.
    if (not settings.STAGING or settings.REVIEW_MODE) and request.method in ('GET', 'HEAD') and status in (200, 304):
        if request.path in ('/favicon.ico','/blissful-bookmark-icon.png','/blissful-studio-icon-192.png',
                            '/blissful-studio-icon-512.png','/blissful-studio-icon-180.png',
                            '/apple-touch-icon.png','/apple-touch-icon-precomposed.png'):
            return None
        if request.path == '/' and status == 200 and not request.args.get('page') and not request.args.get('post') and request.args.get('shortcut') != '1':
            return None
    return 'noindex, nofollow'


def headers(resp):
    if settings.PUBLIC or settings.STAGING: resp.headers['Strict-Transport-Security']='max-age=31536000'
    resp.headers['X-Content-Type-Options']='nosniff';resp.headers['Referrer-Policy']='no-referrer';resp.headers['X-Frame-Options']='SAMEORIGIN' if request.endpoint in ('analytics_frame','teacher_student_preview') else 'DENY'
    resp.headers['Permissions-Policy']='camera=(), geolocation=(), microphone=(self)'
    # Only published picture slides explicitly opt in to private revalidation.
    # Drafts, scraps, errors, staging and all other authenticated APIs remain no-store.
    slide_revalidation = (not settings.STAGING and request.method in ('GET', 'HEAD')
                          and request.endpoint == 'post_slide' and resp.status_code in (200, 304)
                          and resp.cache_control.private and resp.cache_control.no_cache
                          and not resp.cache_control.no_store)
    if not slide_revalidation:
        resp.headers['Cache-Control'] = public_cache_policy(resp.status_code)
    if request.endpoint in ('analytics_frame',): resp.headers['Content-Security-Policy']="frame-ancestors 'self'"
    if request.endpoint == 'static' and request.path.endswith('.woff2'):
        # The sandboxed student preview has an opaque origin; fonts always need CORS there.
        resp.headers['Access-Control-Allow-Origin'] = '*'
    robots = robots_policy(resp.status_code)
    if robots:
        resp.headers['X-Robots-Tag'] = robots
    return resp
