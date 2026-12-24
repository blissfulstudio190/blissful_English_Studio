"""The monthly OpenAI limit, cost notices and the temporary usage-limit waiver."""
from datetime import date
from decimal import Decimal
import time
from studio_notification_state import record_teacher_notice

INTRO_START = date(2026, 12, 15)
INTRO_END = date(2027, 2, 1)  # Exclusive, Korean calendar dates.
OPENAI_MONTHLY_LIMIT_USD = '90'  # Until the administrator saves another one. OpenAI only.
OPENAI_LIMIT_MAX_USD = 1000  # Guards against a mistyped amount.
OPENAI_LIMIT_MESSAGE = '이번 달 AI 사용 한도에 도달했어요. 다음 달 1일부터 다시 이용할 수 있어요.'

def learning_intro_active(day):
    return INTRO_START <= day < INTRO_END

def _warning(c, day, service, threshold, detail):
    # The main application owns this table; isolated diary instances may not have it.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='teacher_notice_events'").fetchone():
        return
    key = f"system_error:ai-budget:{service}:{day[:7]}:{threshold}"
    record_teacher_notice(c, key, 'system_error', '__system__', detail, time.time())

def warn_tts_budget(c, day, used, ceiling):
    for percent in (80, 90, 100):
        if used * 100 >= ceiling * percent:
            _warning(c, day, 'azure-tts', percent,
                     f'Azure Reader 월간 음성 생성 한도 {percent}% 도달 · {used:,}/{ceiling:,}자')

def warn_provider_quota(c, day):
    _warning(c, day, 'openai-provider', 100, 'OpenAI API 결제 또는 할당량 오류 · 실제 Billing 잔액 및 한도를 확인해 주세요.')

def openai_monthly_limit(c):
    """The administrator's saved OpenAI ceiling in USD. Azure keeps its own limits."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_openai_limits'").fetchone():
        return Decimal(OPENAI_MONTHLY_LIMIT_USD)
    row = c.execute('SELECT cents FROM studio_openai_limits ORDER BY id DESC LIMIT 1').fetchone()
    return Decimal(row[0]) / 100 if row else Decimal(OPENAI_MONTHLY_LIMIT_USD)


def save_openai_limit(c, cents, stamp):
    """Append each change, so the administrator's change log can show it. 0 pauses OpenAI."""
    if type(cents) is not int or not 0 <= cents <= OPENAI_LIMIT_MAX_USD * 100:
        raise ValueError('Invalid limit')
    c.execute("""CREATE TABLE IF NOT EXISTS studio_openai_limits(
        id INTEGER PRIMARY KEY, cents INTEGER NOT NULL, previous INTEGER NOT NULL, created REAL NOT NULL)""")
    previous = int(openai_monthly_limit(c) * 100)
    if cents != previous:
        c.execute('INSERT INTO studio_openai_limits(cents,previous,created) VALUES(?,?,?)', (cents, previous, stamp))


def openai_limit_changes(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_openai_limits'").fetchone():
        return []
    return [tuple(row) for row in c.execute(
        'SELECT previous,cents,created FROM studio_openai_limits ORDER BY id DESC LIMIT 100')]


def openai_spent(c, day):
    """Studio estimate for the Korean calendar month, in nano-USD."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='studio_openai_cost'").fetchone():
        return 0
    row = c.execute('SELECT nanodollars FROM studio_openai_cost WHERE month=?', (day[:7],)).fetchone()
    return row[0] if row else 0


def openai_allowed(c, day, cost=0):
    """Check before every OpenAI request. Text requests are priced afterwards, so the
    last one can pass the limit by its own cost, normally below one cent."""
    ceiling = int(openai_monthly_limit(c) * 1000000000)
    spent = openai_spent(c, day)
    return spent < ceiling and spent + cost <= ceiling


def charge_openai(c, day, cost):
    month = day[:7]
    c.execute("CREATE TABLE IF NOT EXISTS studio_openai_cost(month TEXT PRIMARY KEY,nanodollars INTEGER NOT NULL)")
    c.execute("INSERT INTO studio_openai_cost VALUES(?,?) ON CONFLICT(month) DO UPDATE SET nanodollars=nanodollars+excluded.nanodollars", (month, cost))
    total, limit = openai_spent(c, day), openai_monthly_limit(c)
    for percent in (80, 90, 100):
        if limit and total * 100 >= int(limit * 1000000000) * percent:
            # A changed limit gets its own notices.
            _warning(c, day, f'openai-estimate-{limit:.2f}', percent,
                     f'OpenAI 월 한도 {percent}% 도달 · ${total/1000000000:.2f} / ${limit:.2f} (자체 집계, 실제 청구액 별도 확인)')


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
