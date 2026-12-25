"""Student-only, explicitly approved speaking AI requests. No recording storage."""
import json
import os
import secrets
import sys
from array import array
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from flask import request, session

from studio_http import private_json
from studio_question_routes import register_bank
from studio_request_timing import ai_call
from studio_speaking_plan_routes import register_plan
from studio_speaking_results import register_results
from studio_speaking_estimate import full_mock, estimate_payload, parse_estimate
import studio_mock_limits as mock_limits
import studio_request_context as context
import studio_speaking_archive as archive
from studio_speaking_survey import survey_snapshot
from studio_speaking_history import merge_history, valid_history
from studio_ai_budget import (OPENAI_LIMIT_MESSAGE, openai_allowed, record_openai_usage,
                              transcription_cost, warn_provider_quota)
from studio_speaking_feedback import (MAX_TRANSCRIPT, parse_suggestion, reserve_usage,
                                     suggestion_fields, suggestion_payload, validated_recording)


def enabled():
    return os.environ.get('SPEAKING_AI_APPROVED') == '1' and bool(os.environ.get('OPENAI_API_KEY'))


class NoSpeech(ValueError):
    """The provider answered, but heard no words in the recording."""


def failure_reason(error):
    """Describe a failure for the log without any provider or learner text."""
    # Validation in this package raises plain ValueError with a fixed message.
    detail = str(error) if type(error) is ValueError and len(error.args) == 1 else ''
    return type(error).__name__ + (': ' + detail[:80] if detail else '')


def provider_request(url, content, content_type):
    req = Request(url, data=content, headers={
        'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY'],
        'Content-Type': content_type, 'Accept': 'application/json'}, method='POST')
    # No automatic retry: repeated audio submissions could incur additional charges.
    with ai_call('speaking_' + url.rsplit('/', 1)[-1]) as call, urlopen(req, timeout=25) as response:
        call['result'] = json.loads(response.read(150000))
    return call['result']


def describe_recording(audio):
    """Length and loudness only, to tell a silent microphone from a provider problem."""
    samples = array('h', audio[44:])
    if sys.byteorder == 'big':
        samples.byteswap()
    return f'{len(samples) / 16000:.1f}s, peak {max(map(abs, samples), default=0) / 32768:.3f}'


def transcribe(audio):
    # Use the current file-transcription model and a randomized multipart boundary.
    boundary = 'StudioSpeech' + secrets.token_hex(16)
    def part(name, value, *, filename=None):
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            header += f'; filename="{filename}"\r\nContent-Type: audio/wav'
        return (header + '\r\n\r\n').encode() + value + b'\r\n'
    model = os.environ.get('OPENAI_TRANSCRIBE_MODEL', '').strip() or 'gpt-transcribe'
    # The older models take one language in another field, so they get no hint.
    hints = b''.join(part('languages[]', code) for code in (b'en', b'ko')) if model == 'gpt-transcribe' else b''
    payload = (part('model', model.encode()) + hints + part('file', audio, filename='answer.wav')
               + f'--{boundary}--\r\n'.encode())
    result = provider_request('https://api.openai.com/v1/audio/transcriptions', payload,
                              'multipart/form-data; boundary=' + boundary)
    text = result.get('text')
    if isinstance(text, str) and not text.strip():
        raise NoSpeech(describe_recording(audio))
    if not isinstance(text, str) or len(text) > MAX_TRANSCRIPT:
        raise ValueError('Missing or invalid transcription')
    return {'transcript': text.strip()}


def suggest(fields, day):
    model = os.environ.get('OPENAI_PROOFREAD_MODEL', '').strip() or 'gpt-4.1-mini'
    estimate = 'items' in fields
    payload = estimate_payload(fields, model) if estimate else suggestion_payload(fields, model)
    result = provider_request('https://api.openai.com/v1/responses',
                              json.dumps(payload, ensure_ascii=False).encode(), 'application/json')
    with context.db() as c:
        record_openai_usage(c, day, model, result)
    return parse_estimate(result, fields) if estimate else parse_suggestion(result, fields)


def register_routes(app):
    register_results(app, context, private_json)
    register_plan(app, context, private_json)
    register_bank(app, context, private_json, enabled, provider_request, reserve_usage, record_openai_usage)

    @app.route('/api/studio/opic-survey', methods=['GET', 'POST'])
    def opic_survey():
        if context.in_review_scope() or context.auth() or session.get('instructor'):
            return context.error('회원 로그인 후 이용해 주세요.', 403)
        with context.db() as c:
            member = context.active_member(c)
            if not member:
                return context.error('회원 로그인 후 이용해 주세요.', 403)
            owner = str(member['id'])
            update = None
            if request.method == 'POST':
                update = context.body()
                if not isinstance(update, dict) or update.get('account') != owner:
                    return context.error('로그인을 다시 확인해 주세요.', 403)
            try:
                return private_json(survey_snapshot(c, owner, update))
            except ValueError:
                return context.error('설문 응답을 확인해 주세요.')
            except RuntimeError:
                return context.error('다른 창에서 설문이 변경되었어요.', 409)

    # Both modes share rotation. The session determines ownership; the supplied
    # account is only a guard against a stale tab following a login change.
    @app.post('/api/studio/speaking-history')
    def speaking_history():
        if context.review_request() or context.auth():
            return context.error('Unavailable in review mode.', 403)
        with context.db() as c:
            student = context.active_member(c)
            if not student:
                return context.error('회원 로그인 후 이용해 주세요.', 403)
            payload = context.body()
            if not isinstance(payload, dict) or payload.get('account') != str(student['id']):
                return context.error('로그인을 다시 확인해 주세요.', 403)
            exam = payload.get('exam')
            seed, pending = payload.get('seed', []), payload.get('pending', [])
            if exam not in ('opic', 'toss') or not valid_history(exam, seed, pending):
                return context.error('출제 기록 형식을 확인해 주세요.')
            keys = merge_history(c, student['id'], exam, seed, pending)
            today = context.now()
            return private_json({'keys': keys, 'edition': max(0, (today.year - 2027)*12 + today.month)})

    @app.route('/api/studio/speaking-feedback', methods=['GET', 'POST'])
    def speaking_feedback():
        if context.review_request():
            return context.error('Unavailable in review mode.', 403)
        with context.db() as c:
            student = context.active_member(c)
            if not student or context.auth():
                return context.error('회원 로그인 후 이용해 주세요.', 403)
            if request.method == 'GET':
                return private_json({'enabled': enabled()})
            if not enabled():
                return context.error('AI 분석 서비스가 아직 활성화되지 않았습니다.', 503)
            try:
                data = context.body()
                if data.get('consent') is not True:
                    return context.error('AI 음성 및 답변 전송에 동의해 주세요.', 403)
                action = data.get('action')
                if action == 'transcribe':
                    parameters = validated_recording(data.get('audio'))
                elif action == 'estimate':
                    parameters = full_mock(data)
                    action = 'suggest'  # Use the same account and studio budget.
                elif action == 'suggest':
                    parameters = suggestion_fields(data)
                else:
                    return context.error('잘못된 요청입니다.')
            except (ValueError, TypeError):
                return context.error('녹음 또는 답변 형식을 확인해 주세요. 녹음은 최대 120초입니다.')
            day = context.now().date().isoformat()
            # Validated recordings are 16 kHz, 16-bit mono WAV with a 44-byte header.
            cost = transcription_cost((len(parameters) - 44) / 32000) if action == 'transcribe' else 0
            if not openai_allowed(c, day, cost):
                return context.error(OPENAI_LIMIT_MESSAGE, 429)
            if not reserve_usage(c, student['id'], day, action, cost):
                return context.error('오늘 AI 분석 이용 한도에 도달했습니다. 내일 다시 이용해 주세요.', 429)
        return run_provider(lambda: transcribe(parameters) if action == 'transcribe' else suggest(parameters, day), day, data.get('action'))

    def run_provider(work, day, action):
        try:
            return private_json(work())
        except HTTPError as error:
            if error.code == 402:
                with context.db() as c:
                    warn_provider_quota(c, day)
            app.logger.warning('Speaking AI provider failed: HTTP %s', error.code)
            return context.error('AI 분석 서비스가 응답하지 못했습니다. 잠시 후 다시 시도해 주세요.', 502)
        except NoSpeech as error:
            app.logger.warning('Speaking AI heard no words: %s', error)
            return context.error('말소리를 찾지 못했어요. 마이크 가까이에서 다시 녹음해 주세요.', 422)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            app.logger.warning('Speaking AI provider failed without a usable result: %s, %s', action, failure_reason(error))
            return context.error('음성 또는 답변을 분석하지 못했습니다. 잠시 후 다시 시도해 주세요.', 502)

    @app.post('/api/studio/speaking-saved-feedback')
    def saved_feedback():
        """Finish the feedback on an exam taken before signing up, using only the saved answer."""
        if context.review_request() or context.auth():
            return context.error('회원 로그인 후 이용해 주세요.', 403)
        data = context.body()
        with context.db() as c:
            member = context.active_member(c)
            if not member or data.get('account') != str(member['id']) or mock_limits.is_guest(member['id']):
                return context.error('회원 로그인 후 이용해 주세요.', 403)
            if data.get('consent') is not True:
                return context.error('AI 답변 전송에 동의해 주세요.', 403)
            if not enabled():
                return context.error('AI 분석 서비스가 아직 활성화되지 않았습니다.', 503)
            key = (str(member['id']), str(data.get('attempt')), data.get('position'))
            try:
                fields = suggestion_fields(archive.guest_answer(c, *key))
            except (ValueError, TypeError):
                return context.error('저장된 답변을 확인해 주세요.')
            day = context.now().date().isoformat()
            if not reserve_usage(c, member['id'], day, 'suggest'):
                return context.error('오늘 AI 분석 이용 한도에 도달했습니다. 내일 다시 이용해 주세요.', 429)

        def work():
            result = suggest(fields, day)
            with context.db() as c:
                archive.add_feedback(c, *key, fields['transcript'], result)
            return dict(ok=True)
        return run_provider(work, day, 'saved')
