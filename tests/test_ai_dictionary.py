"""Dictionary lookups with a mocked provider, and one-tap saving of a sense."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from unittest.mock import patch

from flask import Flask, request
import studio_ai_dictionary as dictionary
from studio_items import studio_read, studio_save
from studio_notebook import update_notebook


def sense(expression='bank', meaning='은행', fits=False, **fields):
    return dict(dict(expression=expression, pronunciation='/bæŋk/', part_of_speech='명사', meaning=meaning,
                     example='I went to the bank.', example_translation='은행에 갔다.', fits_context=fits), **fields)


def provider(senses, **entry):
    text = json.dumps(dict(dict(kind='word', context_meaning='강둑', context_note='강 옆이에요.', senses=senses), **entry))
    return BytesIO(json.dumps(dict(status='completed', output=[
        dict(type='message', content=[dict(type='output_text', text=text)])])).encode())


class LiveProvider(BytesIO):
    """An event stream that sends the entry in small pieces."""
    def __init__(self, senses, cut=False):
        final = json.loads(provider(senses).getvalue())
        text = final['output'][0]['content'][0]['text']
        events = [dict(type='response.output_text.delta', delta=text[i:i+40]) for i in range(0, len(text), 40)]
        if not cut:
            events.append(dict(type='response.completed', response=final))
        super().__init__(b''.join(b'data: ' + json.dumps(event).encode() + b'\n' for event in events))


class DictionaryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        @contextmanager
        def db():
            c = sqlite3.connect(folder.name + '/test.sqlite', isolation_level=None)
            c.row_factory = sqlite3.Row
            try:
                yield c
            finally:
                c.close()
        self.db = db
        with db() as c:
            c.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY,kind TEXT,owner TEXT,payload TEXT,created REAL)')
            for table, ident in (('students', "'alice'),('bob'"), ('teacher_identity', '1')):
                c.execute(f"CREATE TABLE {table}(id PRIMARY KEY,dictionary_mode TEXT NOT NULL DEFAULT 'ko')")
                c.execute(f'INSERT INTO {table}(id) VALUES({ident})')
            studio_save(c, 'vocab', 'alice', dict(expression='Bank', meaning='은행', folder='여행'))
            studio_save(c, 'vocab', 'bob', dict(expression='bank', meaning='강둑', folder='비밀'))
        app = Flask(__name__)
        for name, value in (('db', db), ('auth', lambda: request.headers.get('X-Teacher') == '1'),
                            ('in_review_scope', lambda: False), ('now', lambda: datetime(2026, 12, 25, 9)),
                            ('learning_member_id', lambda c=None: request.headers.get('X-Member'))):
            replaced = patch.object(dictionary.context, name, value)
            replaced.start()
            self.addCleanup(replaced.stop)
        dictionary.register_routes(app)
        self.client = app.test_client()
        env = patch.dict(os.environ, dict(DICTIONARY_AI_APPROVED='1', OPENAI_API_KEY='mock'))
        env.start()
        self.addCleanup(env.stop)

    def ask(self, member='alice', headers=None, **fields):
        data = dict(dict(text='bank', sentence='We sat on the bank.', paragraph='The river was calm.', consent=True), **fields)
        return self.client.post('/api/learning/dictionary', json=data, headers=headers or {'X-Member': member})

    def test_context_sense_comes_first_and_only_own_words_are_marked(self):
        with patch.object(dictionary, 'urlopen', return_value=provider([sense(), sense(meaning='강둑, 둑', fits=True)])) as call:
            response = self.ask()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['meaning'] for row in response.json['senses']], ['강둑, 둑', '은행'])
        self.assertEqual(response.json['context_meaning'], '강둑')
        self.assertEqual(response.json['saved'], [dict(expression='Bank', meaning='은행')])
        sent = json.loads(call.call_args.args[0].data)
        self.assertFalse(sent['store'])
        self.assertEqual(json.loads(sent['input'])['direction'], 'en-ko')
        self.assertNotIn('alice', json.dumps(sent))

    def test_streamed_lookup_shows_finished_parts_then_the_same_entry(self):
        senses = [sense(meaning='강둑, "둑"', fits=True), sense(), sense('riverbank', '강가')]
        with patch.object(dictionary, 'urlopen', return_value=LiveProvider(senses)) as call, \
                patch('studio_correction_stream.SEND_SECONDS', 0):
            lines = [json.loads(line) for line in self.ask(stream=True).get_data(as_text=True).splitlines()]
        self.assertTrue(json.loads(call.call_args.args[0].data)['stream'])
        with patch.object(dictionary, 'urlopen', return_value=provider(senses)):
            whole = self.ask().json
        parts, last = [line['entry'] for line in lines[:-1]], lines[-1]
        self.assertEqual(last, dict(status=200, result=whole))
        self.assertEqual((parts[0]['context_meaning'], parts[0]['senses']), ('강둑', []))
        self.assertEqual(sorted({len(part['senses']) for part in parts}), [0, 1, 2, 3])
        for part in parts:
            self.assertEqual(part['senses'], whole['senses'][:len(part['senses'])])

    def test_interrupted_stream_ends_with_an_error(self):
        with patch.object(dictionary, 'urlopen', return_value=LiveProvider([sense(fits=True)], cut=True)), \
                patch('studio_correction_stream.SEND_SECONDS', 0):
            lines = [json.loads(line) for line in self.ask(stream=True).get_data(as_text=True).splitlines()]
        self.assertEqual(lines[-1]['status'], 502)
        self.assertIn('error', lines[-1]['result'])

    def test_korean_words_and_lookups_without_context(self):
        with patch.object(dictionary, 'urlopen', return_value=provider([sense('riverbank', '강둑', fits=True)])) as call:
            entry = self.ask(text='강둑', sentence='', paragraph='').json
        self.assertEqual(json.loads(json.loads(call.call_args.args[0].data)['input'])['direction'], 'ko-en')
        self.assertEqual((entry['direction'], entry['context_meaning'], entry['senses'][0]['fits_context']), ('ko-en', '', False))

    def test_english_definitions_use_their_own_instructions(self):
        english = sense(meaning='the land beside a river', part_of_speech='noun', example_translation='', fits=True)
        with patch.object(dictionary, 'urlopen', side_effect=lambda *a, **k: provider([english])) as call:
            entry = self.ask(mode='en').json
            self.ask(mode='en', text='강둑')
            self.ask()
            self.assertEqual(self.ask(mode='fr').status_code, 400)
            self.assertEqual(self.ask(mode=['en']).status_code, 400)
        self.assertEqual((entry['mode'], entry['senses'][0]['meaning']), ('en', 'the land beside a river'))
        sent = [json.loads(row.args[0].data) for row in call.call_args_list]
        self.assertEqual([row['instructions'] for row in sent],
                         [dictionary.ENGLISH_INSTRUCTIONS] * 2 + [dictionary.INSTRUCTIONS])
        self.assertEqual([json.loads(row['input'])['direction'] for row in sent], ['en-en', 'ko-en', 'en-ko'])

    def test_each_account_keeps_its_own_dictionary_choice(self):
        url, alice, bob, teacher = '/api/learning/dictionary', {'X-Member': 'alice'}, {'X-Member': 'bob'}, {'X-Teacher': '1'}

        def choose(mode, headers):
            return self.client.post(url + '/mode', json=dict(mode=mode), headers=headers).status_code

        def modes():
            return [self.client.get(url, headers=who).json['mode'] for who in (alice, bob, teacher)]
        self.assertEqual(modes(), ['ko'] * 3)
        self.assertEqual(choose('en', alice), 200)
        self.assertEqual(modes(), ['en', 'ko', 'ko'])
        self.assertEqual((choose('en', teacher), choose('ko', alice)), (200, 200))
        self.assertEqual(modes(), ['ko', 'ko', 'en'])
        self.assertEqual((choose('fr', bob), choose(None, bob), choose('en', {})), (400, 400, 403))
        self.assertEqual(modes(), ['ko', 'ko', 'en'])

    def test_access_consent_and_approval_come_before_any_paid_request(self):
        with patch.object(dictionary, 'urlopen') as call:
            self.assertEqual(self.client.get('/api/learning/dictionary').status_code, 403)
            self.assertEqual(self.ask(consent=False).status_code, 403)
            for invalid in (dict(text=''), dict(text='x' * 201), dict(text='123'), dict(text=None), dict(paragraph='x' * 1501)):
                self.assertEqual(self.ask(**invalid).status_code, 400, invalid)
            with patch.dict(os.environ, DICTIONARY_AI_APPROVED='0'):
                state = self.client.get('/api/learning/dictionary', headers={'X-Member': 'alice'}).json
                self.assertEqual(state, dict(enabled=False, mode='ko', folders=['여행']))
                self.assertEqual(self.ask().status_code, 503)
            call.assert_not_called()

    def test_daily_limits_and_teacher_lookup(self):
        with patch.object(dictionary, 'PERSONAL_DAILY_LIMIT', 1), \
                patch.object(dictionary, 'urlopen', side_effect=lambda *a, **k: provider([sense()])):
            self.assertEqual(self.ask().status_code, 200)
            self.assertEqual(self.ask().status_code, 429)
            self.assertEqual(self.ask('bob').status_code, 200)
            teacher = self.ask(headers={'X-Teacher': '1'})
        self.assertEqual(teacher.status_code, 200)
        self.assertNotIn('saved', teacher.json)

    def test_shared_monthly_spending_limit_stops_lookups(self):
        with patch.object(dictionary, 'openai_allowed', return_value=False), patch.object(dictionary, 'urlopen') as call:
            response = self.ask()
        self.assertEqual((response.status_code, response.json['error']), (429, dictionary.OPENAI_LIMIT_MESSAGE))
        call.assert_not_called()

    def test_provider_failures_can_be_retried(self):
        with patch.object(dictionary, 'urlopen', side_effect=[OSError(), BytesIO(b'{}'), provider([]), provider([sense()])]):
            self.assertEqual([self.ask().status_code for _ in range(4)], [502, 502, 502, 200])

    def save(self, owner='alice', **fields):
        data = dict(sense(), from_dictionary=True, account=owner)
        data.update(fields)
        with self.db() as c:
            return update_notebook(c, owner, 'vocab_add', data, restricted=False, review_scope=False)

    def test_saving_keeps_details_and_detects_the_same_sense(self):
        self.assertTrue(self.save())
        self.assertTrue(self.save(meaning='금융 기관, 은행'))
        self.assertFalse(self.save(meaning='강둑', folder='  새   폴더 ', context_meaning='강가', source_sentence='We sat on the bank.'))
        self.assertTrue(self.save(expression='BANK', meaning='둑, 강둑'))
        with self.db() as c:
            row = next(r for r in studio_read(c, 'vocab', 'alice') if r['meaning'] == '강둑')
        self.assertEqual((row['folder'], row['pronunciation'], row['part_of_speech'], row['context_meaning'], row['source_sentence']),
                         ('새 폴더', '/bæŋk/', '명사', '강가', 'We sat on the bank.'))
        self.assertNotIn('fits_context', row)
        # Meanings typed by the learner keep their exact comparison.
        self.assertFalse(self.save(from_dictionary=False, meaning='은행, 저장소'))

    def test_journal_words_keep_their_sentence(self):
        self.assertFalse(self.save(expression='calm', source_kind='journal', source_sentence='I felt calm today.'))
        with self.db() as c:
            row = next(r for r in studio_read(c, 'vocab', 'alice') if r['expression'] == 'calm')
        self.assertEqual((row['source_kind'], row['source_sentence']), ('journal', 'I felt calm today.'))
        self.assertEqual(row['example'], 'I went to the bank.')

    def test_moving_an_expression_between_folders(self):
        with self.db() as c:
            ident = studio_read(c, 'vocab', 'alice')[0]['id']
            for data, expected in ((dict(folder='시험'), '시험'), ({}, '시험'), (dict(folder=''), '')):
                update_notebook(c, 'alice', 'vocab_update', dict(id=ident, meaning='은행', **data), restricted=False, review_scope=False)
                self.assertEqual(studio_read(c, 'vocab', 'alice')[0]['folder'], expected)


if __name__ == '__main__':
    unittest.main()
