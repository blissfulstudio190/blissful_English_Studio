from email.message import EmailMessage

from flask import jsonify

import studio_account_mail as account_mail
import studio_request_context as context
import studio_settings as settings
from studio_lesson_note_store import saved_note
from studio_request_context import auth, body, error


def register_routes(app):
    @app.post('/api/admin/lesson-note-email')
    def email_saved_lesson_note():
        if not auth():
            return error('Not permitted.', 403)
        data = body()
        owner = data.get('owner')
        booking = data.get('booking')
        if not isinstance(owner, str) or not isinstance(booking, str) or not booking:
            return error('Save the lesson note first.')
        with context.db() as c:
            person = c.execute('SELECT id,email,verified,lesson_note_notice FROM students WHERE id=?', (owner,)).fetchone()
            note = saved_note(c, owner, booking, historical=booking.startswith('historical_'))
            if not person or not note:
                return error('Lesson note not found.', 404)
            if (not person['verified'] or not person['lesson_note_notice'] or not person['email']
                    or person['email'].endswith('.invalid') or owner == settings.REVIEW_ID or owner.startswith('trialguest_')):
                return error('The student has no verified email or has disabled lesson-note emails.', 409)
            recipient = person['email']
        if context.throttled('lesson-note-email'):
            return error('Too many email requests. Try again later.', 429)
        mail = EmailMessage()
        mail['From'] = settings.MAIL_FROM
        mail['To'] = recipient
        mail['Subject'] = '[Blissful English Studio] 수업일지 안내'
        mail.set_content('새로운 수업일지 또는 수정된 수업일지를 확인해 주세요.\n\n로그인 후 My Learning에서 확인할 수 있습니다.\n' + settings.BASE_URL)
        if not account_mail.deliver_email(mail):
            return error('Email could not be sent. Try again later.', 502)
        return jsonify(ok=True)
