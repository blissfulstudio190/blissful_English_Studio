"""Compose private source fragments, preserving the original CSS and script order."""
from calendar import Calendar
from functools import lru_cache
from html import escape
from pathlib import Path
import re

from studio_modules import module_manifest
from studio_pass_catalog import render_pass_values
from studio_schedule import SCHEDULE

ROOT = Path(__file__).resolve().parent
INCLUDE = re.compile(r'<!-- STUDIO_INCLUDE:([a-z0-9/_.-]+) -->')
MODULE_LIST = '<!-- STUDIO_MODULES -->'
ALLOWED_SUFFIXES = frozenset({'.html', '.js', '.json'})


def compose_studio_page(root: Path, template=None) -> str:
    """Render the source tree without caching, using only approved fragments."""
    if template is None:
        template = (root / 'static' / 'index.html').read_text(encoding='utf-8')
    source_root = (root / 'frontend').resolve()

    def expand(source, stack=()):
        def fragment(match):
            relative = match.group(1)
            path = (root / relative).resolve()
            if not path.is_relative_to(source_root) or path.suffix not in ALLOWED_SUFFIXES:
                raise ValueError(f'Invalid studio fragment: {relative}')
            if path in stack:
                raise ValueError(f'Cyclic studio fragment: {relative}')
            try:
                content = path.read_text(encoding='utf-8')
                if '{{pass:' in content:
                    content = render_pass_values(content)
                return expand(content, (*stack, path))
            except OSError as exc:
                raise ValueError(f'Unable to load studio fragment: {relative}') from exc
        return INCLUDE.sub(fragment, source)

    page = expand(template)
    if MODULE_LIST in page:
        page = page.replace(MODULE_LIST, module_manifest(), 1)
    if 'STUDIO_INCLUDE:' in page:
        raise ValueError('Unresolved studio fragment')
    return page


@lru_cache(maxsize=1)
def load_studio_page():
    """Retain the existing per-process immutable production page cache."""
    return compose_studio_page(ROOT)


def show_section(tag):
    return re.sub(r'class="hidden\b ?',r'class="',tag[0],count=1).replace(' class=""','',1)


def select_initial_studio_view(page,view):
    # The homepage is the default visible section in the source template.
    # Direct links must not display its availability calendar above another page,
    # even before JavaScript runs or when an account API is temporarily unavailable.
    if view is None or view=='account':
        return page
    page=page.replace('<section id="account">','<section class="hidden" id="account">',1)
    if not view:
        return page.replace('data-view="account"','data-view=""',1).replace('<main class="wrap"','<main class="wrap" data-waiting',1)
    display='authPage' if view in ('signupPage','loginPage') else view
    # The inbox of lesson materials is a tab inside My Learning.
    sections=('myLessons',display) if display=='studentMaterialsPage' else (display,)
    # The styles read the open sections from here; syncStudioView keeps them current.
    page=page.replace('data-view="account"','data-view="'+' '.join(sections)+'"',1)
    for section in sections:
        page=re.sub(r'<section\b(?=[^>]*\bid="'+section+r'")[^>]*>',show_section,page,count=1)
    if display=='authPage':
        page=page.replace('id="authStartupStatus" role="status" hidden','id="authStartupStatus" role="status"',1)
        page=page.replace('id="studentSubmit"','id="studentSubmit" disabled',1)
        if view=='signupPage':
            page=page.replace('<h1 id="authHeading">로그인</h1>','<h1 id="authHeading">회원가입</h1>',1)
            page=page.replace('id="authSubtitle" hidden></p>','id="authSubtitle">이메일 인증</p>',1)
    return page


@lru_cache(maxsize=2)
def public_page_shell(current, business_fields, admin_link, *, template=load_studio_page):
    """Cache the calendar and public footer before adding any request or session data."""
    # Public registered business fields are visible even before JavaScript or /api/config loads.
    page=template()
    # Render the current Korean month before any JavaScript or API request.
    # These placeholder dates become interactive in the independent calendar script.
    month_label=f'{current.year}년 {current.month}월'
    dates=['<span class="dow">'+day+'</span>' for day in '일월화수목금토']
    for day in Calendar(firstweekday=6).itermonthdays(current.year,current.month):
        if day==0:
            dates.append('<span></span>')
            continue
        value=current.replace(day=day).isoformat()
        classes='day'+(' today active' if day==current.day else '')+(' studio-public-holiday' if value in SCHEDULE['holidays'] else '')
        dates.append('<button type="button" class="'+classes+'" disabled aria-label="'+value+'">'+str(day)+'</button>')
    page=page.replace('<b id="homeMonth"></b>','<b id="homeMonth">'+month_label+'</b>',1)
    page=page.replace('<div class="calendar" id="homeCalendar"></div>','<div class="calendar" id="homeCalendar">'+''.join(dates)+'</div>',1)
    def footer_value(label, value):
        if label == '카카오톡 채널' and value == '/kakao':
            return '<a href="/kakao" target="_blank" rel="noopener noreferrer">채팅하기</a>'
        value = escape(value)
        if label == '상호명' and admin_link:
            return value.replace('Blissful Studio','<a href="/admin-login" class="business-name-admin" aria-label="Blissful Studio · 관리자 로그인">Blissful Studio</a>',1)
        return value

    details = ''.join(f'<div data-field="{escape(label, quote=True)}"><dt>{escape(label)}</dt>'
                      f'<dd>{footer_value(label, value)}</dd></div>' for label, value in business_fields)
    if not details: return page
    return page.replace('<section class="business-footer hidden" id="businessFooter"','<section class="business-footer" id="businessFooter"',1).replace('<dl id="businessDetails"></dl>','<dl id="businessDetails">'+details+'</dl>',1)
