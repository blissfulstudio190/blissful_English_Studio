"""OpenAI prices, provider notices and the temporary usage-limit waiver."""
from datetime import date
import time

import studio_paid_services as paid
from studio_notification_state import record_teacher_notice

INTRO_START = date(2026, 12, 15)
INTRO_END = date(2027, 2, 1)  # Exclusive, Korean calendar dates.
OPENAI_LIMIT_MESSAGE = '이번 달 AI 사용 한도에 도달했어요. 다음 달 1일부터 다시 이용할 수 있어요.'

def learning_intro_active(day):
    return INTRO_START <= day < INTRO_END

def _warning(c, day, service, threshold, detail):
    # The main application owns this table; isolated diary instances may not have it.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='teacher_notice_events'").fetchone():
        return
    key = f"system_error:ai-budget:{service}:{day[:7]}:{threshold}"
    record_teacher_notice(c, key, 'system_error', '__system__', detail, time.time())

def warn_provider_quota(c, day):
    _warning(c, day, 'openai-provider', 100, 'OpenAI API 결제 또는 할당량 오류 · 실제 Billing 잔액 및 한도를 확인해 주세요.')

def openai_allowed(c, day, cost=0):
    """Check before every OpenAI request. Text requests are priced afterwards, so the
    last one can pass the limit by its own cost, normally below one cent."""
    return paid.allowed(c, 'openai', day, cost)


def charge_openai(c, day, cost):
    paid.charge(c, 'openai', day, cost)


def transcription_cost(seconds):
    # gpt-transcribe list price: USD 0.0045 per minute of audio.
    return round(seconds * 75000)


def record_openai_usage(c, day, model, result):
    # Only price explicitly recognized models, using reported API tokens.
    # USD estimates exclude taxes, other applications and unsupported models.
    if model != 'gpt-4.1-mini' and not model.startswith('gpt-4.1-mini-'):
        return
    usage = result.get('usage')
    if not isinstance(usage, dict):
        return
    inp, out = usage.get('input_tokens'), usage.get('output_tokens')
    if type(inp) is not int or type(out) is not int or not (0 <= inp <= 10000000 and 0 <= out <= 10000000):
        return
    # Nano-USD; conservatively count cached input at the ordinary input rate.
    charge_openai(c, day, inp * 400 + out * 1600)
