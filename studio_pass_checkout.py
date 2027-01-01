from studio_support import contact_support
import os
import secrets
import time

from flask import jsonify

import studio_card_invoices as card_invoices
import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
import studio_member_phone as member_phone
from studio_notification_state import INVOICE_REQUEST_PREFIX, record_teacher_notice
import studio_order_numbers as order_numbers
import studio_order_items as order_items
import studio_order_policy as order_policy
import studio_invoice_queue as invoice_queue
import studio_request_context as context
import studio_settings as settings
from studio_pass_catalog import SINGLE_PRICES
from studio_bank_matching import (
    bank_confirmed_predecessor, bank_history_matches, bank_match_name, bank_name_keys,
)
from studio_request_context import body, error, review_request


_ORDER_TYPES = {'bank': ('bank_', 'bank_pending'), 'card': ('card_', 'card_pending'),
                'toss': ('bundle_', 'pending')}


def check_purchase_method(x, method):
    bank, card = method == 'bank', method == 'card'
    if not isinstance(method, str) or method not in _ORDER_TYPES: return error('결제 방법을 선택해 주세요.')
    if bank and not checkout_policy.bank_enabled(): return error('계좌이체 결제를 이용할 수 없습니다.',503)
    if bank and x.get('order_before_transfer') is not True: return error('페이지를 새로고침하고 주문을 먼저 접수해 주세요.',409)
    if card and not checkout_policy.card_request_enabled(): return error('카드결제 주문 접수를 이용할 수 없습니다.',503)
    if not bank and not card and not checkout_policy.checkout_enabled(): return error('온라인 결제를 아직 이용할 수 없습니다.',503)


def trial_phone_eligibility(c, current):
    if not current['guest_trial'] and not current['phone_verified']: return error('체험 수강권 구매 전 휴대폰 인증을 완료해 주세요.',403)
    try: phone=member_phone.trial_phone(current['phone'])
    except ValueError: return error('휴대폰 인증을 완료해 주세요.',403)
    owner=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
    fresh_guest=bool(settings.GUEST_TRIAL_NO_SMS_ENABLED and current['guest_trial'] and not current['phone_verified'] and current['guest_contact_email'])
    if fresh_guest:
        if owner and owner['student_id'] != current['id']:
            return error(contact_support('체험 신청 가능 여부는'),409)
    elif not owner or owner['student_id'] != current['id']:
        return error('휴대폰 번호 연결을 확인해 주세요.',403)
    # Older members may have purchased before phone verification was introduced. Block duplicate purchases, not automatic record disclosure.
    for legacy in c.execute("SELECT DISTINCT s.phone FROM students s JOIN pass_orders p ON p.student_id=s.id WHERE s.id<>? AND p.status IN ('pending','bank_pending','card_pending','paid','demo','processing','review','refund_pending','refunded') AND p.amount>1",(current['id'],)):
        try: same=member_phone.trial_phone(legacy['phone'])==phone
        except ValueError: same=False
        if same: return error(contact_support('체험 신청 가능 여부는'),409)


def pending_card_order(c, owner, duration, quantity, amount, requested_phone, items=()):
    """Resume the newest matching invoice, including after an older request is declined."""
    order = c.execute(f"""SELECT p.id,p.created,j.state,j.recipient_phone,monitor.state AS payment_state,
               ({order_policy.UNPAID_CARD}) AS unpaid
        FROM pass_orders p LEFT JOIN card_invoice_jobs j ON j.order_id=p.id
        LEFT JOIN card_invoice_payments monitor ON monitor.order_id=j.order_id
        WHERE p.student_id=? AND p.payment_method='card' AND p.status='card_pending'
          AND p.duration=? AND p.quantity=? AND p.amount=? AND {order_items.ITEMS} IS ?
          AND NOT {order_policy.RELEASED_CARD}
        ORDER BY p.created DESC,p.rowid DESC LIMIT 1""",
        (owner, duration, quantity, amount, order_items.as_text(items))).fetchone()
    if not order:
        return None
    original = order['recipient_phone']
    if not order['unpaid'] or (requested_phone is not None and requested_phone != original):
        return error('같은 수강권의 미결제 주문이 있어요. 내 프로필의 구매 내역에서 기존 주문을 확인해 주세요.', 409)
    return jsonify(id=order['id'], amount=amount, status='card_pending', payment_method='card',
                   created=order['created'], request_state=None,
                   **invoice_queue.student_checkout_fields(order['state'], original[-4:] if original else None,
                                                           payment_state=order['payment_state']))


def trial_order_check(c, current, method, amount):
    if not review_request():
        denied = trial_phone_eligibility(c, current)
        if denied is not None:
            return denied
    owner = current['id']
    blocker = order_policy.trial_purchase_blocker(c, owner)
    if blocker == 'regular':
        return error('체험 수강권은 처음 수강할 때 정규 수강권을 구매하기 전에만 이용할 수 있습니다.',409)
    if order_policy.has_nontrial_booking(c, owner):
        return error('체험 수강권은 처음 수강할 때만 이용할 수 있습니다.',409)
    # Check all competing orders before resuming one. A declined cancellation
    # can leave more than one invoice open, even at the same timestamp.
    pending_status = _ORDER_TYPES[method][1]
    pending = order_policy.pending_trial_orders(c, owner)
    if blocker or any(row['status'] != pending_status or row['amount'] != amount for row in pending):
        return error('이미 체험 수강권을 구매했거나 확인 중입니다. 정규 수강권을 선택해 주세요.',409)
    if pending and method == 'toss':
        return jsonify(id=pending[0]['id'], amount=amount, status='pending', customerKey=pending[0]['customerKey'])


def pending_bank_order(c, current, n, q, amount, depositor, x, receipt_choice, items=()):
    existing_bank=c.execute("SELECT id,bank_auto,amount,duration,quantity,bank_depositor,created FROM pass_orders WHERE student_id=? AND status='bank_pending'",(current['id'],)).fetchone()
    if existing_bank:
        if existing_bank['bank_auto']==1 and existing_bank['amount']==amount and existing_bank['duration']==n and existing_bank['quantity']==q and order_items.stored(c,existing_bank['id'])==list(items) and bank_match_name(existing_bank['bank_depositor'])==bank_match_name(depositor):
            if checkout_policy.cash_receipts_enabled() and 'cash_receipt_type' in x:
                c.execute("DELETE FROM bank_cash_receipts WHERE order_id=? AND status='waiting_payment'",(existing_bank['id'],))
                cash_receipts.remember(c,existing_bank['id'],receipt_choice)
                c.commit()
            return jsonify(id=existing_bank['id'],amount=existing_bank['amount'],status='bank_pending',bankAccount=settings.BANK_ACCOUNT,bank_auto=existing_bank['bank_auto'],bank_depositor=existing_bank['bank_depositor'],created=existing_bank['created'])
        return error('입금 확인 대기 중인 주문이 있습니다. 기존 주문을 먼저 확인해 주세요.',409)
    if checkout_policy.bank_auto_enabled() and bank_name_conflict(c, current['id'], amount, depositor, time.time()):
        return error(contact_support('입금 확인이 겹칠 수 있는 다른 주문이 있습니다.'),409)


def place_order(c, current, x, method, n, q, test_pass, depositor, single=False, items=()):
    bank, card = method == 'bank', method == 'card'
    amount = sum(i['amount'] for i in items) if items else 1 if test_pass else (SINGLE_PRICES if single else settings.BUNDLE_PRICES)[n, q]
    if test_pass and (current['guest_trial'] or not checkout_policy.bank_test_allowed(c,current['id'])): return error('관리자가 허용한 테스트 계정만 구매할 수 있습니다.',403)
    receipt_choice=cash_receipts.choice(x,amount) if bank and checkout_policy.cash_receipts_enabled() else None
    automatic = card and card_invoices.automatic()
    if 'invoice_phone' in x and not automatic:
        return error('결제 방법을 다시 확인해 주세요.', 409)
    recipient = None
    if automatic:
        try:
            recipient = card_invoices.checkout_recipient(x, current['phone'])
        except ValueError:
            return error('청구서 받을 휴대전화 번호를 확인해 주세요.', 422)
    if q == 1 and not single and not items:
        existing = trial_order_check(c, current, method, amount)
        if existing is not None:
            return existing
    pending = None
    if card:
        pending = pending_card_order(c, current['id'], n, q, amount, recipient if 'invoice_phone' in x else None, items)
    elif bank:
        pending = pending_bank_order(c, current, n, q, amount, depositor, x, receipt_choice, items)
    if pending is not None:
        return pending
    return create_pass_order(c, current, method, n, q, amount, depositor, receipt_choice, recipient, items)


def create_pass_order(c, current, method, n, q, amount, depositor, receipt_choice, recipient, items=()):
    bank, card = method == 'bank', method == 'card'
    prefix, status = _ORDER_TYPES[method]
    ident = prefix + secrets.token_hex(16)
    cust = 'customer_' + secrets.token_hex(16) if method == 'toss' else None
    created=context.now().timestamp()
    display_number=order_numbers.new_order_display_number(c,current['english_first_name'],current['english_last_name'],created)
    c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,customerKey,paymentKey,created,display_number) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,current['id'],n,q,0,amount,status,cust,None,created,display_number))
    order_items.remember(c, ident, items)
    if bank:
        c.execute("UPDATE pass_orders SET payment_method='bank',bank_depositor=?,bank_auto=? WHERE id=?",(depositor,1,ident))
        cash_receipts.remember(c,ident,receipt_choice)
    on_close = None
    if card:
        c.execute("UPDATE pass_orders SET payment_method='card' WHERE id=?",(ident,))
        on_close = card_invoices.prepare_alert(c, ident, current, n, q, amount, created, recipient)
        # Only a new order reaches here. Resuming the same invoice cannot alert twice.
        request_key = INVOICE_REQUEST_PREFIX + ident
        record_teacher_notice(c, request_key, 'purchase', current['id'],
                              f'{display_number} · {order_items.label(items or [dict(duration=n, quantity=q)])} · {amount:,}원', created)
    c.execute('INSERT INTO purchase_consents VALUES(?,?,?)',(ident,settings.POLICY_VERSION,time.time()));c.commit()
    extra = {'bankAccount': settings.BANK_ACCOUNT, 'bank_auto': 1} if bank else {}
    if card:
        # Read the actual persisted job, not the callback: configuration
        # failure has an alert callback too, but no automatic invoice.
        job = c.execute("SELECT state,recipient_phone FROM card_invoice_jobs WHERE order_id=?",(ident,)).fetchone()
        extra.update(invoice_queue.student_checkout_fields(job['state'] if job else None,
                     job['recipient_phone'][-4:] if job and job['recipient_phone'] else None))
    response = jsonify(id=ident, amount=amount, status=status, customerKey=cust, payment_method=method,
                       created=created, **extra)
    if on_close:
        response.call_on_close(on_close)
    if card:
        from studio_notification_dispatch import attach_committed_teacher_notices
        return attach_committed_teacher_notices(response, (request_key,))
    return response


def bank_name_conflict(c, owner, amount, name, created, exclude=None):
    # Historical names reserve a possible collision but never authorize a payment.
    keys = None
    normalized = bank_match_name(name)
    rows = c.execute('''SELECT p.id, p.student_id, p.bank_depositor, p.status, p.created,
                        p.bank_auto, p.bank_reference, a.paid_at, a.live AS paid_live, h.digest
        FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id
        LEFT JOIN bankapi_prior_names h ON h.order_id=p.id
        WHERE p.payment_method='bank' AND p.amount=? AND (p.status='bank_pending' OR p.created>=?)
        AND (? IS NULL OR p.id<>?)''', (amount, time.time()-86400, exclude, exclude))
    for prior in rows:
        if (prior['student_id'] == owner and prior['status'] == 'bank_rejected'
                and not prior['bank_reference'] and prior['paid_at'] is None):
            continue
        if bank_match_name(prior['bank_depositor']) == normalized:
            if bank_confirmed_predecessor(prior, owner, created):
                continue
            return True
        if prior['digest'] is None:
            continue
        # Expanding legacy case variants is necessary only for saved digests.
        if keys is None:
            keys = bank_name_keys(name, os.environ.get('BANKAPI_RELAY_TOKEN', '').strip())
        if bank_history_matches({prior['digest']}, keys):
            return True
    return False


def purchase():
    try:
        x = body()
        method = x.get('method', 'toss')
        denied = check_purchase_method(x, method)
        if denied is not None:
            return denied
        bank = method == 'bank'
        depositor=str(x.get('depositor','')).strip() if bank else ''
        if bank and not 1<=len(depositor)<=60: return error('입금자명을 입력해 주세요.')
        items=order_items.requested(x.get('items')) or []
        if items: x={**x,'duration':items[0]['duration'],'quantity':items[0]['quantity'],'single':True}
        n=int(x.get('duration',0)); q=int(x.get('quantity',0))
        test_pass=x.get('bank_test_pass') is True
        if test_pass and (not bank or n not in (25,50,100) or q!=4): return error('테스트 수강권을 확인해 주세요.')
        single=x.get('single') is True
        if single and test_pass: return error('테스트 수강권을 확인해 주세요.')
        if (n,q) not in (SINGLE_PRICES if single else settings.BUNDLE_PRICES): return error('수강권을 선택해 주세요.')
        with context.db() as c:
            # Read eligibility once under the same lock as duplicate detection and insertion.
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            if account['guest_trial'] and (single or (n,q)!=(50,1)): return error('비회원은 50분 체험 수강권만 구매할 수 있습니다.',403)
            if x.get('policy_version')!=settings.POLICY_VERSION or x.get('accept') is not True or account['policy_version']!=settings.POLICY_VERSION: return error('이용약관과 환불규정에 동의해 주세요.',403)
            return place_order(c, account, x, method, n, q, test_pass, depositor, single, items)
    except (ValueError,TypeError) as e:
        return error(str(e))


def register_routes(app):
    app.post('/api/passes/purchase')(purchase)
    app.get('/api/macrodroid/invoice')(card_invoices.invoice_details)
    app.post('/api/macrodroid/invoice/<event>')(card_invoices.device_event)
    card_invoices.start_worker()
