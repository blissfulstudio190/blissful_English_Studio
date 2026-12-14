"""Compose private source fragments, preserving the original CSS and script order."""
from functools import lru_cache
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
INCLUDE = re.compile(r'<!-- STUDIO_INCLUDE:([a-z0-9/_.-]+) -->')

@lru_cache(maxsize=1)
def load_studio_page():
    template = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
    source_root = (ROOT / 'frontend').resolve()
    def fragment(match):
        path = (ROOT / match.group(1)).resolve()
        if not path.is_relative_to(source_root) or path.suffix not in ('.html', '.js', '.json'):
            raise ValueError('Invalid studio fragment')
        return path.read_text(encoding='utf-8')
    page = INCLUDE.sub(fragment, template)
    if 'STUDIO_INCLUDE:' in page:
        raise ValueError('Unresolved studio fragment')
    return page
