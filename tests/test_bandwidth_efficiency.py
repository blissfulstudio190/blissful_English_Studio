"""Bandwidth regressions: no user data or external provider is needed."""
from hashlib import sha256
from io import BytesIO
import unittest

from PIL import Image
from studio_slide_delivery import display_picture, MAX_DISPLAY_SIDE


class DisplayPictureTests(unittest.TestCase):
    def test_larger_original_is_preserved_and_display_is_smaller(self):
        image = Image.effect_noise((2400, 1800), 45).convert('RGB')
        output = BytesIO()
        image.save(output, 'PNG')
        original = output.getvalue()
        digest = sha256(original).hexdigest()
        body, mime = display_picture(original, 'image/png')
        self.assertEqual(mime, 'image/webp')
        self.assertLess(len(body), len(original))
        with Image.open(BytesIO(body)) as rendered:
            self.assertEqual(max(rendered.size), MAX_DISPLAY_SIDE)
            self.assertEqual(rendered.size, (1600, 1200))
        self.assertEqual(sha256(original).hexdigest(), digest)
        self.assertEqual(display_picture(original, 'image/png'), (body, mime))

    def test_animated_png_is_unchanged(self):
        out = BytesIO()
        Image.new('RGB', (1700, 16), 'red').save(out, 'PNG', save_all=True,
            append_images=[Image.new('RGB', (1700, 16), 'blue')], duration=100)
        original = out.getvalue()
        self.assertEqual(display_picture(original, 'image/png'), (original, 'image/png'))

    def test_small_transparent_image_is_unchanged(self):
        out = BytesIO()
        Image.new('RGBA', (30, 30), (0, 0, 0, 0)).save(out, 'PNG')
        original = out.getvalue()
        self.assertEqual(display_picture(original, 'image/png'), (original, 'image/png'))


if __name__ == '__main__':
    unittest.main()
