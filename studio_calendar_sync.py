import fcntl
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from flask import jsonify, request, session

import studio_request_context as context
import studio_settings as settings
from studio_request_context import error, lesson_location_text, review_request, teacher_required
from studio_web import app


# Google Calendar: a durable outbox, deterministic event IDs, and best-effort retries.
GOOGLE_CALENDAR_ID=os.environ.get('GOOGLE_CALENDAR_ID','').strip()
GOOGLE_CLIENT_ID=os.environ.get('GOOGLE_CALENDAR_CLIENT_ID','').strip()
GOOGLE_CLIENT_SECRET=os.environ.get('GOOGLE_CALENDAR_CLIENT_SECRET','').strip()
GOOGLE_REFRESH_TOKEN=os.environ.get('GOOGLE_CALENDAR_REFRESH_TOKEN','').strip()


def google_calendar_enabled():
    # The teacher's calendar is independent of payment and optional learning integrations.
    return bool(settings.PUBLIC and GOOGLE_CALENDAR_ID and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN and not settings.STAGING and not settings.REVIEW_MODE and not review_request())


def google_access_token():
    data=urlencode({'client_id':GOOGLE_CLIENT_ID,'client_secret':GOOGLE_CLIENT_SECRET,'refresh_token':GOOGLE_REFRESH_TOKEN,'grant_type':'refresh_token'}).encode()
    req=Request('https://oauth2.googleapis.com/token',data=data,headers={'Content-Type':'application/x-www-form-urlencoded'},method='POST')
    with urlopen(req,timeout=4) as response: return json.loads(response.read(65536))['access_token']


def google_event_id(ident): return 'blissful'+hashlib.sha256(ident.encode()).hexdigest()


def google_event_payload(r):
    online=r['lesson_mode']=='online'
    loc=lesson_location_text(r)
    event={'id':google_event_id(r['id']),'summary':'Blissful · '+(r['name'] or 'Student')+' · '+loc,
      'start':{'dateTime':r['date']+'T'+r['start']+':00+09:00','timeZone':'Asia/Seoul'},
      'end':{'dateTime':r['date']+'T'+r['end']+':00+09:00','timeZone':'Asia/Seoul'},'location':r['meeting_url'] if online and r['meeting_url'] else loc,
      'visibility':'private','description':'Blissful English Studio · '+str(r['duration'])+' min'+((' · Absent' if r['attendance']=='absent' else ' · No show') if r['status']=='no_show' else ''),
      'extendedProperties':{'private':{'blissfulBookingId':r['id']}}}
    return event


def google_event_request(token,method,ident=None,payload=None):
    url='https://www.googleapis.com/calendar/v3/calendars/'+quote(GOOGLE_CALENDAR_ID,safe='')+'/events'+('/'+google_event_id(ident) if ident else '')+'?sendUpdates=none'
    req=Request(url,data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method=method)
    with urlopen(req,timeout=4) as response: return response.status


def google_sync_one(token,ident,r):
    if not r or not r['student_id'] or r['status'] not in ('paid','demo','no_show'):
        try: google_event_request(token,'DELETE',ident)
        except HTTPError as e:
            if e.code not in (404,410): raise
        return
    payload=google_event_payload(r)
    # Insert with stable ID; update on conflict. Retrying cannot create a second event.
    try: google_event_request(token,'POST',payload=payload)
    except HTTPError as e:
        if e.code!=409: raise
        google_event_request(token,'PATCH',ident,payload={k:v for k,v in payload.items() if k!='id'})


# Automatic authorization rejection is not a transient booking failure.
# A manual Retry can bypass this process-local cooldown after reauthorization.
_calendar_retry_after=0.0


def google_authorization_failure(exc):
    if isinstance(exc,HTTPError):
        # Never record Google's free-form error_description or response body:
        # it can contain account or credential information. Only known OAuth
        # error names are permitted in logs, the durable outbox, and admin UI.
        code=''
        try:
            candidate=json.loads(exc.read(8192)).get('error')
            if isinstance(candidate,str) and candidate in {
                'invalid_grant','invalid_client','unauthorized_client','invalid_request',
                'invalid_scope','unsupported_grant_type','access_denied','admin_policy_enforced',
                'temporarily_unavailable','server_error',
            }:
                code=candidate
        except (OSError,ValueError,AttributeError,TypeError):
            pass
        detail='HTTP '+str(exc.code)+('; '+code if code else '')
        if exc.code in (400,401,403):
            action=('reconnect Google Calendar' if code=='invalid_grant' else
                    'check Google OAuth client credentials' if code in ('invalid_client','unauthorized_client') else
                    'check Google OAuth configuration')
            return ('Google authorization rejected ('+detail+'); '+action,300)
        return ('Google authorization failed ('+detail+')',60)
    return ('Google authorization failed (network/configuration)',60)


def sync_google_calendar(limit=13,seconds=10,force=False):
    global _calendar_retry_after
    if not google_calendar_enabled(): return {'enabled':False,'synced':0}
    # Coordinate workers without holding a database write lock during network calls.
    count=0
    deadline=time.monotonic()+seconds
    with open(Path(settings.DB).resolve().parent/'.calendar-sync.lock','a+b') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return {'enabled':True,'synced':0,'busy':True}
        if not force and time.monotonic()<_calendar_retry_after:
            return {'enabled':True,'synced':0,'failed':True,'retry_pending':True}
        with context.db(settings.DB) as c:
            queue=c.execute('SELECT * FROM calendar_outbox WHERE synced<revision ORDER BY touched,booking_id LIMIT ?',(limit,)).fetchall()
        if not queue: return {'enabled':True,'synced':0}
        try: token=google_access_token()
        except Exception as e:
            reason,cooldown=google_authorization_failure(e)
            _calendar_retry_after=time.monotonic()+cooldown
            with context.db(settings.DB) as c: c.execute('UPDATE calendar_outbox SET error=? WHERE synced<revision',(reason,))
            app.logger.warning('Calendar sync: %s',reason)
            return {'enabled':True,'synced':0,'failed':True}
        _calendar_retry_after=0.0
        for item in queue:
            if time.monotonic()>deadline: break
            ident=item['booking_id']
            with context.db(settings.DB) as c: r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            try: google_sync_one(token,ident,r)
            except Exception as e:
                with context.db(settings.DB) as c: c.execute('UPDATE calendar_outbox SET error=?,touched=? WHERE booking_id=? AND revision=?',('Google API error '+str(getattr(e,'code','network')),time.time(),ident,item['revision']))
                continue
            with context.db(settings.DB) as c: c.execute("UPDATE calendar_outbox SET synced=?,error='',last_synced=? WHERE booking_id=? AND revision=?",(item['revision'],time.time(),ident,item['revision']))
            count+=1
    return {'enabled':True,'synced':count}


def safe_calendar_sync(**kwargs):
    try: return sync_google_calendar(**kwargs)
    except Exception:
        app.logger.warning('Calendar sync failed; pending changes remain queued')
        return {'enabled':google_calendar_enabled(),'synced':0,'failed':True}


calendar_wakeup=threading.Event()


def calendar_retry_worker():
    # One lightweight daemon per Render process; file lock serializes actual sync.
    while True:
        calendar_wakeup.clear()
        result=safe_calendar_sync(limit=30,seconds=20)
        if result.get('failed'):
            # Avoid hammering Google when credentials or network access fail.
            time.sleep(60)
        else:
            calendar_wakeup.wait(60)
            time.sleep(1)


def calendar_sync_after_booking(resp):
    # The DB triggers are authoritative for all booking paths. Wake the worker
    # on successful writes without delaying the student's response.
    if request.method=='POST' and 200<=resp.status_code<300 and not session.get('review_scope') and google_calendar_enabled() and request.path in ('/api/book','/api/student/change','/api/admin/booking-change','/api/admin/meeting-link','/api/admin/remove','/api/admin/no-show','/api/studio/action','/api/student/withdraw'):
        calendar_wakeup.set()
    return resp


def register_routes(app):
    @app.get('/api/admin/calendar/status')
    @teacher_required('Admin login required.')
    def admin_calendar_status():
        with context.db(settings.DB) as c:
            pending=c.execute('SELECT count(*) FROM calendar_outbox WHERE synced<revision').fetchone()[0]
            failed=c.execute("SELECT count(*) FROM calendar_outbox WHERE synced<revision AND error<>''").fetchone()[0]
            last=c.execute('SELECT MAX(last_synced) FROM calendar_outbox').fetchone()[0]
            latest_error=c.execute("SELECT error FROM calendar_outbox WHERE synced<revision AND error<>'' ORDER BY touched DESC LIMIT 1").fetchone()
        configured=bool(GOOGLE_CALENDAR_ID and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN)
        reason='' if google_calendar_enabled() else 'Google 연동 정보가 누락되었습니다.' if not configured else '현재 운영 모드에서는 실제 Google Calendar에 반영하지 않습니다.'
        return jsonify(enabled=google_calendar_enabled(),configured=configured,pending=pending,failed=failed,last_synced=last,error=latest_error['error'] if latest_error else '',reason=reason)

    @app.post('/api/admin/calendar/sync')
    @teacher_required('Admin login required.')
    def admin_calendar_sync():
        if context.throttled('calendar-sync'): return error('Too many requests.',429)
        return jsonify(safe_calendar_sync(force=True))
