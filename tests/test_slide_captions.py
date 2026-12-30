"""Caption drafts for picture slides, with a mocked provider and a disposable database."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from PIL import Image

PATH = '/api/admin/slide-notes'
NOTE = dict(text="He can't afford | lunch.\n\nGreat.", meaning='점심을 살 수 없어요.',
            words=[dict(expression="can't afford", meaning='~을 살 형편이 안 되다; 부족'), dict(expression=' ', meaning='x')])


def provider(notes, stop='end_turn'):
    return BytesIO(json.dumps(dict(stop_reason=stop, usage=dict(input_tokens=2000, output_tokens=100), content=[
        dict(type='thinking', thinking='', signature='x'), dict(type='text', text=json.dumps(dict(notes=notes)))])).encode())


class SlideCaptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234', 'ANTHROPIC_API_KEY': 'mock'}, clear=True)
        cls.env.start()
        import app as studio
        import studio_attachment_files as files
        import studio_paid_services as paid
        import studio_slide_captions as captions
        cls.studio, cls.captions, cls.paid, cls.files = studio, captions, paid, files
        studio.app.config.update(TESTING=True)
        out = BytesIO()
        Image.new('RGB', (2160, 2700), 'navy').save(out, 'PNG')
        with studio.db() as c:
            cls.slide = files.store_file(c, '1.png', out.getvalue())
            cls.paper = files.store_file(c, 'note.txt', b'private words')

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        with self.studio.db() as c:
            c.execute('DROP TABLE IF EXISTS studio_service_usage')
            c.execute('DELETE FROM teacher_notice_events')

    def ask(self, slides, answer=None, teacher=True):
        client = self.studio.app.test_client()
        if teacher:
            with client.session_transaction() as sess:
                sess['teacher'] = True
        with patch.object(self.captions, 'urlopen', **answer or dict(return_value=provider([NOTE]))) as call:
            return client.post(PATH, json=dict(slides=slides), headers={'X-Booking-Request': '1'}), call

    def test_a_picture_becomes_a_draft_and_is_counted(self):
        response, call = self.ask([self.slide])
        self.assertEqual(response.status_code, 200, response.data)
        # The editor's own separators never stay inside a field.
        self.assertEqual(response.json['notes'], [dict(text="He can't afford , lunch.\nGreat.", meaning='점심을 살 수 없어요.',
                         words=[dict(expression="can't afford", meaning='~을 살 형편이 안 되다, 부족')])])
        sent = json.loads(call.call_args[0][0].data)
        image = next(b for b in sent['messages'][0]['content'] if b['type'] == 'image')['source']
        with Image.open(BytesIO(base64.b64decode(image['data']))) as small:
            self.assertEqual((small.format, small.size), ('JPEG', (1120, 1400)))
        self.assertNotIn('1.png', json.dumps(sent))
        with self.studio.db() as c:
            self.assertEqual(self.paid.used(c, 'claude', self.studio.now().strftime('%Y-%m')), 2000 * 4000 + 100 * 20000)

    def test_only_the_teacher_and_only_pictures(self):
        for slides, teacher, status in (([self.slide], False, 403), ([self.paper], True, 400), (['f' * 32], True, 400),
                                        ([], True, 400), ([self.slide] * 5, True, 400), ('x', True, 400)):
            response, call = self.ask(slides, teacher=teacher)
            self.assertEqual(response.status_code, status, (slides, response.data))
            call.assert_not_called()
        with patch.dict(os.environ, {'ANTHROPIC_API_KEY': ''}):
            response, call = self.ask([self.slide])
        self.assertEqual(response.status_code, 403)
        call.assert_not_called()

    def test_the_monthly_limit_stops_the_request(self):
        with self.studio.db() as c:
            self.paid.charge(c, 'claude', self.studio.now().date().isoformat(), 100 * self.paid.NANO)
        response, call = self.ask([self.slide])
        self.assertEqual(response.status_code, 429)
        call.assert_not_called()

    def test_provider_failures_leave_the_editor_usable(self):
        for answer in (dict(return_value=provider([NOTE], 'max_tokens')), dict(return_value=provider([NOTE], 'refusal')),
                       dict(return_value=provider([NOTE, NOTE])), dict(side_effect=TimeoutError()),
                       dict(side_effect=HTTPError('https://api.anthropic.com', 401, 'no', {}, BytesIO(b'{}')))):
            response, _ = self.ask([self.slide], answer)
            self.assertEqual((response.status_code, response.json['error']), (502, self.captions.FAILED))
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE id LIKE '%claude-provider%'").fetchone()[0], 1)

    def save(self, slides, published=True, **extra):
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        with patch.object(self.captions, 'wake') as wake:
            response = client.post('/api/admin/daily-beatitudes/save', json=dict(dict(
                source='직접 작성', category='Daily English', title='Truck', content='Meet Kevin.', expression='', url='',
                published=published, cta=False, shareable=True, slides=slides), **extra), headers={'X-Booking-Request': '1'})
        self.assertEqual(response.status_code, 200, response.data)
        return response.json, wake

    def cuts(self, post):
        with self.studio.db() as c:
            return json.loads(c.execute('SELECT payload FROM studio_items WHERE id=?', (post,)).fetchone()[0])['slides']

    def fill(self, *answers):
        failed, results = {}, []
        with patch.object(self.captions, 'urlopen', side_effect=answers) as call:
            for _ in range(8):
                results.append(self.captions.fill_next(failed))
                if not results[-1]:
                    break
        return results, call

    def pictures(self, count):
        with self.studio.db() as c:
            raw = c.execute('SELECT data FROM attachment_files WHERE id=?', (self.slide,)).fetchone()[0]
            return [self.files.store_file(c, f'{n}.png', raw) for n in range(count)]

    def test_public_posts_new_and_old_are_filled_once(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items")
        # A draft waits for the teacher.
        saved, wake = self.save(self.pictures(1), published=False)
        self.assertEqual(saved['drafting'], 0)
        wake.assert_not_called()
        slides = self.pictures(5)
        saved, wake = self.save(slides, slide_notes=[dict(text='Mine.', meaning='', words=[])])
        self.assertEqual(saved['drafting'], 4)
        wake.assert_called_once()
        blank = dict(text='', meaning='', words=[])
        results, call = self.fill(provider([NOTE, blank, NOTE, NOTE]))
        self.assertEqual((results, call.call_count), ([True, False], 1))
        cuts = self.cuts(saved['id'])
        self.assertEqual([cut.get('text', '') for cut in cuts],
                         ['Mine.', "He can't afford , lunch.\nGreat.", '', "He can't afford , lunch.\nGreat.", "He can't afford , lunch.\nGreat."])
        # Saving again, even with a cut cleared, pays for no picture twice.
        again, wake = self.save(slides, id=saved['id'], slide_notes=[dict(text='Mine.', meaning='', words=[])])
        self.assertEqual(again['drafting'], 0)
        wake.assert_not_called()
        self.assertEqual(self.fill()[0], [False])

    def test_a_teacher_edit_during_the_request_stays(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items")
        slides = self.pictures(1)
        saved, _ = self.save(slides)
        self.save(slides, id=saved['id'], slide_notes=[dict(text='Written meanwhile.', meaning='', words=[])])
        self.captions.keep_notes(saved['id'], {slides[0]: dict(text='AI', meaning='', words=[])})
        self.assertEqual(self.cuts(saved['id'])[0]['text'], 'Written meanwhile.')

    def test_failures_rest_or_skip_without_a_loop(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items")
        saved, _ = self.save(self.pictures(1))
        # An outage keeps the cut waiting; an unusable answer is tried twice, then left to the teacher.
        self.assertEqual(self.fill(TimeoutError())[0], [None])
        self.assertNotIn('read', self.cuts(saved['id'])[0])
        results, call = self.fill(provider([NOTE], 'refusal'), provider([NOTE], 'refusal'))
        self.assertEqual((results, call.call_count), ([True, True, False], 2))
        self.assertTrue(self.cuts(saved['id'])[0]['read'])

    def test_a_picture_kept_before_its_words_gets_them(self):
        from studio_board import attach_daily_sources
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items")
            slide = self.pictures(1)[0]
        saved, _ = self.save([slide])
        self.fill(provider([NOTE]))
        kept = [dict(source_type='slide', slide=dict(id=slide, name='0.png')),
                dict(post_id='daily:' + saved['id'], slides=[dict(id=slide, name='0.png')]),
                dict(source_type='slide', slide=dict(id=slide, name='0.png', text='Kept.'))]
        with self.studio.db() as c:
            attach_daily_sources(c, kept)
        self.assertEqual([kept[0]['slide']['words'][0]['expression'], kept[1]['slides'][0]['text'], kept[2]['slide']['text']],
                         ["can't afford", "He can't afford , lunch.\nGreat.", 'Kept.'])


if __name__ == '__main__':
    unittest.main()
