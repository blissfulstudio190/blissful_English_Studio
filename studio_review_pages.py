import re
from html import escape

from flask import request

import studio_search_pages as search_pages
import studio_settings as settings
import studio_site_content as site_content
from studio_passes import BUNDLE_EXPIRY_WEEKS
from studio_request_context import error


REVIEW_SHORTCUT_BRANDING_PATHS=frozenset((
    '/favicon.ico','/blissful-bookmark-icon.png','/apple-touch-icon.png','/apple-touch-icon-precomposed.png',
    '/blissful-studio-icon-180.png','/blissful-studio-icon-192.png',
    '/blissful-studio-icon-512.png','/blissful-studio-icon-512-maskable.png','/blissful-footer-wordmark.png',
))
REVIEW_SHORTCUT_HEAD=(
    '<link rel="manifest" href="/blissful-studio.webmanifest">'
    '<meta name="application-name" content="Blissful Studio">'
    '<meta name="apple-mobile-web-app-title" content="Blissful Studio">'
    '<meta name="theme-color" content="#f6f0fc">'
    '<link rel="icon" type="image/png" sizes="192x192" href="/blissful-bookmark-icon.png">'
    '<link rel="icon" type="image/x-icon" href="/favicon.ico">'
    '<link rel="apple-touch-icon" sizes="180x180" href="/blissful-studio-icon-180.png">'
    '<link rel="apple-touch-icon" sizes="192x192" href="/blissful-studio-icon-192.png">'
)


def shortcut_launcher_icon(page):
    # Browsers that use a favicon rather than the manifest or Apple touch icon
    # for a home-screen shortcut must still receive the original studio logo.
    return re.sub(r'<link rel="icon"[^>]*>',lambda match: '<link rel="icon" type="image/png" sizes="192x192" href="/blissful-studio-icon-192.png">' if 'image/png' in match.group(0) else '',page)


def review_page(shortcut=False):
    details=''.join('<div data-field="'+escape(item['label'])+'"><dt>'+escape(item['label'])+'</dt><dd>'+escape(item['value'])+'</dd></div>' for item in site_content.public_business_details())
    rows=''.join(f'<tr><th>{n}분</th><td>{settings.BUNDLE_PRICES[n,4]:,}원</td><td>{settings.BUNDLE_PRICES[n,8]:,}원</td><td>4회권 {BUNDLE_EXPIRY_WEEKS[4]}주 / 8회권 {BUNDLE_EXPIRY_WEEKS[8]}주</td></tr>' for n in (25,50,100))
    page=REVIEW_HTML.replace('%%DETAILS%%',details).replace('%%ROWS%%',rows).replace('%%LOCATION%%',escape(settings.BUSINESS['LESSON_LOCATION']))
    if settings.INQUIRY_LAUNCH:
        contacts=[]
        if settings.BUSINESS['BUSINESS_PHONE']:
            phone=re.sub(r'[^0-9+]','',settings.BUSINESS['BUSINESS_PHONE'])
            if phone: contacts.append('<a href="tel:'+escape(phone,quote=True)+'">전화 문의</a>')
        if settings.BUSINESS['BUSINESS_EMAIL']:
            contacts.append('<a href="mailto:'+escape(settings.BUSINESS['BUSINESS_EMAIL'],quote=True)+'">이메일 문의</a>')
        notice='<p class="notice">블리스풀 스튜디오 수업 문의를 받고 있습니다. 수업 상담과 일정 문의는 고객센터로 연락해 주세요. 회원가입, 웹 예약 및 결제는 준비 중입니다. 입금은 수업 및 환불 조건을 개별 안내받은 뒤 진행해 주세요.</p><nav>'+(' · '.join(contacts))+'</nav><p><small>문의 시 연락처와 필요한 상담 내용만 제공해 주세요. 민감정보는 보내지 마세요. 회원용 개인정보처리방침과 약관은 정식 서비스 개시 전에 확정됩니다.</small></p>'
        page=page.replace('<p class="notice">정식 오픈 준비 중입니다. 현재 수업 안내와 가격을 확인할 수 있으며, 회원가입·예약·온라인 결제는 아직 공개되지 않았습니다.</p>',notice,1)
        page=re.sub(r'<link rel="stylesheet" href="https://fonts.googleapis.com/[^\"]+">','',page,count=1)
    if settings.REVIEW_ENABLED and not settings.INQUIRY_LAUNCH: page=page.replace('</div><section class="card"><h2>Lesson information', '<p><a href="/review?page=login">심사 전용 학생 로그인 · Review login</a> (테스트 결제, 실제 청구 없음)</p></div><section class="card"><h2>Lesson information',1)
    page=page.replace('</body>',search_pages.SEO_FOOTER+('' if settings.INQUIRY_LAUNCH else '<script src="/analytics-client.js" data-landing="1"></script>')+'</body>',1)
    page=page.replace('<meta charset="utf-8">','<meta charset="utf-8">'+REVIEW_SHORTCUT_HEAD,1)
    page=search_pages.seo_apply_head(page,'Blissful Studio' if shortcut else search_pages.SEO_TITLE,search_pages.SEO_DESCRIPTION,'/home-screen' if shortcut else '/',kind='home')
    if shortcut:
        page=page.replace('name="robots" content="index, follow, max-image-preview:large"','name="robots" content="noindex, nofollow"',1)
        page=shortcut_launcher_icon(page)
    return page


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
REVIEW_HTML = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="naver-site-verification" content="93f2ee8e3f5c473a3f549068199b8c0d641fd4d4" /><meta name="viewport" content="width=device-width,initial-scale=1"><title>Blissful English Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&amp;family=Nanum+Gothic:wght@400;700&amp;family=Noto+Sans+KR:wght@400;500;600;700&amp;display=swap"><style>
/* English letters remain regular Georgia; Korean uses Gowun Dodum. */
*{box-sizing:border-box}body{margin:0;background:#f8f4fb;color:#352b48;font:16px/1.65 "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}header img{display:block;width:100%;height:auto}main,footer{max-width:1080px;margin:auto;padding:24px}h1,h2{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-weight:400;line-height:1.2}h1{font-size:clamp(30px,4vw,44px);margin:12px 0}h2{font-size:26px;margin:0 0 16px}.intro{margin:12px 0 26px}.card{background:white;border:1px solid #e6dceb;border-radius:16px;padding:24px;margin-bottom:20px}table{width:100%;border-collapse:collapse;text-align:center}th,td{padding:12px 6px;border-bottom:1px solid #eee7f2}th{font-weight:400}tbody tr:nth-child(1) th{background:#fff5df}tbody tr:nth-child(2) th{background:#dcefe8}tbody tr:nth-child(3) th{background:#dceafa}.trial{background:#fff0df;border-radius:12px;padding:14px;margin-top:20px}a{color:#795ca7}small{color:#716780}dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;font-size:14px}dd{margin:0;overflow-wrap:anywhere}dt{font-weight:400}.notice{background:#eee6f5;padding:12px 16px;border-radius:10px;color:#5d4776}footer{border-top:1px solid #e6dceb}nav{display:flex;gap:18px;flex-wrap:wrap;margin:12px 0}@media(max-width:500px){main,footer{padding:16px}.card{padding:16px}th,td{font-size:13px}dl{grid-template-columns:1fr;gap:2px}dd{margin-bottom:8px}}
.intro>p:not(.notice){font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:18px;line-height:1.9;word-break:keep-all}
footer{padding-top:12px;padding-bottom:22px;color:#716780}footer h2{font-size:12px;color:#5d4776;margin:0 0 6px}footer small{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:11px;display:block;margin-top:10px}
footer dl{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr) minmax(0,1fr);gap:4px 18px;margin:0;font-size:11px;line-height:1.55;align-items:start}
footer dl>div{display:flex;flex-wrap:wrap;gap:0 5px;min-width:0;max-width:100%;align-items:baseline}
footer dt{font-weight:400;flex:none}footer dt::after{content:":"}footer dd{margin:0;min-width:0;max-width:100%;overflow-wrap:anywhere;flex:1 1 auto}
footer dl>[data-field="상호명"]{grid-column:1;grid-row:1}
footer dl>[data-field="사업자등록번호"]{grid-column:2;grid-row:1}
footer dl>[data-field="전화번호"]{grid-column:3;grid-row:1}
footer dl>[data-field="사업장 주소"]{grid-column:1;grid-row:2}
footer dl>[data-field="대표자명"]{grid-column:2;grid-row:2}
footer dl>[data-field="이메일"]{grid-column:3;grid-row:2}
@media(max-width:600px){footer dl{grid-template-columns:minmax(0,1fr);gap:3px}footer dl>[data-field]{grid-column:1;grid-row:auto}}
.refund-summary{border-top:1px solid #e6dceb;padding-top:18px;margin-top:18px;font-size:14px}.refund-summary h2{font-size:22px}.refund-summary p{margin:8px 0}</style>''' + REVIEW_TYPOGRAPHY + r'''<script defer src="/static/studio-typography.js"></script></head><body><header><img src="/static/top-banner.webp" alt="Blissful English Studio"></header><main><div class="intro"><small>BLISSFUL ENGLISH STUDIO</small><h1>Express yourself in English.</h1><p>영어에 자신감을<br>억지로 배우는 영어가 아닌 재미있게 자신을 표현하는 영어.<br>일상 회화부터 비지니스 영어, 오픽, 토익스피킹 까지 자신의 목표에 맞춰 공부해 보세요.</p><p class="notice">정식 오픈 준비 중입니다. 현재 수업 안내와 가격을 확인할 수 있으며, 회원가입·예약·온라인 결제는 아직 공개되지 않았습니다.</p></div><section class="card"><h2>Lesson information · 수업 안내</h2><p>영등포구청역, 방배역 인근 성인 1:1 개인 영어회화. 대면 수업과 온라인 화상 영어회화(Google Meet)를 안내합니다.</p><p>일상 영어회화(English Conversation), 비즈니스 영어 및 비즈니스 회화(Business English), OPIc(오픽), TOEIC Speaking(토익스피킹·토스·토쓰), 영어 원서 읽기 등 개인의 목표에 맞춘 수업입니다.</p><p><a href="/public/about">Karen 강사 소개 및 수업 안내</a></p><p>소그룹 영어회화는 운영 여부를 문의해 주세요.</p><p>수업 장소 및 방식: %%LOCATION%%</p><p>대면 수업 장소는 예약 시 선택할 수 있습니다. 2026년 12월 15일부터 2027년 1월 31일까지는 영등포에서만 대면 수업을 진행합니다. Google Meet 온라인 1:1 수업은 모든 운영시간에 선택할 수 있습니다.</p><p>수업 시간 · 월·화·목 12:00–22:00 · 수·금 14:00–22:00 · 토·일 11:00–22:00 (2026년 12월까지)</p><p>2027년 1월부터 수업 시간 (KST) · 월–금 12:00–22:00 · 토–일 11:00–20:00</p><p>영등포·방배 대면 수업은 요일별 제한 없이 예약 가능 (2026년 12월 15일~2027년 1월 31일 특별 일정 제외) / 모든 운영일 온라인 가능</p></section><section class="card"><h2>Lesson passes · 수강권 안내</h2><table><thead><tr><th>수업 시간</th><th>4회권</th><th>8회권</th><th>유효기간</th></tr></thead><tbody>%%ROWS%%</tbody></table><div class="trial"><b>50분 체험 수업 · 24,000원</b> — 계정당 1회, 유효기간 3주</div><p><small>모든 금액은 VAT 포함이며 신규 정규 수강권은 실제 첫 수업일부터, 체험권은 결제 완료일부터 유효기간을 계산합니다.</small></p></section><section class="card"><h2>Booking policy · 예약 안내</h2><p>수업 시작 5시간 전까지 예약, 48시간 전까지 예약 변경이 가능합니다. 48시간 이상 남은 시점에 취소하면 수강권 1회, 48시간 미만 남은 시점에 수업 시작 전 취소하면 25분 수강권은 반환되지 않고, 그 외 수강권은 0.5회가 반환됩니다. No show 또는 수업 시작 이후 취소 시 모든 수강권은 반환되지 않습니다. 관련 법령에 따른 환불 권리는 별도로 적용됩니다.</p><div class="refund-summary"><h2>서비스 이용기간 및 환불·교환 규정</h2><p><b>서비스 이용기간:</b> 실제 첫 수업일부터 신규 정규 4회권 6주, 정규 8회권 10주, 결제 완료일부터 50분 체험 수강권 3주. 유효기간 내 수업 완료. 실물 배송 없음.</p><p><b>환불 기준:</b> 미사용 수강권 전액 환불. 사용 후 실제 결제금액에서 사용분(실제 결제금액 ÷ 구매 횟수 × 사용 횟수)을 차감한 잔액 환불. 별도 위약금 없음. 관련 법령상 더 유리한 환불 기준 우선 적용.</p><p><b>교환:</b> 실물 교환 해당 없음. 미사용 수강권 환불 후 재구매 가능. 변경·환불은 하단 전화번호 또는 이메일로 문의해 주세요.</p><p><b>예약 취소:</b> 시작 48시간 전까지 1회 반환, 시작 전 48시간 미만은 25분 수강권 반환 없음, 그 외 0.5회 반환, 시작 이후·No show 반환 없음. 계약 해지 환불과 별개입니다.</p></div><nav><a href="/review-policy/terms">이용약관</a><a href="/review-policy/privacy">개인정보 처리방침</a><a href="/review-policy/refund">환불규정</a></nav></section></main><footer><h2>Business information · 사업자 정보</h2><dl>%%DETAILS%%</dl><small>Blissful English Studio</small></footer></body></html>'''


def register_routes(app):
    @app.get('/policy/<name>')
    @app.get('/review-policy/<name>')
    def review_policy(name):
        if name not in site_content.POLICY_TITLES: return error('Not found.',404)
        title=site_content.POLICY_TITLES[name]; content=site_content.policy_text(name)
        # Only accept known same-site return destinations. Never redirect to supplied external URLs.
        back=request.args.get('return','/')
        if back not in {p+q for p in ('/','/studio','/review') for q in ('','?page=login','?page=signup','?page=order','?page=cart','?page=passes','?page=booking','?page=my-lessons','?page=profile','?page=materials','?page=home')}: back='/'
        if back.startswith('/review') and not settings.REVIEW_ENABLED: back='/'
        navigation=''.join('<a href="/review-policy/'+key+'?return='+escape(back,quote=True)+'"'+(' aria-current="page"' if key==name else '')+'>'+label+'</a>' for key,label in site_content.POLICY_TITLES.items())
        details=''.join('<div><b>'+escape(item['label'])+'</b> '+escape(item['value'])+'</div>' for item in site_content.public_business_details())
        notice='' if settings.PUBLIC and settings.POLICY_APPROVED else '<p class="notice">심사용 정책 안내 · 정식 운영 전 검토 및 확정 예정</p>'
        return ('''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+''' | Blissful English Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&amp;family=Nanum+Gothic:wght@400;700&amp;family=Noto+Sans+KR:wght@400;500;600;700&amp;display=swap"><style>
/* English letters remain regular Georgia; Korean uses Gowun Dodum. */
*{box-sizing:border-box}body{margin:0;background:#f8f4fb;color:#352b48;font:14px/1.85 "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}header img{display:block;width:100%;height:auto}main,footer{max-width:960px;margin:auto;padding:24px}h1{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:clamp(28px,4vw,36px);font-weight:400;line-height:1.15;letter-spacing:-1px;margin:14px 0}a{color:#795ca7;text-decoration:none}a:hover{text-decoration:underline}nav{display:flex;gap:20px;flex-wrap:wrap;margin:10px 0 22px}nav a[aria-current]{font-weight:400;text-decoration:underline}.card{background:#fff;border:1px solid #e6dceb;border-radius:16px;padding:28px}.notice{font-size:12px;color:#776b82}.policy{white-space:pre-wrap;overflow-wrap:anywhere;word-break:keep-all;font:inherit;margin:0}footer{border-top:1px solid #e6dceb;font-size:11px;color:#776b82}.details{display:grid;grid-template-columns:1.35fr 1fr 1fr;gap:4px 18px}.details>div{overflow-wrap:anywhere}@media(max-width:620px){main,footer{padding:16px}.card{padding:18px}.details{grid-template-columns:1fr}}
</style>''' + REVIEW_TYPOGRAPHY + '''<script defer src="/static/studio-typography.js"></script></head><body><header><a href="/"><img src="/static/top-banner.webp" alt="Blissful English Studio"></a></header><main><a href="'''+escape(back,quote=True)+'''">← 이전 화면으로 돌아가기</a><h1>'''+title+'</h1><nav>'+navigation+'</nav>'+notice+'<article class="card"><div class="policy">'+escape(content)+'</div></article></main><footer><div class="details">'+details+'</div><p>Blissful English Studio</p></footer></body></html>')
