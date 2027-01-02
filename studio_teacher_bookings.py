import json
import math
import secrets
import time
from datetime import datetime

from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_accounting_reconcile as reconciliation
import studio_checkout_policy as checkout_policy
import studio_request_context as context
import studio_settings as settings
from studio_items import studio_text
from studio_lesson_series import weekly_dates
from studio_passes import debit_pass, issued_pass_validity, leftover_orders, lesson_end, lesson_orders, usable_orders
from studio_request_context import error, parse_date, teacher_required
from studio_schedule import hm, lesson_location, mins


def studio_grant(c,owner,n,q,reason):
    ident='grant_'+secrets.token_hex(16)
    c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,customerKey,paymentKey,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,owner,n,math.ceil(q),q,0,'paid' if checkout_policy.real_pass_mode() else 'demo',None,None,time.time()))
    expiry,weeks=issued_pass_validity(n,0,math.ceil(q))
    c.execute('UPDATE pass_orders SET expires_at=?,validity_weeks=? WHERE id=?',(expiry,weeks,ident))
    c.execute('INSERT INTO pass_adjustments VALUES(?,?,?,?,?,?)',(secrets.token_hex(16),owner,n,q,reason,time.time()))
    c.execute('INSERT INTO accounting_grant_units VALUES(?,?)',(ident,q))
    return ident


def studio_completed(c,owner,booking=None,regular=False):
    for r in c.execute("SELECT b.*,p.amount AS order_amount,p.quantity AS order_quantity FROM bookings b LEFT JOIN pass_orders p ON b.pass_order=p.id WHERE b.student_id=? AND b.status IN ('paid','demo')",(owner,)):
        if booking and r['id']!=booking: continue
        if regular and not (r['order_amount'] and r['order_quantity'] in (4,8)): continue
        if datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=settings.KST)<=context.now(): return True
    return False


def without_passes(c, owner, status, lesson):
    """A student holding any usable pass, or a returned half that fits this lesson, must be booked with it."""
    return not leftover_orders(c, owner, lesson, status) and not any(sum(r['remaining'] for r in usable_orders(c, owner, duration, status)) >= 1
                   for duration in settings.PRICES)


def teacher_manual_booking(c, owner, target, data):
    # The caller holds BEGIN IMMEDIATE through all allocations and inserts.
    dates = weekly_dates(parse_date(data.get('date','')), data.get('repeat_count', 1))
    if len(dates) > 1 and (owner.startswith('trialguest_') or c.execute(
            'SELECT 1 FROM student_invitations WHERE student_id=? AND activated_at IS NULL', (owner,)).fetchone()):
        raise ValueError('체험 또는 가입 대기 학생은 한 번에 한 수업만 예약할 수 있어요.')
    for day in dates:
        try:
            _insert_lesson(c, owner, target, data, day)
        except ValueError as exc:
            if len(dates) == 1:
                raise
            raise ValueError(f'{day} · {exc} 전체 예약이 취소되었습니다.') from exc


def _insert_lesson(c, owner, target, data, day):
    duration = int(data.get('duration',0))
    start = data.get('start','')
    minute = mins(start)
    start_time = datetime.fromisoformat(f'{day}T{start}').replace(tzinfo=settings.KST)
    if duration not in settings.PRICES or minute % 30 or start_time <= context.now():
        raise ValueError('Choose a valid future slot.')
    if start not in context.slots(c, day, duration, lead=0):
        raise ValueError('Time unavailable.')
    invited = c.execute('SELECT 1 FROM student_invitations WHERE student_id=? AND activated_at IS NULL', (owner,)).fetchone()
    status = 'paid' if checkout_policy.real_pass_mode() else 'demo'
    if data.get('without_pass') is True and not invited and not without_passes(c, owner, status, duration):
        raise ValueError('사용 가능한 수강권이 있습니다. 학생을 다시 선택해 주세요.')
    allocations = [] if invited or data.get('without_pass') is True else debit_pass(
        c, owner, duration, status, lesson_end(day,start,duration))
    mode = booking_slots.checked_lesson_mode(data.get('lesson_mode','in_person'))
    location = lesson_location(c, day, mode, data.get('lesson_location'))
    c.execute("""INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,status,created,
                 student_id,pass_order,pass_allocations,lesson_mode,lesson_location) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              ('lesson_'+secrets.token_hex(16), str(day), start, hm(minute+duration), duration, 0, target['name'],
               target['email'], target['phone'], 'Studio booking', status, time.time(), owner,
               allocations[0][0] if allocations else None, json.dumps(allocations), mode, location))


def half_steps(value):
    """Late cancellations return half a pass, so balances and adjustments move in steps of 0.5."""
    amount = float(value)
    if not (amount * 2).is_integer():
        raise ValueError('수강권은 0.5회 단위로 조정할 수 있습니다.')
    return int(amount) if amount.is_integer() else amount


def teacher_pass_adjustment(c, owner, data):
    """Return the change with the balance around it, so a message can show both."""
    duration = int(data.get('duration',0))
    delta = half_steps(data.get('delta',0))
    reason = studio_text(data, 'reason', 200, required=False) or 'Manual pass adjustment'
    if duration not in settings.PRICES or delta == 0 or abs(delta) > 100:
        raise ValueError('Invalid adjustment.')
    orders = usable_orders(c, owner, duration, 'paid' if checkout_policy.real_pass_mode() else 'demo')
    before = sum(order['remaining'] for order in orders)
    change = dict(duration=duration, delta=delta, before=before, after=before+delta)
    if delta > 0:
        state=data.get('financial_state') or 'unreviewed'
        if state not in reconciliation.GRANT_STATES:
            raise ValueError('Invalid issuance reason.')
        ident=studio_grant(c, owner, duration, delta, reason)
        if state!='unreviewed' and checkout_policy.real_pass_mode():
            reconciliation.event(c,'classification',ident,'',state,0,reason,context.now())
        return change
    remaining = -delta
    if before < remaining:
        raise ValueError('Not enough unused passes.')
    for order in orders:
        take = min(remaining, order['remaining'])
        c.execute('UPDATE pass_orders SET remaining=remaining-? WHERE id=?', (take,order['id']))
        remaining -= take
        if not remaining:
            break
    c.execute('INSERT INTO pass_adjustments VALUES(?,?,?,?,?,?)', (secrets.token_hex(16),owner,duration,delta,reason,time.time()))
    return change


def register_routes(app):
    @app.get('/api/admin/manual-slots')
    @teacher_required('Admin access required.')
    def admin_manual_slots():
        try:
            d=parse_date(request.args.get('date','')); n=int(request.args.get('duration','0')); owner=request.args.get('owner','')
            if n not in settings.PRICES: raise ValueError('Invalid duration.')
            with context.db() as c:
                context.expire(c)
                if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Choose a student.',404)
                status='paid' if checkout_policy.real_pass_mode() else 'demo'
                invited=bool(c.execute('SELECT 1 FROM student_invitations WHERE student_id=? AND activated_at IS NULL',(owner,)).fetchone())
                passless=invited or without_passes(c,owner,status,n)
                return jsonify(slots=[s for s in context.slots(c,d,n,lead=0) if passless or lesson_orders(c,owner,n,status,lesson_end(d,s,n))[0]])
        except (ValueError,TypeError) as e: return error(str(e))
