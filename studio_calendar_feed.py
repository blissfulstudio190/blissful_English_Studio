"""Serialize calendar events without Flask, sessions or database dependencies."""
from datetime import datetime, timezone
from io import StringIO
import hashlib

CALENDAR_HEADER = '\r\n'.join((
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Blissful English Studio//Personal calendar//EN',
    'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:Blissful English Studio', 'X-WR-TIMEZONE:Asia/Seoul',
    'REFRESH-INTERVAL;VALUE=DURATION:PT1H', 'X-PUBLISHED-TTL:PT1H', 'BEGIN:VTIMEZONE', 'TZID:Asia/Seoul',
    'BEGIN:STANDARD', 'DTSTART:19700101T000000', 'TZOFFSETFROM:+0900', 'TZOFFSETTO:+0900', 'TZNAME:KST',
    'END:STANDARD', 'END:VTIMEZONE', '',
))


def render_calendar_feed(rows):
    # Consume the cursor before its private connection closes. Only the finished feed
    # is retained by Flask. Stable UIDs and revision numbers let subscribers update
    # existing lessons when their times or cancellation status change.
    output = StringIO()
    output.write(CALENDAR_HEADER)
    for row in rows:
        try:
            start = datetime.fromisoformat(f"{row['date']}T{row['start']}")
            end = datetime.fromisoformat(f"{row['date']}T{row['end']}")
            created = row['created'] or 0
            modified = datetime.fromtimestamp(max(row['modified'], created), timezone.utc)
            created = datetime.fromtimestamp(created, timezone.utc)
        except (ValueError, TypeError, OverflowError):
            continue
        uid = hashlib.sha256(f"calendar:{row['id']}".encode()).hexdigest()
        status = 'CANCELLED' if row['status'] in ('cancelled','no_show') else 'CONFIRMED'
        stamp = modified.strftime('%Y%m%dT%H%M%SZ')
        output.write(f'BEGIN:VEVENT\r\nUID:{uid}@blissful-studio\r\nDTSTAMP:{stamp}\r\n'
                     f'CREATED:{created:%Y%m%dT%H%M%SZ}\r\nLAST-MODIFIED:{stamp}\r\n'
                     f'SEQUENCE:{row["revision"]}\r\nDTSTART;TZID=Asia/Seoul:{start:%Y%m%dT%H%M%S}\r\n'
                     f'DTEND;TZID=Asia/Seoul:{end:%Y%m%dT%H%M%S}\r\nSUMMARY:Blissful English Studio - English lesson\r\n'
                     f'STATUS:{status}\r\nEND:VEVENT\r\n')
    output.write('END:VCALENDAR\r\n')
    return output.getvalue()
