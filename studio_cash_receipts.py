"""PaySync v2 cash receipts for verified bank payments.

Direct issuance has no documented idempotency key. Persist a claim BEFORE
sending a mutation. If delivery is ambiguous, never repeat it automatically;
the operator must reconcile against PaySync/NTIS. No historical backfill.
"""
import json
import os
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = 'https://api.paysync.kr/v2/cash-receipts'
STATES = {'PENDING', 'ISSUED', 'FAILED', 'CANCELED'}
SELF_THRESHOLD = 100000
# Only this allowlist is visible in receipt lookups and pass order histories.
SUMMARY_FIELDS = ('status', 'cancel_status', 'approval', 'self_issued', 'email_status', 'cancel_email_status')


def configured():
    return bool(os.environ.get('PAYSYNC_API_KEY', '').strip()
                and os.environ.get('PAYSYNC_AUTO_ISSUE') == '1')


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS bank_cash_receipts(
        order_id TEXT PRIMARY KEY, receipt_type TEXT NOT NULL,
        identifier TEXT NOT NULL DEFAULT '', self_issued INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL, provider_id TEXT, approval TEXT,
        updated REAL NOT NULL, next_check REAL NOT NULL DEFAULT 0,
        refund_amount INTEGER NOT NULL DEFAULT 0,
        cancel_status TEXT NOT NULL DEFAULT '', cancel_id TEXT,
        email_status TEXT NOT NULL DEFAULT '', cancel_email_status TEXT NOT NULL DEFAULT ''
    )""")
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS bank_cash_provider ON bank_cash_receipts(provider_id) WHERE provider_id IS NOT NULL')


def choice(payload, amount):
    kind = payload.get('cash_receipt_type', 'none')
    if kind not in ('none', 'personal', 'corporate'):
        raise ValueError('현금영수증 발급 유형을 확인해 주세요.')
    if kind == 'none':
        return ('PERSONAL', '', 1) if amount >= SELF_THRESHOLD else None
    raw = payload.get('cash_receipt_identifier', '')
    if not isinstance(raw, str) or len(raw) > 40:
        raise ValueError('현금영수증 발급 번호를 확인해 주세요.')
    number = re.sub(r'[ -]', '', raw)
    if kind == 'corporate':
        valid = re.fullmatch(r'[0-9]{10}', number)
    else:
        valid = re.fullmatch(r'[0-9]{10,18}', number)
    if not valid:
        raise ValueError('현금영수증 발급 번호를 확인해 주세요.')
    return (kind.upper(), number, 0)


def remember(c, order_id, selected):
    if selected is None:
        return
    c.execute("""INSERT INTO bank_cash_receipts
        (order_id,receipt_type,identifier,self_issued,status,updated)
        VALUES(?,?,?,?,'waiting_payment',?)""", (order_id, *selected, time.time()))


def queue(c, order_id):
    c.execute("""UPDATE bank_cash_receipts SET status='queued',updated=?,next_check=0
        WHERE order_id=? AND status='waiting_payment'""", (time.time(), order_id))


def reject(c, order_id):
    c.execute("""UPDATE bank_cash_receipts SET status='skipped',identifier='',updated=?
        WHERE order_id=? AND status='waiting_payment'""", (time.time(), order_id))


def manual_request(c, order_id, selected):
    # A skipped request never reached the provider. All other existing states
    # require reconciliation before another issue request can be accepted.
    existing=summary(c,order_id)
    if existing and existing['status']!='skipped':
        raise ValueError('이미 현금영수증 기록이 있습니다. 중복 발급하지 마세요.')
    if existing:
        c.execute("DELETE FROM bank_cash_receipts WHERE order_id=? AND status='skipped'",(order_id,))
    remember(c,order_id,selected)
    queue(c,order_id)


def record_external(c,order_id,kind,approval,self_issued=False):
    existing=summary(c,order_id)
    if existing and existing['status']!='skipped':
        raise ValueError('이미 현금영수증 기록이 있습니다. 중복 발급하지 마세요.')
    if kind not in ('PERSONAL','CORPORATE') or not isinstance(approval,str) or not re.fullmatch(r'[A-Za-z0-9]{4,40}',approval):
        raise ValueError('발급 유형과 실제 국세청 승인번호를 확인해 주세요.')
    if existing:
        c.execute("DELETE FROM bank_cash_receipts WHERE order_id=? AND status='skipped'",(order_id,))
    # This records a teacher-confirmed external receipt; it is not an API issuance.
    c.execute("""INSERT INTO bank_cash_receipts
        (order_id,receipt_type,identifier,self_issued,status,approval,updated)
        VALUES(?,?,'',?,'external_recorded',?,?)""",(order_id,kind,int(self_issued),approval,time.time()))


def refund(c, order_id, amount):
    c.execute("""UPDATE bank_cash_receipts SET refund_amount=?,cancel_status='external_cancel_required',updated=?
        WHERE order_id=? AND status='external_recorded' AND cancel_status=''""",(amount,time.time(),order_id))
    c.execute("""UPDATE bank_cash_receipts SET refund_amount=?,cancel_status='queued',next_check=0
        WHERE order_id=? AND cancel_status='' AND status NOT IN ('skipped','waiting_payment','external_recorded')""",
        (amount, order_id))


def _api(path='', payload=None):
    key = os.environ.get('PAYSYNC_API_KEY', '').strip()
    if not key:
        raise RuntimeError('PaySync unavailable')
    req = Request(BASE + path, data=None if payload is None else json.dumps(payload, ensure_ascii=False).encode(),
                  headers={'Authorization': 'Bearer '+key, 'Content-Type': 'application/json', 'Accept': 'application/json'},
                  method='GET' if payload is None else 'POST')
    # HTTP failures may still have reached the provider. Never log the response or credentials.
    with urlopen(req, timeout=5) as res:
        result = json.loads(res.read(1024*1024))
    if result.get('code') != '10001':
        raise RuntimeError('PaySync request unsuccessful')
    return result.get('data')


def _id(value):
    return isinstance(value, str) and bool(re.fullmatch(r'crt_[A-Za-z0-9_-]{1,100}', value))


def _result(data, amount, kind, expected_id=None):
    if (not isinstance(data, dict) or not _id(data.get('id'))
            or (expected_id is not None and data.get('id') != expected_id)
            or data.get('status') not in STATES
            or data.get('kind') != kind or data.get('amount') != amount):
        raise RuntimeError('Unexpected receipt response')
    return data['id'], data['status'], str(data.get('ntsConfirmNum') or '')[:40]


def process_one(c, call=_api):
    """One bounded action; run only on authenticated production scheduler.
    All DB statements use autocommit; no network calls in a payment transaction.
    """
    if not configured():
        return False
    t = time.time()
    # A crashed worker is indistinguishable from a delivered request.
    c.execute("UPDATE bank_cash_receipts SET status='uncertain' WHERE status='submitting' AND updated<?", (t-120,))
    c.execute("UPDATE bank_cash_receipts SET cancel_status='uncertain' WHERE cancel_status='submitting' AND updated<?", (t-120,))
    r = c.execute("""SELECT b.*,p.amount,s.name,COALESCE(s.guest_contact_email,s.email) AS email
        FROM bank_cash_receipts b JOIN pass_orders p ON p.id=b.order_id
        JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
        LEFT JOIN students s ON s.id=p.student_id
        WHERE p.payment_method='bank' AND p.bank_reference IS NOT NULL AND p.amount>0
        AND p.status IN ('paid','refund_pending','refunded')
        AND b.next_check<=?
        AND (b.status IN ('queued','PENDING')
          OR (b.status='ISSUED' AND b.cancel_status='queued')
          OR b.cancel_status='PENDING'
          OR (b.status='ISSUED' AND b.self_issued=0 AND b.email_status='' AND b.refund_amount=0 AND s.id IS NOT NULL)
          OR (b.cancel_status='ISSUED' AND b.self_issued=0 AND b.cancel_email_status='' AND s.id IS NOT NULL))
        ORDER BY CASE WHEN b.status='queued' THEN 0 ELSE 1 END,b.next_check,b.updated LIMIT 1""", (t,)).fetchone()
    if not r:
        return False
    oid = r['order_id']
    if r['status']=='queued':
        # Copy only the data necessary for the receipt, then erase the raw number.
        payload = {'type':r['receipt_type'], 'selfIssued':bool(r['self_issued']), 'amount':r['amount']}
        if not r['self_issued']:
            payload['identifier'] = r['identifier']
        # Use the studio's stable display reference locally; API has no external reference field.
        # No buyer name is needed to issue a cash receipt.
        if c.execute("""UPDATE bank_cash_receipts SET status='submitting',identifier='',updated=?
            WHERE order_id=? AND status='queued'""", (t, oid)).rowcount != 1:
            return False
        try:
            provider, status, approval = _result(call('',payload),r['amount'],'ORIGINAL')
            c.execute("UPDATE bank_cash_receipts SET provider_id=?,status=?,approval=?,updated=?,next_check=? WHERE order_id=? AND status='submitting'",
                      (provider,status,approval,t,t+300,oid))
        except Exception:
            c.execute("UPDATE bank_cash_receipts SET status='uncertain',updated=? WHERE order_id=? AND status='submitting'", (t,oid))
        return True
    if r['status']=='PENDING' or r['cancel_status']=='PENDING':
        cancel = r['status']!='PENDING'
        field = 'cancel_status' if cancel else 'status'
        pid = r['cancel_id'] if cancel else r['provider_id']
        # GET is safe to retry; postpone before making the call.
        if c.execute("UPDATE bank_cash_receipts SET next_check=? WHERE order_id=? AND next_check<=?",(t+300,oid,t)).rowcount != 1:
            return False
        try:
            if not _id(pid):
                raise RuntimeError('Invalid provider id')
            _, status, approval = _result(call('/'+pid),r['refund_amount'] if cancel else r['amount'],'CANCELLATION' if cancel else 'ORIGINAL',pid)
            if cancel:
                c.execute("UPDATE bank_cash_receipts SET cancel_status=?,updated=? WHERE order_id=? AND cancel_status='PENDING'",(status,t,oid))
            else:
                c.execute("UPDATE bank_cash_receipts SET status=?,approval=?,updated=? WHERE order_id=? AND status='PENDING'",(status,approval,t,oid))
        except Exception:
            pass
        return True
    if r['cancel_status']=='queued' and r['status']=='ISSUED':
        if not _id(r['provider_id']) or not 0<r['refund_amount']<=r['amount']:
            c.execute("UPDATE bank_cash_receipts SET cancel_status='uncertain' WHERE order_id=?",(oid,))
            return True
        if c.execute("UPDATE bank_cash_receipts SET cancel_status='submitting',updated=? WHERE order_id=? AND cancel_status='queued'",(t,oid)).rowcount!=1:
            return False
        try:
            pid,status,_ = _result(call('/'+r['provider_id']+'/cancel',{'amount':r['refund_amount'],'reason':'거래 취소'}),r['refund_amount'],'CANCELLATION')
            c.execute("UPDATE bank_cash_receipts SET cancel_id=?,cancel_status=?,updated=?,next_check=? WHERE order_id=? AND cancel_status='submitting'",(pid,status,t,t+300,oid))
        except Exception:
            c.execute("UPDATE bank_cash_receipts SET cancel_status='uncertain',updated=? WHERE order_id=? AND cancel_status='submitting'",(t,oid))
        return True
    cancel = r['cancel_status']=='ISSUED'
    field = 'cancel_email_status' if cancel else 'email_status'
    pid = r['cancel_id'] if cancel else r['provider_id']
    if c.execute("UPDATE bank_cash_receipts SET "+field+"='claimed',updated=? WHERE order_id=? AND "+field+"=''",(t,oid)).rowcount!=1:
        return False
    try:
        email = r['email']
        if not _id(pid) or not isinstance(email,str) or not 3<len(email)<=100 or '@' not in email:
            raise RuntimeError('No email')
        call('/'+pid+'/send-email',{'email':email})
        state='sent'
    except Exception:
        state='uncertain'
    c.execute("UPDATE bank_cash_receipts SET "+field+"=? WHERE order_id=? AND "+field+"='claimed'",(state,oid))
    return True


def summary(c, order_id):
    r = c.execute(f"SELECT {','.join(SUMMARY_FIELDS)} FROM bank_cash_receipts WHERE order_id=?",
                  (order_id,)).fetchone()
    return dict(r) if r else None


def document(c, order_id, call=_api):
    r=c.execute("SELECT provider_id,status,self_issued FROM bank_cash_receipts WHERE order_id=?",(order_id,)).fetchone()
    if not r or r['self_issued'] or r['status'] not in ('ISSUED','CANCELED') or not _id(r['provider_id']):
        return None
    data=call('/'+r['provider_id']+'/urls')
    if not isinstance(data,dict):
        return None
    # Return only temporary HTTPS provider links; do not cache.
    from urllib.parse import urlsplit
    value=data.get('pdf')
    if not isinstance(value,str):
        return None
    u=urlsplit(value)
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.hostname not in ('popbill.linkhub.co.kr','www.popbill.com','popbill.com'):
        return None
    return value
