"""Host adapter for the speaking planner and the existing opt-in To-do List."""
from flask import request, session
from studio_request_context import active_member
import studio_instructors as teachers
import studio_speaking_plan as plan
from studio_speaking_archive import install as install_answers
from studio_speaking_results import ensure_table, TASKS


def add_task(db, owner, text, deadline):
    # Reuse host capacity, due-date and priority rules without creating a lesson note.
    from studio_learning_tasks import apply_task_change
    apply_task_change(db, owner, dict(action='add', text=text, deadline=deadline or None))


def identity(db, context, owner):
    if not isinstance(owner, str) or not owner:
        raise PermissionError()
    if session.get('instructor'):
        login = teachers.principal(db)
        if login and db.execute('SELECT 1 FROM instructor_roster WHERE login=? AND owner=?',
                                (login, owner)).fetchone():
            return login
        raise PermissionError()
    member = active_member(db, member_lookup=context.student)
    if not member or str(member['id']) != owner:
        raise PermissionError()
    return None


def change(db, owner, login, data, now, deliver):
    exam, action = data.get('exam'), data.get('action')
    if login:
        if action != 'assign' or data.get('task') not in TASKS.get(exam, ()):
            raise PermissionError()
        return plan.assign(db, owner, login, data, now)
    if action == 'date' and exam in TASKS:
        db.execute('INSERT OR REPLACE INTO speaking_dates VALUES (?,?,?)',
                   (owner, exam, plan.day(data.get('day'))))
    elif action == 'star':
        plan.favorite(db, owner, data)
    elif action == 'accept' and isinstance(data.get('id'), str):
        plan.accept(db, owner, data['id'], now, deliver)
    else:
        raise PermissionError()


def register_plan(app, context, reply, deliver=add_task):
    @app.route('/api/studio/speaking-plan', methods=['GET', 'POST'])
    def speaking_plan():
        if context.review_request() or session.get('review_scope') or context.auth():
            return context.error('접근 권한이 없습니다.', 403)
        try:
            write = request.method == 'POST'
            data = context.body() if write else request.args
            owner = data.get('owner')
            with context.db() as db, db:
                # Check assignment and session inside the write lock for sends.
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                login = identity(db, context, owner)
                ensure_table(db)
                install_answers(db)
                plan.install(db)
                current = context.now()
                if write:
                    change(db, owner, login, data, current, deliver)
                return reply(dict(plan.snapshot(db, owner, login), today=current.date().isoformat()))
        except PermissionError:
            return context.error('접근 권한이 없습니다.', 403)
        except (ValueError, TypeError, LookupError):
            return context.error('날짜, 과제 내용과 할 일 목록의 여유 공간을 확인하세요.')
