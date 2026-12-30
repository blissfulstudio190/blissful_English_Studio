"""Toofish picture slides: the saved list, access, clean-up and the shared link's picture."""
import base64
import sqlite3
import unittest
from io import BytesIO

from PIL import Image

import studio_attachment_files as files
import studio_post_slides as slides
from studio_board import attach_daily_sources, scrap_snapshot
from studio_items import studio_save


def picture(color='red', kind='JPEG'):
    out = BytesIO()
    Image.new('RGB', (40, 50), color).save(out, format=kind)
    return out.getvalue()


class PostSlides(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.c.executescript("""
            CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL);
            CREATE TABLE board_posts(id TEXT PRIMARY KEY, attachment TEXT);
            CREATE TABLE accounting_entries(id TEXT PRIMARY KEY, receipt_more TEXT NOT NULL DEFAULT '');""")
        files.init_attachment_files(self.c)

    def store(self, count):
        return [files.store_file(self.c, f'{n + 1:02d}.jpg', picture()) for n in range(count)]

    def test_twenty_in_order_and_no_more(self):
        ids = self.store(21)
        saved = slides.chosen_slides(self.c, dict(slides=ids[:20]))
        self.assertEqual([s['id'] for s in saved], ids[:20])
        self.assertEqual(saved[0]['name'], '01.jpg')
        self.assertIs(slides.chosen_slides(self.c, {}, saved), saved)
        self.assertEqual([s['id'] for s in slides.chosen_slides(self.c, dict(slides=[ids[20], ids[0]]), saved)], [ids[20], ids[0]])
        self.assertEqual(slides.chosen_slides(self.c, dict(slides=[]), saved), [])
        text = files.store_file(self.c, 'fake.jpg', b'not a picture')
        for bad in (ids, 'x', ['x'], [1], [ids[0], ids[0]], ['f' * 32], [text]):
            with self.assertRaises(ValueError):
                slides.chosen_slides(self.c, dict(slides=bad))

    def test_saved_slides_outlive_the_daily_clean_up(self):
        kept, scrapped, whole, unused = self.store(4)
        studio_save(self.c, 'scrap', 'student', dict(source_type='daily', slides=[dict(id=whole)]))
        studio_save(self.c, 'scrap', 'student', dict(source_type='slide', slide=dict(id=scrapped)))
        studio_save(self.c, 'daily_marketing', 'public_marketing', dict(slides=slides.chosen_slides(self.c, dict(slides=[kept]))))
        files.remove_unused(self.c, 9e12)
        self.assertEqual({r[0] for r in self.c.execute('SELECT id FROM attachment_files')}, {kept, scrapped, whole})


    def test_a_whole_kept_post_keeps_its_pictures(self):
        note = dict(id='a' * 32, name='1.jpg', text='Hello.')
        studio_save(self.c, 'daily_marketing', 'public_marketing',
                    dict(title='T', content='C', category='Study', published=True, slides=[note]), 'post')
        snapshot = scrap_snapshot(self.c, 'post', True)
        self.assertEqual(snapshot['slides'], [note])
        # An older scrap borrows them from the public post, and loses them when it is hidden.
        older, copied = dict(post_id='daily:post'), dict(snapshot, slides=[dict(note, text='Kept.')])
        attach_daily_sources(self.c, [older, copied])
        self.assertEqual((older['slides'], older['slides_live']), ([note], True))
        self.assertEqual(copied['slides'][0]['text'], 'Kept.')
        self.assertNotIn('slides_live', copied)
        self.c.execute("UPDATE studio_items SET payload=json_set(payload,'$.published',json('false')) WHERE id='post'")
        older = dict(post_id='daily:post')
        attach_daily_sources(self.c, [older])
        self.assertNotIn('slides', older)


if __name__ == '__main__':
    unittest.main()
