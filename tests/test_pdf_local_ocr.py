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

class ReaderLibraryTests(unittest.TestCase):
    def test_owner_isolation_deduplication_expiry_and_capacity(self):
        import sqlite3
        from studio_documents import reader_library_init, reader_library_store, reader_library_list, reader_library_prune
        c=sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory=sqlite3.Row
        c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        c.executemany('INSERT INTO students VALUES(?)',[('alice',),('bob',)])
        reader_library_init(c)
        pages=[{'page':1,'text':'Hello','source':'text'}]
        stamp=1800000000
        first=reader_library_store(c,'alice','hello.txt',b'Hello',pages,stamp)
        self.assertEqual(reader_library_store(c,'alice','duplicate.txt',b'Hello',pages,stamp),first)
        self.assertEqual(reader_library_list(c,'bob'),[])
        self.assertNotEqual(reader_library_store(c,'teacher','hello.txt',b'Hello',pages,stamp),first)
        for i in range(29):
            reader_library_store(c,'alice',str(i)+'.txt',str(i).encode(),pages,stamp)
        self.assertEqual(len(reader_library_list(c,'alice')),30)
        with self.assertRaises(ValueError):
            reader_library_store(c,'alice','extra.txt',b'extra',pages,stamp)
        reader_library_prune(c,stamp+180*86400)
        self.assertEqual(reader_library_list(c,'alice'),[])
        self.assertEqual(len(reader_library_list(c,'teacher')),1)
        reader_library_store(c,'bob','hello.txt',b'Hello',pages,stamp)
        c.execute("DELETE FROM students WHERE id='bob'")
        self.assertEqual(reader_library_list(c,'bob'),[])

