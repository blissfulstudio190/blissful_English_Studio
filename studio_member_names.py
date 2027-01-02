from studio_support import contact_support
from collections import Counter
import re
import sqlite3
import unicodedata

from flask import jsonify

import studio_request_context as context
import studio_settings as settings
import studio_signup_email as email_verification
from studio_nicknames import name_key, remove_nickname, set_nickname
from studio_request_context import body, error, review_request
from studio_security import (
    english_display_name, validate_english_name, validate_middle_initial, validate_username,
)


def admin_student_display_names(c):
    """Names for teacher screens; a birth date separates members who share one."""
    def normalized(name): return ' '.join(unicodedata.normalize('NFKC', name or '').split()).lower()
    rows = list(c.execute('SELECT id,name,birth_date FROM students'))
    counts = Counter(normalized(r['name']) for r in rows)
    result = {}
    for r in rows:
        label = r['name'] or 'Member'
        if counts[normalized(r['name'])] > 1:
            born = r['birth_date'] or ''
            label += ' (' + (born if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', born) else 'DOB not provided') + ')'
        result[r['id']] = label
    return result


def choose_student_middle_initial(c,first,last,value,owner=None,previous=None):
    """Called inside BEGIN IMMEDIATE; names are not account identifiers."""
    base=english_display_name(first,last).casefold()
    occupied=set()
    duplicate=False
    for row in c.execute('SELECT english_first_name,english_last_name,english_middle_initial FROM students WHERE id<>? AND english_first_name IS NOT NULL AND english_last_name IS NOT NULL',(owner or '',)):
        other=english_display_name(row['english_first_name'],row['english_last_name'])
        label=english_display_name(row['english_first_name'],row['english_last_name'],row['english_middle_initial'])
        if other and other.casefold()==base: duplicate=True
        if label: occupied.add(label.casefold())
    taken={r[0] for r in c.execute('SELECT nickname_key FROM students WHERE id<>? AND nickname_key IS NOT NULL',(owner or '',))}
    if name_key(base) in taken: occupied.add(base)
    # Keep a previously assigned initial when saving the same base name.
    if not duplicate and base not in occupied and not previous: return None
    if not value:
        raise ValueError('같은 댓글 표시 이름이 있습니다. 한글 이름의 영문 이니셜을 입력해 주세요. 예: HJ')
    middle=validate_middle_initial(value)
    if english_display_name(first,last,middle).casefold() in occupied:
        raise ValueError(contact_support('같은 이니셜까지 사용 중입니다. 한글 성을 포함한 이니셜을 입력해 보시거나'))
    return middle


def register_routes(app):
    @app.post('/api/student/public-id')
    def set_public_id():
        if review_request(): return error('Not available in review mode.',403)
        if context.throttled('public-id'): return error('잠시 후 다시 시도해 주세요.',429)
        try:
            username=validate_username(body().get('username'))
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE'); account=context.active_member(c)
                if not account: return error('회원 로그인 후 이용해 주세요.',403)
                if account['username']: return error('이미 공개 아이디가 설정되어 있습니다.',409)
                if c.execute('SELECT 1 FROM teacher_identity WHERE username=? COLLATE NOCASE',(username,)).fetchone(): return error('이미 사용 중인 아이디입니다.',409)
                c.execute('UPDATE students SET username=? WHERE id=?',(username,account['id'])); c.commit()
                return jsonify(student=dict(context.student(c)))
        except ValueError as e: return error(str(e))
        except sqlite3.IntegrityError: return error('이미 사용 중인 아이디입니다.',409)

    @app.post('/api/student/nickname')
    def set_student_nickname():
        if review_request() or settings.REVIEW_MODE: return error('심사용 화면에서는 이용할 수 없습니다.',403)
        if context.throttled('nickname'): return error('잠시 후 다시 시도해 주세요.',429)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE'); account=context.active_member(c)
            if not account: return error('회원 로그인 후 이용해 주세요.',403)
            try: set_nickname(c,account['id'],body().get('nickname'))
            except ValueError as e: return jsonify(error=str(e),field='nickname'),409
            c.commit()
            return jsonify(student=dict(context.student(c)))

    @app.post('/api/admin/student-nickname/remove')
    @context.teacher_required('Admin access required.')
    def remove_student_nickname():
        x=body(); owner,nickname=x.get('student_id'),x.get('nickname')
        if not isinstance(owner,str) or not isinstance(nickname,str): return error('Student not found.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not remove_nickname(c,owner,nickname,context.now().timestamp()):
                return error('This nickname has already changed. Reopen the student.',409)
            c.commit()
        return jsonify(ok=True)

    @app.post('/api/student/english-name')
    def set_student_english_name():
        if review_request() or settings.REVIEW_MODE: return error('심사용 화면에서는 이용할 수 없습니다.',403)
        if context.throttled('english-name'): return error('잠시 후 다시 시도해 주세요.',429)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE'); account=context.active_member(c)
            if not account: return error('회원 로그인 후 이용해 주세요.',403)
            x=body()
            try: last=validate_english_name(x.get('english_last_name'))
            except ValueError: return error('영문 성(Last name)을 올바르게 입력해 주세요.')
            try: first=validate_english_name(x.get('english_first_name'))
            except ValueError: return error('영문 이름(First name)을 올바르게 입력해 주세요.')
            same=english_display_name(first,last).casefold()==(english_display_name(account['english_first_name'],account['english_last_name']) or '').casefold()
            previous=account['english_middle_initial'] if same else None
            try: middle=choose_student_middle_initial(c,first,last,x.get('english_middle_initial') or previous,account['id'],previous)
            except ValueError as e: return jsonify(error=str(e),field='english_middle_initial'),409
            c.execute('UPDATE students SET english_last_name=?,english_first_name=?,english_middle_initial=? WHERE id=?',(last,first,middle,account['id']))
            c.commit()
            return jsonify(student=dict(context.student(c)))

    @app.post('/api/student/signup-username-check')
    def signup_username_check():
        if review_request(): return error('심사용 화면에서는 이용할 수 없습니다.',403)
        if context.throttled('signup-username'): return error('잠시 후 다시 확인해 주세요.',429)
        with context.db() as c:
            if not email_verification.signup_grant(c): return error('먼저 이메일 인증을 완료해 주세요.',403)
            try: username=validate_username(body().get('username'))
            except ValueError as e: return error(str(e))
            taken=bool(c.execute('SELECT 1 FROM students WHERE username=? COLLATE NOCASE',(username,)).fetchone() or c.execute('SELECT 1 FROM teacher_identity WHERE username=? COLLATE NOCASE',(username,)).fetchone())
            return jsonify(available=not taken)
