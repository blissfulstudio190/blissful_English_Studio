from flask import request

from studio_http import private_json
import studio_mistake_review as mistake_review
import studio_request_context as context
from studio_documents import reader_library_expiring
from studio_items import studio_read
from studio_learning_insights import (
    recent_lesson_note, recent_material_meta, student_insights, teacher_insights,
)
from studio_garden_progress import garden_progress
from studio_learning_tasks import learning_tasks
from studio_learning_task_groups import task_groups
from studio_learning_task_store import task_snapshot
from studio_homework_tasks import accepted_homework
from studio_learning_position import latest_reading_position
from studio_student_homework import homework_record, homework_status
from studio_learning_record_routes import register_routes as register_learning_record_routes
from studio_speaking_results import has_results
from studio_study_time import register_routes as register_study_time_routes
from studio_ten_minutes import register_routes as register_ten_minute_routes, reviewed_on, ten_minute_day
from studio_weather import register_routes as register_weather_routes
from studio_learning_progress import continue_learning, journal_daily_state, journal_summary, progress_periods
from studio_notebook import notebook_items
from studio_request_context import error, teacher_required
from studio_lesson_prep import register_routes as register_lesson_prep_routes
from studio_learning_encouragement import encouragements, register_routes as register_encouragement_routes
from studio_review_periods import default_period, period_starts
from studio_shadow_practice import practice_items, practice_review_cohorts
from studio_vocab_review import vocab_review_cohorts


def register_routes(app):
    register_learning_record_routes(app)
    register_study_time_routes(app)
    register_ten_minute_routes(app)
    register_weather_routes(app)
    register_encouragement_routes(app)
    register_lesson_prep_routes(app)
    @app.get('/api/admin/student-learning')
    @teacher_required('Admin access required.')
    def admin_student_learning():
        # Read only. Never expose the entire student population's personal notes through workspace().
        owner=request.args.get('owner','')
        with context.db() as c:
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
            garden_only=request.args.get('view')=='garden'
            items=[] if garden_only else notebook_items(c, owner)
            garden=garden_progress(c,owner)
            recordings={} if garden_only else {r['item_id']:dict(reference=r['reference'],duration=r['duration'],created=r['created']) for r in c.execute('SELECT r.item_id,r.reference,r.duration,r.created FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(owner,))}
            insights=None if garden_only else teacher_insights(c,owner,context.now())
            return private_json(dict(items=items,recordings=recordings,garden=garden,insights=insights))

    @app.get('/api/learning/overview')
    def learning_overview():
        owner=context.learning_member_id()
        if not owner: return error('Member sign-in required.',403)
        current=context.now(); day=current.date().isoformat(); month=day[:7]
        with context.db() as c:
            prompt,_,recent_journal=journal_summary(c,owner,day,include_prompt=True)
            topic=prompt['topic'] if prompt else None
            journal_status,journal_entry=journal_daily_state(c,owner,day)
            recent_note=recent_lesson_note(c,owner)
            homework=recent_lesson_note(c,owner,homework=True)
            homework_saved=homework_record(c,owner,homework['id']) if homework else None
            recent_material=recent_material_meta(c,owner)
            mistakes=studio_read(c,'mistake',owner)
            mistake_progress=mistake_review.mistake_progress(mistakes,day)
            review_cohorts=dict(mistake=mistake_review.mistake_review_cohorts(mistakes,current.date()),vocab=vocab_review_cohorts(c,owner,current.date()),
                practice=practice_review_cohorts(practice_items(c,owner),current.date()))
            vocab=c.execute("SELECT COUNT(*) FROM studio_items WHERE owner=? AND kind='vocab'",(owner,)).fetchone()[0]
            latest=c.execute("SELECT name,position_page FROM reader_library WHERE owner=? AND (expires IS NULL OR expires>?) ORDER BY accessed DESC LIMIT 1",(owner,current.timestamp())).fetchone()
            periods=progress_periods(c,owner,current)
            try:
                task_data = task_snapshot(learning_tasks(c, owner, day), task_groups(c, owner),
                                          request.args.get('compact') == '1', request.args.get('history_limits'))
            except (ValueError, TypeError) as exc:
                return error(str(exc), 400)
            return private_json(dict(day=day,month=month,insights=student_insights(c,owner,current),tasks=task_data['items'],task_groups=task_data['groups'],task_history=task_data.get('history'),topic=topic,journal_done=journal_status=='completed',journal_status=journal_status,
                journal_prompt=prompt,journal_draft_id=journal_entry if journal_status=='in_progress' else None,
                homework={'text':homework['homework'],'date':homework['date'],'note_id':homework['id'],'booking':homework['booking'],'completed':bool((homework_saved or {}).get('completed_at')),'status':homework_status(homework_saved),'accepted':bool(accepted_homework(c,owner,homework['id']))} if homework else None,
                latest_document={'name':latest['name'],'page':latest['position_page']+1} if latest else None,
                recent_journal=recent_journal,continue_learning=continue_learning(c,owner,current.timestamp()),
                last_material_read=latest_reading_position(c,owner,'material'),last_journal_read=latest_reading_position(c,owner,'journal'),
                recent_note={'booking':recent_note.get('booking'),'title':recent_note.get('title','Lesson Note'),'date':recent_note['date']} if recent_note else None,
                recent_material={'id':recent_material['id'],'title':recent_material.get('title','Lesson Material')} if recent_material else None,
                expiring_count=len(reader_library_expiring(c,owner,current.timestamp())),
                vocabulary=vocab,mistakes_due=mistake_progress['due'],mistake_progress=mistake_progress,review_cohorts=review_cohorts,
                has_speaking_results=has_results(c,owner),
                progress=periods['month'],progress_periods=periods,
                progress_starts=period_starts(current.date()),progress_default=default_period(current.date()),
                encouragements=encouragements(c),ten_minutes=ten_minute_day(c,owner,day),
                reviewed_today=reviewed_on(c,owner,day,mistakes,homework_saved)))
