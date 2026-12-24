"""Public, content-addressed script groups from the static studio template."""
from functools import lru_cache
import gzip
import hashlib
import re

from studio_page import ROOT, compose_studio_page, public_page_shell


# The slots are replaced only in trusted static markup. Public footer content
# is escaped, and private bootstrap data is added after script selection.
PRELOAD = '<!-- PRELOAD_STUDIO_SCRIPTS -->'
CORE = '<!-- CORE_STUDIO_SCRIPTS -->'
STUDY = '<!-- STUDY_SCRIPTS -->'
# One cached stylesheet replaces the inline cascade, in its original order.
STYLES = re.compile(r'<style\b([^>]*)>(.*?)</style>\s*', re.S)


def balanced(css):
    depth = 0
    for token in re.findall(r'/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]', css, re.S):
        depth += (token == '{') - (token == '}')
        if depth < 0:
            return False
    return depth == 0


def shared_stylesheet(page):
    """Move the head cascade into one file. Order decides the design, so a style
    with its own media or type attribute stops the build instead of moving."""
    head, end, body = page.partition('</head>')
    blocks = STYLES.findall(head)
    if not end or any(re.sub(r'\bid="[^"]*"', '', attributes).strip() for attributes, _ in blocks):
        raise ValueError('Unexpected studio style layout')
    # A stray brace is harmless in its own <style>, but swallows the next rule here.
    if any(not balanced(block) for _, block in blocks):
        raise ValueError('Unbalanced braces in a studio style')
    css = fingerprint('\n'.join(block for _, block in blocks))
    link = PRELOAD + f'<link rel="stylesheet" href="/studio-assets/styles-{css[0]}.css">'
    first = STYLES.search(head)
    head = head[:first.start()] + link + STYLES.sub('', head[first.start():])
    return head + end + body, css


def fingerprint(body: str):
    """Build one deterministic version for raw and gzip representations."""
    raw = body.encode('utf-8')
    return hashlib.sha256(raw).hexdigest(), raw, gzip.compress(raw, compresslevel=5, mtime=0)


@lru_cache(maxsize=1)
def startup_assets():
    """Compile the approved source fragments once, without retaining inline copies per role."""
    template = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    scripts = re.findall(r'<script>((?:<!-- STUDIO_INCLUDE:frontend/js/[a-z0-9.-]+ -->)+)</script>', template)
    main = next(script for script in scripts if 'frontend/js/speech-engine.js' in script)
    accounting = '<!-- STUDIO_INCLUDE:frontend/js/accounting.js -->'
    speaking = ['<!-- STUDIO_INCLUDE:frontend/js/' + name + ' -->'
                for name in ('speaking-question-bank.js', 'speaking-exam-data.js', 'speaking-simulation.js')]
    # Collect journal dependencies with the lazy study bundle, even when the
    # standalone template loads them before the Reader scripts.
    study = ['<!-- STUDIO_INCLUDE:frontend/js/' + name + ' -->'
             for name in ('teacher-reader.js', 'journal-tools.js', 'journal-audio.js', 'journal-music.js', 'journal-card.js', 'diary-topics.js', 'student-diary.js')]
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
    page, css = shared_stylesheet(compose_studio_page(ROOT, template))
    return page, assets, {'styles': css}


def startup_template():
    return startup_assets()[0]


def public_scripts():
    return startup_assets()[1]


def public_styles():
    return startup_assets()[2]


@lru_cache(maxsize=3)
def script_tags(role):
    urls = {group: f'/studio-assets/{group}-{digest}.js'
            for group, (digest, _, _) in public_scripts().items()}
    core = f'<script id="studioCore" src="{urls["core"]}" data-study="{urls["study"]}" data-accounting="{urls["accounting"]}" data-speaking="{urls["speaking"]}"></script>'
    if role == 'teacher':
        core += f'<script src="{urls["accounting"]}"></script>'
    study = f'<script src="{urls["study"]}"></script>' if role != 'guest' else ''
    preload = ''.join(f'<link rel="preload" as="script" href="{url}">'
                      for url in re.findall(r' src="([^"]+)"', core + study))
    return core, study, preload


@lru_cache(maxsize=1)
def shell_sections(day, fields):
    page = public_page_shell(day, fields, True, template=startup_template)
    head, text = page.split(PRELOAD, 1)
    body, text = text.split(CORE, 1)
    middle, footer = text.split(STUDY, 1)
    return head, body, middle, footer


def startup_shell(day, fields, role):
    head, body, middle, footer = shell_sections(day, fields)
    core, study, preload = script_tags(role)
    return ''.join((head, preload, body, core, middle, study, footer))
