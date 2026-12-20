"""Canonical student and teacher profile JPEG validation."""
import base64
from io import BytesIO

from PIL import Image


def normalize_profile_photo(photo):
    prefix = 'data:image/jpeg;base64,'
    if not isinstance(photo, str) or not photo.startswith(prefix) or len(photo) > 150000:
        raise ValueError('Invalid profile photo.')
    raw = base64.b64decode(photo[len(prefix):], validate=True)
    with Image.open(BytesIO(raw)) as image:
        if image.format != 'JPEG' or image.size != (256, 256):
            raise ValueError('Invalid profile photo.')
        output = BytesIO()
        image.convert('RGB').save(output, format='JPEG', quality=85)
    return prefix + base64.b64encode(output.getvalue()).decode('ascii')
