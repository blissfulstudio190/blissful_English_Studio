"""Notification policy and account-scoped persistence, without Flask or providers."""
from studio_contact_fields import valid_email_syntax
import base64
import json
import os
import re
from urllib.parse import urlsplit

NEW_NOTIFICATION_KINDS=('student_board_notice', 'beatitudes_notice', 'lesson_note_notice', 'lesson_reply_notice', 'comment_reply_notice', 'promotion_notice', 'payment_notice', 'refund_notice', 'review_available_notice', 'review_gift_notice', 'review_gift_select_notice','garden_growth_notice','material_notice','contact_reply_notice','direct_message_notice','exam_comment_notice')
NOTIFICATION_KINDS=('booking_reminder', 'renewal_reminder', 'admin_change_reminder','slot_notice')+NEW_NOTIFICATION_KINDS
NOTIFICATION_CHANNEL_KEYS=tuple(k+'_'+ch for k in NOTIFICATION_KINDS for ch in ('email','push','web'))
TEACHER_NOTICE_LABELS={'signup':'신규 회원가입','booking':'새 수업 예약','purchase':'수강권 신청·결제','refund':'환불 완료','cancellation':'예약 취소','question':'학생 질문','contact':'고객센터 문의','review':'새 수강 후기','direct_message':'새 개인 메시지','system_error':'시스템 오류'}
TEACHER_CHANNELS=('email','push','web')
TEACHER_PREF_KEYS=tuple(k+'_'+ch for k in TEACHER_NOTICE_LABELS for ch in TEACHER_CHANNELS)
TEACHER_PUSH_OWNER='__teacher_questions__'

def push_endpoint_valid(endpoint):
    if not isinstance(endpoint,str) or len(endpoint)>2048: return False
    try:
        u=urlsplit(endpoint); host=u.hostname or ''
        return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and not u.fragment and bool(u.path) and (host in ('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com','wns.windows.com') or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com'))
    except ValueError: return False


def b64_size(value,n):
    try: return isinstance(value,str) and len(value)<150 and bool(re.fullmatch(r'[A-Za-z0-9_-]+={0,2}',value)) and len(base64.urlsafe_b64decode(value+'='*(-len(value)%4)))==n
    except Exception: return False


def teacher_question_email():
    value=os.environ.get('TEACHER_QUESTION_EMAIL','').strip()
    return value if valid_email_syntax(value) else ''


RETIRED_PHONE_NOTICE_PREFIX = 'system_error:galaxy-off:'
INVOICE_NOTICE_PREFIX = 'system_error:invoice:'
INVOICE_CANCEL_REQUEST_PREFIX = INVOICE_NOTICE_PREFIX + 'cancel-request:'
INVOICE_BROWSER_RETRY_PREFIX = INVOICE_NOTICE_PREFIX + 'browser-retry-'
INVOICE_REQUEST_PREFIX = 'purchase:invoice-request:'
MANUAL_PAYMENT_PREFIX = 'purchase:manual:'


def invoice_notice_key(category, identity):
    return INVOICE_NOTICE_PREFIX + category + ':' + str(identity)


def record_teacher_notice(c, key, kind, owner, detail, stamp):
    """Write once inside the caller's transaction; never send or commit here."""
    if kind not in TEACHER_NOTICE_LABELS:
        raise ValueError('Unknown teacher notice kind.')
    result = c.execute("""INSERT OR IGNORE INTO teacher_notice_events(id,kind,owner,detail,created)
                          VALUES(?,?,?,?,?)""", (key, kind, owner, detail, stamp))
    return result.rowcount == 1


def record_order_notice(c, order_id, category, message, stamp, *, identity=None, alerts=None):
    order = c.execute('SELECT display_number FROM pass_orders WHERE id=?', (order_id,)).fetchone()
    number = order and order['display_number']
    detail = f'{number} · {message}' if number else message
    key = invoice_notice_key(category, order_id if identity is None else identity)
    if record_teacher_notice(c, key, 'system_error', '', detail, stamp) and alerts is not None:
        alerts.append(key)
    return key


def teacher_notice_dispatchable(c, event):
    """Keep historical notices, but don't push obsolete action instructions."""
    key = event['id']
    if key.startswith((RETIRED_PHONE_NOTICE_PREFIX, 'purchase:bank-request:')):
        return False
    if key.startswith(('purchase:bank_', 'purchase:bundle_', 'purchase:card_')):
        # The existing paid-order trigger runs before accounting records whether
        # this was a test. Apply the same rule to immediate and scheduled sends.
        return c.execute("""SELECT 1 FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id
                            WHERE p.id=? AND p.amount>1 AND a.live=1""",
                         (key.removeprefix('purchase:'),)).fetchone() is not None
    payment_retry = invoice_notice_key('payment-retry', '')
    if key.startswith(payment_retry):
        match = re.fullmatch(r'([1-3]):(.+)', key[len(payment_retry):])
        if not match:
            return False
        attempt, order_id = match.groups()
        return c.execute("""SELECT 1 FROM card_invoice_payments m JOIN pass_orders p ON p.id=m.order_id
            WHERE m.order_id=? AND m.state='watching' AND m.failures=? AND p.status='card_pending'
              AND NOT EXISTS (SELECT 1 FROM pass_order_requests WHERE order_id=m.order_id AND state='pending')""",
            (order_id, int(attempt))).fetchone() is not None
    if key.startswith(INVOICE_BROWSER_RETRY_PREFIX):
        # Failure notices remain in the web inbox. If a later attempt ran or
        # the order closed before scheduled delivery, don't push a stale
        # "will retry" instruction to the administrator.
        match = re.fullmatch(r'([1-3]):(.+)', key[len(INVOICE_BROWSER_RETRY_PREFIX):])
        if not match:
            return False
        attempt, order_id = match.groups()
        return c.execute("""SELECT 1 FROM card_invoice_jobs j JOIN pass_orders p ON p.id=j.order_id
                            WHERE j.order_id=? AND j.provider='playwright' AND j.state='queued'
                              AND j.attempts=? AND p.status='card_pending'""",
                         (order_id, int(attempt))).fetchone() is not None
    for category in ('device-fallback', 'device-fallback-wait'):
        prefix = invoice_notice_key(category, '')
        if key.startswith(prefix):
            return c.execute("""SELECT 1 FROM card_invoice_jobs j JOIN pass_orders p ON p.id=j.order_id
                WHERE j.order_id=? AND j.provider='macrodroid_fallback'
                  AND j.state IN ('queued','offered','claimed','sending') AND p.status='card_pending'""",
                (key[len(prefix):],)).fetchone() is not None
    if key.startswith(invoice_notice_key('manual-granted', '')):
        order_id = key[len(invoice_notice_key('manual-granted', '')):]
        return c.execute("SELECT 1 FROM card_invoice_jobs WHERE order_id=? AND provider='manual' AND state='sending'",
                         (order_id,)).fetchone() is not None
    if not key.startswith(INVOICE_CANCEL_REQUEST_PREFIX):
        return True
    number = key[len(INVOICE_CANCEL_REQUEST_PREFIX):]
    if not number.isascii() or not number.isdecimal() or len(number) > 19:
        return False
    if int(number) >= 2**63:
        return False
    return c.execute("""SELECT 1 FROM pass_order_requests r JOIN pass_orders p ON p.id=r.order_id
                        WHERE r.id=? AND r.kind='cancel' AND r.state='pending' AND p.status='card_pending'""",
                     (int(number),)).fetchone() is not None


_TEACHER_TITLE_PREFIXES = (
    (INVOICE_REQUEST_PREFIX, '수강권 청구서 신청'),
    (MANUAL_PAYMENT_PREFIX, '수동 결제 등록'),
    ('purchase:', '수강권 결제 완료'),
    (RETIRED_PHONE_NOTICE_PREFIX, '결제선생 전용폰 화면 꺼짐'),
    (invoice_notice_key('cancelled', ''), '카드 주문 취소 완료'),
    (invoice_notice_key('void-review', ''), '청구서 파기 확인 필요'),
    (invoice_notice_key('void-retry', ''), '청구서 파기 재시도'),
    (invoice_notice_key('payment-review', ''), '결제선생 납부 확인 필요'),
    (invoice_notice_key('payment-retry', ''), '결제선생 납부 조회 재시도'),
    (INVOICE_CANCEL_REQUEST_PREFIX, '카드 주문 취소 요청'),
    (invoice_notice_key('bank-cancel-request', ''), '계좌이체 주문 취소 요청'),
    (invoice_notice_key('bank-cancelled', ''), '계좌이체 주문 취소 완료'),
    (invoice_notice_key('recovery', ''), '서버 재시작 · 청구서 복구 확인'),
    (INVOICE_BROWSER_RETRY_PREFIX, '청구서 발송 실패 · 자동 재시도 안내'),
    (invoice_notice_key('retry-success', ''), '청구서 재시도 성공'),
    (invoice_notice_key('device-fallback', ''), '청구서 전용폰 대체 발송'),
    (invoice_notice_key('device-fallback-wait', ''), '청구서 전용폰 응답 확인 필요'),
    (invoice_notice_key('device-fallback-success', ''), '청구서 전용폰 대체 발송 완료'),
    (invoice_notice_key('manual-granted', ''), '청구서 직접 발송 중'),
    (invoice_notice_key('manual-success', ''), '청구서 직접 발송 완료'),
    (invoice_notice_key('retry', ''), '청구서 발송 지연 · 자동 재시도 중'),
    (invoice_notice_key('points', ''), '쌤포인트 잔여량 확인'),
    (invoice_notice_key('session', ''), '결제선생 로그인 확인 필요'),
    (INVOICE_NOTICE_PREFIX, '청구서 발송 확인 필요'),
    ('system_error:ai-budget:', 'AI 서비스 비용 알림'),
)


def teacher_event_title(event):
    for prefix, title in _TEACHER_TITLE_PREFIXES:
        if event['id'].startswith(prefix):
            return title
    return TEACHER_NOTICE_LABELS[event['kind']]


def teacher_notice_prefs(c):
    return {r['kind']+'_'+ch:bool(r[ch]) for r in c.execute('SELECT * FROM teacher_notice_preferences') for ch in TEACHER_CHANNELS}


WATCH_FIELDS=('watch_date','watch_start','watch_duration','watch_token')
MAX_PUSH_DEVICES=10


def member_scope_keys(scope):
    """Only a selected settings surface may modify its own channel keys."""
    if scope not in ('all','profile','slot'):
        raise ValueError('알림 설정을 확인해 주세요.')
    return tuple(k for k in NOTIFICATION_CHANNEL_KEYS if scope=='all' or (k.startswith('slot_notice_') if scope=='slot' else not k.startswith('slot_notice_')))


def merge_member_preferences(account, data, keys):
    """Preserve omitted channels and the required gift-selection website notice."""
    prefs={key:data[key] if key in keys and key in data else bool(account[key]) for key in NOTIFICATION_CHANNEL_KEYS}
    prefs['review_gift_select_notice_web']=True
    for kind in NOTIFICATION_KINDS:
        prefs[kind]=any(prefs[kind+'_'+ch] for ch in TEACHER_CHANNELS)
    for channel in ('email','push'):
        prefs[channel+'_notifications']=any(prefs[k+'_'+channel] for k in NOTIFICATION_KINDS)
    return prefs


def valid_push_subscription(endpoint, keys):
    return push_endpoint_valid(endpoint) and isinstance(keys,dict) and b64_size(keys.get('p256dh'),65) and b64_size(keys.get('auth'),16)


def persist_push_subscription(c, owner, endpoint, keys, timestamp):
    """Use one limit and atomic registration path for member and teacher devices."""
    with c:
        c.execute('BEGIN IMMEDIATE')
        existing = c.execute('SELECT student_id,p256dh,auth_key FROM push_subscriptions WHERE endpoint=?',
                             (endpoint,)).fetchone()
        if existing and existing[0] != owner:
            # A shared browser can transfer its existing subscription when the account changes.
            # A different key pair must not displace another account's registered device.
            if (existing[1].rstrip('='), existing[2].rstrip('=')) != (keys['p256dh'].rstrip('='), keys['auth'].rstrip('=')):
                raise ValueError('기기 연결 정보를 다시 확인해 주세요.')
        count = c.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=? AND endpoint<>?',
                          (owner, endpoint)).fetchone()[0]
        if count >= MAX_PUSH_DEVICES:
            return False
        c.execute("""INSERT INTO push_subscriptions(endpoint,student_id,p256dh,auth_key,created) VALUES(?,?,?,?,?)
                     ON CONFLICT(endpoint) DO UPDATE SET student_id=excluded.student_id,p256dh=excluded.p256dh,
                                                         auth_key=excluded.auth_key,created=excluded.created""",
                  (endpoint, owner, keys['p256dh'], keys['auth'], timestamp))
    return True


def discard_expired_subscription(c, attempted):
    """A delayed delivery failure applies only to the registration used for that attempt."""
    c.execute("""DELETE FROM push_subscriptions WHERE endpoint=:endpoint AND student_id=:student_id
                 AND created=:created AND p256dh=:p256dh AND auth_key=:auth_key""", dict(attempted))


def init_dismissals(c):
    c.execute("CREATE TABLE IF NOT EXISTS site_notification_dismissals(owner TEXT NOT NULL,event_key TEXT NOT NULL,PRIMARY KEY(owner,event_key))")


def dismissed_notice_ids(c, owner):
    return {row[0] for row in c.execute("SELECT event_key FROM site_notification_dismissals WHERE owner=?", (owner,))}


def dismiss_notices(c, owner, candidates, ids=None):
    """Only dismiss notifications generated for the authenticated account."""
    wanted = None if ids is None else set(ids)
    c.executemany(
        "INSERT OR IGNORE INTO site_notification_dismissals(owner,event_key) VALUES(?,?)",
        ((owner, row["id"]) for row in candidates if wanted is None or row["id"] in wanted),
    )


def mark_visible_notices(c, owner, teacher, rows, ids, read):
    """Update read state only for rows projected for this account in the current transaction."""
    wanted=set(ids)
    for r in rows:
        if r['id'] not in wanted or r['read']==read: continue
        key=r['id']
        if key.startswith('qa:') or (not read and key.startswith('dm:')):
            kind='note_question' if key.startswith('qa:') else 'direct_message'
            row = c.execute("SELECT id,owner,payload FROM studio_items WHERE id=? AND kind=? AND (? OR owner=?)",
                            (key[3:], kind, teacher, owner)).fetchone()
            if row:
                payload=json.loads(row['payload']); payload['teacher_read' if teacher else 'student_read']=read
                c.execute("UPDATE studio_items SET payload=? WHERE id=? AND kind=? AND owner=?",(json.dumps(payload,ensure_ascii=False),row['id'],kind,row['owner']))
        if not read:
            c.execute('DELETE FROM site_notification_reads WHERE owner=? AND event_key=?',(owner,key))
        elif not key.startswith('qa:'):
            c.execute('INSERT OR IGNORE INTO site_notification_reads VALUES(?,?)',(owner,key))
