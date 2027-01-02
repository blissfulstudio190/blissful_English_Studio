"""Compose the guest homepage from existing shell fragments, without private screens."""
from functools import lru_cache
import re
from html.parser import HTMLParser
from urllib.parse import quote

from studio_assets import LOADING, fingerprint
from studio_home_labels import LABELS
from studio_page import ROOT, compose_studio_page, public_page_shell

STYLE = re.compile(r'<style\b[^>]*>(.*?)</style>', re.S)
# CSS delimiters outside strings/comments. Keep functional selector arguments
# intact and do not discard rules containing escaped identifiers.
TOKEN = re.compile(r'/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}();,\[\]]', re.S)
ID = re.compile(r'#([a-zA-Z_][\w-]*)')
CLASS = re.compile(r'\.([a-zA-Z_][\w-]*)')


class HomeIds(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.classes = set()

    def handle_starttag(self, _tag, attrs):
        self.ids.update(value for key, value in attrs if key == 'id' and value)
        for key, value in attrs:
            if key == 'class' and value:
                self.classes.update(value.split())


def selector_parts(selector):
    """Split only top-level selector lists; ignore optional/negated arguments."""
    parts, start, depth = [], 0, 0
    for m in TOKEN.finditer(selector):
        token = m.group()
        if token in ('(', '['):
            depth += 1
        elif token in (')', ']'):
            depth -= 1
        elif token == ',' and depth == 0:
            parts.append(selector[start:m.start()])
            start = m.end()
    return parts + [selector[start:]]


def required_tokens(selector):
    if '\\' in selector:
        return set(), set()
    plain, cursor, depth = [], 0, 0
    for m in TOKEN.finditer(selector):
        if depth == 0:
            plain.append(selector[cursor:m.start()])
        token = m.group()
        if token in ('(', '['):
            depth += 1
        elif token in (')', ']'):
            depth -= 1
        cursor = m.end()
    if depth == 0:
        plain.append(selector[cursor:])
    text = ' '.join(plain)
    return set(ID.findall(text)), set(CLASS.findall(text))


def home_css(css, ids, classes=None):
    """Remove only selectors requiring IDs absent from the shared guest shell.

    Preserve cascade ordering, generic rules, functional pseudos, non-group
    at-rules and all responsive media. No client-side CSS rewriting.
    """
    def applicable(selector):
        required_ids, required_classes = required_tokens(selector)
        return required_ids <= ids and (classes is None or required_classes <= classes)

    parts, cursor, head, depth = [], 0, None, 0
    for m in TOKEN.finditer(css):
        token = m.group()
        if token == '{':
            if depth == 0:
                head = m.start()
            depth += 1
        elif token == '}' and depth:
            depth -= 1
            if depth:
                continue
            prelude, body = css[cursor:head], css[head+1:m.start()]
            clean = re.sub(r'/\*.*?\*/', '', prelude, flags=re.S).strip()
            if clean.startswith(('@media', '@supports', '@container', '@layer')):
                parts.append(prelude+'{'+home_css(body, ids, classes)+'}')
            elif clean.startswith('@') or not clean:
                parts.append(prelude+'{'+body+'}')
            else:
                keep = [s for s in selector_parts(prelude) if applicable(s)]
                if keep:
                    parts.append(','.join(keep)+'{'+body+'}')
            cursor = m.end()
        elif token == ';' and depth == 0:
            parts.append(css[cursor:m.end()])
            cursor = m.end()
    return ''.join(parts)+css[cursor:]


@lru_cache(maxsize=1)
def home_assets():
    source = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    head, rest = source.split('</head>', 1)
    before, after = rest.split('<main class="wrap" id="studioMain" tabindex="-1">', 1)
    footer = after.split('</main>', 1)[1].split('</footer>', 1)[0]+'</footer>'
    markup = before+'<main class="wrap" id="studioMain" tabindex="-1"><!-- STUDIO_INCLUDE:frontend/pages/home.html --></main>'+footer
    markup = compose_studio_page(ROOT, markup)
    # The shared header contains private destinations hidden by the role
    # controller. They cannot be used by this guest shell, so omit them entirely.
    private_nav = ('boardNav','bookNav','profileNav','extraNav',
        'adminCalendarNav','accountingNav','teacherMessagesNav','adminModeratorNav',
        'adminDailyModeratorNav','teacherReaderNav','teacherJournalNav',
        'teacherProfileNav','teacherLogout','studentLogout')
    for nav_id in private_nav:
        markup = re.sub(r'<button\b(?=[^>]*\bid="'+nav_id+r'")[^>]*>.*?</button>', '', markup, count=1, flags=re.S)
    markup = re.sub(r'<div id="siteNoticeBar" hidden>.*?</div>', '', markup, count=1, flags=re.S)
    # Match the homepage CSS so a phone downloads only the wordmark, even sideways.
    compact_src = '/blissful-footer-wordmark.webp'
    markup = markup.replace('height="240" src="/static/top-banner.webp" width="2048"',
        f'height="137" src="{compact_src}" width="360"')
    wide_banner = 'media="(width > 1100px), (width > 780px) and (height > 540px)"'
    compact_banner = 'media="(max-width:780px), (max-width:1100px) and (max-height:540px)"'
    wide_src = '/static/home-banner-1900x140.webp'
    markup = re.sub(r'<img class="studio-banner-art"[^>]*>',
        rf'<picture><source {wide_banner} srcset="{wide_src}" width="1900" height="140">\g<0></picture>',
        markup, count=1)
    markup = markup.replace('<body>', '<body data-light-home data-gardens="/studio-assets/gardens-'+garden_script()[0]+'.js" data-studio-session-role="guest" class="studio-visitor-nav">', 1)
    # Preserve role-specific header behavior without initializing private forms.
    parser = HomeIds()
    parser.feed(markup)
    full_head = compose_studio_page(ROOT, head)
    styles = '\n'.join(STYLE.findall(full_head))
    # Share only the text and button factories with the full application.
    controls = compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/js/ui-controls.js -->')
    native, separator, _ = controls.partition('// STUDIO_APP_CONTROLS')
    if not separator:
        raise ValueError('Missing public control boundary')
    native, _, _ = native.partition('// STUDIO_DEFERRED_HOME_CONTROLS')
    script_source = native + compose_studio_page(ROOT, '\n;\n'.join(
        '<!-- STUDIO_INCLUDE:frontend/js/'+name+' -->'
        for name in ('home-sections.js', 'public-home.js', 'home-calendar.js', 'compact-navigation.js')))
    # The standalone guest page has no secondary workspace tabs.
    script_source = script_source.partition('// STUDIO_WORKSPACE_TABS')[0]
    # A visitor never has the member's menu, so its code stays with the full application.
    script_source = re.sub(r'^[ \t]*// STUDIO_MEMBER_ONLY:.*?// STUDIO_MEMBER_ONLY_END\n', '', script_source, flags=re.M | re.S)
    # Whole-line comments document the source, not the guest download.
    script_source = re.sub(r'^[ \t]*//.*\n', '', script_source, flags=re.M)
    # Indentation is for reading the source. These files hold no text that spans lines.
    if '`' in script_source:
        raise ValueError('The light homepage script cannot hold template literals')
    script_source = re.sub(r'^[ \t]+', '', script_source, flags=re.M)
    # Include every possible class token referenced by the guest code, even
    # tokens also used as ordinary JS variables. Dynamic classes are retained.
    drawn = compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/js/greenhouse-scene.js -->')
    classes = parser.classes | set(re.findall(r'[a-zA-Z_][\w-]*', script_source+drawn))
    # Published posts and reviews are added per request, after this cached shell is built.
    ids = parser.ids | {'homeReviews', 'homeReviewsTitle', 'homeSections', 'homeFeed', 'homeFeedKind', 'homeFeedMore', 'homePosts', 'homeOther', 'homeOtherStatus'}
    classes |= {'given', 'grew', 'home-practice-plant', 'home-practice-body', 'home-practice-say', 'home-practice-meaning',
                'home-practice-steps', 'home-practice-next', 'home-post-tools', 'home-post-talk', 'post-slides-side', 'post-slides-actions', 'post-cut-quick', 'home-gardens', 'home-diaries', 'home-feed-heading', 'home-post-face', 'home-post-track', 'home-post-foot', 'home-post-bar', 'home-post-count', 'home-post-next', 'post-page-dot', 'is-current', 'is-edge', 'home-post-title', 'home-post-category', 'home-reviews-heading', 'home-review-stars', 'home-review-text'}
    css = fingerprint(home_css(styles, ids, classes))
    script = fingerprint(script_source)
    full_head = STYLE.sub('', full_head)
    full_head = full_head.replace('as="image" href="/static/top-banner.webp" fetchpriority="high"',
        f'as="image" {wide_banner} href="{wide_src}" fetchpriority="high"><link rel="preload" '
        f'as="image" {compact_banner} href="{compact_src}" fetchpriority="high"')
    full_head = full_head.replace('family=Nanum+Gothic:wght@400;700&amp;', '').replace('Noto+Sans+KR:wght@400;500;600;700', 'Noto+Sans+KR:wght@400..700')
    full_head = full_head.replace('<script src="/analytics-client.js"></script>',
        '<script defer src="/analytics-client.js"></script>')
    public_chars = ''.join(sorted(set(re.findall(r'[가-힣ㄱ-ㅎㅏ-ㅣ]', markup+script_source+full_head+LABELS)) | set(chr(n) for n in range(32,127)) | set('·‹›₩…–—×✕✓년월일부터화수목금토오전낮후밤시분')))
    full_head = full_head.replace('display=swap"', 'display=swap&amp;text='+quote(public_chars, safe='')+'"')
    full_head += LOADING
    full_head += '<link rel="stylesheet" href="/studio-assets/home-'+css[0]+'.css">'
    full_head += '<link rel="preload" as="script" href="/studio-assets/home-'+script[0]+'.js">'
    page = full_head+'</head>'+markup+'<script src="/studio-assets/home-'+script[0]+'.js" defer></script></body></html>'
    return page, css, script


@lru_cache(maxsize=1)
def garden_script():
    """The greenhouse artwork, fetched only after the light homepage is ready."""
    controls = compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/js/ui-controls.js -->')
    _, marker, deferred = controls.partition('// STUDIO_DEFERRED_HOME_CONTROLS')
    if not marker:
        raise ValueError('Missing deferred public control boundary')
    deferred = deferred.partition('// STUDIO_APP_CONTROLS')[0]
    return fingerprint(deferred + compose_studio_page(ROOT, '\n;\n'.join(
        '<!-- STUDIO_INCLUDE:frontend/js/'+name+' -->' for name in ('garden-growth.js', 'garden-art.js', 'greenhouse-scene.js', 'home-practice.js', 'home-gardens.js', 'home-swipe.js'))))


def home_template():
    return home_assets()[0]


def guest_home(day, fields):
    return public_page_shell(day, fields, True, template=home_template)
