"""Public, content-addressed script groups from the static studio template."""
from functools import lru_cache
import gzip
import hashlib
import re
import threading

from studio_page import ROOT, compose_studio_page, public_page_shell


# The slots are replaced only in trusted static markup. Public footer content
# is escaped, and private bootstrap data is added after script selection.
PRELOAD = '<!-- PRELOAD_STUDIO_SCRIPTS -->'
CORE = '<!-- CORE_STUDIO_SCRIPTS -->'
STUDY = '<!-- STUDY_SCRIPTS -->'
# A page's own script blocks. Those worth a request of their own are cached like the bundles.
INLINE_SCRIPT = re.compile(r'<script(?P<id> id="[\w-]+")?>(?P<code>[^<]*(?:<(?!/script>)[^<]*)*)</script>')
INLINE_LIMIT = 1800  # Keep the teacher identity, preview and backup scripts out of the HTML.
STYLE = re.compile(r'<style\b[^>]*>(.*?)</style>', re.S)
# The page appears once, finished. Until its code has placed the menus and drawn the first view, only a
# quiet ring shows, so no button moves or disappears while loading (owner request, December 31, 2026).
# The 8 seconds for a failed start count from the arrived page: a slow phone must not uncover a half-drawn one.
# The style is in frontend/styles/first-visit.html. Without JavaScript nothing is hidden, and a page whose code fails still appears.
LOADING = ('<script>(()=>{const root=document.documentElement;let timer=0;'
           'window.studioShowPage=()=>{clearTimeout(timer);root.removeAttribute("data-loading")};'
           'root.setAttribute("data-loading","");timer=setTimeout(studioShowPage,30000);'
           'addEventListener("DOMContentLoaded",()=>{clearTimeout(timer);timer=setTimeout(studioShowPage,8000)})})()</script>')
CSS_BRACE = re.compile(r'/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]', re.S)

# Notes for the reader of the source are a sixth of what a phone downloads. Quoted text stays as it is.
CSS_NOTE = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|/\*.*?\*/', re.S)


def fingerprint(body: str):
    """Build one deterministic version for raw and gzip representations."""
    raw = body.encode('utf-8')
    return hashlib.sha256(raw).hexdigest(), raw, gzip.compress(raw, compresslevel=5, mtime=0)


def external_styles(page: str):
    """Move the head's style blocks, in cascade order, into one cacheable stylesheet.

    Separate style elements recover independently from a syntax error, a joined
    file does not. Refuse an unbalanced block instead of losing the rules after it.
    """
    end = page.index('</head>')
    head, blocks = page[:end], STYLE.findall(page[:end])
    for css in blocks:
        depth = 0
        for token in CSS_BRACE.finditer(css):
            depth += (token.group() == '{') - (token.group() == '}')
            if depth < 0:
                break
        if depth or re.search(r'@(?:import|charset|namespace)\b', css):
            raise ValueError('Unsafe studio style block: ' + css.strip()[:80])
    asset = fingerprint(CSS_NOTE.sub(lambda m: m[1] or ' ', '\n'.join(blocks)))
    link = f'<link id="studioStyles" rel="stylesheet" href="/studio-assets/styles-{asset[0]}.css">'
    head = STYLE.sub(lambda _: PRELOAD + link, head, count=1)
    return STYLE.sub('', head) + page[end:], asset


def external_page_scripts(page: str):
    """Give each larger script block its own cacheable file, in the same place and order.

    They are the same for everyone, but were sent again inside every page: 290 KB of a 535 KB page
    (owner request, December 31, 2026). They stay separate files, so an error in one stops only that one.
    """
    assets = {}

    def external(match):
        code = match['code']
        if len(code) < INLINE_LIMIT or '<!-- ' in code:
            return match[0]
        name = f'page{len(assets) + 1}'
        assets[name] = fingerprint(code)
        return f'<script{match["id"] or ""} src="/studio-assets/{name}-{assets[name][0]}.js"></script>'
    return INLINE_SCRIPT.sub(external, page), assets


_smaller, _smaller_lock = {}, threading.Lock()


def brotli_body(asset):
    """The Brotli form of an asset, about a quarter smaller than gzip, once it is ready.

    Compressing takes seconds, so it runs beside the first requests, which get gzip.
    """
    if asset[0] not in _smaller:
        with _smaller_lock:
            if asset[0] not in _smaller:
                _smaller[asset[0]] = None
                threading.Thread(target=_compress, args=(asset,), name='asset-brotli', daemon=True).start()
    return _smaller[asset[0]]


_one_at_a_time = threading.Lock()


def _compress(asset):
    try:
        import brotli
    except ImportError:
        return
    with _one_at_a_time:
        _smaller[asset[0]] = brotli.compress(asset[1], mode=brotli.MODE_TEXT, quality=11)


@lru_cache(maxsize=1)
def startup_assets():
    """Compile the approved source fragments once, without retaining inline copies per role."""
    template = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    scripts = re.findall(r'<script>((?:<!-- STUDIO_INCLUDE:frontend/js/[a-z0-9.-]+ -->)+)</script>', template)
    main = next(script for script in scripts if 'frontend/js/speech-engine.js' in script)
    accounting = ('<!-- STUDIO_INCLUDE:frontend/js/accounting.js -->'
                  '<!-- STUDIO_INCLUDE:frontend/js/accounting-import.js -->'
                  '<!-- STUDIO_INCLUDE:frontend/js/accounting-reconcile.js -->'
                  '<!-- STUDIO_INCLUDE:frontend/js/accounting-journal.js -->')
    speaking = ['<!-- STUDIO_INCLUDE:frontend/js/' + name + ' -->'
                for name in ('speaking-question-bank.js', 'speaking-exam-data.js', 'speaking-report-data.js', 'speaking-simulation.js')]
    # Collect journal dependencies with the lazy study bundle, even when the
    # standalone template loads them before the Reader scripts.
    study = ['<!-- STUDIO_INCLUDE:frontend/js/' + name + ' -->'
             for name in ('reader-file-activity.js', 'teacher-reader.js', 'journal-tools.js', 'journal-audio.js', 'journal-music.js', 'journal-card.js', 'diary-topics.js',
                          'journal-editor.js', 'journal-styles.js', 'journal-shared-feed.js', 'student-diary.js', 'student-notes.js')]
    if any(main.count(code) != 1 for code in [accounting, *speaking]):
        raise ValueError('Unexpected studio script layout')
    template = template.replace('<script>' + main + '</script>', CORE, 1)
    for code in study:
        tag = '<script>' + code + '</script>'
        if template.count(tag) != 1:
            raise ValueError('Unexpected study script layout')
        template = template.replace(tag, STUDY if code == study[0] else '', 1)
    core = main.replace(accounting, '')
    for code in speaking:
        core = core.replace(code, '')
    groups = {'core': core, 'accounting': accounting,
              'study': '\n;\n'.join(study), 'speaking': '\n;\n'.join(speaking)}
    assets = {group: fingerprint(compose_studio_page(ROOT, source))
              for group, source in groups.items()}
    page, styles = external_styles(compose_studio_page(ROOT, template))
    page, own = external_page_scripts(page)
    return page, {**assets, **own}, styles


def startup_template():
    return startup_assets()[0]


def public_scripts():
    return startup_assets()[1]


def public_styles():
    return startup_assets()[2]


@lru_cache(maxsize=3)
def script_tags(role):
    urls = {group: f'/studio-assets/{group}-{digest}.js'
            for group, (digest, _, _) in public_scripts().items() if not group.startswith('page')}
    core = f'<script id="studioCore" src="{urls["core"]}" data-study="{urls["study"]}" data-accounting="{urls["accounting"]}" data-speaking="{urls["speaking"]}"></script>'
    if role == 'teacher':
        core += f'<script src="{urls["accounting"]}"></script>'
    preload = ''.join(f'<link rel="preload" as="script" href="{url}">'
                      for url in re.findall(r' src="([^"]+)"', core))
    # The Reader and journal run after the first page is up (ensureStudioScripts).
    # Fetch them early, but behind everything that page needs.
    if role != 'guest':
        preload += f'<link rel="preload" as="script" fetchpriority="low" href="{urls["study"]}">'
    return core, preload


@lru_cache(maxsize=1)
def shell_sections(day, fields):
    page = public_page_shell(day, fields, True, template=startup_template)
    head, text = page.split(PRELOAD, 1)
    body, text = text.split(CORE, 1)
    middle, footer = text.split(STUDY, 1)
    return head, body, middle, footer


def startup_shell(day, fields, role):
    head, body, middle, footer = shell_sections(day, fields)
    core, preload = script_tags(role)
    return ''.join((head, LOADING, preload, body, core, middle, footer))
