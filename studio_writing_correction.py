"""Shared writing AI service: reservations, provider calls, budget and failure handling.

The caller supplies the database, schema initializer, logger and reply adapter.
The diary, vocabulary and notes routes retain their individual consent, ownership,
revision and persistence rules. This module never imports their route controllers.
"""
from datetime import date
import json
import os
import re
import time
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from studio_diary_correction_store import correction_usage
from studio_request_timing import ai_call
from studio_correction import proofreading_payload, parse_proofreading_response
from studio_correction_stream import read_events
from studio_ai_budget import OPENAI_LIMIT_MESSAGE, learning_intro_active, openai_allowed, record_openai_usage, warn_provider_quota

DIARY_PERSONAL_DAILY_LIMIT = 10
DIARY_STUDIO_DAILY_LIMIT = 200

def diary_provider_diagnostics(logger, exc):
    # Record only allowlisted categories and bounded numeric headers, not raw bodies,
    # error messages, credentials, diary content or arbitrary header values.
    provider_code = 'unknown'
    provider_type = 'unknown'
    provider_reason = 'unknown'
    safe_categories = ('invalid_api_key','insufficient_quota','rate_limit_exceeded',
        'model_not_found','invalid_request_error','billing_hard_limit_reached',
        'billing_not_active','requests','tokens','rate_limit_error','quota_exceeded')
    quota_categories = ('insufficient_quota','billing_hard_limit_reached',
        'billing_not_active','quota_exceeded')
    rate_categories = ('rate_limit_exceeded','requests','tokens','rate_limit_error')
    try:
        error = json.loads(exc.read(8192)).get('error', {})
        if error.get('code') in safe_categories:
            provider_code = error['code']
        if error.get('type') in safe_categories:
            provider_type = error['type']
        if provider_code in quota_categories or provider_type in quota_categories:
            provider_reason = 'quota_or_billing'
        elif provider_code in rate_categories or provider_type in rate_categories:
            provider_reason = 'rate_limit'
    except (OSError,ValueError,AttributeError,TypeError):
        pass
    finally:
        exc.close()
    numeric_headers = {}
    for name in ('retry-after','x-ratelimit-limit-requests','x-ratelimit-remaining-requests',
                 'x-ratelimit-limit-tokens','x-ratelimit-remaining-tokens'):
        value = (exc.headers or {}).get(name)
        if isinstance(value,str) and re.fullmatch(r'[0-9]{1,12}',value):
            numeric_headers[name] = int(value)
    logger.warning('Diary correction provider failure: HTTP %s; code=%s; type=%s; reason=%s; limits=%s',
        exc.code, provider_code, provider_type, provider_reason, numeric_headers)
    return provider_code, provider_type, provider_reason, numeric_headers


class WritingCorrectionService:
    """One shared budget policy, independent of the consuming route."""
    def __init__(self, db, schema, logger, reply):
        self.db = db
        self.schema = schema
        self.logger = logger
        self.reply = reply

    def reserve_correction(self, c, owner, day, today):
        # A crashed worker cannot hold the day indefinitely. The token
        # prevents a late completion from releasing a newer reservation.
        if not openai_allowed(c, today):
            return None, self.reply(429, error=OPENAI_LIMIT_MESSAGE, code='openai_monthly_limit')
        stamp = time.time()
        c.execute('DELETE FROM diary_correction_requests WHERE started<?', (stamp - 120,))
        token = uuid.uuid4().hex
        claim = c.execute('INSERT OR IGNORE INTO diary_correction_requests VALUES(?,?,?,?)',
                          (owner, day, token, stamp))
        if not claim.rowcount:
            return None, self.reply(409, error='이미 글을 다듬고 있어요. 잠시 후 확인해 주세요.')
        own, total, failed = correction_usage(c, owner, today)
        limited = not learning_intro_active(date.fromisoformat(today))
        if limited and own>=DIARY_PERSONAL_DAILY_LIMIT:
            return None, self.reply(429, error=f'오늘의 개인 AI 다듬기 한도({DIARY_PERSONAL_DAILY_LIMIT}회)를 모두 사용했어요. 내일 다시 이용할 수 있어요.', code='diary_personal_limit')
        if limited and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
            self.logger.warning('Diary correction shared daily ceiling reached: successful_or_pending=%s failed=%s', total, failed)
            return None, self.reply(429, error='오늘 스튜디오 전체 AI 다듬기 서비스 이용 한도에 도달했어요. 개인 사용 횟수와는 별개이며, 내일 다시 이용할 수 있어요.', code='diary_studio_limit')
        c.execute('DELETE FROM diary_ai_usage WHERE day<?',(today,))
        c.execute('DELETE FROM diary_ai_failed_calls WHERE day<?',(today,))
        c.execute('INSERT INTO diary_ai_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET uses=uses+1',(owner,today))
        c.commit()
        return token, None

    def reserve_retry(self, today):
        with self.db() as c:
            self.schema(c)
            c.execute('BEGIN IMMEDIATE')
            _, total, failed = correction_usage(c, None, today)
            if not learning_intro_active(date.fromisoformat(today)) and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
                c.commit()
                return False
            c.execute('INSERT INTO diary_ai_failed_calls VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
            c.commit()
        return True

    def request_correction(self, original, today, *, target_expression=None, on_text=None):
        # Reuse the previously configured Content Studio proofreading key,
        # model and Responses API. Never send student identity or metadata.
        return parse_proofreading_response(self.provider_request(
            lambda model: proofreading_payload(original, model, target_expression=target_expression), today, on_text))

    def provider_request(self, build_payload, today, on_text=None):
        payload = build_payload(os.environ.get('OPENAI_PROOFREAD_MODEL', '').strip() or 'gpt-4.1-mini')
        if on_text: payload['stream'] = True
        req = Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),
            headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'},method='POST')
        # One retry only for a potentially transient upstream rejection.
        # Keep the request budget below the usual 30-second worker timeout.
        deadline = time.monotonic() + 28
        for attempt in range(2):
            try:
                with ai_call('diary_correction',payload['model']) as call:
                    with urlopen(req,timeout=min(20,max(1,deadline-time.monotonic()))) as res:
                        # The writer sees a streamed answer grow, so it may take longer.
                        result=read_events(res,call.watch(on_text),75) if on_text else json.loads(res.read(100000))
                        call['result']=result
                break
            except HTTPError as exc:
                provider_code, provider_type, provider_reason, limits = diary_provider_diagnostics(self.logger, exc)
                exc.diary_reason = provider_reason
                permanent = ('invalid_api_key','model_not_found','invalid_request_error')
                retryable = (exc.code in (429,503) and provider_reason != 'quota_or_billing'
                    and provider_code not in permanent and provider_type not in permanent)
                delay = max(2, limits.get('retry-after',0))
                if attempt or not retryable or delay+2 > deadline-time.monotonic():
                    raise
                time.sleep(delay)
                if deadline-time.monotonic()<2:
                    raise
                # The existing reservation covers the eventual success or final failure.
                # Record the first failed attempt before issuing any additional API call.
                if not self.reserve_retry(today):
                    raise
                self.logger.info('Diary correction retry: HTTP %s; delay=%s',exc.code,delay)
        with self.db() as c:
            record_openai_usage(c,today,payload['model'],result)
        return result

    def correction_failure(self, owner, day, today, token, exc):
        provider_reason = getattr(exc, 'diary_reason', 'unknown')
        if not isinstance(exc, HTTPError):
            self.logger.warning('Diary correction provider failure: %s', type(exc).__name__)
        with self.db() as c:
            self.schema(c)
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                      (owner, day, token))
            restored = c.execute('UPDATE diary_ai_usage SET uses=uses-1 WHERE owner=? AND day=? AND uses>0',(owner,today))
            if restored.rowcount:
                c.execute('INSERT INTO diary_ai_failed_calls VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
            if provider_reason == 'quota_or_billing':
                warn_provider_quota(c,today)
            c.commit()
        if isinstance(exc, HTTPError) and provider_reason == 'quota_or_billing':
            return self.reply(502,error='현재 AI 다듬기 서비스 이용 한도 또는 결제 설정에 문제가 있어요. 사용 횟수는 차감되지 않았습니다.',code='diary_provider_quota')
        if isinstance(exc, HTTPError) and exc.code in (429,503):
            return self.reply(502,error='현재 AI 다듬기 서비스가 일시적으로 응답하지 못하고 있어요. 사용 횟수는 차감되지 않았습니다. 잠시 후 다시 시도해 주세요.',code='diary_provider_busy')
        return self.reply(502,error='문장을 다듬지 못했어요. 사용 횟수는 차감되지 않았습니다. 다시 시도해 주세요.')
