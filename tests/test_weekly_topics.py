"""Exercise teacher planning through real Flask handlers and disposable journal tables."""
from base64 import b64encode
from datetime import datetime, timedelta
from io import BytesIO
import os
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask, request
from PIL import Image

from studio_diary import register_diary
from studio_learning_progress import journal_summary
from studio_request_context import db


DAILY = '/api/admin/diary/topic'
WEEK = DAILY + 's'
ADMIN = {'X-Test-Teacher': '1'}
TODAY = '2026-12-15'
TOMORROW = '2026-12-16'


def ref(item):
    return dict(day=item['day'], version=item['version'])


def photo(color):
    output = BytesIO()
    Image.new('RGB', (5, 5), color).save(output, format='PNG')
    return b64encode(output.getvalue()).decode()


class WeeklyTopics(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.db = lambda: db(directory + '/topics.sqlite')
        with self.db() as c:
            c.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
        app = Flask(__name__)
        app.testing = True
        register_diary(app, self.db, lambda: request.headers.get('X-Test-Member'),
                       lambda: datetime(2026, 12, 15, 12),
                       teacher_allowed=lambda: request.headers.get('X-Test-Teacher') == '1')
        self.client = app.test_client()

    def week(self, day=None):
        response = self.client.get(WEEK + ('?day=' + day if day else ''), headers=ADMIN)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json

    def write(self, day, topic, action='save_draft', **values):
        data = dict(action=action, day=day, topic=topic, hint='설명', example='Example.', **values)
        response = self.client.post(DAILY, json=data, headers=ADMIN)
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def operate(self, action, status=200, **values):
        response = self.client.post(WEEK, json=dict(action=action, **values), headers=ADMIN)
        self.assertEqual(response.status_code, status, response.json)
        return response.json

    def test_private_plan_and_calendar_boundaries(self):
        for headers in ({}, {'X-Test-Member': 'member'}):
            self.assertEqual(self.client.get(WEEK, headers=headers).status_code, 403)
            for action in ('move', 'approve_many', 'duplicates'):
                self.assertEqual(self.client.post(WEEK, json=dict(action=action), headers=headers).status_code, 403)
        self.assertEqual(self.week()['day'], '2026-12-14')
        items = self.week('2026-12-31')['items']
        self.assertEqual(len(items), 7)
        self.assertEqual(items[-1]['day'], '2027-01-06')
        for day in ('', '2026-02-30', '9999-12-26'):
            self.assertEqual(self.client.get(WEEK + '?day=' + day, headers=ADMIN).status_code, 400)
        self.assertEqual(self.client.post(WEEK, json=[], headers=ADMIN).status_code, 400)
        self.operate('invalid', 400)
        self.operate('duplicates', 400, day=TODAY, topic=' ')

    def test_history_is_published_only_and_duplicates_span_all_dates(self):
        self.write('2026-12-13', 'A day out?', 'approve')
        self.write(TODAY, 'A  DAY out?')
        self.write(TOMORROW, 'A day out?', 'approve')
        self.write('2026-12-30', 'New draft')
        result = self.week()
        self.assertEqual(result['pending_count'], 2)
        self.assertEqual(result['history'], [dict(day='2026-12-13', topic='A day out?', hint='설명', example='Example.')])
        self.assertEqual(result['items'][1]['duplicates'], [TOMORROW, '2026-12-13'])
        self.assertEqual(result['items'][2]['duplicates'], [TODAY, '2026-12-13'])
        self.assertEqual(self.operate('duplicates', day=TODAY, topic='Ａ day out?')['duplicates'],
                         [TOMORROW, '2026-12-13'])
        with self.db() as c:
            rows = [((datetime(2026, 1, 1) - timedelta(days=i)).date().isoformat(),) for i in range(125)]
            c.executemany("INSERT INTO diary_topics VALUES(?, 'Another question', '', 'An example', '')", rows)
        self.assertEqual(len(self.week()['history']), 120)
        self.assertEqual(len(self.operate('duplicates', day=TODAY, topic='Another question')['duplicates']), 125)

    def test_selected_approval_respects_schedule_and_ignores_browser_replacements(self):
        first = self.write(TODAY, 'Selected', image=photo('blue'), image_position=3)
        second = self.write(TOMORROW, 'Scheduled')
        self.write('2026-12-17', 'Keep private')
        student = '/api/student/diary/topic'
        member = {'X-Test-Member': 'alice'}
        self.assertIsNone(self.client.get(student, headers=member).json['topic'])
        self.assertEqual(self.client.get(first['draft']['image_url'], headers=member).status_code, 404)
        result = self.operate('approve_many', days=[dict(ref(first), topic='Not reviewed'), ref(second)])
        self.assertEqual(result['pending_count'], 1)
        public = self.client.get(student, headers=member).json['topic']
        self.assertEqual(public['topic'], 'Selected')
        self.assertNotIn('version', public)
        self.assertNotIn('updated', public)
        self.assertEqual(public['image_position'], 3)
        self.assertTrue(self.client.get(public['image_url']).data)
        self.assertEqual(self.client.get(student + '?day=' + TOMORROW, headers=member).status_code, 400)
        week = self.week(TODAY)['items']
        self.assertEqual(week[1]['topic']['topic'], 'Scheduled')
        self.assertIsNone(week[2]['topic'])
        self.assertEqual(week[2]['draft']['topic'], 'Keep private')

    def test_approval_rejects_stale_or_malformed_batches_without_partial_publication(self):
        first = ref(self.write(TODAY, 'First'))
        second = ref(self.write(TOMORROW, 'Second'))
        self.write(TOMORROW, 'Revised')
        self.operate('approve_many', 409, days=[first, second])
        empty = ref(self.week(TODAY)['items'][2])
        for invalid in (None, [], [first, empty], [first, first], [first] * 8,
                        [first, {}], [dict(day=TODAY)], [dict(day=[], version='bad')]):
            self.operate('approve_many', 400, days=invalid)
        self.assertIsNone(self.week(TODAY)['items'][0]['topic'])
        self.assertEqual(self.week()['pending_count'], 2)
        self.assertEqual(self.client.post(DAILY, json=dict(second, action='discard'), headers=ADMIN).status_code, 409)

    def test_bad_legacy_entry_rolls_back_preceding_publication_and_photo(self):
        self.write(TODAY, 'Original', 'approve', image=photo('red'))
        first = self.write(TODAY, 'Replacement', image=photo('blue'))
        with self.db() as c:
            c.execute("INSERT INTO diary_topic_drafts VALUES(?, ?, '', '', '')", (TOMORROW, 'x' * 1001))
        second = self.week(TODAY)['items'][1]
        before = self.client.get(first['topic']['image_url'], headers=ADMIN).data
        self.operate('approve_many', 400, days=[ref(first), ref(second)])
        result = self.week(TODAY)['items'][0]
        self.assertEqual(result['version'], first['version'])
        self.assertEqual(self.client.get(result['topic']['image_url'], headers=ADMIN).data, before)
        self.assertNotEqual(self.client.get(result['draft']['image_url'], headers=ADMIN).data, before)

    def test_moves_swap_only_drafts_with_their_photos_and_require_both_versions(self):
        self.write(TODAY, 'Published', 'approve', image=photo('red'), image_position=4)
        a = self.write(TODAY, 'First')
        b = self.write(TOMORROW, 'Second', image=photo('blue'), image_position=2)
        original = self.client.get(a['topic']['image_url'], headers=ADMIN).data
        other = self.client.get(b['draft']['image_url'], headers=ADMIN).data
        self.assertNotEqual(original, other)
        self.operate('move', source=ref(a), target=ref(b))
        first, second, empty = self.week(TODAY)['items'][:3]
        self.assertEqual(first['topic']['topic'], 'Published')
        self.assertEqual(first['draft']['topic'], 'Second')
        self.assertEqual(self.client.get(first['draft']['image_url'], headers=ADMIN).data, other)
        self.assertEqual(second['draft']['image_position'], 4)
        self.assertEqual(self.client.get(second['draft']['image_url'], headers=ADMIN).data, original)
        self.operate('move', 409, source=ref(first), target=ref(b))
        self.operate('move', 400, source=ref(first), target=ref(first))
        self.operate('move', 400, source=ref(empty), target=ref(first))
        self.operate('move', source=ref(first), target=ref(empty))
        latest = self.week(TODAY)['items']
        self.assertIsNone(latest[0]['draft'])
        self.assertEqual(self.client.get(latest[0]['topic']['image_url'], headers=ADMIN).data, original)
        self.assertEqual(self.client.get(latest[2]['draft']['image_url'], headers=ADMIN).data, other)
        self.assertEqual(self.client.get(a['draft']['image_url'], headers=ADMIN).status_code, 404)

    def test_image_only_edits_invalidate_review_and_explicit_removal_is_preserved(self):
        first = self.write(TODAY, 'Original', image=photo('red'))
        second = self.write(TODAY, 'Original', image=photo('blue'), version=first['version'])
        self.operate('approve_many', 409, days=[ref(first)])
        self.operate('approve_many', days=[ref(second)])
        revision = self.write(TODAY, 'Revised', image='')
        self.operate('approve_many', days=[ref(revision)])
        self.assertNotIn('image_url', self.week(TODAY)['items'][0]['topic'])

    def month(self, items=None, status=200, month='2026-12'):
        response = (self.client.get(f'{WEEK}/month?month={month}', headers=ADMIN) if items is None else
                    self.client.post(WEEK + '/month', json=dict(month=month, items=items), headers=ADMIN))
        self.assertEqual(response.status_code, status, response.json)
        return {item['day']: item for item in response.json.get('items', [])}

    def test_month_saves_every_optional_field_and_keeps_what_it_was_not_sent(self):
        reflection = dict(title='A quiet day', thought='What stayed with you?')
        self.write(TODAY, 'Published', 'approve', image=photo('red'), image_position=1, reflection=reflection)
        self.write(TODAY, 'Newer draft')
        self.write(TOMORROW, 'Only a draft', image=photo('blue'))
        listed = self.month()
        self.assertEqual((listed[TODAY]['topic'], listed[TODAY]['pending']), ('Published', True))
        self.assertEqual(listed[TODAY]['reflection'], reflection)
        self.assertIn('scope=draft', listed[TOMORROW]['image_url'])
        self.assertNotIn('updated', listed[TODAY])
        original = self.client.get(listed[TODAY]['image_url'], headers=ADMIN).data
        new = '2026-12-17'
        saved = self.month([dict(day=TODAY, topic='Edited'), dict(day=TOMORROW, topic='Only a draft', hint='', image=''),
                            dict(day=new, topic='New\nIts body', hint='설명', example='A line.', image=photo('green'),
                                 image_position=0)])
        self.assertEqual((saved[TODAY]['hint'], saved[TODAY]['example'], saved[TODAY]['reflection']),
                         ('설명', 'Example.', reflection))
        self.assertEqual(self.client.get(saved[TODAY]['image_url'], headers=ADMIN).data, original)
        self.assertEqual(self.week(TODAY)['items'][0]['draft']['topic'], 'Newer draft')
        self.assertEqual((saved[TOMORROW]['status'], saved[TOMORROW]['hint']), ('published', ''))
        self.assertNotIn('image_url', saved[TOMORROW])
        self.assertEqual((saved[new]['topic'], saved[new]['image_position']), ('New\nIts body', 0))
        cleared = self.month([dict(day=TODAY, topic='Edited', hint='', example='', image='')])[TODAY]
        self.assertEqual((cleared['hint'], cleared['example']), ('', ''))
        self.assertNotIn('image_url', cleared)
        # The list never shows a reflection, so it never removes one.
        self.assertEqual(cleared['reflection'], reflection)

    def test_one_invalid_optional_field_rejects_the_whole_month(self):
        for bad in (dict(image='not a photo'), dict(image_position=-2),
                    dict(example='x' * 501), dict(hint=1)):
            self.month([dict(day=TODAY, topic='Fine'), dict(day=TOMORROW, topic='Bad', **bad)], 400)
        self.assertEqual(self.month(), {})

    def test_reflections_follow_reviewed_drafts_without_changing_published_details(self):
        old = dict(title='Old title')
        new = dict(title='Revised', quote='First line', reference='Letter', quote_ko='첫 문장',
                   reading_ko='한 통의 편지', thought='What would you say?', thought_ko='무엇을 말할까요?')
        self.write(TODAY, 'Question', 'approve', reflection=old)
        initial = self.write(TOMORROW, 'Question', reflection=old)
        changed = self.write(TOMORROW, 'Question', reflection=new)
        self.operate('approve_many', 409, days=[ref(initial)])
        today = self.week(TODAY)['items'][0]
        self.operate('move', source=ref(changed), target=ref(today))
        today, tomorrow = self.week(TODAY)['items'][:2]
        self.assertIsNone(tomorrow['draft'])
        self.assertEqual(today['draft']['reflection'], new)
        self.assertEqual(today['topic']['reflection'], old)
        self.assertEqual(self.week()['history'][0]['reflection'], old)
        self.operate('approve_many', days=[dict(ref(today), reflection=old)])
        self.assertEqual(self.week()['history'][0]['reflection'], new)
        self.write(TODAY, 'Later draft', reflection=old)
        self.write(TODAY, '', 'discard')
        with self.db() as c:
            self.assertEqual([tuple(row) for row in c.execute(
                'SELECT scope,day FROM diary_topic_reflections')], [('topic', TODAY)])
        plain = self.write(TODAY, 'Plain', 'approve', reflection=None)
        self.assertNotIn('reflection', plain['topic'])
        self.write(TODAY, 'Restored', 'approve', reflection=new)
        self.write(TODAY, '', 'delete')
        with self.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_topic_reflections').fetchone()[0], 0)

    def test_reflection_fields_are_bounded_text(self):
        saved = self.write(TODAY, 'Question', reflection=dict(title='  My title  ', quote='', thought=''))
        self.assertEqual(saved['draft']['reflection'], dict(title='My title'))
        for invalid in ([], {}, {'title': ' '}, {'title': 'x'*101}, {'title':'A', 'other': 'x'},
                        {'title':'B', 'thought': 1}, {'title':'C', 'reading_ko':'x'*701},
                        *[dict(title='D', starters=s) for s in (['A sentence'], 'text', [1], [''], ['x'*161], ['x']*4)]):
            data = dict(action='save_draft', day=TODAY, topic='Question', example='Read', reflection=invalid)
            self.assertEqual(self.client.post(DAILY, json=data, headers=ADMIN).status_code, 400)
        self.assertEqual(self.week(TODAY)['items'][0]['version'], saved['version'])

    def test_overview_before_lazy_schema_upgrade_preserves_original_question_and_photo(self):
        self.write(TODAY, 'Question', 'approve', image=photo('red'), image_position=1)
        with self.db() as c:
            c.execute('DROP TABLE diary_topic_reflections')
            self.assertEqual(journal_summary(c, 'alice', TODAY)[0], 'Question')
            prompt = journal_summary(c, 'alice', TODAY, include_prompt=True)[0]
            self.assertEqual(prompt['topic'], 'Question')
            self.assertEqual(prompt['image_position'], 1)
            self.assertEqual(prompt['image_url'], '/api/diary/topic/image?day=' + TODAY)
            self.assertNotIn('reflection', prompt)

    def test_generation_rechecks_all_days_before_replacing_a_draft(self):
        self.write(TODAY, 'Original', image=photo('red'), reflection=dict(title='Draft'))
        versions = [ref(item) for item in self.week(TODAY)['items']]
        request_data = dict(day=TODAY, action='generate', days=versions)
        generated = [('Generated ' + str(i), 'Hint', 'Example') for i in range(7)]

        def concurrent_edit(*args):
            self.write(TOMORROW, 'Newer version')
            return generated

        with patch.dict(os.environ, {'OPENAI_API_KEY': 'offline'}), \
                patch('studio_diary_topics.recommend_topics', side_effect=concurrent_edit) as recommend:
            self.assertEqual(self.client.post(DAILY, json=request_data, headers=ADMIN).status_code, 409)
            self.assertEqual(self.client.post(DAILY, json=request_data, headers=ADMIN).status_code, 409)
            self.assertEqual(recommend.call_count, 1)
            week = self.week(TODAY)['items']
            self.assertEqual(week[1]['draft']['topic'], 'Newer version')
            self.assertIn('image_url', week[0]['draft'])
            self.assertEqual(week[0]['draft']['reflection']['title'], 'Draft')
            recommend.side_effect = None
            recommend.return_value = generated
            request_data['days'] = [ref(item) for item in week]
            self.assertEqual(self.client.post(DAILY, json=request_data, headers=ADMIN).status_code, 200)
            self.assertNotIn('image_url', self.week(TODAY)['items'][0]['draft'])
            self.assertNotIn('reflection', self.week(TODAY)['items'][0]['draft'])
            self.assertEqual(self.week()['pending_count'], 7)
