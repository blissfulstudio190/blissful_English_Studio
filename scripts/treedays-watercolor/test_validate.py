"""Synthetic quality-gate tests; these are fixtures, never production artwork."""
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw
from validate import compare_frame


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.reference = self.root / "reference.png"
        self.master = self.root / "master.png"
        self.draw(self.reference, 512)

    @staticmethod
    def draw(path, size, *, offset=0, alpha=255, opaque_back=False):
        pic = Image.new("RGBA", (size, size), (230, 220, 238, 255 if opaque_back else 0))
        draw = ImageDraw.Draw(pic)
        draw.ellipse((size//4+offset, size//4, 3*size//4+offset, 3*size//4),
                     fill=(90, 120, 88, alpha))
        pic.save(path)

    def test_clean_master(self):
        self.draw(self.master, 2048)
        self.assertGreater(compare_frame(self.master, self.reference)["iou"], .98)

    def test_small_master_rejected(self):
        self.draw(self.master, 336)
        with self.assertRaisesRegex(ValueError, "native master"):
            compare_frame(self.master, self.reference)

    def test_shift_rejected(self):
        self.draw(self.master, 2048, offset=160)
        with self.assertRaisesRegex(ValueError, "silhouette/anchor"):
            compare_frame(self.master, self.reference)

    def test_transparent_interior_rejected(self):
        self.draw(self.master, 2048, alpha=180)
        with self.assertRaisesRegex(ValueError, "interior translucency"):
            compare_frame(self.master, self.reference)

    def test_native_opaque_narrow_stem_has_no_resampling_false_positive(self):
        # Width/placement chosen to reproduce LANCZOS ringing below 250
        # at the 512px review scale on an entirely opaque source stem.
        for size, path in ((512, self.reference), (2048, self.master)):
            pic = Image.new("RGBA", (size, size))
            mul = size // 512
            ImageDraw.Draw(pic).rectangle((253*mul, 100*mul, 258*mul-1, 400*mul-1),
                                         fill=(90, 120, 88, 255))
            pic.save(path)
        self.assertEqual(compare_frame(self.master, self.reference)["translucency"], 0)

    def test_native_subpixel_holes_rejected(self):
        self.draw(self.master, 2048)
        with Image.open(self.master) as pic:
            copy = pic.copy()
        # One low-alpha native pixel in every 4x4 block: less visible
        # after downsampling but still 6.25% genuinely nonopaque.
        for y in range(800, 1200, 4):
            for x in range(800, 1200, 4):
                copy.putpixel((x,y), (90,120,88,220))
        copy.save(self.master)
        with self.assertRaisesRegex(ValueError, "interior translucency"):
            compare_frame(self.master, self.reference)

    def test_background_rejected(self):
        self.draw(self.master, 2048, opaque_back=True)
        with self.assertRaisesRegex(ValueError, "canvas edge"):
            compare_frame(self.master, self.reference)


if __name__ == "__main__":
    unittest.main()
