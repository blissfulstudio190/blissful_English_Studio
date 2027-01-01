"""Pass validity and allocation rules. Callers own the database transaction.

Shared by student booking, teacher booking, refunds and rescheduling.
No Flask request, session or global database dependencies.
"""
from studio_support import CUSTOMER_SUPPORT
import json
import math
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from studio_pass_catalog import (
    BUNDLE_EXPIRY_WEEKS, GRANT_EXPIRY_WEEKS, TRIAL_WEEKS, is_single_sale, regular_weeks,
)

KST = ZoneInfo('Asia/Seoul')

def install_paid_pass_window(c):
    """Only new payment records activate the cap. Never backfill earlier purchases."""
    # The payment row is written after issuance, in the same transaction.
    # Keep the original ceiling separate from the reschedulable first lesson.
    # Trials have no validity_weeks, so any quantity with them is a regular pass.
    c.execute('DROP TRIGGER IF EXISTS paid_pass_window_v1')
    c.execute("""CREATE TRIGGER IF NOT EXISTS paid_pass_window_v2
        AFTER INSERT ON accounting_payments
        BEGIN
          UPDATE pass_orders
             SET validity_deadline = NEW.paid_at + 7 * 86400,
                 validity_start_at = NEW.paid_at + 7 * 86400,
                 expires_at = NEW.paid_at + (1 + validity_weeks) * 7 * 86400
           WHERE id = NEW.order_id AND status = 'paid' AND amount > 1
             AND validity_weeks IS NOT NULL
             AND validity_deadline IS NULL AND validity_start_at IS NULL AND expires_at IS NULL;
        END""")

def expiry_at(n,issued=None,trial=False,quantity=None):
    if n not in GRANT_EXPIRY_WEEKS: return None
    weeks=TRIAL_WEEKS if trial else BUNDLE_EXPIRY_WEEKS[quantity] if quantity is not None else GRANT_EXPIRY_WEEKS[n]
    return (time.time() if issued is None else issued)+weeks*7*86400

def issued_pass_validity(n,amount,quantity,issued=None):
    """Initial duration. Payment recording caps regular starts. Grants stay uncapped."""
    if amount==0: return None,GRANT_EXPIRY_WEEKS.get(n)
    if amount!=1 and (quantity>1 or is_single_sale(n,quantity,amount)): return None,regular_weeks(quantity)
    return expiry_at(n,issued=issued,trial=quantity==1,quantity=quantity),None

def pass_booking_allocations(r):
    return json.loads(r['pass_allocations']) if r['pass_allocations'] else [[r['pass_order'],1]]

def active_pass_bookings(c, order, now):
    """Upcoming and ongoing lessons can be split across multiple passes."""
    rows = c.execute("""SELECT * FROM bookings WHERE student_id=?
        AND status IN ('paid','demo','pending','processing','review')
        AND (date || 'T' || end)>?""", (order['student_id'], now.strftime('%Y-%m-%dT%H:%M')))
    for booking in rows:
        if any(oid == order['id'] for oid, _ in pass_booking_allocations(booking)):
            yield booking


def pass_lesson_start(d,s):
    return datetime.fromisoformat(str(d)+'T'+s).replace(tzinfo=KST).timestamp()

def pass_linked_lessons(c,order,exclude=None):
    return [r for r in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo','no_show')",(order['student_id'],))
            if r['id']!=exclude and any(oid==order['id'] for oid,_ in pass_booking_allocations(r))]

def pass_window(c,order,start=None,exclude=None,stamp=None):
    """Project a window from the earliest lesson, never from the booking request timestamp."""
    stamp=time.time() if stamp is None else stamp
    anchor=order['validity_start_at']; weeks=order['validity_weeks']
    if not weeks or (anchor is not None and anchor<=stamp):
        return anchor,order['expires_at'],True
    if start is None and exclude is None:
        return anchor,order['expires_at'],True
    lessons=pass_linked_lessons(c,order,exclude)
    starts=[pass_lesson_start(r['date'],r['start']) for r in lessons]
    if start is not None: starts.append(start)
    if order['validity_deadline'] is not None:
        starts.append(order['validity_deadline'])
    if not starts: return None,None,True
    anchor=min(starts); expiry=anchor+weeks*7*86400
    return anchor,expiry,all(lesson_end(r['date'],r['start'],r['duration'])<=expiry for r in lessons)

def refresh_pass_windows(c,booking):
    for oid,_ in pass_booking_allocations(booking):
        order=c.execute('SELECT * FROM pass_orders WHERE id=? AND student_id=?',(oid,booking['student_id'])).fetchone()
        if not order or not order['validity_weeks']: continue
        if order['validity_start_at'] is not None and order['validity_start_at']<=time.time(): continue
        # Exclude the old version and include the current version, if still confirmed.
        current=c.execute('SELECT * FROM bookings WHERE id=?',(booking['id'],)).fetchone()
        start=pass_lesson_start(current['date'],current['start']) if current and current['status'] in ('paid','demo','no_show') else None
        anchor,expiry,valid=pass_window(c,order,start,booking['id'])
        if not valid: raise ValueError('수강권 유효기간 내에 모든 예약 수업이 포함되어야 합니다.')
        c.execute('UPDATE pass_orders SET validity_start_at=?,expires_at=? WHERE id=?',(anchor,expiry,oid))

def lesson_end(d,s,n):
    return (datetime.fromisoformat(str(d)+'T'+s).replace(tzinfo=KST)+timedelta(minutes=n)).timestamp()

def usable_orders(c,owner,n,status,until=None,length=None):
    stamp=time.time(); cutoff=max(stamp,until or 0)
    rows=c.execute('SELECT * FROM pass_orders WHERE student_id=? AND duration=? AND remaining>0 AND amount<>1 AND status=? ORDER BY expires_at IS NULL,expires_at,created,id',(owner,n,status)).fetchall()
    start=until-(length or n)*60 if until is not None else None
    return [r for r in rows if (window:=pass_window(c,r,start,stamp=stamp))[2] and (window[1] is None or window[1]>=cutoff)]

def has_leftover_half(order):
    """A late cancellation returned half of this pass. Whole passes are never split."""
    return order['remaining']*2%2==1

def leftover_orders(c,owner,n,status,until=None):
    """Half of a pass twice as long is one n-minute lesson."""
    return [r for r in usable_orders(c,owner,2*n,status,until,n) if has_leftover_half(r)]

def lesson_orders(c,owner,n,status,until=None,chosen=None):
    """Passes for one lesson and the units it takes, whichever expires first.

    A matching pass goes first when a returned half would not run out any sooner.
    A chosen pass must cover the lesson by itself.
    """
    orders=usable_orders(c,owner,n,status,until); half=leftover_orders(c,owner,n,status,until)
    if chosen:
        whole=[o for o in orders if o['id']==chosen and o['remaining']>=1]
        return (whole,1) if whole else ([o for o in half if o['id']==chosen],0.5)
    half=half[:1]
    if sum(o['remaining'] for o in orders)<1: return half,0.5
    if half and (half[0]['expires_at'] or math.inf)<(orders[0]['expires_at'] or math.inf): return half,0.5
    return orders,1

def allocations_valid(c,r,d,s):
    if not r['pass_order']: return True
    end=lesson_end(d,s,r['duration'])
    for oid,_ in pass_booking_allocations(r):
        o=c.execute('SELECT * FROM pass_orders WHERE id=? AND student_id=?',(oid,r['student_id'])).fetchone()
        if not o: return False
        _,expiry,valid=pass_window(c,o,pass_lesson_start(d,s),r['id'])
        if not valid or (expiry is not None and expiry<end): return False
    return True

def debit_pass(c,owner,n,status,until=None,chosen=None):
    orders,left=lesson_orders(c,owner,n,status,until,chosen)
    if not orders: raise ValueError('You need one full matching pass valid through the lesson end.')
    alloc=[]
    for o in orders:
        take=min(left,o['remaining'])
        anchor,expiry,valid=pass_window(c,o,until-n*60 if until is not None else None)
        if not valid: raise ValueError('Invalid pass validity window.')
        c.execute('UPDATE pass_orders SET remaining=remaining-?,validity_start_at=?,expires_at=? WHERE id=?',(take,anchor,expiry,o['id']))
        alloc.append([o['id'],take]);left-=take
        if not left: break
    return alloc

def refund_units(r,fraction):
    # Credit the first allocation(s) up to the refund amount. Half a pass is the smallest unit,
    # so a lesson booked with a half returns that half or nothing.
    returned=fraction*sum(used for _,used in pass_booking_allocations(r))
    return returned if returned>=0.5 else 0


def refund_pass(c,r,fraction):
    alloc=pass_booking_allocations(r)
    returned=refund_units(r,fraction)
    if not returned: return 0
    left=returned
    for oid,used in alloc:
        amount=min(left,used)
        if not amount: break
        changed=c.execute("UPDATE pass_orders SET remaining=remaining+? WHERE id=? AND student_id=? AND duration>=? AND remaining+?<=quantity AND status IN ('paid','demo')",(amount,oid,r['student_id'],r['duration'],amount))
        if changed.rowcount!=1: raise ValueError(f'Pass balance needs reconciliation. Contact {CUSTOMER_SUPPORT}.')
        left-=amount
    if left: raise ValueError(f'Pass balance needs reconciliation. Contact {CUSTOMER_SUPPORT}.')
    return returned
