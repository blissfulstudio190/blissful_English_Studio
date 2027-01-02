"""Allocate paid lesson value and report remaining, booked and expired passes."""
from decimal import Decimal

from studio_accounting_validation import won
from studio_passes import pass_booking_allocations

def prepare_passes(orders, manual_funding=None, manual_units=None):
    pending = 0
    for order in orders:
        amount = (manual_funding or {}).get(order['id'], 0)
        if order['source'] not in ('live','legacy') and not amount:
            continue
        if amount and order['source'] == 'excluded':
            order.update(funded_amount=amount, source='manual', funded_units=(manual_units or {}).get(order['id'],order['quantity']))
        if order['status'] == 'refund_pending':
            pending += 1
        if order['quantity'] > 0:
            order.update(unit=Decimal(order.get('funded_amount',order['amount'])) / Decimal(str(order.get('funded_units',order['quantity']))),
                         reserved=Decimal(0), earned=Decimal(0), noshow=Decimal(0))
    return pending


def allocate_lesson(booking, by_id, ended):
    try: alloc=pass_booking_allocations(booking)
    except (TypeError,ValueError): return Decimal(0)
    booking_value=Decimal(0)
    for oid,fraction in alloc:
        r=by_id.get(oid)
        if not r or 'unit' not in r: continue
        value=r['unit']*Decimal(str(fraction))
        if ended:
            r['earned']+=value
            if booking['status']=='no_show': r['noshow']+=value
            booking_value+=value
        elif r['status'] in ('paid','refund_pending'): r['reserved']+=value
    return booking_value


def lesson_totals(c, by_id, current, start, end, comparison):
    earned = noshow = minutes = 0
    students = set()
    current_minute = current.strftime('%Y-%m-%dT%H:%M')
    for b in c.execute("SELECT id,student_id,date,end,duration,status,pass_order,pass_allocations FROM bookings WHERE status IN ('paid','no_show') AND pass_order IS NOT NULL"):
        ended=b['date']+'T'+b['end']<=current_minute
        if not ended and b['status']=='no_show': continue
        booking_value = allocate_lesson(b, by_id, ended)
        if comparison and ended and comparison['start'] <= b['date'] <= comparison['end']:
            comparison['totals']['ended'] += booking_value
        if ended and start <= b['date'] <= end and booking_value:
            earned+=booking_value
            if b['status']=='no_show': noshow+=booking_value
            else:
                minutes+=b['duration']
                if b['student_id']: students.add(b['student_id'])
    return earned, noshow, minutes, students


def pass_balances(orders, current):
    unused = reserved = expired = 0
    pass_rows = []
    outstanding_minutes=Decimal(0); expiring_minutes=Decimal(0); expiring_value=Decimal(0)
    for r in orders:
        if 'unit' not in r: continue
        active=r['status'] in ('paid','refund_pending')
        remaining=r['unit']*Decimal(str(max(0,r['remaining']))) if active else Decimal(0)
        is_expired=bool(r['expires_at'] and r['expires_at']<current.timestamp())
        if is_expired: expired+=remaining
        else:
            unused+=remaining
            if active and r['quantity']>0:
                outstanding_minutes+=Decimal(str(max(0,r['remaining'])))*r['duration']
                if r['expires_at'] and r['expires_at']<=current.timestamp()+7*86400:
                    expiring_minutes+=Decimal(str(max(0,r['remaining'])))*r['duration']
                    expiring_value+=remaining
        if r['unit']>0: outstanding_minutes+=r['reserved']/r['unit']*r['duration']
        reserved+=r['reserved']
        gap=Decimal(r.get('funded_amount',r['amount'])-r['refunded'])-remaining-r['reserved']-r['earned']
        pass_rows.append(dict(id=r['id'],name=r['student_name'] or 'Former student',duration=r['duration'],quantity=r.get('funded_units',r['quantity']),remaining=r['remaining'],status=r['status'],source=r['source'],unbooked=won(remaining),reserved=won(r['reserved']),ended=won(r['earned']),expired=is_expired,expires_at=r['expires_at'],gap=won(gap)))
    return pass_rows, unused, reserved, expired, outstanding_minutes, expiring_minutes, expiring_value
