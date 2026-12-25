import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import wave
from io import BytesIO
from urllib.request import Request, urlopen

from flask import jsonify, request

import studio_mock_limits as mock_guests
import studio_paid_services as paid
import studio_request_context as context
import studio_settings as settings
import studio_speech_service as speech_service
from studio_ai_budget import learning_intro_active
from studio_items import studio_text
from studio_pronunciation import assessment_feedback, score
from studio_question_rules import attempt_id
from studio_request_context import body, error, review_request
from studio_request_timing import ai_call
from studio_web import app


# A full mock exam has its own allowance, apart from the five daily practice checks.
# Every answer is checked in clips of up to 30 seconds, and an OPIc lasts up to 40 minutes.
EXAM_CHECKS = 120
EXAMS_PER_DAY = 1
# The web server has four workers. Leave the others free for the rest of the studio.
EXAM_SLOTS = threading.BoundedSemaphore(2)


def pronunciation_recording(x=None):
    try:
        if x is None: x=body()
        if x.get('consent') is not True: return None, error('음성 전송에 동의해 주세요.',403)
        mode=x.get('mode','scripted')
        if mode not in ('scripted','speaking','speaking-read-aloud'): return None, error('발음 평가 유형을 확인해 주세요.')
        reference=None if mode=='speaking' else studio_text(x,'reference',500)
        if reference is not None and (not re.search(r'[A-Za-z]',reference) or re.search(r'[가-힣]',reference)): return None, error('영어 문장만 평가할 수 있습니다.')
        encoded=x.get('audio','')
        if not isinstance(encoded,str) or len(encoded)>1300000: return None, error('30초 이하 녹음만 평가할 수 있습니다.')
        audio=base64.b64decode(encoded,validate=True)
        with wave.open(BytesIO(audio),'rb') as w:
            if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000) or not 1600<=w.getnframes()<=480000 or len(w.readframes(w.getnframes()))!=w.getnframes()*2: return None, error('녹음 형식을 확인해 주세요.')
        return (reference, audio), None
    except (ValueError,TypeError,wave.Error,EOFError): return None, error('녹음을 다시 시도해 주세요.')


def guests_used_up(c, owner, stamp):
    """Practice and exam checks of all guests share one daily pool."""
    if not mock_guests.is_guest(owner):
        return False
    tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE name IN ('speech_daily','speaking_exam_checks')")}
    total = sum(c.execute(f'SELECT COALESCE(SUM(uses),0) FROM {table} WHERE day=? AND substr(owner,1,?)=?',
                          (stamp, len(mock_guests.PREFIX), mock_guests.PREFIX)).fetchone()[0] for table in tables)
    return total >= mock_guests.DAILY_PRONUNCIATION_CHECKS


def reserve_practice(c, owner, day):
    """Count one practice check inside the caller's transaction, or explain the limit."""
    stamp = day.isoformat()
    c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
    if guests_used_up(c, owner, stamp):
        return '오늘의 비회원 발음 확인을 모두 사용했습니다.'
    if not learning_intro_active(day):
        row = c.execute('SELECT uses FROM speech_daily WHERE owner=? AND day=?', (owner,stamp)).fetchone()
        if row and row['uses'] >= 5:
            return '오늘의 발음 평가 5회를 모두 사용했습니다.'
    c.execute('INSERT INTO speech_daily VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET uses=uses+1', (owner,stamp))
    return None


def reserve_exam(c, owner, day, exam):
    """Count one exam check. The introductory waiver covers practice only."""
    stamp = day.isoformat()
    c.execute('''CREATE TABLE IF NOT EXISTS speaking_exam_checks(owner TEXT NOT NULL, day TEXT NOT NULL,
                 exam TEXT NOT NULL, uses INTEGER NOT NULL, PRIMARY KEY(owner,day,exam))''')
    c.execute('DELETE FROM speaking_exam_checks WHERE day<?', (stamp,))
    if guests_used_up(c, owner, stamp):
        return '오늘의 비회원 발음 확인을 모두 사용했습니다.'
    used = dict(tuple(row) for row in c.execute(
        'SELECT exam,uses FROM speaking_exam_checks WHERE owner=? AND day=?', (owner, stamp)))
    if used.get(exam, 0) >= EXAM_CHECKS or (exam not in used and len(used) >= EXAMS_PER_DAY):
        return '오늘의 모의고사 발음 확인을 모두 사용했습니다.'
    c.execute('''INSERT INTO speaking_exam_checks VALUES(?,?,?,1)
                 ON CONFLICT(owner,day,exam) DO UPDATE SET uses=uses+1''', (owner, stamp, exam))
    return None


def reserve_assessment(c, owner, reference, audio, exam=None):
    # Claim only an exact in-flight match. Never persist the recording, text,
    # or a reusable public hash. An interrupted worker leaves a bounded lease.
    secret = (settings.SESSION_KEY or app.secret_key).encode()
    key = hmac.new(secret, json.dumps([owner, reference]).encode(), hashlib.sha256)
    key.update(audio)
    digest, token = key.hexdigest(), secrets.token_hex(16)
    c.execute('BEGIN IMMEDIATE')
    c.execute('''CREATE TABLE IF NOT EXISTS assessment_requests (
                 digest TEXT PRIMARY KEY, token TEXT NOT NULL, started REAL NOT NULL)''')
    c.execute('DELETE FROM assessment_requests WHERE started<?', (time.time()-120,))
    claim = c.execute('INSERT OR IGNORE INTO assessment_requests VALUES(?,?,?)', (digest, token, time.time()))
    if not claim.rowcount:
        c.rollback()
        return None, error('이미 발음 평가 중입니다. 잠시 기다려 주세요.', 409)
    day = context.now().date()
    # Validated 16 kHz, 16-bit mono WAV with a 44-byte header, charged before it is sent.
    cost = round((len(audio) - 44) / 32000 * paid.PRONUNCIATION_SECOND)
    if not paid.allowed(c, 'azure_pronunciation', day.isoformat(), cost):
        c.rollback()
        return None, error(paid.LIMIT_MESSAGE, 429)
    limit = reserve_exam(c, owner, day, exam) if exam else reserve_practice(c, owner, day)
    if limit:
        c.rollback()
        return None, error(limit, 429)
    paid.charge(c, 'azure_pronunciation', day.isoformat(), cost)
    c.commit()
    return (digest, token), None


def request_assessment(reference, audio, *, partial=False):
    params={'ReferenceText':reference,'GradingSystem':'HundredMark','Granularity':'Phoneme','PhonemeAlphabet':'IPA','Dimension':'Comprehensive','EnableMiscue':not partial,'EnableProsodyAssessment':False}
    req=Request('https://'+speech_service.SPEECH_REGION+'.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1?language=en-US&format=detailed',data=audio,headers={'Ocp-Apim-Subscription-Key':speech_service.SPEECH_KEY,'Content-Type':'audio/wav; codecs=audio/pcm; samplerate=16000','Pronunciation-Assessment':base64.b64encode(json.dumps(params).encode()).decode(),'Accept':'application/json'},method='POST')
    try:
        with ai_call('pronunciation'), urlopen(req,timeout=25) as response: result=json.loads(response.read(2000000))
        best=result.get('NBest',[])
        if result.get('RecognitionStatus')!='Success' or not best: return error('음성을 인식하지 못했습니다. 다시 녹음해 주세요.',422)
        feedback = assessment_feedback(best[0], partial=partial)
        if feedback is None:
            return error('발음 점수를 받지 못했습니다.',502)
        return jsonify(feedback)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
        return error('발음 평가 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',502)


def merge_segments(segments):
    """Join the phrases of one clip. Accuracy is weighted by words and fluency by speaking time."""
    def average(key, weights):
        pairs = [(score(row.get('PronunciationAssessment', row).get(key)), weight)
                 for row, weight in zip(best, weights)]
        pairs = [(value, weight) for value, weight in pairs if value is not None]
        return sum(value*weight for value, weight in pairs)/sum(weight for _, weight in pairs) if pairs else None
    best = [row['NBest'][0] for row in segments]
    return dict(AccuracyScore=average('AccuracyScore', [max(1, len(row.get('Words', []))) for row in best]),
                FluencyScore=average('FluencyScore', [max(1, row.get('Duration') or 1) for row in segments]),
                Words=[word for row in best for word in row.get('Words', [])])


def request_unscripted_assessment(audio):
    """Evaluate recognized speech without pretending it matches a reference script.

    Continuous recognition: a single recognition would stop at the first pause."""
    try:
        import azure.cognitiveservices.speech as sdk
        with wave.open(BytesIO(audio),'rb') as w:
            pcm=w.readframes(w.getnframes())
        speech=sdk.SpeechConfig(subscription=speech_service.SPEECH_KEY,region=speech_service.SPEECH_REGION)
        speech.speech_recognition_language='en-US'
        speech.set_property(sdk.PropertyId.SpeechServiceConnection_InitialSilenceTimeoutMs,'5000')
        stream=sdk.audio.PushAudioInputStream(stream_format=sdk.audio.AudioStreamFormat(samples_per_second=16000,bits_per_sample=16,channels=1))
        try:
            recognizer=sdk.SpeechRecognizer(speech_config=speech,audio_config=sdk.audio.AudioConfig(stream=stream))
            assessment=sdk.PronunciationAssessmentConfig(reference_text='',grading_system=sdk.PronunciationAssessmentGradingSystem.HundredMark,granularity=sdk.PronunciationAssessmentGranularity.Phoneme,enable_miscue=False)
            assessment.phoneme_alphabet='IPA'
            assessment.apply_to(recognizer)
            segments, failures, finished = [], [], threading.Event()
            def recognized(event):
                if event.result.reason==sdk.ResultReason.RecognizedSpeech:
                    segments.append(event.result.properties.get_property(sdk.PropertyId.SpeechServiceResponse_JsonResult))
            def canceled(event):
                # The end of the recording also arrives here, without an error.
                details=event.cancellation_details
                if details and details.reason==sdk.CancellationReason.Error: failures.append(True)
                finished.set()
            recognizer.recognized.connect(recognized)
            recognizer.canceled.connect(canceled)
            recognizer.session_stopped.connect(lambda event: finished.set())
            recognizer.start_continuous_recognition_async().get()
            stream.write(pcm)
        finally:
            stream.close()
        complete=finished.wait(45)
        recognizer.stop_continuous_recognition_async().get()
        if failures or not complete: raise OSError('Incomplete assessment')
        rows=[row for row in map(json.loads,segments) if row.get('NBest') and row['NBest'][0].get('Words')]
        if not rows:
            return error('음성을 인식하지 못했습니다. 다시 녹음해 주세요.',422)
        feedback=assessment_feedback(merge_segments(rows),unscripted=True)
        if feedback is None: return error('발음 점수를 받지 못했습니다.',502)
        return jsonify(feedback)
    except (ImportError, RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
        return error('발음 평가 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',502)


def register_routes(app):
    @app.route('/api/studio/pronunciation',methods=['GET','POST'])
    def assess_pronunciation():
        if review_request(): return error('Unavailable in review mode.',403)
        with context.db() as c:
            teacher,a=context.teacher_or_member(c)
            if not teacher and not a: return error('Member sign-in required.',403)
            owner='teacher' if teacher else a['id']
            if request.method=='GET': return jsonify(enabled=bool(speech_service.SPEECH_READY and speech_service.pronunciation_allowed()),processing_location=speech_service.speech_processing_location())
            if not speech_service.SPEECH_READY or not speech_service.pronunciation_allowed(): return error('발음 평가 서비스 준비 중입니다.',503)
            payload=body()
            recording, failure = pronunciation_recording(payload)
            if failure:
                return failure
            if payload.get('mode') in ('speaking','speaking-read-aloud') and (teacher or not a): return error('Member sign-in required.',403)
            exam = payload.get('exam')
            # Long checks and every guest check wait for a free slot.
            slot = exam is not None or mock_guests.is_guest(owner)
            if exam is not None:
                try:
                    attempt_id(exam)
                except ValueError:
                    return error('모의고사 정보를 확인해 주세요.')
                if payload.get('mode') not in ('speaking','speaking-read-aloud'):
                    return error('발음 평가 유형을 확인해 주세요.')
            # Nothing is counted or charged while every slot is taken. The exam screen asks again.
            if slot and not EXAM_SLOTS.acquire(blocking=False):
                return error('다른 발음 확인이 진행 중입니다. 잠시 기다려 주세요.',409)
            try:
                claim, failure = reserve_assessment(c, owner, *recording, exam=exam)
            except Exception:
                if slot: EXAM_SLOTS.release()
                raise
            if failure:
                if slot: EXAM_SLOTS.release()
                return failure
        try:
            if recording[0] is None: return request_unscripted_assessment(recording[1])
            if payload.get('mode')=='speaking-read-aloud': return request_assessment(*recording, partial=True)
            return request_assessment(*recording)
        finally:
            if slot: EXAM_SLOTS.release()
            with context.db() as c:
                c.execute('DELETE FROM assessment_requests WHERE digest=? AND token=?', claim)
