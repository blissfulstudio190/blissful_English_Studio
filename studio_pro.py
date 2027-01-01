"""Pro accounts via teacher grants, codes, and previously eligible lesson passes.

The studio's monthly Azure cost limit still covers Pro voices.
"""
import re
import secrets
import time

from studio_ai_budget import INTRO_END
from studio_notification_state import record_teacher_notice

FREE_VOICE_CHARACTERS = 100000  # Once per member, without an end date.
FREE_VOICE_START = INTRO_END.isoformat()  # Voices made during the introductory period are not counted.
HEAVY_MONTH_CHARACTERS = 1000000  # Tell the teacher. Never stops the member.
CODE_DAYS = (30, 90, 365, None)  # None never ends.
CODE_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
DIRECT = 'direct:'  # Switched on from the student's page, never shown or typed as a code.


class FreeVoiceUsed(ValueError):
    """Players answer this with the device voice instead of stopping."""
    def __init__(self):
        super().__init__('무료 음성을 모두 사용했습니다. 저장된 음성과 기기 음성은 계속 이용할 수 있어요.')


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS pro_codes(
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, days INTEGER, created REAL NOT NULL,
        owner TEXT, redeemed REAL, until REAL, revoked REAL)""")
    c.execute('CREATE INDEX IF NOT EXISTS pro_codes_owner ON pro_codes(owner)')
    c.execute("""CREATE TABLE IF NOT EXISTS pro_voice_usage(
        owner TEXT NOT NULL, day TEXT NOT NULL, chars INTEGER NOT NULL, PRIMARY KEY(owner,day))""")


def _ready(c):
    """Isolated Reader and speech databases may have neither table."""
    return c.execute("""SELECT COUNT(*) FROM sqlite_master WHERE type='table'
                        AND name IN ('pro_codes','pro_voice_usage','pass_orders','students','pro_legacy_passes')""").fetchone()[0] == 5


# Regular passes count until they expire, also after the last lesson is booked.
# Trial passes and the 1-won test pass do not. Refunded passes are no longer 'paid'.
_CODE = "owner IS NOT NULL AND revoked IS NULL AND (days IS NULL OR until>:now)"
_ACTIVE_PASS = """status='paid' AND amount<>1 AND NOT (quantity=1 AND amount>0)
                  AND (expires_at>:now OR (expires_at IS NULL AND remaining>0))"""
_PASS = f"""{_ACTIVE_PASS} AND EXISTS (
            SELECT 1 FROM pro_legacy_passes old
            WHERE old.order_id=pass_orders.id AND old.owner=pass_orders.student_id)"""


def preserve_existing_passes(c, stamp):
    """Snapshot eligible orders once. An empty snapshot also survives restarts.

    A pending order paid later never qualifies. Access still depends on the
    original owner and the live status and expiry of the original pass.
    """
    c.execute(f"""CREATE TABLE IF NOT EXISTS pro_legacy_passes AS
                  SELECT id AS order_id, student_id AS owner FROM pass_orders
                  WHERE {_ACTIVE_PASS}""", dict(now=stamp))
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS pro_legacy_order ON pro_legacy_passes(order_id)')


def pro_status(c, owner, now=None):
    """None for a free account, otherwise what grants Pro and when it ends."""
    if owner == 'teacher' or not _ready(c):
        return None
    values = dict(owner=owner, now=time.time() if now is None else now)
    code = c.execute(f"""SELECT COUNT(*),MAX(days IS NULL),MAX(until) FROM pro_codes
                         WHERE owner=:owner AND {_CODE}""", values).fetchone()
    if code[0]:
        return dict(source='code', until=None if code[1] else code[2])
    row = c.execute(f"""SELECT COUNT(*),MAX(expires_at) FROM pass_orders
                        WHERE student_id=:owner AND {_PASS}""", values).fetchone()
    return dict(source='pass', until=row[1]) if row[0] else None


def pro_members(c):
    """What gives each member Pro, for the teacher's student list."""
    if not _ready(c):
        return {}
    values, members = dict(now=time.time()), {}
    for owner, endless, until in c.execute(
            f'SELECT owner,MAX(days IS NULL),MAX(until) FROM pro_codes WHERE {_CODE} GROUP BY owner', values):
        members[owner] = dict(granted=True, until=None if endless else until, lesson=False)
    for (owner,) in c.execute(f'SELECT DISTINCT student_id FROM pass_orders WHERE {_PASS}', values):
        members.setdefault(owner, dict(granted=False, until=None))['lesson'] = True
    return members


def switch_member(c, owner, on, stamp):
    """Turn a member's Pro on without an end date, or end every grant. Lesson passes are untouched."""
    granted = c.execute(f'SELECT 1 FROM pro_codes WHERE owner=:owner AND {_CODE}', dict(owner=owner, now=stamp)).fetchone()
    if on and not granted:
        c.execute('INSERT INTO pro_codes(code,created,owner,redeemed) VALUES(?,?,?,?)',
                  (DIRECT+secrets.token_hex(12), stamp, owner, stamp))
    elif not on:
        c.execute('UPDATE pro_codes SET revoked=? WHERE owner=? AND revoked IS NULL', (stamp, owner))


def keep_documents(c, stamp, retention):
    """Opening a document starts its free period again. Pro documents never expire.

    When Pro ends, the member gets the full free period again.
    """
    c.execute("UPDATE reader_library SET expires=accessed+:keep WHERE owner<>'teacher' AND expires<accessed+:keep",
              dict(keep=retention))
    if not _ready(c):
        return
    values = dict(now=stamp, expires=stamp+retention)
    owners = f'SELECT owner FROM pro_codes WHERE {_CODE} UNION SELECT student_id FROM pass_orders WHERE {_PASS}'
    c.execute(f'UPDATE reader_library SET expires=NULL WHERE expires IS NOT NULL AND owner IN ({owners})', values)
    c.execute(f"""UPDATE reader_library SET expires=:expires WHERE expires IS NULL
                  AND owner IN (SELECT id FROM students) AND owner NOT IN ({owners})""", values)


def pro_voice_used(c, day):
    """Characters made by Pro members on one day, left out of the shared daily limit."""
    return c.execute('SELECT COALESCE(SUM(chars),0) FROM pro_voice_usage WHERE day=?',
                     (day,)).fetchone()[0] if _ready(c) else 0


def has_free_voice(c, owner, day):
    """The one-time allowance replaces the daily limit for members once the introduction ends."""
    return day >= FREE_VOICE_START and _ready(c) and bool(
        c.execute("SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'", (owner,)).fetchone())


def free_voice_remaining(c, owner):
    made = c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE owner=? AND day>=?',
                     (owner, FREE_VOICE_START)).fetchone()[0]
    as_pro = c.execute('SELECT COALESCE(SUM(chars),0) FROM pro_voice_usage WHERE owner=? AND day>=?',
                       (owner, FREE_VOICE_START)).fetchone()[0]
    return max(0, FREE_VOICE_CHARACTERS-made+as_pro)


def record_pro_voice(c, owner, day, chars):
    c.execute("""INSERT INTO pro_voice_usage VALUES(?,?,?) ON CONFLICT(owner,day)
                 DO UPDATE SET chars=chars+excluded.chars""", (owner, day, chars))
    month = c.execute('SELECT SUM(chars) FROM pro_voice_usage WHERE owner=? AND day LIKE ?',
                      (owner, day[:7]+'-%')).fetchone()[0]
    if month >= HEAVY_MONTH_CHARACTERS:
        name = c.execute('SELECT name FROM students WHERE id=?', (owner,)).fetchone()
        record_teacher_notice(c, f'system_error:pro-voice:{owner}:{day[:7]}', 'system_error', '__system__',
                              f"Pro 음성 사용량 확인 · {name[0] if name else '회원'} · 이번 달 {month:,}자", time.time())


def new_code(c, days, stamp):
    if days not in CODE_DAYS or isinstance(days, (bool, float)):
        raise ValueError('기간을 확인해 주세요.')
    text = ''.join(secrets.choice(CODE_LETTERS) for _ in range(12))
    c.execute('INSERT INTO pro_codes(code,days,created) VALUES(?,?,?)', (text, days, stamp))


def redeem(c, owner, text, stamp):
    """Use a code once. Time left on an earlier code is kept."""
    text = re.sub(r'[\s-]', '', text).upper() if isinstance(text, str) and len(text) <= 40 else ''
    row = c.execute('SELECT id,days FROM pro_codes WHERE code=? AND owner IS NULL AND revoked IS NULL', (text,)).fetchone()
    if not row:
        raise ValueError('사용할 수 없는 코드예요. 코드를 다시 확인해 주세요.')
    current = pro_status(c, owner, stamp)
    if current and current['source'] == 'code' and current['until'] is None:
        raise ValueError('이미 기간 제한 없는 Pro 계정이에요.')
    base = current['until'] if current and current['source'] == 'code' else stamp
    until = None if row['days'] is None else base+row['days']*86400
    c.execute('UPDATE pro_codes SET owner=?,redeemed=?,until=? WHERE id=?', (owner, stamp, until, row['id']))


def member_overview(c, owner, day):
    status = pro_status(c, owner)
    return dict(pro=bool(status), source=status['source'] if status else None, until=status['until'] if status else None,
                free_voice_limit=FREE_VOICE_CHARACTERS,
                free_voice_remaining=free_voice_remaining(c, owner) if not status and has_free_voice(c, owner, day) else None)


def code_rows(c):
    now = time.time()
    rows = []
    for r in c.execute("""SELECT p.*,s.name FROM pro_codes p LEFT JOIN students s ON s.id=p.owner
                          WHERE substr(p.code,1,7)<>'direct:'
                          ORDER BY p.id DESC LIMIT 200"""):
        state = ('revoked' if r['revoked'] else 'ready' if r['owner'] is None else
                 'active' if r['days'] is None or r['until'] > now else 'ended')
        rows.append(dict(id=r['id'], code='-'.join(re.findall('.{4}', r['code'])), days=r['days'], state=state,
                         member=r['name'] or ('탈퇴 회원' if r['owner'] else None), until=r['until']))
    return rows
