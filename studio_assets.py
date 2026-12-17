"""Public, content-addressed script groups from the static studio template."""
from functools import lru_cache
import gzip
import hashlib
import re

from studio_page import INCLUDE, ROOT


@lru_cache(maxsize=1)
def script_groups():
    # Derive order from the source template. Never use a rendered page as asset input.
    template = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    scripts = re.findall(r'<script>((?:<!-- STUDIO_INCLUDE:frontend/js/[a-z0-9.-]+ -->)+)</script>', template)
    main = next(script for script in scripts if 'frontend/js/speech-engine.js' in script)
    names = INCLUDE.findall(main)
    accounting = 'frontend/js/accounting.js'
    if names.count(accounting) != 1:
        raise ValueError('Missing accounting script')
    sources = {name: (ROOT / name).read_text(encoding='utf-8') for name in names}
    study = [(ROOT / 'frontend/js' / name).read_text(encoding='utf-8')
             for name in ('teacher-reader.js', 'student-diary.js')]
    return {
        'core': (''.join(sources.values()), ''.join(body for name, body in sources.items() if name != accounting)),
        'accounting': ('', sources[accounting]),
        'study': ('</script><script>'.join(study), '\n;\n'.join(study)),
    }


@lru_cache(maxsize=1)
def public_scripts():
    assets = {}
    for group, (_, source) in script_groups().items():
        body = source.encode('utf-8')
        digest = hashlib.sha256(body).hexdigest()
        assets[group] = (digest, body, gzip.compress(body, compresslevel=5, mtime=0))
    return assets


@lru_cache(maxsize=3)
def script_tags(role):
    urls = {group: f'/studio-assets/{group}-{digest}.js'
            for group, (digest, _, _) in public_scripts().items()}
    core = f'<script id="studioCore" src="{urls["core"]}" data-study="{urls["study"]}" data-accounting="{urls["accounting"]}"></script>'
    if role == 'teacher':
        core += f'<script src="{urls["accounting"]}"></script>'
    study = f'<script src="{urls["study"]}"></script>' if role != 'guest' else ''
    preload = ''.join(f'<link rel="preload" as="script" href="{url}">'
                      for url in re.findall(r' src="([^"]+)"', core + study))
    return core, study, preload


def use_public_scripts(page, role):
    core, study, preload = script_tags(role)
    groups = script_groups()
    for name, tags in (('core', core), ('study', study)):
        original = '<script>' + groups[name][0] + '</script>'
        if original not in page:
            raise ValueError(f'Missing {name} script group')
        page = page.replace(original, tags, 1)
    return page.replace('<style>', preload + '<style>', 1)
