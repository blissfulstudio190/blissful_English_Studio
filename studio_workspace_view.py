from flask import jsonify

import studio_referrals as referrals
import studio_request_context as context
from studio_board import attach_daily_sources
from studio_items import studio_read
from studio_lesson_note_store import attach_note_metadata
from studio_vocab_review import mastered_vocab_ids
from studio_request_context import auth, error
from studio_student_homework import attach_homework_status


def studio_workspace():
    with context.db() as c:
        a=context.student(c); teacher=auth()
        if not a and not teacher: return error('Sign in first.',401)
        excluded=('message','wait','daily_marketing','note_question','review_gift','lesson_material','customer_enquiry','direct_message','pdf_study','teacher_material_template')
        excluded+=('mistake','teacher_enrollment_history','learning_task','student_homework','learning_position')
        excluded+=('vocab','scrap','lesson_annotation') if teacher else ('teacher_lesson_note','learning_goal','teacher_profile_note','teacher_level_history')
        items=studio_read(c,owner=None if teacher else a['id'],exclude_kinds=excluded)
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
        return jsonify(items=items,students=[dict(r) for r in c.execute('SELECT id,name,CASE WHEN email LIKE \'%@invite.blissful.invalid\' THEN COALESCE((SELECT NULLIF(i.email,students.email) FROM student_invitations i WHERE i.student_id=students.id AND i.activated_at IS NULL),\'\') ELSE COALESCE(guest_contact_email,email) END AS email,phone,created,birth_date,username,english_first_name,english_last_name,english_middle_initial,guest_focus,COALESCE(english_display_name(english_first_name,english_last_name,english_middle_initial),username,board_public_id(id)) AS public_id,avatar,(SELECT created FROM student_invitations i WHERE i.student_id=students.id) AS invited_at,(SELECT sent_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_sent_at,(SELECT delivery_state FROM student_invitations i WHERE i.student_id=students.id) AS invitation_delivery,(SELECT activated_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_activated_at,EXISTS(SELECT 1 FROM student_invitations i WHERE i.student_id=students.id AND i.activated_at IS NULL) AS invited_pending,enrollment_status FROM students ORDER BY name')] if teacher else [],adjustments=[dict(r) for r in c.execute('SELECT * FROM pass_adjustments ORDER BY created DESC')] if teacher else [],code=referrals.referral_code(c,a['id']) if a else None)


def register_routes(app):
    app.get('/api/studio/workspace')(studio_workspace)
