"""One weekly schedule policy for students and teachers, in studio time."""
from datetime import timedelta

import studio_request_context as context


def weekly_dates(first, count):
    if type(count) is not int or not 1 <= count <= 13:
        raise ValueError('예약 횟수를 확인해 주세요.')
    dates = [first + timedelta(weeks=i) for i in range(count)]
    if dates[-1] > context.now().date() + timedelta(days=90):
        raise ValueError('90일 이내의 날짜만 예약할 수 있습니다.')
    return dates
