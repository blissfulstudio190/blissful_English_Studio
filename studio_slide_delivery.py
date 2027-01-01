"""Bounded display derivatives for published Toofish slides; originals stay untouched."""
from collections import OrderedDict
from hashlib import sha256
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps

MAX_DISPLAY_SIDE = 1600
MAX_CACHE_BYTES = 12 * 1024 * 1024
MAX_CACHE_ITEMS = 64
VERSION = 'display-v1'
_cache = OrderedDict()
_cache_bytes = 0
_lock = Lock()


def display_picture(raw, mime, digest=None):
    """Keep small originals; generate readable WebP for larger images, never enlarge bytes."""
    global _cache_bytes
    key = digest or sha256(raw).hexdigest()
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    try:
        with Image.open(BytesIO(raw)) as source:
            if getattr(source, "is_animated", False):
                return raw, mime
            image = ImageOps.exif_transpose(source)
            if max(image.size) <= MAX_DISPLAY_SIDE and len(raw) <= 200_000:
                return raw, mime
            image.thumbnail((MAX_DISPLAY_SIDE, MAX_DISPLAY_SIDE), Image.Resampling.LANCZOS)
            image = image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')
            output = BytesIO()
            image.save(output, 'WEBP', quality=88, method=4)
            smaller = output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        return raw, mime
    if len(smaller) >= len(raw):
        return raw, mime
    with _lock:
        if key in _cache:
            return _cache[key]
        while _cache and (_cache_bytes + len(smaller) > MAX_CACHE_BYTES or len(_cache) >= MAX_CACHE_ITEMS):
            _, (old, _) = _cache.popitem(last=False)
            _cache_bytes -= len(old)
        if len(smaller) <= MAX_CACHE_BYTES:
            _cache[key] = (smaller, 'image/webp')
            _cache_bytes += len(smaller)
    return smaller, 'image/webp'
