import gzip
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask import Response, abort, redirect, request, session

import studio_home_feed as home_feed
import studio_lesson_reviews as lesson_reviews
import studio_member_sessions as member_sessions
import studio_request_context as context
import studio_review_pages as review_pages
import studio_search_pages as search_pages
import studio_settings as settings
import studio_site_content as site_content
import studio_contact_channels as contact_channels
from studio_assets import brotli_body, public_scripts, public_styles, startup_shell
from studio_modules import module_asset
from studio_public_home import garden_script, guest_home, home_assets
from studio_request_context import auth



def choose_home_shell(role, fields):
    public_home = role == 'guest' and request.path == '/' and not settings.STAGING and 'BlissfulStudioApp/' not in request.user_agent.string and all(
        key.startswith('utm_') or key == 'analytics' for key in request.args)
    day = context.now().date()
    return guest_home(day, fields) if public_home else startup_shell(day, fields, role)


def public_home_gzip(role):
    # Never compress reflected query parameters or credentialed pages.
    return (role == 'guest' and request.path == '/' and not request.args
            and not request.cookies and not session and not settings.STAGING
            and request.accept_encodings['gzip'] > 0)


def home_head(page, admin_entry):
    shortcut = not admin_entry and (request.path == '/home-screen' or request.args.get('shortcut') == '1')
    if not shortcut:
        page = search_pages.seo_apply_head(page, search_pages.SEO_TITLE, search_pages.SEO_DESCRIPTION, '/', kind='home')
        return page
    # Preserve launcher branding, canonical URL and metadata before styles/scripts.
    page = search_pages.seo_apply_head(page, 'Blissful Studio', search_pages.SEO_DESCRIPTION, '/home-screen', kind='home')
    page = page.replace('name="robots" content="index, follow, max-image-preview:large"', 'name="robots" content="noindex, nofollow"', 1)
    page = review_pages.shortcut_launcher_icon(page)
    for tag in ('<meta property="og:title" content="Blissful Studio">', '<meta name="twitter:title" content="Blissful Studio">'):
        page = page.replace(tag, '', 1).replace('<script src="/analytics-client.js">', tag+'<script src="/analytics-client.js">', 1)
    return page

NOT_FOUND_PAGE = '''<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>페이지를 찾을 수 없어요 | Blissful English Studio</title><style>
body{margin:0;min-height:100vh;display:grid;place-content:center;justify-items:center;gap:12px;padding:24px;box-sizing:border-box;
background:#fdfcfa;color:#312a3d;font:16px/1.6 "Gowun Dodum","Noto Sans KR","Malgun Gothic",sans-serif;text-align:center;word-break:keep-all}
img{width:72px;height:72px}h1{margin:0;font-size:22px;font-weight:400}p{margin:0}
a{display:inline-flex;align-items:center;min-height:44px;padding:0 20px;border-radius:8px;background:#665087;color:#fff;text-decoration:none}
</style></head><body><img src="/static/blissful-icon-192.png" alt=""><h1>페이지를 찾을 수 없어요</h1>
<p>주소가 바뀌었거나 삭제된 페이지예요.</p><a href="/">홈으로 가기</a></body></html>'''


def not_found(exc):
    # Only a person opening a page gets the page; API calls and files keep the plain reply.
    if (request.method not in ('GET', 'HEAD') or request.path.startswith(('/api/', '/static/', '/studio-assets/', '/studio-modules/'))
            or 'text/html' not in request.headers.get('Accept', '')):
        return exc
    return Response(NOT_FOUND_PAGE, status=404, mimetype='text/html')


# Public links are fixed navigation aliases, not arbitrary redirects. Keep the
# established destination routes as the single owner of access and UI behavior.
PUBLIC_SHORT_LINKS = {
    '/contact': '/?page=home&entry=contactCenterOpen',
    '/kakao': '/?page=home&entry=contactCenterOpen',
    '/booking': '/#booking',
    '/pricing': '/?page=home&entry=homePrices',
    '/trial': '/?page=trial',
    '/signup': '/?page=signup',
    '/login': '/?page=login',
    '/about': '/?page=about',
}
MEMBER_SHORT_LINKS = {'/booking': '/?page=booking', '/pricing': '/?page=passes'}
SHARE_CHANNELS = frozenset(('google', 'google_maps', 'naver', 'daangn', 'instagram', 'facebook',
                            'youtube', 'kakao', 'tiktok', 'bing', 'threads', 'x'))
SHARE_MEDIA = frozenset(('organic', 'social', 'referral', 'cpc', 'qr', 'email'))
SHARE_SHORT_SOURCES = {'kakao': 'social', 'instagram': 'social', 'google_maps': 'referral'}


def public_short_destination(path, args, member=False):
    destination = MEMBER_SHORT_LINKS.get(path) if member else None
    parts = urlsplit(destination or PUBLIC_SHORT_LINKS[path])
    query = dict(parse_qsl(parts.query))
    source = args.get('utm_source', '').lower()
    source = {'karrot': 'daangn', 'daum': 'kakao', 'twitter': 'x'}.get(source, source)
    medium = args.get('utm_medium', '').lower()
    short = args.get('from', '').lower()
    if source not in SHARE_CHANNELS and short in SHARE_SHORT_SOURCES:
        source, medium = short, SHARE_SHORT_SOURCES[short]
    if source in SHARE_CHANNELS:
        query.update(utm_source=source, utm_medium=medium if medium in SHARE_MEDIA else 'referral')
    if args.get('analytics') == 'off':
        query['analytics'] = 'off'
    return urlunsplit(('', '', parts.path, urlencode(query), parts.fragment))


def public_code(asset, mimetype):
    """One versioned file, in the smallest form that the browser accepts."""
    smallest = brotli_body(asset) if request.accept_encodings['br'] > 0 else None
    encoding = 'br' if smallest else 'gzip' if request.accept_encodings['gzip'] > 0 else ''
    response = Response(smallest or asset[2 if encoding else 1], mimetype=mimetype)
    if encoding:
        response.headers['Content-Encoding'] = encoding
    response.vary.add('Accept-Encoding')
    return response


def register_routes(app):
    app.register_error_handler(404, not_found)

    @app.get('/studio-assets/<group>-<digest>.css', defaults={'extension':'css'})
    @app.get('/studio-assets/<group>-<digest>.js', defaults={'extension':'js'})
    def studio_asset(group, digest, extension):
        if group == 'home':
            asset = home_assets()[1 if extension == 'css' else 2]
        elif group == 'gardens':
            asset = garden_script() if extension == 'js' else None
        elif group == 'styles':
            asset = public_styles() if extension == 'css' else None
        else:
            asset = public_scripts().get(group) if extension == 'js' else None
        if not asset or asset[0] != digest:
            abort(404)
        return public_code(asset, 'text/css' if extension == 'css' else 'text/javascript')

    @app.get('/studio-modules/<digest>/<path:name>.mjs')
    def studio_module(digest, name):
        attempt = request.args.get('retry', '')
        asset = module_asset(name, digest, attempt if re.fullmatch(r'[1-9]\d?', attempt) else '')
        if not asset:
            abort(404)
        response = public_code(asset, 'text/javascript')
        # The sandboxed sample page has no origin of its own. This is the same public code for everyone.
        response.headers['Access-Control-Allow-Origin'] = '*'
        return response

    def public_short_link():
        if settings.REVIEW_MODE:
            abort(404)
        path = request.path.rstrip('/')
        member = bool(session.get('student_id')) and not auth()
        channel = contact_channels.kakao_chat_url() if path == contact_channels.KAKAO_PATH else ''
        response = redirect(channel or public_short_destination(path, request.args, member), code=302)
        if channel:
            response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        response.vary.add('Cookie')
        return response

    for path in PUBLIC_SHORT_LINKS:
        app.add_url_rule(path, endpoint='public_short_' + path[1:], view_func=public_short_link,
                         methods=['GET'], strict_slashes=False)


    @app.route('/')
    @app.route('/home-screen')
    @app.get('/admin-login')
    def index():
        if settings.REVIEW_MODE:
            abort(404)
        role = 'teacher' if auth() else 'member' if session.get('student_id') else 'guest'
        fields = tuple((item['label'], item['value']) for item in site_content.public_business_details())
        page = choose_home_shell(role, fields)
        admin_entry=request.path=='/admin-login' or request.args.get('page')=='admin'
        page=home_head(page, admin_entry)
        # Only published posts and reviews reach the page, escaped, after the shared cache.
        page=page.replace('<!-- HOME_REVIEWS -->', '' if admin_entry or role!='guest' else lesson_reviews.home_reviews(), 1)
        sections, feed = home_feed.home_feed('teacher' if admin_entry else role)
        page=page.replace('<!-- HOME_SECTIONS -->', sections, 1).replace('<!-- HOME_FEED -->', feed, 1)
        if 'data-for="student"' in sections:
            page=page.replace('<html lang="ko"', '<html lang="ko" data-home="student"', 1)
        page=member_sessions.add_studio_bootstrap(page,route='admin' if admin_entry else request.args.get('page', ''))
        if request.args.get('page')=='daily-beatitudes' and request.args.get('post') and not admin_entry:
            page=search_pages.open_shared_post(page,next(iter(search_pages.seo_shared_rows('beatitudes',request.args['post'])),None))
        response=Response(page,mimetype='text/html')
        response.vary.add('Cookie')
        response.vary.add('User-Agent')
        # Only the uncredentialed, canonical public homepage can be compressed.
        # Never compress reflected query strings, cookies, staging or member HTML.
        response.vary.add('Accept-Encoding')
        if public_home_gzip(role):
            response.set_data(gzip.compress(response.get_data(),compresslevel=3,mtime=0))
            response.headers['Content-Encoding']='gzip'
        if admin_entry or request.args.get('page') in ('signup','login'):
            response.headers['Cache-Control']='no-store'
            response.headers['X-Robots-Tag']='noindex, nofollow'
        return response

    @app.get('/static/banner-crop.webp')
    @app.get('/static/studio-banner.webp')
    def legacy_banner_alias():
        # Identical historic artwork; preserve both public URLs and cache behavior.
        return app.send_static_file('banner-wide.webp')

    @app.get('/static/index.html')
    def assembled_static_index():
        response=Response(member_sessions.add_studio_bootstrap(site_content.studio_page_with_business()),mimetype='text/html')
        response.vary.add('Cookie')
        return response

    @app.get('/studio', strict_slashes=False)
    def private_studio():
        # Old bare shortcut URLs always open the canonical homepage. Private review
        # preview routes with query parameters still require staging authentication.
        if not settings.REVIEW_MODE or not request.args: return redirect('/',code=302)
        response=Response(member_sessions.add_studio_bootstrap(site_content.studio_page_with_business()),mimetype='text/html')
        response.vary.add('Cookie')
        return response
