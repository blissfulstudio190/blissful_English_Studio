"""Temporary usage-limit waiver; provider billing and cost safeguards remain independent."""
from datetime import date
from decimal import Decimal, InvalidOperation
import os
import time

INTRO_START = date(2026, 12, 15)
INTRO_END = date(2027, 1, 15)  # Exclusive, Korean calendar dates.

def learning_intro_active(day):
    return INTRO_START <= day < INTRO_END

def _warning(c, day, service, threshold, detail):
    # The main application owns this table; isolated diary instances may not have it.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='teacher_notice_events'").fetchone():
        return
    key = f"system_error:ai-budget:{service}:{day[:7]}:{threshold}"
    c.execute("INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)",
              (key, 'system_error', '__system__', detail, time.time()))

def warn_tts_budget(c, day, used, ceiling):
    for percent in (80, 90, 100):
        if used * 100 >= ceiling * percent:
            _warning(c, day, 'azure-tts', percent,
                     f'Azure Reader 월간 음성 생성 한도 {percent}% 도달 · {used:,}/{ceiling:,}자')

def warn_provider_quota(c, day):
    _warning(c, day, 'openai-provider', 100, 'OpenAI API 결제 또는 할당량 오류 · 실제 Billing 잔액 및 한도를 확인해 주세요.')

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
    cost = inp * 400 + out * 1600
    c.execute("CREATE TABLE IF NOT EXISTS studio_openai_cost(month TEXT PRIMARY KEY,nanodollars INTEGER NOT NULL)")
    month = day[:7]
    c.execute("INSERT INTO studio_openai_cost VALUES(?,?) ON CONFLICT(month) DO UPDATE SET nanodollars=nanodollars+excluded.nanodollars",(month,cost))
    total = c.execute("SELECT nanodollars FROM studio_openai_cost WHERE month=?",(month,)).fetchone()[0]
    try:
        budget = Decimal(os.environ.get('OPENAI_BUDGET_WARNING_USD','25'))
        if not budget.is_finite() or not 0 < budget <= 100000:
            return
        ceiling = int(budget * 1000000000)
    except (InvalidOperation, ValueError, OverflowError):
        return
    for percent in (80,90,100):
        if total * 100 >= ceiling * percent:
            _warning(c,day,'openai-estimate',percent,
                     f'OpenAI 스튜디오 자체 집계 예상 비용 {percent}% 도달 · ${total/1000000000:.2f} / ${budget:.2f} (실제 청구액 별도 확인)')
