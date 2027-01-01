"""Toofish picture slides: the saved list, access, clean-up and the shared link's picture."""
import base64
import sqlite3
import unittest
from io import BytesIO

from PIL import Image
from flask import Flask
from unittest.mock import patch
from contextlib import nullcontext
import studio_response_policy as response_policy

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

    def test_published_slide_revalidation_and_withdrawal(self):
        raw = picture()
        ident = files.store_file(self.c, 'one.jpg', raw)
        studio_save(self.c, 'daily_marketing', 'public_marketing',
                    dict(published=True, slides=[dict(id=ident, name='one.jpg')]), 'post')
        app = Flask('slide-cache')
        slides.register_routes(app)
        app.after_request(response_policy.headers)
        url = '/api/post-slide/post/' + ident
        with patch.object(slides.context, 'db', lambda: nullcontext(self.c)), \
                patch.object(slides.context, 'auth', return_value=False), \
                patch.object(response_policy.settings, 'STAGING', False), \
                patch.object(response_policy, 'robots_policy', return_value=None):
            client = app.test_client()
            response = client.get(url)
            self.assertEqual(response.data, raw)
            self.assertIn('no-cache', response.headers['Cache-Control'])
            self.assertIn('private', response.headers['Cache-Control'])
            tag = response.headers['ETag']
            cached = client.get(url, headers={'If-None-Match': tag})
            self.assertEqual((cached.status_code, cached.data), (304, b''))
            self.assertIn('no-cache', cached.headers['Cache-Control'])
            display = client.get(url + '?view=display')
            self.assertNotEqual(display.headers['ETag'], tag)
            self.c.execute("UPDATE studio_items SET payload=json_set(payload,'$.published',json('false')) WHERE id='post'")
            hidden = client.get(url, headers={'If-None-Match': tag})
            self.assertEqual(hidden.status_code, 404)
            self.assertEqual(hidden.headers['Cache-Control'], 'no-store')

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

    def test_a_new_order_moves_each_note_with_its_picture(self):
        ids = self.store(3)
        saved = slides.noted_slides(slides.chosen_slides(self.c, dict(slides=ids)),
                                    [dict(text=f'Line {n}.', words=[dict(expression=f'w{n}', meaning='뜻')]) for n in range(3)])
        saved[1]['read'] = True
        turned = slides.noted_slides(slides.chosen_slides(self.c, dict(slides=[ids[2], ids[0], ids[1]]), saved), None)
        self.assertEqual(turned, [saved[2], saved[0], saved[1]])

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

    def test_the_teacher_questions_follow_their_pictures(self):
        pictures = [dict(id=c * 32, name='x.jpg') for c in 'ab']
        good = dict(cut=1, kind='choice', sentence='He can’t afford it.', answer="can't afford", hint='뜻', wrong=['decent', ''])
        saved = slides.quiz_levels(dict(quiz=dict(easy=[good])), pictures, {})
        self.assertEqual(saved, dict(easy=[dict(slide='b' * 32, kind='choice', sentence=good['sentence'], answer="can't afford", hint='뜻', wrong=['decent'])], normal=[], hard=[]))
        for wrong in (dict(cut=2), dict(cut=True), dict(kind='essay'), dict(answer=''), dict(sentence='Nothing here.'), dict(sentence='', hint=''),
                      dict(wrong=[]), dict(wrong=["Can't afford"]), dict(wrong=['a', 'b', 'c', 'd']), dict(wrong='decent')):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                slides.quiz_levels(dict(quiz=dict(easy=[dict(good, **wrong)])), pictures, {})
        for quiz in ([], dict(expert=[]), dict(easy=[good] * 6), dict(easy='x')):
            with self.subTest(quiz=quiz), self.assertRaises(ValueError):
                slides.quiz_levels(dict(quiz=quiz), pictures, {})
        # An older form keeps them, a removed picture takes its own along, and None returns to automatic questions.
        self.assertEqual(slides.quiz_levels({}, pictures, dict(quiz=saved)), saved)
        self.assertEqual(slides.quiz_levels({}, pictures[:1], dict(quiz=saved))['easy'], [])
        self.assertIsNone(slides.quiz_levels(dict(quiz=None), pictures, dict(quiz=saved)))
        # Only a public post's questions reach a kept picture.
        studio_save(self.c, 'daily_marketing', 'public_marketing', dict(title='T', published=True, slides=pictures, quiz=saved), 'post')
        kept, other = dict(slide=pictures[1]), dict(slide=dict(id='c' * 32))
        attach_daily_sources(self.c, [kept, other])
        self.assertEqual(kept['quiz'], saved)
        self.assertNotIn('quiz', other)
        self.c.execute("UPDATE studio_items SET payload=json_set(payload,'$.published',json('false')) WHERE id='post'")
        kept.pop('quiz')
        attach_daily_sources(self.c, [kept])
        self.assertNotIn('quiz', kept)

    def test_a_kept_picture_names_its_post_only_when_there_is_something_to_practise(self):
        cover, cut = dict(id='a' * 32, name='1.jpg', text='Nine Judges'), dict(id='b' * 32, name='2.jpg', words=[dict(expression='rule', meaning='규칙')])
        question = dict(slide='b' * 32, kind='type', sentence='', answer='rule', hint='규칙', wrong=[])

        def named(**post):
            studio_save(self.c, 'daily_marketing', 'public_marketing', dict(dict(title='T', published=True, slides=[cover, cut]), **post), 'post')
            kept, other = dict(slide=dict(cover)), dict(slide=dict(id='c' * 32))
            attach_daily_sources(self.c, [kept, other])
            self.assertNotIn('whole_post', other)
            return kept.get('whole_post')
        self.assertEqual(named(), 'post')
        self.assertIsNone(named(published=False))
        self.assertIsNone(named(slides=[cover]))
        # The teacher's own questions decide when there are any.
        self.assertEqual(named(slides=[cover], quiz=dict(easy=[dict(question, slide='a' * 32)], normal=[], hard=[])), 'post')
        self.assertIsNone(named(quiz=dict(easy=[], normal=[], hard=[])))


if __name__ == '__main__':
    unittest.main()
