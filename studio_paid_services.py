"""Monthly limits and estimated use of the paid services the studio calls. No provider requests."""
import time

from studio_notification_state import record_teacher_notice

NANO = 1000000000
# Limits are stored in the smallest unit: US cents or Korean won. None means no limit.
# Prices are list prices without tax, checked on 2026-12-25.
SERVICES = {
    'openai': dict(label='OpenAI', currency='USD', default=9000, maximum=100000),
    'claude': dict(label='Claude', currency='USD', default=10000, maximum=100000),
    'azure_voice': dict(label='Azure 음성 생성', currency='USD', default=3600, maximum=100000),
    'azure_pronunciation': dict(label='Azure 발음 확인', currency='USD', default=None, maximum=100000),
    'sms': dict(label='문자·알림톡', currency='KRW', default=None, maximum=1000000),
}
MINOR = {'USD': 100, 'KRW': 1}
VOICE_CHARACTER = 15000  # USD 15 per million characters.
PRONUNCIATION_SECOND = 361112  # USD 1.30 an hour: speech to text plus assessment.
SMS_MESSAGE = 18 * NANO  # KRW 18 a message.
LIMIT_MESSAGE = '이번 달 사용 한도에 도달했어요. 다음 달 1일부터 다시 이용할 수 있어요.'


def exists(c, table):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def limit_of(c, service):
    if exists(c, 'studio_service_limits'):
        row = c.execute('SELECT amount FROM studio_service_limits WHERE service=? ORDER BY id DESC LIMIT 1',
                        (service,)).fetchone()
        if row:
            return row[0]
    return SERVICES[service]['default']


def save_limit(c, service, amount, stamp):
    """Append each change for the administrator's change log. 0 pauses the service."""
    known = SERVICES.get(service) if isinstance(service, str) else None
    if known is None or amount is not None and (type(amount) is not int or not 0 <= amount <= known['maximum']):
        raise ValueError('Invalid limit')
    c.execute("""CREATE TABLE IF NOT EXISTS studio_service_limits(
        id INTEGER PRIMARY KEY, service TEXT NOT NULL, amount INTEGER, previous INTEGER, created REAL NOT NULL)""")
    previous = limit_of(c, service)
    if amount != previous:
        c.execute('INSERT INTO studio_service_limits(service,amount,previous,created) VALUES(?,?,?,?)',
                  (service, amount, previous, stamp))


def used(c, service, month):
    """Estimated spending in nano-dollars or nano-won for one Korean calendar month."""
    if service == 'openai':
        query, table = 'SELECT nanodollars FROM studio_openai_cost WHERE month=?', 'studio_openai_cost'
        values = (month,)
    elif service == 'azure_voice':
        # The existing character counter stays the only record of generated voices.
        query, table = f'SELECT COALESCE(SUM(chars),0)*{VOICE_CHARACTER} FROM tts_usage WHERE day LIKE ?', 'tts_usage'
        values = (month + '-%',)
    else:
        query, table = 'SELECT nano FROM studio_service_usage WHERE service=? AND month=?', 'studio_service_usage'
        values = (service, month)
    row = c.execute(query, values).fetchone() if exists(c, table) else None
    return row[0] if row else 0


def ceiling(c, service):
    limit = limit_of(c, service)
    return None if limit is None else limit * NANO // MINOR[SERVICES[service]['currency']]


def allowed(c, service, day, cost=0):
    top = ceiling(c, service)
    if top is None:
        return True
    spent = used(c, service, day[:7])
    return spent < top and spent + cost <= top


def money(service, amount):
    if amount is None:
        return '한도 없음'
    return f'${amount/100:,.2f}' if SERVICES[service]['currency'] == 'USD' else f'{amount:,}원'


def warn(c, service, day):
    top, spent = ceiling(c, service), used(c, service, day[:7])
    # Isolated diary instances may not have the notice table.
    if not top or not exists(c, 'teacher_notice_events'):
        return
    minor = MINOR[SERVICES[service]['currency']]
    for percent in (80, 90, 100):
        if spent * 100 >= top * percent:
            # A changed limit gets its own notices.
            record_teacher_notice(c, f'system_error:ai-budget:{service}:{day[:7]}:{top}:{percent}', 'system_error', '__system__',
                f"{SERVICES[service]['label']} 월 한도 {percent}% 도달 · {money(service, spent*minor//NANO)} / "
                f"{money(service, limit_of(c, service))} (자체 집계, 실제 청구액 별도 확인)", time.time())


def charge(c, service, day, nano):
    if service == 'openai':
        c.execute('CREATE TABLE IF NOT EXISTS studio_openai_cost(month TEXT PRIMARY KEY,nanodollars INTEGER NOT NULL)')
        c.execute("""INSERT INTO studio_openai_cost VALUES(?,?) ON CONFLICT(month)
                     DO UPDATE SET nanodollars=nanodollars+excluded.nanodollars""", (day[:7], nano))
    else:
        c.execute("""CREATE TABLE IF NOT EXISTS studio_service_usage(service TEXT NOT NULL, month TEXT NOT NULL,
                     nano INTEGER NOT NULL, PRIMARY KEY(service,month))""")
        c.execute("""INSERT INTO studio_service_usage VALUES(?,?,?) ON CONFLICT(service,month)
                     DO UPDATE SET nano=nano+excluded.nano""", (service, day[:7], nano))
    warn(c, service, day)


def month_before(month):
    year, number = map(int, month.split('-'))
    return f'{year-1}-12' if number == 1 else f'{year}-{number-1:02d}'


def overview(c, month, start):
    services = [dict(id=key, label=item['label'], currency=item['currency'], maximum=item['maximum'],
                     limit=limit_of(c, key), used=used(c, key, month) * MINOR[item['currency']] / NANO,
                     previous=used(c, key, month_before(month)) * MINOR[item['currency']] / NANO)
                for key, item in SERVICES.items()]
    # Stopping these would stop payments or legally required receipts, so they are shown only.
    counts = []
    for label, table, column in (('카드 청구서', 'card_invoice_jobs', 'sent_at'), ('현금영수증', 'bank_cash_receipts', 'updated')):
        if exists(c, table):
            counts.append(dict(label=label, count=c.execute(
                f'SELECT COUNT(*) FROM {table} WHERE {column}>=?', (start,)).fetchone()[0]))
    return dict(month=month, services=services, counts=counts)


def limit_changes(c):
    if not exists(c, 'studio_service_limits'):
        return []
    return [dict(created=row[3], student=SERVICES[row[0]]['label'], action='Monthly limit',
                 detail=money(row[0], row[1]) + ' → ' + money(row[0], row[2]))
            for row in c.execute('SELECT service,previous,amount,created FROM studio_service_limits ORDER BY id DESC LIMIT 100')
            if row[0] in SERVICES]
