import re
from html import escape

from flask import request

import studio_settings as settings
import studio_site_content as site_content
from studio_request_context import error


REVIEW_SHORTCUT_BRANDING_PATHS=frozenset((
    '/favicon.ico','/blissful-bookmark-icon.png','/apple-touch-icon.png','/apple-touch-icon-precomposed.png',
    '/blissful-studio-icon-180.png','/blissful-studio-icon-192.png',
    '/blissful-studio-icon-512.png','/blissful-studio-icon-512-maskable.png','/blissful-footer-wordmark.png',
))
def shortcut_launcher_icon(page):
    # Browsers that use a favicon rather than the manifest or Apple touch icon
    # for a home-screen shortcut must still receive the original studio logo.
    return re.sub(r'<link rel="icon"[^>]*>',lambda match: '<link rel="icon" type="image/png" sizes="192x192" href="/blissful-studio-icon-192.png">' if 'image/png' in match.group(0) else '',page)


REVIEW_TYPOGRAPHY = r'''<style id="blissful-unified-typography">
/* Site-wide typography. Preserve sizes, spacing, italic and underline, but never bold. */
/* Restrict serif fonts to English letters; Hangul, digits and symbols use Gowun Dodum. */
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0030-0039}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0030-0039}
[data-studio-number-font="english"]{--studio-font:"Studio Georgia Digits","Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}
:root { --studio-font: "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif; }
html, body, body *, body *::before, body *::after,
body *::placeholder, body input::file-selector-button {
  font-family: var(--studio-font) !important;
  font-weight: 400 !important;
  font-synthesis: none !important;
}
</style>'''
def register_routes(app):
    @app.get('/policy/<name>')
    @app.get('/review-policy/<name>')
    def review_policy(name):
        if name not in site_content.POLICY_TITLES: return error('Not found.',404)
        title=site_content.POLICY_TITLES[name]; content=site_content.policy_text(name)
        # Only accept known same-site return destinations. Never redirect to supplied external URLs.
        back=request.args.get('return','/')
        if back not in {p+q for p in ('/','/studio') for q in ('','?page=login','?page=signup','?page=order','?page=cart','?page=passes','?page=booking','?page=my-lessons','?page=profile','?page=materials','?page=home')}: back='/'
        navigation=''.join('<a href="/policy/'+key+'?return='+escape(back,quote=True)+'"'+(' aria-current="page"' if key==name else '')+'>'+label+'</a>' for key,label in site_content.POLICY_TITLES.items())
        details=''.join('<div><b>'+escape(item['label'])+'</b> '+escape(item['value'])+'</div>' for item in site_content.public_business_details())
        notice='' if settings.PUBLIC and settings.POLICY_APPROVED else '<p class="notice">정식 운영 전 정책 안내 · 검토 및 확정 예정</p>'
        return ('''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+''' | Blissful English Studio</title><link rel="stylesheet" href="/static/fonts/gowun-dodum.css"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nanum+Gothic:wght@400;700&amp;family=Noto+Sans+KR:wght@400;500;600;700&amp;display=swap"><style>
/* English letters remain regular Georgia; Korean uses Gowun Dodum. */
*{box-sizing:border-box}body{margin:0;background:#f8f4fb;color:#352b48;font:14px/1.85 "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}header img{display:block;width:100%;height:auto}main,footer{max-width:960px;margin:auto;padding:24px}h1{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:1.75rem;font-weight:400;line-height:1.15;letter-spacing:-1px;margin:14px 0}@media(max-width:700px){h1{font-size:1.5rem}}a{color:#795ca7;text-decoration:none}a:hover{text-decoration:underline}nav{display:flex;gap:20px;flex-wrap:wrap;margin:10px 0 22px}nav a[aria-current]{font-weight:400;text-decoration:underline}.card{background:#fff;border:1px solid #e6dceb;border-radius:16px;padding:28px}.notice{font-size:12px;color:#776b82}.policy{white-space:pre-wrap;overflow-wrap:anywhere;word-break:keep-all;font:inherit;margin:0}footer{border-top:1px solid #e6dceb;font-size:11px;color:#776b82}.details{display:grid;grid-template-columns:1.35fr 1fr 1fr;gap:4px 18px}.details>div{overflow-wrap:anywhere}@media(max-width:620px){main,footer{padding:16px}.card{padding:18px}.details{grid-template-columns:1fr}}
</style>''' + REVIEW_TYPOGRAPHY + '''<script defer src="/static/studio-typography.js"></script></head><body><header><a href="/"><img src="/static/top-banner.webp" alt="Blissful English Studio"></a></header><main><a href="'''+escape(back,quote=True)+'''">← 이전 화면으로 돌아가기</a><h1>'''+title+'</h1><nav>'+navigation+'</nav>'+notice+'<article class="card"><div class="policy">'+escape(content)+'</div></article></main><footer><div class="details">'+details+'</div><p>Blissful English Studio</p></footer></body></html>')
