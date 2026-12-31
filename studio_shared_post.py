"""The first look at a Toofish post opened from a link, on a phone.

The opened post fills a phone's screen. Its first picture and name are sent ahead of the styles and the code, in
the place they will have, so the reader sees the post at once and nothing moves when the real one takes over
(owner report, December 31, 2026). It shows only while the page is still covered (LOADING in studio_assets.py).
"""
from datetime import datetime
from html import escape
import re
from urllib.parse import quote

from studio_assets import LOADING
import studio_settings as settings

# Everything in the head that a browser waits for before it draws. Data for search engines stays in the head.
WAITING = re.compile(r'<script\b(?![^>]*ld\+json)[^>]*>.*?</script>|<style\b[^>]*>.*?</style>'
                     r'|<link\b(?=[^>]*\brel="(?:stylesheet|preload)")[^>]*>', re.S)
BANNER = '<link rel="preload" as="image" href="/static/top-banner.webp"'
# The same measures as the opened post: a 60px header line, then the picture, 8px from each edge.
STYLE = '''<style>#sharedPost{display:none}
@media(max-width:600px){html[data-loading] body>#sharedPost{display:block;position:fixed;inset:0;opacity:1!important;background:#fff;color:#1f2937;font:15px/1.25 "Studio Georgia Latin","Gowun Dodum","Noto Sans KR",sans-serif}
#sharedPost>div{display:flex;align-items:center;gap:8px;box-sizing:border-box;height:60px;padding:1px 12px 0;background:#faf5ee}
#sharedPost>div>img{width:36px;height:36px;border-radius:50%}#sharedPost small{display:block;margin-top:3px;color:#404b57;font-size:12px;line-height:1.4}
#sharedPost>img{display:block;box-sizing:border-box;width:calc(100% - 16px);margin:8px;aspect-ratio:4/5;object-fit:contain;border-radius:10px;background:#f4f1f7}
html[data-loading] body:has(>#sharedPost)::before{inset:calc(125vw + 72px) 0 auto!important;z-index:1;width:28px!important;height:28px!important}}</style>'''


def first_look(page, post, slide='1', author='Blissful'):
    """Show this published post first. A post without pictures, and any other page, stays as it is."""
    slides = (post or {}).get('slides')
    if not slides or LOADING not in page:
        return page
    at = int(slide) if re.fullmatch(r'[1-9]\d?', slide or '') and int(slide) <= len(slides) else 1
    day = datetime.fromtimestamp(post['created'], settings.KST)
    picture = '/api/post-slide/' + quote(post['id'], safe='') + '/' + quote(slides[at - 1]['id'], safe='')
    look = ('<div id="sharedPost" aria-hidden="true"><div><img src="/static/blissful-icon-192.png" alt="">'
            f'<span>{escape(author)}<small>{day.year}년 {day.month}월 {day.day}일</small></span></div>'
            f'<img src="{escape(picture)}" alt="" fetchpriority="high"></div>')
    head, rest = page.replace(LOADING, '', 1).split('</head>', 1)
    late = ''.join(WAITING.findall(head)).replace(BANNER, BANNER + ' media="(min-width:601px)"', 1)
    opening, body = re.match(r'(\s*<body\b[^>]*>)(.*)', rest, re.S).groups()
    return ''.join((WAITING.sub('', head), LOADING, STYLE, '</head>', opening, look,
                    '<div id="studioLateHead" hidden>', late, '</div>', body))
