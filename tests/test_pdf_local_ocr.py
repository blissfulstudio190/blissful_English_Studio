import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont
from pdf_local_ocr import recognize_words


class PdfLocalOCRTests(unittest.TestCase):
    def test_packaged_engine_without_system_binary(self):
        image = Image.new("RGB", (1000, 400), "white")
        draw = ImageDraw.Draw(image)
        draw.text((70, 100), "English lesson", font=ImageFont.load_default(size=64), fill="black")
        with patch("pdf_local_ocr.shutil.which", return_value=None):
            words, source = recognize_words(image)
        self.assertEqual(source, "ocr")
        self.assertIn("english", " ".join(w["text"] for w in words).lower())
        self.assertTrue(all(0 <= w["x"] < 1 and 0 <= w["y"] < 1 and w["w"] > 0 and w["h"] > 0 for w in words))

    def test_blank_page(self):
        with patch("pdf_local_ocr.shutil.which", return_value=None):
            words, source = recognize_words(Image.new("RGB", (600, 800), "white"))
        self.assertEqual((words, source), ([], "none"))

    def test_worker_failure(self):
        with patch("pdf_local_ocr.shutil.which", return_value=None), patch("pdf_local_ocr.subprocess.run", side_effect=OSError):
            words, source = recognize_words(Image.new("RGB", (100, 100), "white"))
        self.assertEqual((words, source), ([], "ocr_unavailable"))
