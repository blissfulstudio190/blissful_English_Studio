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
        cls.studio, cls.captions, cls.paid = studio, captions, paid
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
            self.paid.charge(c, 'claude', self.studio.now().date().isoformat(), 10 * self.paid.NANO)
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
            self.assertEqual(c.execute("SELECT COUNT(*) FROM teacher_notice_events WHERE event_key LIKE '%claude-provider%'").fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
