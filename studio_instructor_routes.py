"""Separate, allow-listed teaching workspace for explicitly assigned students."""
import json
from flask import request, session, render_template, make_response
from studio_http import private_response
from studio_attachment_files import load_file, more_files
import studio_instructors as accounts
import studio_settings as settings
from studio_speaking_results import list_results
from studio_passes import usable_orders, lesson_end


def production_passes():
    from studio_checkout_policy import real_pass_mode
    return real_pass_mode()


def learning_profile(db, owner, real):
    """Expose teaching fields only. Do not serialize order records, level notes or contacts."""
    def latest(kind, field):
        row = db.execute("""SELECT json_extract(payload, ?) FROM studio_items
                            WHERE owner=? AND kind=? ORDER BY created DESC,rowid DESC LIMIT 1""",
                         ('$.'+field, owner, kind)).fetchone()
        return (row[0] or '') if row else ''
    balances = []
    status = 'paid' if real else 'demo'
    for minutes in (25,50,100):
        left = sum(r['remaining'] for r in usable_orders(db,owner,minutes,status))
        if left:
            balances.append(dict(minutes=minutes, remaining=left))
    return dict(level=latest('teacher_level_history','level'),
                goal=latest('learning_goal','text'),balances=balances)


def schedule(db, owner, now):
    rows = db.execute("""SELECT id,date,start,duration,status FROM bookings
                         WHERE student_id=? AND status IN ('paid','demo','no_show','cancelled')
                         ORDER BY date DESC,start DESC""", (owner,))
    meetings = []
    for key,day,start,duration,status in rows:
        state = {'cancelled':'취소','no_show':'결석'}.get(status)
        if not state:
            state = '지난 수업' if lesson_end(day,start,duration)<=now else '예약'
        meetings.append(dict(id=key,date=day,start=start,minutes=duration,state=state,
                             writable=status in ('paid','demo')))
    return meetings


def lessons(db, owner, now, real):
    # Project only lesson fields. No contacts, personal journals, payment data or internal admin notes.
    rows = db.execute("""SELECT id,kind,payload FROM studio_items WHERE owner=?
                         AND kind IN ('note','lesson_material') ORDER BY created DESC""", (owner,))
    items = []
    for ident,kind,raw in rows:
        payload = json.loads(raw)
        item = {key:payload.get(key,'') for key in ('title','text','lesson_date','hw_previous','hw_today','booking')}
        items.append(dict(item,id=ident,kind=kind,attached=bool(payload.get('attachment')),more=more_files(payload.get('attachment'))))
    return dict(meetings=schedule(db,owner,now), profile=learning_profile(db,owner,real), items=items,
                rows=list_results(db,owner))


def add_note(db, owner, name, data):
    from studio_lesson_notes import save_booked_note
    from studio_notice_visibility import queue_content_notification
    from studio_lesson_note_store import saved_note
    fields = {key:data.get(key,'') for key in ('booking','title','text','hw_today','hw_previous')}
    if not all(isinstance(v,str) for v in fields.values()) or not fields['text'].strip():
        raise ValueError('수업 내용을 입력해 주세요.')
    if saved_note(db,owner,fields['booking']):
        raise ValueError('이미 일지가 있는 수업입니다. 기존 일지를 확인해 주세요.')
    if db.execute('SELECT 1 FROM lesson_note_drafts WHERE owner=? AND booking=?',
                  (owner,fields['booking'])).fetchone():
        raise ValueError('작성 중인 일지가 있는 수업입니다.')
    key,created = save_booked_note(db,owner,name,fields)
    if created:
        queue_content_notification(db,'lesson_note_notice',key,owner)


def teaching(db, data, context, reply, pass_mode):
    # Assignment and session are checked inside the same transaction as the data access.
    with db:
        db.execute('BEGIN IMMEDIATE' if request.method == 'POST' else 'BEGIN')
        login = accounts.principal(db)
        if not login:
            return context.error('수업용 계정으로 로그인해 주세요.',401)
        if data.get('action') == 'logout':
            db.execute("UPDATE instructors SET ticket='' WHERE login=?", (login,))
            session.clear()
            return reply({'ok': True})
        roster = accounts.roster(db,login)
        owner = data.get('owner')
        if not owner and request.method == 'GET':
            return reply(dict(login=login, students=roster))
        target = next((s for s in roster if s['id']==owner),None)
        if not target:
            return context.error('담당 학생만 조회할 수 있습니다.',403)
        if request.method == 'POST':
            if data.get('action') != 'note':
                return context.error('허용되지 않는 요청입니다.',403)
            add_note(db,owner,target['name'],data)
        detail = lessons(db,owner,context.now().timestamp(),pass_mode())
        return reply(dict(detail, reviewAnswers=accounts.lead(db) == login))


def register_instructors(app, context, reply, pass_mode=production_passes):
    def blocked():
        return context.review_request() or session.get('review_scope')

    @app.get('/instructor')
    @app.get('/instructor/manage')
    def instructor_page():
        managing = request.path.endswith('/manage')
        if blocked() or (managing and not context.auth()):
            return context.error('관리자 로그인이 필요합니다.',403)
        response = make_response(render_template('instructor.html', managing=managing))
        private_response(response)
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    @app.route('/api/admin/instructors', methods=['GET','POST'])
    def manage_instructors():
        if blocked() or not context.auth():
            return context.error('관리자 로그인이 필요합니다.',403)
        with context.db() as db:
            accounts.install(db)
            try:
                if request.method == 'POST':
                    return reply(accounts.manage(db,context.body()))
                return reply(accounts.directory(db))
            except ValueError as exc:
                return context.error(str(exc))

    @app.post('/api/instructor/login')
    def instructor_login():
        if blocked() or session.get('student_id') or session.get('teacher'):
            return context.error('기존 계정에서 로그아웃한 뒤 로그인해 주세요.',403)
        if context.throttled('instructor'):
            return context.error('5분 후 다시 시도해 주세요.',429)
        with context.db() as db:
            accounts.install(db)
            try:
                data = context.body()
                if context.throttled('instructor', settings.ACCOUNT_ATTEMPT_LIMIT, account=accounts.login_name(data)):
                    return context.error('5분 후 다시 시도해 주세요.',429)
                if accounts.sign_in(db, data):
                    return reply({'ok': True})
            except ValueError:
                pass
        return context.error('아이디와 비밀번호를 확인해 주세요.',401)

    @app.route('/api/instructor/classroom', methods=['GET','POST'])
    def classroom():
        if blocked() or not session.get('instructor'):
            return context.error('수업용 로그인이 필요합니다.',401)
        with context.db() as db:
            accounts.install(db)
            try:
                data = context.body() if request.method == 'POST' else {'owner':request.args.get('owner')}
                return teaching(db,data,context,reply,pass_mode)
            except (ValueError,TypeError):
                return context.error('수업과 입력 내용을 확인해 주세요. 기존 일지와 임시 저장본은 유지됩니다.')

    @app.get('/api/instructor/attachment')
    def instructor_attachment():
        from base64 import b64decode
        from io import BytesIO
        from flask import send_file
        if blocked() or not session.get('instructor'):
            return context.error('로그인이 필요합니다.',401)
        with context.db() as db:
            accounts.install(db)
            db.execute('BEGIN')
            login = accounts.principal(db)
            row = db.execute("""SELECT i.payload FROM studio_items i
                JOIN instructor_roster r ON r.owner=i.owner
                WHERE r.login=? AND i.owner=? AND i.id=? AND i.kind IN ('note','lesson_material')""",
                (login,request.args.get('owner'),request.args.get('id'))).fetchone()
            attachment = json.loads(row[0]).get('attachment') if row else None
            if not attachment:
                return context.error('첨부 파일을 확인할 수 없습니다.',404)
            try: attachment = load_file(db,attachment,request.args.get('file',''))
            except LookupError as exc: return context.error(str(exc),404)
            response = send_file(BytesIO(b64decode(attachment['data'],validate=True)),
                                 mimetype='application/octet-stream', as_attachment=True,
                                 download_name=attachment['name'])
            private_response(response)
            response.headers['X-Content-Type-Options']='nosniff'
            return response
