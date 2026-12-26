"""Redeem Pro codes as a member, and create or stop them as the teacher."""
import time

from flask import request

from studio_http import private_json
import studio_pro
import studio_request_context as context
from studio_reader_usage import ensure_speech_usage
from studio_request_context import body, error, teacher_required


def register_routes(app):
    @app.route('/api/student/pro', methods=['GET', 'POST'])
    def student_pro():
        with context.db() as c:
            owner = context.learning_member_id(c)
            if not owner:
                return error('Member sign-in required.', 403)
            ensure_speech_usage(c)
            if request.method == 'POST':
                if context.throttled('pro-code'):
                    return error('잠시 후 다시 시도해 주세요.', 429)
                try:
                    code = body().get('code')
                    c.execute('BEGIN IMMEDIATE')
                    studio_pro.redeem(c, owner, code, time.time())
                    c.commit()
                except ValueError as failure:
                    if c.in_transaction:
                        c.rollback()
                    return error(str(failure))
            return private_json(**studio_pro.member_overview(c, owner, context.now().date().isoformat()))

    @app.post('/api/admin/student-pro')
    @teacher_required('Admin access required.')
    def admin_student_pro():
        x = body()
        owner, on = x.get('student_id'), x.get('pro')
        if not isinstance(owner, str) or type(on) is not bool:
            return error('Invalid request.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute("SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'", (owner,)).fetchone():
                return error('Student not found.', 404)
            studio_pro.switch_member(c, owner, on, time.time())
            c.commit()
            return private_json(pro=studio_pro.pro_members(c).get(owner))

    @app.route('/api/admin/pro-codes', methods=['GET', 'POST'])
    @teacher_required('Admin access required.')
    def admin_pro_codes():
        with context.db() as c:
            if request.method == 'POST':
                try:
                    x = body()
                    if x.get('action') == 'create':
                        if 'days' not in x:
                            raise ValueError('기간을 확인해 주세요.')
                        studio_pro.new_code(c, x['days'], time.time())
                    elif x.get('action') == 'revoke' and type(x.get('id')) is int:
                        c.execute('UPDATE pro_codes SET revoked=? WHERE id=? AND revoked IS NULL', (time.time(), x['id']))
                    else:
                        raise ValueError('Invalid request.')
                    c.commit()
                except ValueError as failure:
                    return error(str(failure))
            return private_json(codes=studio_pro.code_rows(c))
