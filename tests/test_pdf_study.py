"""A PDF post: its first page as a picture and passages chosen once by a mocked provider."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from pdf_fixture import STORY, scanned_pdf, text_pdf

PASSAGES = [dict(page=2, text='He fell down on the floor at once.', meaning='그는 바로 바닥에 쓰러졌어요.',
                 words=[dict(expression='fell down', meaning='쓰러졌다'), dict(expression='at once', meaning='바로')]),
            dict(page=99, text="The Duke's only son has disappeared.", meaning='공작의 외아들이 사라졌어요.',
                 words=[dict(expression='disappeared', meaning='사라졌다')])]


def provider(notes, stop='end_turn'):
    return BytesIO(json.dumps(dict(stop_reason=stop, usage=dict(input_tokens=2000, output_tokens=100),
                                   content=[dict(type='text', text=json.dumps(dict(notes=notes)))])).encode())


class PdfStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234', 'ANTHROPIC_API_KEY': 'mock'}, clear=True)
        env.start()
        cls.addClassCleanup(env.stop)
        import app as studio
        import studio_slide_captions as captions
        cls.studio, cls.captions = studio, captions
        with studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('reader', 'Reader Example', 'reader@example.invalid', '', 'unused', 1, 1, studio.POLICY_VERSION))

    def setUp(self):
        with self.studio.db() as c:
            c.execute('DELETE FROM studio_items')
            c.execute('DROP TABLE IF EXISTS studio_service_usage')

    def client(self, **identity):
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess.update(identity)
        return client

    def save(self, raw=None, name='Story.PDF', status=200, published=True, **extra):
        if raw is not None:
            extra['attachment'] = dict(name=name, data=base64.b64encode(raw).decode())
        with patch.object(self.captions, 'wake') as wake:
            response = self.client(teacher=True).post('/api/admin/daily-beatitudes/save', json=dict(dict(
                source='직접 작성', category='Daily English', title='Holmes', content='읽어 보세요.', expression='', url='',
                published=published, cta=False, shareable=True), **extra), headers={'X-Booking-Request': '1'})
        self.assertEqual(response.status_code, status, response.data)
        return response.json, wake

    def fill(self, *answers):
        failed, results = {}, []
        with patch.object(self.captions, 'urlopen', side_effect=answers) as call:
            for _ in range(6):
                results.append(self.captions.fill_next(failed))
                if not results[-1]:
                    break
        return results, call

    def shown(self):
        return self.client().get('/api/daily-beatitudes').json['posts'][0]

    def test_the_teacher_writes_the_passages(self):
        note = dict(page=2, text='He fell down.', words=[dict(expression='fell down', meaning='쓰러졌다')], tip='과거형', activity='read')
        saved, _ = self.save(text_pdf(*STORY), slide_notes=[note, dict(page=3, text='Nobody saw him.')])
        first, second = self.shown()['pdf_cuts']
        self.assertEqual({k: v for k, v in first.items() if k != 'id'}, note)
        # What the teacher wrote is never sent to the provider.
        results, call = self.fill()
        self.assertEqual((any(results), call.call_count), (False, 0))
        # A known passage keeps its id wherever it goes; an unknown or repeated id is replaced.
        self.save(id=saved['id'], slide_notes=[second, first, dict(first), dict(note, id='f' * 32)])
        ids = [cut['id'] for cut in self.shown()['pdf_cuts']]
        self.assertEqual(ids[:2], [second['id'], first['id']])
        self.assertEqual(len(set(ids)), 4)
        self.assertNotIn('f' * 32, ids)
        for wrong in (dict(page=0, text='x'), dict(page='2', text='x'), dict(page=1), dict(page=1, text='x', activity='sing'), dict(page=1, text='x', tip='t' * 601)):
            self.save(id=saved['id'], slide_notes=[wrong], status=400)
        self.save(id=saved['id'], slide_notes=[note] * 21, status=400)
        self.save(id=saved['id'], slide_notes=[])
        self.assertEqual(self.shown()['pdf_cuts'], [])

    def test_lesson_recommendations_are_teacher_only_and_never_save(self):
        note = dict(page=2, text='He fell down at once.', meaning='선생님 해석',
                    words=[dict(expression='fell down', meaning='선생님 뜻')], tip='선생님 설명')
        self.save(text_pdf(*STORY), slide_notes=[note])
        before = self.shown()['pdf_cuts']
        answer = dict(meaning='AI 해석', tip='AI 설명', words=[
            dict(expression='fell down', meaning='쓰러졌다'), dict(expression='at once', meaning='즉시'),
            dict(expression='invented', meaning='없는 표현'), dict(expression='FELL DOWN', meaning='중복')])
        path = '/api/admin/lesson-suggestions'
        request = dict(text=note['text'], words=['fell down'], post='do not send', tip='private')
        ask = lambda client, data=request: client.post(path, json=data, headers={'X-Booking-Request': '1'})
        teacher = self.client(teacher=True)
        with patch.object(self.captions, 'urlopen', return_value=provider([answer])) as call:
            for client in (self.client(), self.client(student_id='reader')):
                self.assertIn(ask(client).status_code, (401, 403))
            for bad in (dict(text=''), dict(text='x'*601), dict(text='x', words=['a']*7),
                        dict(text='x', words=[{}])):
                self.assertEqual(ask(teacher, bad).status_code, 400)
            with patch.object(self.captions.paid, 'allowed', return_value=False):
                self.assertEqual(ask(teacher).status_code, 429)
            call.assert_not_called()
            response = ask(teacher)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['suggestions'], dict(answer, words=answer['words'][:2]))
            payload = json.loads(call.call_args.args[0].data)
            self.assertEqual(json.loads(payload['messages'][0]['content'][0]['text']),
                             dict(passage=note['text'], chosen_expressions=['fell down']))
            self.assertEqual(payload['max_tokens'], 4000)
            call.assert_called_once()
        self.assertEqual(self.shown()['pdf_cuts'], before)
        with patch.object(self.captions, 'urlopen', return_value=provider([answer], stop='max_tokens')):
            self.assertEqual(ask(teacher).status_code, 502)
        self.assertEqual(self.shown()['pdf_cuts'], before)

    def test_only_the_teacher_turns_the_pages(self):
        teacher, path = self.client(teacher=True), '/api/admin/lesson-page'
        ask = lambda client, **data: client.post(path, json=data, headers={'X-Booking-Request': '1'})
        raw = base64.b64encode(text_pdf(*STORY)).decode()
        stored = teacher.post('/api/admin/attachment-file', json=dict(name='Story.pdf', data=raw), headers={'X-Booking-Request': '1'}).json['id']
        saved, _ = self.save(text_pdf(*STORY), published=False)
        for place in (dict(file=stored), dict(file='current', post=saved['id'])):
            page = ask(teacher, page=2, **place)
            self.assertEqual((page.status_code, page.json['pages']), (200, 3))
            self.assertIn('He fell down on the floor at once.', page.json['text'])
            self.assertTrue(page.json['image'].startswith('data:image/jpeg;base64,'))
            for number in (0, 4, '1', None):
                self.assertEqual(ask(teacher, page=number, **place).status_code, 400)
        for wrong in (dict(file='f' * 32), dict(file='current', post='missing'), dict(file='current'), dict()):
            self.assertEqual(ask(teacher, page=1, **wrong).status_code, 400, wrong)
        for client in (self.client(), self.client(student_id='reader')):
            self.assertIn(ask(client, page=1, file=stored).status_code, (401, 403))

    def test_a_scanned_page_is_read_on_the_server(self):
        from studio_pdf_study import scanned_text
        saved, _ = self.save(scanned_pdf(*STORY), published=False)
        ask = lambda number: self.client(teacher=True).post('/api/admin/lesson-page', headers={'X-Booking-Request': '1'},
                                                            json=dict(file='current', post=saved['id'], page=number)).json
        page = ask(2)
        self.assertEqual(page['source'], 'ocr')
        for line in STORY[1]:
            self.assertIn(line, page['text'].split('\n'))
        with patch('pdf_local_ocr.recognize_words', return_value=([], 'ocr_unavailable')):
            page = ask(2)
        self.assertEqual((page['source'], page['text'], page['pages']), ('ocr_unavailable', '', 3))
        # Lines stay lines, and a wider gap starts a new paragraph.
        word = lambda text, x, y: dict(text=text, x=x, y=y, w=.1, h=.02)
        self.assertEqual(scanned_text([word('A', .1, .1), word('title', .3, .101), word('One', .1, .2), word('two.', .1, .23), word('Three.', .1, .26)]),
                         'A title\n\nOne\ntwo.\nThree.')
        self.assertEqual(scanned_text([]), '')

    def test_a_page_loses_its_margins_and_nothing_else(self):
        from studio_pdf_study import trimmed_page

        def page(*boxes, back='white'):
            image = Image.new('RGB', (1000, 1400), back)
            for box in boxes:
                image.paste('black', box)
            return trimmed_page(image)
        text, number = (260, 200, 740, 900), (490, 1200, 510, 1220)
        # 15 pixels of air stay on every side.
        self.assertEqual(page(text).size, (510, 730))
        self.assertEqual(page(text, number).size, (510, 730))
        self.assertEqual(page((490, 60, 510, 80), text, number).size, (510, 730))
        # A short last line, a wide footer and a number close to the text are text.
        self.assertEqual(page(text, (260, 1200, 500, 1220)).height, 1050)
        self.assertEqual(page(text, (260, 920, 300, 940)).height, 770)
        # A number alone is all a page has, so it is not enlarged to the full width.
        self.assertEqual(page(number).width, 430)
        self.assertEqual(page().size, (1000, 1400))
        self.assertEqual(page(back='navy').size, (1000, 1400))

    def test_the_first_page_is_the_picture_while_the_post_is_public(self):
        saved, _ = self.save(text_pdf(*STORY))
        client, path = self.client(), '/api/post-thumbnail/' + saved['id']
        page = client.get('/').get_data(as_text=True)
        self.assertIn(path + '?v=', page)
        for query, size in (('', (480, 480)), ('?large=1', (1043, 1350)), ('?large=1&page=1', (1043, 1350))):
            with Image.open(BytesIO(client.get(path + query).data)) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertLessEqual(max(a - b for a, b in zip(image.size, size)), 1, image.size)
                self.assertGreater(len(image.convert('RGB').getcolors(1 << 20)), 1)
        # A page to read has no margins, and no other page or picture is drawn this way.
        with Image.open(BytesIO(client.get(path + '?large=1&page=1&trim=1').data)) as image:
            self.assertGreater(image.width, image.height * 3)
        self.assertEqual(client.get(path + '?page=2&trim=1').status_code, 404)
        # Only the first page and the pages of the passages are drawn.
        self.assertEqual(client.get(path + '?page=2').status_code, 404)
        self.fill(provider(PASSAGES))
        self.assertEqual([client.get(f'{path}?page={n}').status_code for n in (1, 2, 3, 4)], [200, 200, 200, 404])
        self.save(id=saved['id'], published=False)
        self.assertEqual([client.get(path + q).status_code for q in ('', '?page=1')], [404, 404])
        for raw in (b'%PDF-broken', b'plain text'):
            broken, _ = self.save(raw)
            self.assertEqual(client.get('/api/post-thumbnail/' + broken['id']).status_code, 404)

    def test_a_public_pdf_is_read_once(self):
        saved, wake = self.save(text_pdf(*STORY), published=False)
        self.assertFalse(saved['reading'])
        wake.assert_not_called()
        self.assertEqual(self.fill()[0], [False])
        saved, wake = self.save(id=saved['id'])
        self.assertTrue(saved['reading'])
        wake.assert_called_once()
        results, call = self.fill(provider(PASSAGES))
        self.assertEqual((results, call.call_count), ([True, False], 1))
        sent = json.loads(call.call_args[0][0].data)
        self.assertIn('Page 2\nA strange visitor', json.dumps(sent, ensure_ascii=False).replace('\\n', '\n').replace('\\r', ''))
        self.assertNotIn('Story.PDF', json.dumps(sent))
        cuts = self.shown()['pdf_cuts']
        # A page number outside the document becomes its last page.
        self.assertEqual([(cut['page'], cut['words'][0]['expression']) for cut in cuts], [(2, 'fell down'), (3, 'disappeared')])
        again, wake = self.save(id=saved['id'])
        self.assertFalse(again['reading'])
        self.assertEqual(self.shown()['pdf_cuts'], cuts)
        self.assertEqual(self.fill()[0], [False])

    def test_a_scan_is_sent_as_pictures(self):
        out = BytesIO()
        Image.new('RGB', (600, 800), 'white').save(out, 'PDF', save_all=True, append_images=[Image.new('RGB', (600, 800), 'white')] * 119)
        self.save(out.getvalue())
        _, call = self.fill(provider([]))
        content = json.loads(call.call_args[0][0].data)['messages'][0]['content']
        self.assertEqual(sum(block['type'] == 'image' for block in content), 20)
        self.assertEqual([block['text'] for block in content if block['type'] == 'text'][:-1], [f'Page {n}' for n in range(1, 100, 5)])
        self.assertEqual(self.shown()['pdf_cuts'], [])

    def test_a_long_book_is_read_up_to_page_100(self):
        self.save(text_pdf(*([f'This is the story on page number {n}.'] for n in range(1, 121))))
        _, call = self.fill(provider(PASSAGES))
        content = json.loads(call.call_args[0][0].data)['messages'][0]['content']
        self.assertEqual(len(content), 101)
        self.assertIn('page number 100.', content[99]['text'])

    def test_failures_and_broken_files_end(self):
        self.save(b'%PDF-broken')
        results, call = self.fill()
        self.assertEqual((results, call.call_count), ([True, False], 0))
        self.save(text_pdf(*STORY))
        self.assertEqual(self.fill(TimeoutError())[0], [None])
        results, call = self.fill(provider(PASSAGES, 'max_tokens'), provider(PASSAGES, 'refusal'))
        self.assertEqual((results, call.call_count), ([True, True, False], 2))

    def test_teacher_changes_stay_and_another_pdf_starts_again(self):
        saved, _ = self.save(text_pdf(*STORY))
        self.fill(provider(PASSAGES))
        before = self.shown()['pdf_cuts']
        note = dict(text='He asked for a glass of milk.', meaning='', words=[dict(expression='asked for', meaning='부탁했다')])
        question = dict(cut=0, kind='choice', sentence=note['text'], answer='asked for', hint='부탁했다', wrong=['paid for'])
        self.save(id=saved['id'], slide_notes=[note, dict(before[1], words=[])], quiz=dict(easy=[question], normal=[], hard=[]))
        after = self.shown()['pdf_cuts']
        self.assertEqual([cut['id'] for cut in after], [cut['id'] for cut in before])
        self.assertEqual((after[0]['text'], after[0]['page']), (note['text'], 2))
        self.assertNotIn('quiz', self.shown())
        # The same questions reach a member who kept the post, and the passages follow a correction.
        member = self.client(student_id='reader')
        response = member.post('/api/studio/action', json=dict(action='daily_scrap_add', post_id=saved['id']), headers={'X-Booking-Request': '1'})
        self.assertEqual(response.status_code, 200, response.data)
        kept = lambda: next(item for item in member.get('/api/studio/workspace').json['items'] if item['kind'] == 'scrap')
        self.assertEqual((kept()['pdf_cuts'], kept()['quiz']['easy'][0]['slide']), (after, before[0]['id']))
        self.save(id=saved['id'], slide_notes=[dict(note, text='He asked for milk.')], quiz=None)
        self.assertEqual([cut['text'] for cut in kept()['pdf_cuts']], ['He asked for milk.'])
        self.assertNotIn('quiz', kept())
        self.save(id=saved['id'], slide_notes=[note] * 21, status=400)
        # A replaced PDF drops the old passages and questions, and is read anew.
        replaced, _ = self.save(text_pdf(*STORY[1:]), id=saved['id'], quiz=dict(easy=[question], normal=[], hard=[]))
        self.assertTrue(replaced['reading'])
        self.assertEqual(self.shown()['pdf_cuts'], [])

    def test_a_kept_post_gets_the_passages_written_later(self):
        saved, _ = self.save(text_pdf(*STORY))
        member = self.client(student_id='reader')
        member.post('/api/studio/action', json=dict(action='daily_scrap_add', post_id=saved['id']), headers={'X-Booking-Request': '1'})
        self.fill(provider(PASSAGES))
        kept = next(item for item in member.get('/api/studio/workspace').json['items'] if item['kind'] == 'scrap')
        self.assertEqual(len(kept['pdf_cuts']), 2)


if __name__ == '__main__':
    unittest.main()
