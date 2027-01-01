"""Disposable public-home derivatives, bounded and reusable across server restarts.

Access checks belong to the caller; never use this for private document previews.
"""
from functools import wraps
from hashlib import sha256
from pathlib import Path
import os
import tempfile

import studio_settings as settings

MAX_ITEMS = 96
MAX_BYTES = 24 * 1024 * 1024


def cache_directory():
    if settings.PUBLIC and not settings.STAGING:
        return Path(settings.DB).parent / 'home-thumbnail-cache-v1'
    return None


def read_cached(path):
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        result = path.read_bytes()
        if result[:4] != b'RIFF' or result[8:12] != b'WEBP':
            return None
        try:
            os.utime(path, None)
        except OSError:
            pass
        return result
    except OSError:
        return None


def store_cached(path, result):
    if len(result) > MAX_BYTES:
        return
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.preview-', delete=False) as output:
            temporary = Path(output.name)
            output.write(result)
        temporary.replace(path)
        # The caller serializes thumbnail generation; only derived files are evicted.
        entries = sorted(((item.stat().st_mtime, item.stat().st_size, item)
                          for item in path.parent.glob('*.webp')), key=lambda entry: entry[0])
        total = sum(entry[1] for entry in entries)
        while len(entries) > MAX_ITEMS or total > MAX_BYTES:
            _, size, item = entries.pop(0)
            item.unlink(missing_ok=True)
            total -= size
    except OSError:
        # A full/read-only disk must not stop the image from being displayed.
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def persistent_thumbnail(render):
    @wraps(render)
    def preview(raw, *args, **kwargs):
        directory = cache_directory()
        if directory is None:
            return render(raw, *args, **kwargs)
        key = sha256(raw).hexdigest() + '-' + sha256(repr((args, sorted(kwargs.items()))).encode()).hexdigest()
        path = directory / (key + '.webp')
        cached = read_cached(path)
        if cached is not None:
            return cached
        result = render(raw, *args, **kwargs)
        store_cached(path, result)
        return result
    return preview
