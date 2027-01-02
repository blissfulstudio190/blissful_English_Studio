"""WSGI entry point. Initialize the databases and register the Studio routes and request hooks."""
import os
import shutil
import sqlite3
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

import studio_canonical_address as canonical_address
import studio_access_policy as access_policy
import studio_accounting as accounting
import studio_instructor_routes as instructor_routes
import studio_admin_session as admin_session
import studio_ai_dictionary as ai_dictionary
import studio_app_devices as app_devices
import studio_analytics as analytics
import studio_bank_orders as bank_orders
import studio_bank_reconciliation as bank_reconciliation
import studio_board_routes as board_routes
import studio_booking_changes as booking_changes
import studio_booking_history as booking_history
import studio_booking_routes as booking_routes
import studio_booking_slots as booking_slots
import studio_calendar_outbox as calendar_outbox
import studio_calendar_sync as calendar_sync
import studio_cash_receipt_routes as cash_receipt_routes
import studio_cash_receipts as cash_receipts
import studio_certificate_routes as certificate_routes
import studio_contact_routes as contact_routes
import studio_conversation_routes as conversation_routes
import studio_daily_posts as daily_posts
import studio_database_backups as database_backups
import studio_enrollment as enrollment
import studio_garden_routes as garden_routes
import studio_friends
import studio_daily_question_routes
import studio_shared_notes
import studio_pro_routes
import studio_stories
import studio_guest_trials as guest_trials
import studio_health_routes as health_routes
import studio_payssam_connect_routes as payssam_connect_routes
import studio_home_routes as home_routes
import studio_learning_dashboard as learning_dashboard
import studio_lesson_reviews as lesson_reviews
import studio_material_previews as material_previews
import studio_materials as materials
import studio_member_names as member_names
import studio_member_phone as member_phone
import studio_member_profile as member_profile
import studio_member_sessions as member_sessions
import studio_member_signup as member_signup
import studio_mistake_review as mistake_review
import studio_mock_claims as mock_claims
import studio_mock_exams as mock_exams
import studio_note_email as note_email
import studio_notice_feed as notice_feed
import studio_notification_dispatch as notification_dispatch
import studio_notification_events as event_sources
import studio_order_receipts as order_receipts
import studio_pass_adjustments as pass_adjustments
import studio_pass_checkout as pass_checkout
import studio_pass_orders as pass_orders
import studio_payment_results as payment_results
import studio_pronunciation_routes as pronunciation_routes
import studio_request_timing as request_timing
import studio_speaking_routes as speaking_routes
import studio_public_config as public_config
import studio_push_delivery as push_delivery
import studio_reader_uploads as reader_uploads
import studio_request_context as context
import studio_response_policy as response_policy
import studio_review_pages as review_pages
import studio_review_rewards as review_rewards
import studio_schema as schema
import studio_schema_orders as schema_orders
import studio_search_pages as search_pages
import studio_settings as settings
import studio_shared_recordings as shared_recordings
import studio_shortcut_icons as shortcut_icons
import studio_signup_email as email_verification
import studio_social_auth as social_auth
import studio_social_media as social_media
import studio_social_publishing as social_publishing
import studio_student_preview as student_preview
import studio_subscription_routes as subscription_routes
import studio_teacher_bookings as teacher_bookings
import studio_time_blocks as time_blocks
import studio_teacher_address as teacher_address
import studio_teacher_profile as teacher_profile
import studio_tts_routes as tts_routes
import studio_workspace_actions as workspace_actions
import studio_workspace_schema as workspace_schema
import studio_workspace_view as workspace_view
from backup import verify_retained_backup
from studio_account_mail import signup_digest
from studio_accounting_routes import register_accounting_routes
from studio_analytics import analytics_client, analytics_frame
from studio_bank_matching import bank_name_keys
from studio_board import saved_post_ids
from studio_board_routes import comment_rows
from studio_calendar_sync import google_calendar_enabled, sync_google_calendar
from studio_conversations import lesson_question_rows
from studio_database_backups import (
    backup_directory, database_snapshot, record_restore_evidence, scheduled_backup_paths,
    verify_weekly_restore,
)
from studio_diary import register_diary
from studio_documents import teacher_reader_document
from studio_guest_trials import guest_trial_application_error
from studio_items import studio_read, studio_save
from studio_learning_insights import register_learning_insights
from studio_learning_tasks import register_learning_task_routes
from studio_lesson_note_drafts import register_lesson_note_draft_routes
from studio_lesson_notes import teacher_note_allowed
from studio_member_names import choose_student_middle_initial
from studio_member_phone import SIGNUP_PHONE_TAKEN, trial_phone
from studio_member_sessions import studio_session_snapshot
from studio_native_push import native_push_ready, register_native_push_routes
from studio_notebook import notebook_items
from studio_notification_events import notification_events
from studio_notification_routes import register_notification_routes
from studio_notification_state import TEACHER_PREF_KEYS, TEACHER_PUSH_OWNER
from studio_order_numbers import new_order_display_number
from studio_pass_checkout import bank_name_conflict
from studio_passes import (
    allocations_valid, debit_pass, expiry_at, issued_pass_validity, lesson_end,
    pass_booking_allocations, pass_lesson_start, pass_linked_lessons, pass_window,
    refresh_pass_windows, refund_pass, usable_orders,
)
from studio_reader_routes import register_reader_library_routes
from studio_reader_uploads import reserve_reader_document
from studio_reader_usage import reader_document_count, reader_usage
from studio_reading_preferences import register_reading_preference_routes, teacher_reading_voice
from studio_request_context import auth, body, db, error, now, parse_date, review_request, slots
from studio_schedule import hm, mins, within_hours
from studio_schema import init_schema
from studio_search_pages import SEO_DESCRIPTION, SEO_TITLE, seo_apply_head, seo_origin, seo_shared_rows
from studio_security import password_hash, password_matches
from studio_sessions import REMEMBER_SECONDS
from studio_settings import ADMIN, BUNDLE_PRICES, DB, KST, POLICY_VERSION, VALID_DURATIONS
from studio_social_publishing import regular_social_media
from studio_speech_config import TTS_VOICES
from studio_speech_service import (
    READER_DAILY_DOCUMENTS, TTS_DAILY_STUDENT, TTS_MONTHLY_TOTAL, tts_public_allowed,
    tts_reserve,
)
from studio_web import app
from studio_http import private_json
from studio_workspace_schema import init_workspace, install_teacher_notice_triggers


schema.init_schema(settings.DB)

if settings.PUBLIC:
    with context.db(settings.DB) as production:
        if [row[0] for row in production.execute('PRAGMA quick_check')]!=['ok']:
            raise RuntimeError('Production database integrity check failed')
    app.logger.warning('Production database quick check passed.')



# Prepare the isolated production database without copying any staging or reviewer records.
if settings.STAGING and settings.REVIEW_MODE and os.environ.get('PREPARE_PRODUCTION_DB')=='1':
    production_path=Path(settings.DB).with_name('bookings.sqlite3')
    if production_path.is_symlink() or production_path.resolve() in (Path(settings.DB).resolve(),Path(settings.REVIEW_DB).resolve()):
        raise RuntimeError('Unsafe production database path')
    schema.init_schema(str(production_path))
    with context.db(str(production_path)) as production:
        if [row[0] for row in production.execute('PRAGMA integrity_check')]!=['ok']:
            raise RuntimeError('Production database integrity check failed')
    app.logger.warning('Isolated production database schema prepared; integrity check passed.')

calendar_outbox.init_calendar_outbox()
# First, so that the measured time covers every other hook.
request_timing.register(app)
# Some routes handle ValueError themselves; unhandled malformed JSON is still a client error.
app.register_error_handler(context.InvalidRequestBody, lambda exc: context.error(str(exc)))
if os.environ.get('RENDER')=='true': request_timing.widen_server()
guest_trials.register_routes(app)
email_verification.register_routes(app)
access_policy.register_routes(app)
app.before_request(canonical_address.redirect_original_address)
app.before_request(admin_session.verify_admin_session)
app.before_request(teacher_address.separate_logins)
app.before_request(access_policy.staging_access)
app.before_request(access_policy.protect_posts)
app.before_request(access_policy.restrict_trial_guest)
admin_session.register_routes(app)
health_routes.register_routes(app)
payssam_connect_routes.register_routes(app)
database_backups.register_routes(app)
member_phone.register_routes(app)
member_names.register_routes(app)
member_signup.register_routes(app)
member_sessions.register_routes(app)
app_devices.register_routes(app)
social_auth.register_routes(app, member_sessions.sign_in)
member_profile.register_routes(app)
booking_history.register_routes(app)
teacher_profile.register_routes(app)
board_routes.register_routes(app)
analytics.register_routes(app)
app.after_request(response_policy.headers)
home_routes.register_routes(app)
shortcut_icons.register_routes(app)
shortcut_icons.prepare_studio_shortcut_icons()
review_pages.register_routes(app)
student_preview.register_routes(app)
public_config.register_routes(app)
booking_slots.register_routes(app)
pass_orders.register_routes(app)
order_receipts.register_routes(app)
bank_orders.register_routes(app)
cash_receipt_routes.register_routes(app)
certificate_routes.register_routes(app)
register_lesson_note_draft_routes(app, connect=lambda: context.db(settings.DB), auth=lambda: auth(),
                                 error=error, body=body)
subscription_routes.register_routes(app)
booking_routes.register_routes(app)
booking_changes.register_routes(app)
payment_results.register_routes(app)
register_accounting_routes(app, connect=lambda: context.db(settings.DB), auth=lambda: auth(),
                           error=error, body=body, now=lambda: context.now())
bank_reconciliation.register_routes(app)
pass_adjustments.register_routes(app)
workspace_schema.init_workspace(settings.DB)
workspace_schema.install_teacher_notice_triggers(settings.DB)
# Start the invoice worker only after the payment event triggers are ready.
pass_checkout.register_routes(app)

teacher_bookings.register_routes(app)
time_blocks.register_routes(app)
daily_posts.register_routes(app)
lesson_reviews.register_routes(app)
review_rewards.register_routes(app)
conversation_routes.register_routes(app)
workspace_view.register_routes(app)
enrollment.register_routes(app)
note_email.register_routes(app)
workspace_actions.register_routes(app)
notification_dispatch.register_routes(app)
search_pages.register_routes(app)
material_previews.register_routes(app)
materials.register_routes(app)
import studio_attachment_sources
studio_attachment_sources.register_routes(app)
import studio_attachment_files
studio_attachment_files.register_routes(app)
import studio_post_slides
import studio_slide_captions
studio_post_slides.register_routes(app)
studio_slide_captions.register_routes(app)
import studio_home_feed
studio_home_feed.register_routes(app)
import studio_teacher_material_library
studio_teacher_material_library.register_routes(app)
shared_recordings.register_routes(app)
learning_dashboard.register_routes(app)
contact_routes.register_routes(app)
garden_routes.register_routes(app)
studio_friends.register_routes(app)
studio_shared_notes.register_routes(app)
studio_daily_question_routes.register_routes(app)
studio_stories.register_routes(app)
register_reading_preference_routes(app, connect=lambda: context.db(), auth=lambda: auth(),
                                   review_request=lambda: review_request(), student=lambda c: context.student(c),
                                   body=body, error=error, voices=lambda: TTS_VOICES)
reader_uploads.register_routes(app)
register_reader_library_routes(
    app, db=context.db, auth=auth, review_request=review_request,
    body=body, error=error, reader_library_owner=reader_uploads.reader_library_owner,
)
tts_routes.register_routes(app)
studio_pro_routes.register_routes(app)
pronunciation_routes.register_routes(app)
speaking_routes.register_routes(app)
ai_dictionary.register_routes(app)
mock_exams.register_routes(app)
mock_claims.register_routes(app)
instructor_routes.register_instructors(app, context, private_json)
calendar_sync.register_routes(app)
app.after_request(calendar_sync.calendar_sync_after_booking)
social_media.register_routes(app)
social_publishing.register_routes(app)
app.after_request(health_routes.record_system_incident)
studio_slide_captions.start_worker()

if os.environ.get('RENDER')=='true' and calendar_sync.google_calendar_enabled():
    threading.Thread(target=calendar_sync.calendar_retry_worker,name='calendar-retry',daemon=True).start()

register_learning_task_routes(app, db=context.db, member_id=context.learning_member_id, body=body, error=error)
register_learning_insights(app, db=context.db, member_id=context.learning_member_id, body=body, error=error, now=lambda:context.now())
mistake_review.register_routes(app)
register_native_push_routes(app, db=lambda: context.db(), auth=lambda: auth(), student=lambda c: context.student(c),
    review_request=lambda: review_request(), ready=lambda: native_push_ready(push_delivery.notification_ready()),
    error=error, throttled=lambda kind: context.throttled(kind), teacher_owner=TEACHER_PUSH_OWNER)
register_notification_routes(
    app, db=lambda: context.db(), auth=lambda: auth(), student=lambda c: context.student(c),
    review_request=lambda: review_request(), error=error, body=body,
    throttled=lambda kind: context.throttled(kind), parse_date=parse_date, mins=mins, within_hours=within_hours,
    now=lambda: context.now(), KST=settings.KST, push_ready=lambda: push_delivery.push_ready(),
    notification_ready=lambda: push_delivery.notification_ready(),
    notification_events=lambda c, current, owner: event_sources.notification_events(c, current, owner, include_content=False),
    site_notice_rows=lambda c, teacher, owner, limit=100: notice_feed.site_notice_rows(c,teacher,owner,limit),
)
register_diary(app, context.db, context.learning_member_id, context.now, teacher_allowed=auth,
               teacher_display_name=lambda c: teacher_profile.teacher_identity(c)['username'],
               author_photos=teacher_profile.author_photos,
               save_important_mistakes=mistake_review.save_important_mistakes)

if __name__=='__main__': app.run(host='127.0.0.1',port=int(os.environ.get('PORT','5000')),debug=False)
