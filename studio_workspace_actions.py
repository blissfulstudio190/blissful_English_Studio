import json

from flask import jsonify, session

import studio_conversations as conversations
import studio_lesson_reviews as lesson_reviews
import studio_notice_visibility as notice_visibility
import studio_referrals as referrals
import studio_request_context as context
import studio_teacher_bookings as teacher_bookings
import studio_teacher_profile as teacher_profile
from studio_attachment_sources import deferred_attachment
from studio_items import StudioActionError, studio_text
from studio_lesson_annotations import LessonSourceMissing, save_student_note_changes
from studio_lesson_notes import save_booked_note, save_historical_note
from studio_lesson_note_store import save_private_note, teacher_note_allowed
from studio_notebook import NOTEBOOK_ACTIONS, update_notebook
from studio_request_context import auth, body, error, review_request


def note_files(c, note_id):
    """Names and references only, so an open editor can go on from what was saved."""
    row = c.execute("SELECT json_extract(payload,'$.attachment') FROM studio_items WHERE id=?", (note_id,)).fetchone()
    return deferred_attachment(json.loads(row[0]) if row and row[0] else None, 'note_id', note_id)


def student_studio_action(c, account, action, data):
    owner = account['id']
    if action in NOTEBOOK_ACTIONS:
        return update_notebook(c, owner, action, data, restricted=account['guest_trial'] or review_request(),
                               review_scope=session.get('review_scope'))
    if action in ('student_lesson_note_edit','lesson_annotation'):
        if account['guest_trial'] or review_request() or (action == 'student_lesson_note_edit' and session.get('review_scope')):
            raise StudioActionError('Member sign-in required.', 403)
        save_student_note_changes(c, owner, action, data)
    elif action == 'referral':
        referrals.submit_referral(c, owner, data)
    elif action == 'review':
        raise StudioActionError('수업별 후기 작성 화면에서 등록해 주세요.', 403)
    else:
        raise StudioActionError('Not permitted.', 403)
    return False


def teacher_studio_action(c, owner, target, action, data):
    if action in ('profile_note_add','profile_note_delete','learning_goal_add','learning_goal_edit','learning_goal_delete'):
        teacher_profile.update_teacher_profile_item(c, owner, action, data)
    elif action == 'historical_note':
        note_id, booking = save_historical_note(c,owner,target['name'],data)
        draft_key = data.get('booking') or ('new-date-note' if data.get('draft_booking') == 'new-date-note' else '')
        if draft_key:
            c.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?',(owner,draft_key))
        return dict(note_id=note_id, booking=booking, attachment=note_files(c, note_id))
    elif action == 'teacher_lesson_note':
        ident = studio_text(data, 'booking', 100)
        if not teacher_note_allowed(c, owner, ident):
            raise ValueError('Choose a valid lesson.')
        save_private_note(c, owner, ident, studio_text(data, 'text', 8000, required=False))
    elif action == 'note':
        note_id, created = save_booked_note(c, owner, target['name'], data)
        if created:
            notice_visibility.queue_content_notification(c, 'lesson_note_notice', note_id, owner)
        return dict(attachment=note_files(c, note_id))
    elif action == 'student_level_set':
        teacher_profile.set_student_level(c, owner, data)
    elif action == 'manual':
        teacher_bookings.teacher_manual_booking(c, owner, target, data)
    elif action == 'adjust':
        change = teacher_bookings.teacher_pass_adjustment(c, owner, data)
        message = studio_text(data, 'message', 3000, required=False)
        if message:
            conversations.message_student(c, owner, message, context.throttled,
                                          notice_visibility.queue_content_notification, passes=change)
    elif action == 'reward':
        referrals.reward_referral(c, owner, data)
    elif action == 'moderate':
        lesson_reviews.moderate_review(c, owner, data)
    else:
        raise StudioActionError('Not permitted.', 403)


def register_routes(app):
    @app.post('/api/studio/action')
    def studio_action():
        try:
            data = body()
            action = data.get('action')
            with context.db() as c:
                teacher = auth()
                account = context.student(c)
                if not teacher and not account:
                    return error('Sign in first.', 401)
                owner = data.get('owner') if teacher else account['id']
                c.execute('BEGIN IMMEDIATE')
                context.expire(c)
                target = c.execute('SELECT id,name,email,phone FROM students WHERE id=?', (owner,)).fetchone()
                if not target and not (teacher and action == 'moderate' and isinstance(owner,str) and owner.startswith('guest_')):
                    raise ValueError('Choose a student.')
                if action in ('wait','withdraw'):
                    return error('Waiting list is no longer available.',403)
                if action == 'message':
                    return error('Messaging is disabled.',403)
                if teacher:
                    result = teacher_studio_action(c, owner, target, action, data) or {}
                    already_saved = False
                else:
                    result = {}
                    already_saved = student_studio_action(c, account, action, data)
                c.commit()
            return jsonify(ok=True, already_saved=True) if already_saved else jsonify(ok=True, **result)
        except StudioActionError as exc:
            return error(str(exc), exc.status)
        except LessonSourceMissing as exc:
            return error(str(exc), 404)
        except (ValueError,TypeError,KeyError) as exc:
            return error(str(exc))
