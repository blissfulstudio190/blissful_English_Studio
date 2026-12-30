"""Read-only study and attendance certificate projections.

The Flask route owns authentication, production-mode checks and the private
response headers. All queries here receive an already authenticated owner.
"""
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from studio_passes import pass_booking_allocations


KST = ZoneInfo('Asia/Seoul')
SUBJECT_OPTIONS = {
    'english': '',
    'conversation': '일상 영어회화 (English Conversation)',
    'business': '비즈니스 영어 (Business English)',
    'exam': '공인 영어시험 대비 (English Proficiency Test Preparation)',
    'other': '',
}


class CertificateError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def study_certificate_date(stamp):
    return datetime.fromtimestamp(stamp, KST).date().isoformat()


def eligible_orders(orders, current):
    """Only confirmed live purchases with a known, valid registration window."""
    stamp = current.timestamp()
    eligible = [
        row for row in orders
        if row['status'] == 'paid' and row['amount'] > 1
        and row['payment_live'] == 1 and row['paid_at'] and row['expires_at']
        and row['paid_at'] <= stamp and row['expires_at'] >= row['paid_at']
    ]
    return [dict(row, certificate_start=row['validity_start_at'] or row['paid_at'])
            for row in eligible]


def order_options(orders):
    return [
        dict(id=row['id'], duration=row['duration'], quantity=row['quantity'],
             start=study_certificate_date(row['certificate_start']),
             end=study_certificate_date(row['expires_at']))
        for row in orders
    ]


def require_contiguous_period(orders, start, end):
    """Reject any day in the requested range without registered coverage."""
    intervals = sorted(
        (max(start, study_certificate_date(row['certificate_start'])),
         min(end, study_certificate_date(row['expires_at'])))
        for row in orders
    )
    covered = date.fromisoformat(start) - timedelta(days=1)
    for left, right in intervals:
        if date.fromisoformat(left) > covered + timedelta(days=1):
            raise CertificateError('등록되지 않은 기간이 포함되어 있습니다.')
        covered = max(covered, date.fromisoformat(right))
    if covered < date.fromisoformat(end):
        raise CertificateError('등록되지 않은 기간이 포함되어 있습니다.')


def select_period(orders, requested_start, requested_end):
    try:
        start_date = date.fromisoformat(requested_start)
        end_date = date.fromisoformat(requested_end)
        if start_date > end_date:
            raise ValueError()
    except (ValueError, TypeError) as exc:
        raise CertificateError('유효한 수강기간을 선택해 주세요.') from exc
    start, end = start_date.isoformat(), end_date.isoformat()
    if (not orders
            or start < min(study_certificate_date(r['certificate_start']) for r in orders)
            or end > max(study_certificate_date(r['expires_at']) for r in orders)):
        raise CertificateError('등록된 수강기간 안에서 선택해 주세요.')
    selected = [r for r in orders if study_certificate_date(r['certificate_start']) <= end
                and study_certificate_date(r['expires_at']) >= start]
    if not selected:
        raise CertificateError('선택 기간에 등록된 수강권이 없습니다.', 404)
    require_contiguous_period(selected, start, end)
    return selected[0], start, end, {r['id'] for r in selected}


def select_order(orders, ident):
    order = next((r for r in orders if r['id'] == ident), None)
    if not order:
        raise CertificateError('발급 가능한 결제 완료 수강권을 선택해 주세요.', 404)
    return (order, study_certificate_date(order['certificate_start']),
            study_certificate_date(order['expires_at']), {ident})


def certificate_options(args):
    choice = args.get('attendance', '0')
    if choice not in ('0', '1'):
        raise CertificateError('Invalid certificate option.')
    subject = args.get('subject', 'english')
    if subject not in SUBJECT_OPTIONS:
        raise CertificateError('수강과목을 선택해 주세요.')
    detail = SUBJECT_OPTIONS[subject]
    if subject == 'other':
        detail = args.get('subject_detail', '').strip()
        if not 1 <= len(detail) <= 60 or any(
            unicodedata.category(ch).startswith('C') for ch in detail
        ):
            raise CertificateError('영어 수업의 세부 과목을 60자 이내로 입력해 주세요.')
    return choice == '1', detail


def allocation_share(row, eligible_ids):
    allocations = pass_booking_allocations(row)
    if not isinstance(allocations, list):
        raise ValueError()
    parts = [part for part in allocations if isinstance(part, list) and len(part) == 2]
    # A lesson booked with the returned half of a longer pass is still one whole lesson.
    units = sum(float(part[1]) for part in parts)
    return sum(float(part[1]) for part in parts if part[0] in eligible_ids) / units if units else 0


def certified_lessons(c, owner, start, end, current, eligible_ids):
    lessons = []
    for row in c.execute(
        "SELECT date,start,end,duration,status,pass_order,pass_allocations FROM bookings "
        "WHERE student_id=? AND date BETWEEN ? AND ? AND status IN ('paid','no_show') "
        "ORDER BY date,start,id", (owner, start, end)
    ):
        try:
            if datetime.fromisoformat(row['date']+'T'+row['end']).replace(tzinfo=KST) > current:
                continue
            share = allocation_share(row, eligible_ids)
            if share not in (0.5, 1):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        lessons.append(dict(date=row['date'], start=row['start'], end=row['end'],
                            duration=row['duration'], attended=row['status']=='paid', share=share))
    return lessons


def attendance_totals(lessons):
    attended = sum(1 for row in lessons if row['attended'])
    return dict(scheduled=len(lessons), attended=attended, absent=len(lessons)-attended,
                minutes=sum(row['duration'] for row in lessons if row['attended']),
                rate=round(attended*100/len(lessons), 1) if lessons else None,
                split=any(row['share'] < 1 for row in lessons))


def certificate_payload(c, account, current, orders, args, business_details):
    today = current.date().isoformat()
    orders = eligible_orders(orders, current)
    ident = args.get('order', '')
    requested_start = args.get('start', '')
    requested_end = args.get('end', '')
    period = bool(requested_start or requested_end)
    if not ident and not period:
        return dict(today=today, orders=order_options(orders))
    if period:
        order, start, end, eligible_ids = select_period(orders, requested_start, requested_end)
    else:
        order, start, end, eligible_ids = select_order(orders, ident)
    include_attendance, detail = certificate_options(args)
    common = dict(name=account['name'], issued=today,
                  issuer=[item for item in business_details() if item['label'] != '대표자명'],
                  instructor='', course='영어 (English)', subject_detail=detail,
                  start=start, end=end, duration=order['duration'], quantity=order['quantity'],
                  order=ident, include_attendance=include_attendance)
    if period:
        common.update(duration=None, quantity=None, order=None, registered_count=None, period=True)
    if not include_attendance and not period:
        return common
    lessons = certified_lessons(c, account['id'], start, end, current, eligible_ids)
    if period:
        common['registered_count'] = len(lessons)
    if include_attendance:
        common.update(attendance_totals(lessons))
    return common
