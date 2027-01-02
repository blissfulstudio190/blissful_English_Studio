import json
from urllib.parse import unquote

from flask import jsonify, request

import studio_referrals as referrals
import studio_request_context as context
from studio_board import attach_daily_sources
from studio_conversations import teacher_reply_counts
from studio_http import private_json
from studio_items import studio_read
from studio_lesson_note_store import PRIVATE_LESSON, attach_note_metadata, show_private_lessons, unwritten_note_count
from studio_vocab_review import mastered_vocab_ids
from studio_request_context import auth, error
from studio_student_homework import attach_homework_status
from studio_student_roster import register_routes as register_roster, ledger_rows, classroom_rows


def studio_workspace():
    scope = request.headers.get('X-Studio-Scope', '')
    if scope and (not auth() or scope not in ('directory', 'profile', 'classroom', 'ledger')):
        return error('Teacher access required.', 403)
    with context.db() as c:
        if scope == 'ledger':
            return private_json(students=ledger_rows(c))
        if scope == 'directory':
            levels = [dict(owner=r['owner'], kind='teacher_level_history', level=r['level'], created=r['created'])
                      for r in c.execute('''SELECT owner,created,json_extract(payload,'$.level') AS level
                          FROM studio_items WHERE rowid IN (
                              SELECT rowid FROM (
                                  SELECT rowid, ROW_NUMBER() OVER (
                                      PARTITION BY owner ORDER BY created DESC,rowid DESC) AS rank
                                  FROM studio_items WHERE kind='teacher_level_history' AND json_valid(payload)
                              ) WHERE rank=1)''')]
            return private_json(students=classroom_rows(c), items=levels, adjustments=[], code=None)
        profile = None
        if scope == 'profile':
            profile = unquote(request.headers.get('X-Studio-Owner', ''))
            if not profile or not c.execute('SELECT 1 FROM students WHERE id=?', (profile,)).fetchone():
                return error('Choose a student.', 404)
        a=context.student(c); teacher=auth()
        if not a and not teacher: return error('Sign in first.',401)
        excluded=('message','wait','daily_marketing','note_question','review_gift','lesson_material','customer_enquiry','direct_message','pdf_study','teacher_material_template')
        excluded+=('mistake','teacher_enrollment_history','learning_task','learning_task_group','student_homework','learning_position','shadow_practice')
        excluded+=('vocab','scrap','lesson_annotation','student_lesson_note_edit') if teacher else (PRIVATE_LESSON,'teacher_lesson_note','learning_goal','teacher_profile_note','teacher_level_history')
        # Current pages load a note's file only when it is opened. Pages loaded before
        # this header existed still receive the complete attachment.
        deferred=request.headers.get('X-Studio-Attachments')=='deferred'
        items=studio_read(c,owner=profile if teacher else a['id'],exclude_kinds=excluded,attachments=not deferred)
        show_private_lessons(items)
        if deferred:
            for row in items:
                if row['kind']=='note' and row.get('attachment'): row['attachment']['note_id']=row['id']
        if not teacher and any(row['kind'] == 'vocab' for row in items):
            mastered = mastered_vocab_ids(c, a['id'])
            for row in items:
                if row['kind'] == 'vocab':
                    row['mastered'] = row['id'] in mastered
        context.expire(c)
        attach_note_metadata(c, [row for row in items if row['kind'] == 'note'])
        if a and not teacher:
            attach_homework_status(c, a['id'], [row for row in items if row['kind'] == 'note'])
        attach_daily_sources(c, [row for row in items if row['kind'] == 'scrap'])
        students, adjustments = [], []
        if teacher:
            # No implicit bulk identity export, including for older clients.
            students = classroom_rows(c, profile)
            if profile:
                adjustments = [dict(r) for r in c.execute(
                    'SELECT * FROM pass_adjustments WHERE student_id=? ORDER BY created DESC', (profile,))]
            elif not scope:
                adjustments = [dict(r) for r in c.execute('SELECT * FROM pass_adjustments ORDER BY created DESC')]
        return private_json(items=items, students=students, adjustments=adjustments,
                            code=referrals.referral_code(c,a['id']) if a else None)


def note_attachment():
    """Return one lesson note's file under the same access rule as the workspace."""
    with context.db() as c:
        member=context.student(c); teacher=auth()
        if not member and not teacher: return error('Sign in first.',401)
        row=c.execute("SELECT payload FROM studio_items WHERE kind='note' AND id=? AND (? OR owner=?)",
                      (request.args.get('id',''),teacher,member['id'] if member else '')).fetchone()
    attachment=json.loads(row['payload']).get('attachment') if row else None
    if not attachment: return error('첨부 파일을 찾을 수 없습니다.',404)
    return private_json(attachment=attachment)


@context.teacher_required('Admin sign-in required.')
def workspace_attention():
    """One read-only snapshot for the three teacher navigation badges."""
    now = context.now()
    with context.db() as c:
        c.execute('BEGIN')
        notes = unwritten_note_count(c, now)
        direct, questions = teacher_reply_counts(c)
        # The diary is installed lazily. Opening navigation must not create it.
        topics, next_pending = 0, None
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='diary_topic_drafts'").fetchone():
            topics, next_pending = c.execute("""
                SELECT COUNT(*), COALESCE(MIN(CASE WHEN day>=? THEN day END), MAX(day))
                FROM diary_topic_drafts""", (now.date().isoformat(),)).fetchone()
    return private_json(notes=notes, messages=direct+questions, direct=direct, questions=questions,
                        topics=topics, next_pending=next_pending)


def register_routes(app):
    app.get('/api/studio/workspace')(studio_workspace)
    app.get('/api/studio/note-attachment')(note_attachment)
    app.get('/api/admin/workspace-attention')(workspace_attention)
    register_roster(app)
