"""Exam report storage, grounding, access and notices with synthetic members only."""
import base64
import io
import json
import sqlite3
import unittest
import wave
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask, jsonify, request, session

import studio_instructors as accounts
import studio_speaking_comments as comments
from studio_pronunciation import assessment_feedback
from studio_pronunciation_routes import reserve_exam, reserve_practice
from studio_speaking_estimate import estimate_payload, full_mock, parse_estimate
from studio_speaking_results import TASKS, register_results


def wav():
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as audio:
        audio.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
        audio.writeframes(bytes(3200))
    return base64.b64encode(stream.getvalue()).decode()


OPIC = [TASKS['opic'][0], *(TASKS['opic'][1:4] * 3), *TASKS['opic'][4:]]
TOSS = [task for task, n in zip(TASKS['toss'], (2, 2, 3, 3, 1)) for _ in range(n)]
SPOKEN = 'Last week I go there with my friend.'


def exam(attempt, kind='opic', **extra):
    order = OPIC if kind == 'opic' else TOSS
    ids = [f'opic:topic:home:{i}#0' if kind == 'opic' else f'toss:opinion:{i}#0' for i in range(len(order))]
    tasks = [dict(id=key, task=task, issues=[], recorded=True) for key, task in zip(ids, order)]
    answers = [dict(id=key, question='Tell me more.', transcript=SPOKEN, mime='audio/wav', audio=wav()) for key in ids]
    return dict(dict(action='save', archive=True, account='a', attempt=attempt, exam=kind, mode='exam',
                     goal='IH' if kind == 'opic' else '150', band='IM2–IM3' if kind == 'opic' else '120–160',
                     tasks=tasks, answers=answers, seconds=300, words=90, distinct=40, fillers=0, wpm=90,
                     pauses=0, samples=len(order), audioSamples=len(order)), **extra)


REPORT = dict(reason='', strength=dict(question=2, quote='with my friend', note='누구와 갔는지 말했어요.'),
              fix=dict(question=4, before='I go there', after='I went there', title='지난 일은 과거형으로', note='동사를 과거형으로 바꿔 보세요.'),
              sound=dict(question=9, start=21.4, sound='θ', guide='혀끝을 이 사이에 두세요.', words=['think', 'three']))


class ExamReport(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.secret_key = 'test-fixture-only'
        self.db = db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""CREATE TABLE students(id TEXT PRIMARY KEY,name TEXT);
            INSERT INTO students VALUES('a','A'),('b','B');""")
        accounts.install(db)
        for login in ('lead', 'other'):
            db.execute("INSERT INTO instructors(login,credential,ticket) VALUES(?,'x','ticket')", (login,))
            db.execute('INSERT INTO instructor_roster VALUES(?,?)', (login, 'a'))
        accounts.designate(db, 'lead', True)
        context = SimpleNamespace(
            db=lambda: nullcontext(db), auth=lambda: session.get('teacher') is True,
            error=lambda message, status=400: (jsonify(error=message), status),
            review_request=lambda: False, body=lambda: request.json, now=lambda: SimpleNamespace(timestamp=lambda: 1234),
            student=lambda c: dict(id=session['student_id'], guest_trial=False) if 'student_id' in session else None)
        self.notices = []
        patcher = patch.object(comments.write, '__defaults__', (lambda *args: self.notices.append(args[1:]),))
        patcher.start()
        self.addCleanup(patcher.stop)
        register_results(app, context, jsonify)
        self.app = app
        self.student = self.client(student_id='a')
        self.lead = self.client(instructor='lead', instructor_ticket='ticket', instructor_until=9e9)
        self.other = self.client(instructor='other', instructor_ticket='ticket', instructor_until=9e9)
        self.admin = self.client(teacher=True)

    def client(self, **identity):
        client = self.app.test_client()
        with client.session_transaction() as current:
            current.update(identity)
        return client

    def save(self, payload, status=200):
        response = self.student.post('/api/studio/speaking-results', json=payload)
        self.assertEqual(response.status_code, status, response.text)
        return response.json

    def detail(self, client, attempt, status=200):
        response = client.get('/api/studio/speaking-answers?owner=a&attempt=' + attempt)
        self.assertEqual(response.status_code, status)
        return response.json

    def comment(self, client, attempt='opic-exam-1', status=200, **data):
        response = client.post('/api/studio/speaking-comment', json=dict(dict(owner='a', attempt=attempt, action='save', text='잘했어요.'), **data))
        self.assertEqual(response.status_code, status, response.text)
        return response.json

    def test_both_exams_save_a_private_report_and_public_numbers(self):
        for kind in ('opic', 'toss'):
            attempt = kind + '-exam-1'
            delivery = dict(checked=2, accuracy=84)
            report = dict(REPORT, fix=dict(REPORT['fix'], question=5), strength=dict(REPORT['strength'], question=5))
            rows = self.save(exam(attempt, kind, delivery=delivery, report=report))['rows']
            self.assertEqual(rows[0]['delivery'], delivery)  # No invented fluency.
            self.assertEqual(self.detail(self.student, attempt)['report'], report)
        summary = self.admin.get('/api/studio/speaking-results?owner=a').text
        for private in ('I go there', 'with my friend', '과거형'):
            self.assertNotIn(private, summary)
        self.detail(self.admin, 'opic-exam-1', 403)
        self.detail(self.other, 'opic-exam-1', 403)
        self.detail(self.client(student_id='b'), 'opic-exam-1', 403)
        self.assertEqual(self.detail(self.lead, 'opic-exam-1')['report']['fix']['after'], 'I went there')

    def test_unsupported_reports_and_deliveries_are_rejected_before_saving(self):
        bad = [dict(report=dict(REPORT, fix=dict(REPORT['fix'], before='He never said this'))),
               dict(report=dict(REPORT, strength=dict(REPORT['strength'], quote='invented words'))),
               dict(report=dict(REPORT, strength=dict(REPORT['strength'], note='“invented words” 표현이 좋아요.'))),
               dict(report=dict(REPORT, fix=dict(REPORT['fix'], question=99))),
               dict(report=dict(REPORT, reason='insufficient')),  # A range and a reason for none.
               dict(report=dict(REPORT, sound=dict(REPORT['sound'], start=-1))),
               dict(delivery=dict(checked=0, accuracy=0)), dict(delivery=dict(checked=16, accuracy=80)),
               dict(delivery=dict(checked=1, accuracy=None))]
        for extra in bad:
            with self.subTest(extra=extra):
                self.save(exam('opic-exam-1', **extra), 400)
        self.assertEqual(self.student.get('/api/studio/speaking-results').json['rows'], [])
        saved = self.save(exam('opic-exam-1', band='', report=dict(reason='insufficient')))
        self.assertEqual(saved['rows'][0]['band'], '')
        self.assertEqual(self.detail(self.student, 'opic-exam-1')['report'], dict(reason='insufficient'))

    def test_old_exams_open_without_a_report(self):
        self.save(exam('opic-exam-1'))
        for name in ('speaking_reports', 'speaking_comments'):
            self.db.execute('DROP TABLE ' + name)
        detail = self.detail(self.student, 'opic-exam-1')
        self.assertEqual((detail['report'], detail['comment'], len(detail['answers'])), (None, '', 15))

    def test_finished_report_keeps_the_uploaded_recordings(self):
        self.save(exam('opic-exam-1', band=''))
        later = exam('opic-exam-1', report=REPORT, keep=True)
        for row in later['answers']:
            row.pop('audio')
        self.save(later)
        play = '/api/studio/speaking-answers?owner=a&attempt=opic-exam-1&audio=3'
        self.assertEqual(self.student.get(play).data[:4], b'RIFF')
        self.assertEqual(self.detail(self.student, 'opic-exam-1')['report'], REPORT)
        # Never create an exam whose recordings are gone.
        self.save(dict(later, attempt='opic-exam-2'), 400)
        self.assertEqual(len(self.student.get('/api/studio/speaking-results').json['rows']), 1)

    def test_only_the_assigned_lead_comments_and_the_student_hears_once(self):
        self.save(exam('opic-exam-1'))
        for client in (self.student, self.admin, self.other, self.client()):
            self.comment(client, status=403)
        self.comment(self.lead, owner='b', status=403)
        self.comment(self.lead, attempt='missing-exam', status=404)
        for text in ('', '   ', 'x' * 1001, None):
            self.comment(self.lead, text=text, status=400)
        self.assertEqual(self.detail(self.student, 'opic-exam-1')['comment'], '')
        self.assertEqual(self.comment(self.lead, text='  첫 코멘트  ')['comment'], '첫 코멘트')
        self.comment(self.lead, text='고친 코멘트')
        self.assertEqual(self.notices, [('exam_comment_notice', 'opic-exam-1', 'a')])
        self.save(exam('opic-exam-1', report=REPORT))
        self.assertEqual(self.detail(self.student, 'opic-exam-1')['comment'], '고친 코멘트')
        self.db.execute('DELETE FROM instructor_roster WHERE login=?', ('lead',))
        self.comment(self.lead, status=403)
        self.db.execute('INSERT INTO instructor_roster VALUES(?,?)', ('lead', 'a'))
        self.comment(self.lead, action='delete')
        self.assertEqual(self.detail(self.student, 'opic-exam-1')['comment'], '')

    def test_deleting_an_exam_or_account_removes_everything(self):
        tables = ('speaking_results', 'speaking_answers', 'speaking_reports', 'speaking_comments')
        def counts():
            return [self.db.execute('SELECT count(*) FROM ' + name).fetchone()[0] for name in tables]
        for remove in (lambda: self.save(dict(action='delete', account='a', attempt='opic-exam-1')),
                       lambda: self.db.execute("DELETE FROM students WHERE id='a'")):
            self.save(exam('opic-exam-1', report=REPORT))
            self.comment(self.lead)
            self.assertEqual(counts(), [1, 15, 1, 1])
            remove()
            self.assertEqual(counts(), [0, 0, 0, 0])

    def test_practice_cannot_carry_a_report_or_comment(self):
        payload = exam('practice-1', mode='practice', band='')
        self.save(dict(payload, report=REPORT), 400)
        self.save(dict(payload, delivery=dict(checked=1, accuracy=80)), 400)
        self.save(payload)
        self.comment(self.lead, attempt='practice-1', status=404)


class ExamEvidence(unittest.TestCase):
    def fields(self):
        return full_mock(dict(exam='toss', items=[dict(task=task, question='Prompt', context='', transcript=SPOKEN)
                                                  for task in TOSS]))

    def parse(self, **data):
        text = json.dumps(dict(dict(band='120–160', strength=None, fix=None), **data))
        return parse_estimate(dict(output=[dict(content=[dict(type='output_text', text=text)])]), self.fields())

    def test_one_request_returns_the_range_strength_and_fix(self):
        payload = estimate_payload(self.fields(), 'test')
        schema = payload['text']['format']['schema']
        self.assertEqual(schema['required'], ['band', 'strength', 'fix'])
        self.assertFalse(payload['store'])
        self.assertEqual([row['question_number'] for row in json.loads(payload['input'])['items']], list(range(1, 12)))
        fix, strength = dict(REPORT['fix'], question=5), dict(REPORT['strength'], question=11)
        self.assertEqual(self.parse(fix=fix, strength=strength), dict(band='120–160', fix=fix, strength=strength))

    def test_ungrounded_items_are_dropped_without_losing_the_range(self):
        good = dict(REPORT['fix'], question=5)
        for change in (dict(before='never said'), dict(question=1), dict(question=0), dict(question='5'),
                       dict(after=good['before']), dict(title=''), dict(note='“never said” 대신 써 보세요.')):
            with self.subTest(change=change):
                self.assertEqual(self.parse(fix=dict(good, **change)), dict(band='120–160', strength=None, fix=None))
        self.assertEqual(self.parse(band='insufficient')['band'], 'insufficient')

    def test_exam_checks_are_separate_from_practice(self):
        from datetime import date
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        intro, normal = date(2026, 12, 22), date(2027, 3, 1)
        for day in (intro, normal):
            self.assertEqual([bool(reserve_exam(db, 'a', day, 'exam-one')) for _ in range(121)], [False] * 120 + [True])
            self.assertTrue(reserve_exam(db, 'a', day, 'exam-two'))
            self.assertIsNone(reserve_exam(db, 'b', day, 'exam-two'))
        self.assertEqual([bool(reserve_practice(db, 'a', normal)) for _ in range(6)], [False] * 5 + [True])

    def test_transcription_request_and_empty_answer(self):
        import io
        import os
        import wave
        import studio_speaking_routes as speaking
        clip = io.BytesIO()
        with wave.open(clip, 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
            out.writeframes(b'\x00\x40' * 8000)
        with patch.object(speaking, 'provider_request', return_value=dict(text=' Hello. ')) as call, \
                patch.dict(os.environ, OPENAI_TRANSCRIBE_MODEL=''):
            self.assertEqual(speaking.transcribe(clip.getvalue()), dict(transcript='Hello.'))
            sent = call.call_args.args[1]
            self.assertIn(b'name="languages[]"\r\n\r\nen\r\n', sent)
            self.assertIn(b'name="languages[]"\r\n\r\nko\r\n', sent)
            self.assertIn(clip.getvalue(), sent)
            call.return_value = dict(text='')
            with self.assertRaisesRegex(speaking.NoSpeech, '0.5s, peak 0.500'):
                speaking.transcribe(clip.getvalue())

    def test_read_passages_need_no_transcript(self):
        tasks = [task for task, n in zip(TASKS['toss'], (2, 2, 3, 3, 1)) for _ in range(n)]
        rows = [dict(task=task, question='Prompt', context='', transcript='' if task == 'Read aloud' else SPOKEN)
                for task in tasks]
        self.assertEqual(full_mock(dict(exam='toss', items=rows))['items'][0]['transcript'], '')
        rows[2]['transcript'] = ''
        with self.assertRaises(ValueError):
            full_mock(dict(exam='toss', items=rows))

    def test_guests_share_a_daily_pronunciation_pool(self):
        from datetime import date
        import studio_mock_limits as limits
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        with patch.object(limits, 'DAILY_PRONUNCIATION_CHECKS', 2):
            results = [bool(reserve_exam(db, owner, date(2026, 12, 26), 'exam-one'))
                       for owner in ('mockguest_a', 'mockguest_b', 'mockguest_c', 'member')]
        self.assertEqual(results, [False, False, True, False])

    def test_every_phrase_after_a_pause_is_scored(self):
        # A stand-in for the Speech SDK: two phrases, silence, then the end of the recording.
        import io
        import wave
        from types import ModuleType, SimpleNamespace as NS
        import studio_pronunciation_routes as routes
        from studio_web import app
        def phrase(accuracy, fluency, ticks, words):
            return json.dumps(dict(Duration=ticks, NBest=[dict(AccuracyScore=accuracy, FluencyScore=fluency, Words=[
                dict(Word=word, Offset=at, AccuracyScore=60, Phonemes=[dict(Phoneme='θ', AccuracyScore=40)]) for word, at in words])]))
        phrases = [phrase(90, 80, 10_000_000, [('think', 0)]),
                   phrase(60, 50, 20_000_000, [('three', 150_000_000), ('thing', 160_000_000)])]
        outcome = dict(reason='end')
        class Signal:
            def connect(self, handler): self.fire = handler
        class Recognizer:
            def __init__(self, **_): self.recognized, self.canceled, self.session_stopped = Signal(), Signal(), Signal()
            def start_continuous_recognition_async(self):
                def run():
                    for text in phrases:
                        self.recognized.fire(NS(result=NS(reason='speech', properties=NS(get_property=lambda _, text=text: text))))
                    self.recognized.fire(NS(result=NS(reason='silence')))
                    self.canceled.fire(NS(cancellation_details=NS(reason=outcome['reason'])))
                return NS(get=run)
            def stop_continuous_recognition_async(self): return NS(get=lambda: None)
        sdk = ModuleType('azure.cognitiveservices.speech')
        vars(sdk).update(
            SpeechConfig=lambda **_: NS(set_property=lambda *_: None), SpeechRecognizer=Recognizer,
            PropertyId=NS(SpeechServiceConnection_InitialSilenceTimeoutMs=1, SpeechServiceResponse_JsonResult=2),
            ResultReason=NS(RecognizedSpeech='speech'), CancellationReason=NS(Error='error'),
            audio=NS(PushAudioInputStream=lambda **_: NS(write=lambda _: None, close=lambda: None),
                     AudioStreamFormat=lambda **_: None, AudioConfig=lambda **_: None),
            PronunciationAssessmentConfig=lambda **_: NS(apply_to=lambda _: None),
            PronunciationAssessmentGradingSystem=NS(HundredMark=1), PronunciationAssessmentGranularity=NS(Phoneme=1))
        services = ModuleType('azure.cognitiveservices')
        services.speech = sdk
        wav = io.BytesIO()
        with wave.open(wav, 'wb') as out:
            out.setnchannels(1); out.setsampwidth(2); out.setframerate(16000); out.writeframes(b'\0' * 32000)
        modules = {'azure': ModuleType('azure'), 'azure.cognitiveservices': services, 'azure.cognitiveservices.speech': sdk}
        with patch.dict('sys.modules', modules), app.app_context():
            data = routes.request_unscripted_assessment(wav.getvalue()).json
            self.assertEqual((data['metrics']['accuracy'], data['metrics']['fluency']), (70, 60))
            self.assertEqual([(s['word'], s['start']) for s in data['sounds']], [('think', 0), ('three', 15), ('thing', 16)])
            # A dropped connection is never reported as a finished check.
            outcome['reason'] = 'error'
            self.assertEqual(routes.request_unscripted_assessment(wav.getvalue())[1], 502)

    def test_sounds_keep_the_start_of_their_word(self):
        best = dict(AccuracyScore=70, FluencyScore=70, Words=[
            dict(Word='three', Offset=214_000_000, AccuracyScore=60, Phonemes=[dict(Phoneme='θ', AccuracyScore=40)]),
            dict(Word='very', AccuracyScore=60, Phonemes=[dict(Phoneme='v', AccuracyScore=50), dict(Phoneme='?', AccuracyScore=1)])])
        sounds = assessment_feedback(best, unscripted=True)['sounds']
        self.assertEqual([(s['word'], s['sound'], s['start']) for s in sounds], [('three', 'θ', 21.4), ('very', 'v', None)])
        self.assertIn('혀끝', sounds[0]['guide'])


if __name__ == '__main__':
    unittest.main()
