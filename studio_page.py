"""Compose private source fragments, preserving the original CSS and script order."""
from functools import lru_cache
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
INCLUDE = re.compile(r'<!-- STUDIO_INCLUDE:([a-z0-9/_.-]+) -->')
ALLOWED_SUFFIXES = frozenset({'.html', '.js', '.json'})


def compose_studio_page(root: Path) -> str:
    """Render the source tree without caching, using only approved fragments."""
    template = (root / 'static' / 'index.html').read_text(encoding='utf-8')
    source_root = (root / 'frontend').resolve()

    def fragment(match):
        relative = match.group(1)
        path = (root / relative).resolve()
        if not path.is_relative_to(source_root) or path.suffix not in ALLOWED_SUFFIXES:
            raise ValueError(f'Invalid studio fragment: {relative}')
        try:
            return path.read_text(encoding='utf-8')
        except OSError as exc:
            raise ValueError(f'Unable to load studio fragment: {relative}') from exc

    page = INCLUDE.sub(fragment, template)
    if 'STUDIO_INCLUDE:' in page:
        raise ValueError('Unresolved studio fragment')
    return page


@lru_cache(maxsize=1)
def load_studio_page():
    """Retain the existing per-process immutable production page cache."""
    return compose_studio_page(ROOT)
