"""Serialize calendar events without Flask, sessions or database dependencies."""
from datetime import datetime, timezone
import hashlib


def render_calendar_feed(rows):
    def stamp(day,clock):
        return datetime.fromisoformat(day+'T'+clock).strftime('%Y%m%dT%H%M%S')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Blissful English Studio//Student calendar//EN','CALSCALE:GREGORIAN','METHOD:PUBLISH','X-WR-CALNAME:Blissful English Studio','X-WR-TIMEZONE:Asia/Seoul','REFRESH-INTERVAL;VALUE=DURATION:PT1H','X-PUBLISHED-TTL:PT1H',
        'BEGIN:VTIMEZONE','TZID:Asia/Seoul','BEGIN:STANDARD','DTSTART:19700101T000000','TZOFFSETFROM:+0900','TZOFFSETTO:+0900','TZNAME:KST','END:STANDARD','END:VTIMEZONE']
    for row in rows:
        try:
            start=stamp(row['date'],row['start']); end=stamp(row['date'],row['end'])
            created=datetime.fromtimestamp(row['created'] or 0,timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            modified=datetime.fromtimestamp(max(row['modified'],row['created'] or 0),timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        except (ValueError,TypeError,OverflowError): continue
        uid=hashlib.sha256(('calendar:'+row['id']).encode()).hexdigest()+'@blissful-studio'
        status='CANCELLED' if row['status'] in ('cancelled','no_show') else 'CONFIRMED'
        lines.extend(['BEGIN:VEVENT','UID:'+uid,'DTSTAMP:'+modified,'CREATED:'+created,'LAST-MODIFIED:'+modified,'SEQUENCE:'+str(row['revision']),'DTSTART;TZID=Asia/Seoul:'+start,'DTEND;TZID=Asia/Seoul:'+end,'SUMMARY:Blissful English Studio - English lesson','STATUS:'+status,'END:VEVENT'])
    lines.append('END:VCALENDAR')
    return '\r\n'.join(lines)+'\r\n'
