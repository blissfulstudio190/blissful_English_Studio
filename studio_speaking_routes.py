"""Student-only, explicitly approved speaking AI requests. No recording storage."""
import json
import os
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from flask import jsonify, request

import studio_request_context as context
from studio_ai_budget import record_openai_usage, warn_provider_quota
from studio_speaking_feedback import (MAX_TRANSCRIPT, parse_suggestion, reserve_usage,
                                     suggestion_fields, suggestion_payload, validated_recording)


def enabled():
    return os.environ.get('SPEAKING_AI_APPROVED') == '1' and bool(os.environ.get('OPENAI_API_KEY'))


def provider_request(url, content, content_type):
    req = Request(url, data=content, headers={
        'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY'],
        'Content-Type': content_type, 'Accept': 'application/json'}, method='POST')
    # No automatic retry: repeated audio submissions could incur additional charges.
    with urlopen(req, timeout=25) as response:
        return json.loads(response.read(150000))


def transcribe(audio):
    # Use the current file-transcription model and a randomized multipart boundary.
    boundary = 'StudioSpeech' + secrets.token_hex(16)
    def part(name, value, *, filename=None):
        header = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            header += f'; filename="{filename}"\r\nContent-Type: audio/wav'
        return (header + '\r\n\r\n').encode() + value + b'\r\n'
    model = os.environ.get('OPENAI_TRANSCRIBE_MODEL', '').strip() or 'gpt-transcribe'
    payload = (part('model', model.encode()) + part('file', audio, filename='answer.wav')
               + f'--{boundary}--\r\n'.encode())
    result = provider_request('https://api.openai.com/v1/audio/transcriptions', payload,
                              'multipart/form-data; boundary=' + boundary)
    text = result.get('text')
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TRANSCRIPT:
        raise ValueError('Missing or invalid transcription')
    return {'transcript': text.strip()}


def suggest(fields, day):
    model = os.environ.get('OPENAI_PROOFREAD_MODEL', '').strip() or 'gpt-4.1-mini'
    payload = suggestion_payload(fields, model)
    result = provider_request('https://api.openai.com/v1/responses',
                              json.dumps(payload, ensure_ascii=False).encode(), 'application/json')
    with context.db() as c:
        record_openai_usage(c, day, model, result)
    return parse_suggestion(result, fields)


def no_store(data):
    response = jsonify(data)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def register_routes(app):
    @app.route('/api/studio/speaking-feedback', methods=['GET', 'POST'])
    def speaking_feedback():
        if context.review_request():
            return context.error('Unavailable in review mode.', 403)
        with context.db() as c:
            student = context.student(c)
            if not student or student['guest_trial'] or context.auth():
                return context.error('회원 로그인 후 이용해 주세요.', 403)
            if request.method == 'GET':
                return no_store({'enabled': enabled()})
            if not enabled():
                return context.error('AI 분석 서비스가 아직 활성화되지 않았습니다.', 503)
            try:
                data = context.body()
                if data.get('consent') is not True:
                    return context.error('AI 음성 및 답변 전송에 동의해 주세요.', 403)
                action = data.get('action')
                if action == 'transcribe':
                    parameters = validated_recording(data.get('audio'))
                elif action == 'suggest':
                    parameters = suggestion_fields(data)
                else:
                    return context.error('잘못된 요청입니다.')
            except (ValueError, TypeError):
                return context.error('녹음 또는 답변 형식을 확인해 주세요. 녹음은 최대 120초입니다.')
            day = context.now().date().isoformat()
            if not reserve_usage(c, student['id'], day, action):
                return context.error('오늘 AI 분석 이용 한도에 도달했습니다. 내일 다시 이용해 주세요.', 429)
        try:
            result = transcribe(parameters) if action == 'transcribe' else suggest(parameters, day)
            return no_store(result)
        except HTTPError as error:
            if error.code == 402:
                with context.db() as c:
                    warn_provider_quota(c, day)
            app.logger.warning('Speaking AI provider failed: HTTP %s', error.code)
            return context.error('AI 분석 서비스가 응답하지 못했습니다. 잠시 후 다시 시도해 주세요.', 502)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            app.logger.warning('Speaking AI provider failed without a usable result')
            return context.error('음성 또는 답변을 분석하지 못했습니다. 잠시 후 다시 시도해 주세요.', 502)
