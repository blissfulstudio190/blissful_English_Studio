"""Existing member/teacher notification APIs registered with explicit app dependencies."""
from datetime import datetime, timedelta
import secrets
import time

from flask import jsonify, request
from studio_request_context import active_member, teacher_or_member
from studio_notification_state import (
    TEACHER_CHANNELS, TEACHER_NOTICE_LABELS, TEACHER_PREF_KEYS, TEACHER_PUSH_OWNER,
    WATCH_FIELDS, dismiss_notices, mark_visible_notices, member_scope_keys, merge_member_preferences,
    persist_push_subscription, teacher_notice_prefs, teacher_question_email,
    valid_push_subscription,
)


def register_notification_routes(app, *, db, auth, student, review_request, error, body,
                                 throttled, parse_date, mins, hours, is_blocked, now, KST,
                                 push_ready, notification_ready, notification_events, site_notice_rows):
    """Keep existing Flask endpoint names, guards, transaction scope and response keys."""
    @app.post('/api/student/notification-preferences')
    def notification_preferences():
        x=body()
        scope=x.get('scope','all')
        try: keys=member_scope_keys(scope)
        except ValueError as exc: return error(str(exc))
        if any(type(x.get(key)) is not bool for key in keys if not key.endswith('_web') or key in x): return error('알림 설정을 확인해 주세요. 페이지를 새로고침한 후 다시 시도해 주세요.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            a=active_member(c, member_lookup=student)
            if not a or review_request(): return error('회원 로그인 후 이용해 주세요.',403)
            prefs=merge_member_preferences(a,x,keys)
            watch=(None,None,None,None)
            if scope=='profile':
                watch=tuple(a[k] for k in WATCH_FIELDS)
            elif prefs['slot_notice']:
                try:
                    date_value=x.get('watch_date',''); start=x.get('watch_start',''); duration=int(x.get('watch_duration',0))
                    if (date_value,start,str(duration))==(a['watch_date'],a['watch_start'],a['watch_duration']) and a['watch_token']:
                        watch=(date_value,start,str(duration),a['watch_token'])
                    else:
                        d=parse_date(date_value); t=mins(start); lo,hi=hours(d)
                        if duration not in (25,50,100) or t<lo or t+duration>hi or (t-lo)%30 or is_blocked(d,t,t+duration) or datetime.fromisoformat(str(d)+'T'+start).replace(tzinfo=KST)<now()+timedelta(hours=5): raise ValueError('예약 가능한 날짜, 시작 시간 및 수업 시간을 선택해 주세요.')
                        watch=(str(d),start,str(duration),secrets.token_hex(16))
                except (TypeError,ValueError): return error('빈자리 알림은 앞으로 90일 이내, 5시간 이상 남은 운영 시간의 날짜·시간·수업 길이를 선택해 주세요.')
            c.execute('UPDATE students SET '+','.join(key+'=?' for key in prefs)+',watch_date=?,watch_start=?,watch_duration=?,watch_token=? WHERE id=?',(*[int(v) for v in prefs.values()],*watch,a['id']))
            if not prefs['push_notifications']: c.execute('DELETE FROM push_subscriptions WHERE student_id=?',(a['id'],))
            c.commit()
            return jsonify(preferences=dict(prefs,**dict(zip(WATCH_FIELDS,watch))))

    def register_device(c, owner, endpoint, keys, limit_message):
        try:
            if not persist_push_subscription(c, owner, endpoint, keys, time.time()):
                return error(limit_message, 409)
        except ValueError as exc:
            return error(str(exc), 409)

    @app.post('/api/student/push-subscription')
    def push_subscription():
        x=body(); endpoint=x.get('endpoint'); keys=x.get('keys')
        if not push_ready(): return error('휴대폰 알림 발송이 아직 설정되지 않았습니다.',503)
        if not valid_push_subscription(endpoint,keys): return error('지원되는 브라우저의 휴대폰 알림 연결 정보가 필요합니다.')
        with db() as c:
            a=active_member(c, member_lookup=student)
            if not a or review_request(): return error('회원 로그인 후 이용해 주세요.',403)
            if throttled('push-subscription'): return error('잠시 후 다시 시도해 주세요.',429)
            problem = register_device(c, a['id'], endpoint, keys, '연결할 수 있는 기기 수를 초과했습니다.')
            if problem is not None: return problem
        return jsonify(ok=True)

    def teacher_delivery_status(c):
        email_configured = bool(teacher_question_email())
        devices = c.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=?',
                            (TEACHER_PUSH_OWNER,)).fetchone()[0]
        return dict(emailConfigured=email_configured, emailReady=bool(email_configured and notification_ready()),
                    pushReady=push_ready(), devices=devices)

    def teacher_session_required():
        return jsonify(error='관리자 로그인 후 이용해 주세요.', code='teacher_session_required'), 403

    @app.route('/api/admin/question-notifications',methods=['GET','POST'])
    def teacher_question_notifications():
        if not auth(): return teacher_session_required()
        with db() as c:
            if request.method=='POST':
                x = body()
                values = x.get('preferences')
                if values is None and all(type(x.get(key)) is bool for key in ('email', 'push')):
                    # Legacy clients edit only question delivery. Preserve every other setting.
                    email, push = x['email'], x['push']
                    c.execute('BEGIN IMMEDIATE')
                    c.execute("UPDATE teacher_notice_preferences SET email=?,push=? WHERE kind='question'",
                              (email, push))
                else:
                    if not isinstance(values, dict) or any(type(values.get(k)) is not bool for k in TEACHER_PREF_KEYS):
                        return error('알림 설정을 확인해 주세요.')
                    email, push = values['question_email'], values['question_push']
                    c.execute('BEGIN IMMEDIATE')
                    c.executemany('UPDATE teacher_notice_preferences SET email=?,push=?,web=? WHERE kind=?',
                                  [(*(values[kind + '_' + ch] for ch in TEACHER_CHANNELS), kind)
                                   for kind in TEACHER_NOTICE_LABELS])
                c.execute('UPDATE teacher_question_preferences SET email=?,push=? WHERE id=1', (email, push))
                c.commit()
            prefs = teacher_notice_prefs(c)
            return jsonify(preferences=prefs, email=prefs['question_email'], push=prefs['question_push'],
                           **teacher_delivery_status(c))

    @app.post('/api/admin/question-push')
    def teacher_question_push():
        if not auth(): return teacher_session_required()
        x=body(); endpoint=x.get('endpoint')
        with db() as c:
            if x.get('disconnect') is True:
                if not isinstance(endpoint,str): return error('기기 연결 정보를 확인해 주세요.')
                c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',(TEACHER_PUSH_OWNER,endpoint));return jsonify(ok=True, **teacher_delivery_status(c))
            keys=x.get('keys')
            if not push_ready(): return error('휴대폰 알림 발송이 아직 설정되지 않았습니다.',503)
            if not valid_push_subscription(endpoint,keys): return error('유효한 휴대폰 알림 연결 정보가 필요합니다.')
            if throttled('teacher-question-push'): return error('잠시 후 다시 시도해 주세요.',429)
            problem = register_device(c, TEACHER_PUSH_OWNER, endpoint, keys, '기기 연결 한도에 도달했습니다.')
            if problem is not None: return problem
            return jsonify(ok=True, **teacher_delivery_status(c))

    @app.route('/api/studio/notification-center',methods=['GET','POST'])
    def site_notification_center():
        if review_request(): return error('Unavailable in review mode.',403)
        with db() as c:
            teacher,a=teacher_or_member(c,auth_check=auth,member_lookup=student)
            if not teacher and not a: return error('Member sign-in required.',403)
            # Read the marker before building the inbox. A concurrent insert will
            # be in this response or invalidate it on the next visible-tab check.
            extra = {}
            if teacher:
                latest = c.execute('SELECT rowid,created FROM teacher_notice_events ORDER BY rowid DESC LIMIT 1').fetchone()
                extra['revision'] = f'{latest[0]}-{latest[1]}' if latest else 'empty'
            if request.method == 'GET' and request.args.get('revision') == '1':
                if not teacher: return teacher_session_required()
                return jsonify(extra)
            owner='__teacher__' if teacher else a['id']
            if request.method=='POST': c.execute('BEGIN IMMEDIATE')
            if not teacher and request.method=='GET':
                # Refresh due website reminders on demand, even if email/push dispatch is not configured.
                for key,email,subject,content in notification_events(c,now(),owner):
                    if email==a['email'] and not key.startswith('content:'):
                        c.execute('INSERT OR IGNORE INTO site_reminders VALUES(?,?,?,?,?)',(key,owner,subject,content,time.time()))
            if request.method == 'POST':
                x = body()
                action = x.get('action')
                ids = x.get('ids')
                if action not in (None, 'dismiss', 'dismiss_all'):
                    return error('Invalid notification action.')
                if action != 'dismiss_all' and (not isinstance(ids, list) or len(ids) > 100
                                                or not all(isinstance(i, str) for i in ids)):
                    return error('Invalid notification IDs.')
                if action:
                    candidates = site_notice_rows(c, teacher, owner, limit=None)
                    dismiss_notices(c, owner, candidates, None if action == 'dismiss_all' else ids)
                else:
                    read = x.get('read', True)
                    if type(read) is not bool:
                        return error('Invalid read status.')
                    if not read and not teacher:
                        return error('Admin access required.', 403)
                    mark_visible_notices(c, owner, teacher, site_notice_rows(c, teacher, owner), ids, read)
                c.commit()
            rows = site_notice_rows(c, teacher, owner)
            return jsonify(items=rows, unread=sum(not row['read'] for row in rows), **extra)
