import hashlib
import hmac
import re
import secrets
import time
from datetime import timedelta

from flask import Response, abort, jsonify, request

import studio_request_context as context
import studio_settings as settings
from studio_calendar_feed import render_calendar_feed
from studio_request_context import body, error


def calendar_subscription_signature(nonce):
    return hmac.new(settings.SESSION_KEY.encode(),('student-calendar-v1:'+nonce).encode(),hashlib.sha256).hexdigest()


def register_routes(app):
    @app.post('/api/student/calendar-subscription')
    def student_calendar_subscription():
        if not context.is_live_member_environment() or not settings.SESSION_KEY:
            return error('정식 회원 계정에서 이용할 수 있습니다.',403)
        action=body().get('action','get')
        if action not in ('get','revoke'): return error('Invalid request.',400)
        with context.db(settings.DB) as c:
            account=context.student(c)
            if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',401)
            if action=='revoke':
                c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(account['id'],))
                response=jsonify(path=None)
            else:
                c.execute('INSERT OR IGNORE INTO student_calendar_subscriptions(owner,nonce) VALUES(?,?)',(account['id'],secrets.token_urlsafe(32)))
                subscription=c.execute('SELECT nonce,last_fetched FROM student_calendar_subscriptions WHERE owner=?',(account['id'],)).fetchone()
                nonce=subscription['nonce']
                path='/calendar/subscription/'+nonce+'.'+calendar_subscription_signature(nonce)+'.ics'
                response=jsonify(path=path,url=settings.BASE_URL+path,last_fetched=subscription['last_fetched'])
            response.headers['Cache-Control']='private, no-store'
            return response

    @app.get('/calendar/subscription/<token>.ics')
    def student_calendar_feed(token):
        if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE or not settings.SESSION_KEY: abort(404)
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}\.[a-f0-9]{64}',token): abort(404)
        nonce,signature=token.split('.')
        if not hmac.compare_digest(signature,calendar_subscription_signature(nonce)): abort(404)
        with context.db(settings.DB) as c:
            owner=c.execute("SELECT sc.owner FROM student_calendar_subscriptions sc JOIN students s ON s.id=sc.owner WHERE sc.nonce=? AND s.verified=1 AND substr(s.id,1,11)!='trialguest_'",(nonce,)).fetchone()
            if not owner: abort(404)
            rows=c.execute("""SELECT b.id,b.date,b.start,b.end,b.status,b.created, COALESCE(e.revision,0) AS revision, COALESCE(e.modified,b.created,0) AS modified
          FROM bookings b LEFT JOIN (SELECT booking_id,COUNT(*) AS revision,MAX(created) AS modified FROM booking_events WHERE student_id=? GROUP BY booking_id) e ON e.booking_id=b.id
          WHERE b.student_id=? AND b.status IN ('paid','demo','cancelled','no_show') AND b.date>=? ORDER BY b.date,b.start,b.id""",(owner['owner'],owner['owner'],(context.now().date()-timedelta(days=30)).isoformat()))
            # HEAD checks are not evidence of a calendar actually fetching the feed.
            if request.method=='GET': c.execute('UPDATE student_calendar_subscriptions SET last_fetched=? WHERE nonce=?',(time.time(),nonce))
            response=Response(render_calendar_feed(rows),content_type='text/calendar; charset=utf-8')
            response.headers.update({'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow','Content-Disposition':'inline; filename="blissful-lessons.ics"'})
            return response
