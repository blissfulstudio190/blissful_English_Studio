from flask import request

from studio_http import private_json
import studio_mistake_review as mistake_review
import studio_request_context as context
from studio_documents import reader_library_expiring
from studio_items import studio_read
from studio_learning_insights import (
    recent_lesson_note, recent_material_meta, student_insights, teacher_insights,
)
from studio_learning_rules import garden_growth_state
from studio_garden_care import garden_order
from studio_learning_tasks import learning_tasks
from studio_homework_tasks import accepted_homework
from studio_learning_position import latest_reading_position
from studio_student_homework import homework_record, homework_status
from studio_learning_record_routes import register_routes as register_learning_record_routes
from studio_learning_progress import journal_summary, progress_periods
from studio_notebook import notebook_items
from studio_request_context import error, teacher_required


def register_routes(app):
    register_learning_record_routes(app)
    @app.get('/api/admin/student-learning')
    @teacher_required('Admin access required.')
    def admin_student_learning():
        # Read only. Never expose the entire student population's personal notes through workspace().
        owner=request.args.get('owner','')
        with context.db() as c:
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
            garden_only=request.args.get('view')=='garden'
            items=[] if garden_only else notebook_items(c, owner)
            counts={r['activity']:r['n'] for r in c.execute('SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
            total=sum(counts.values()); last=next(iter(studio_read(c,'teacher_level_history',owner,limit=1)),None)
            old=c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
            g=garden_growth_state((last or {}).get('level','unassessed'),total,old['completed'] if old else 0)
            recordings={} if garden_only else {r['item_id']:dict(reference=r['reference'],duration=r['duration'],created=r['created']) for r in c.execute('SELECT r.item_id,r.reference,r.duration,r.created FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(owner,))}
            insights=None if garden_only else teacher_insights(c,owner,context.now())
            return private_json(dict(items=items,recordings=recordings,garden=dict(g,points=total,counts=counts,variety_order=garden_order(c,owner)),insights=insights))

    @app.get('/api/learning/overview')
    def learning_overview():
        owner=context.learning_member_id()
        if not owner: return error('Member sign-in required.',403)
        current=context.now(); day=current.date().isoformat(); month=day[:7]
        with context.db() as c:
            topic,journals,recent_journal=journal_summary(c,owner,day)
            recent_note=recent_lesson_note(c,owner)
            homework=recent_lesson_note(c,owner,homework=True)
            homework_saved=homework_record(c,owner,homework['id']) if homework else None
            recent_material=recent_material_meta(c,owner)
            mistake_progress=mistake_review.mistake_progress(studio_read(c,'mistake',owner),day)
            vocab=c.execute("SELECT COUNT(*) FROM studio_items WHERE owner=? AND kind='vocab'",(owner,)).fetchone()[0]
            latest=c.execute("SELECT name,position_page FROM reader_library WHERE owner=? AND (expires IS NULL OR expires>?) ORDER BY accessed DESC LIMIT 1",(owner,current.timestamp())).fetchone()
            periods=progress_periods(c,owner,current)
            return private_json(dict(day=day,month=month,insights=student_insights(c,owner,current),tasks=learning_tasks(c,owner,day),topic=topic,journal_done=day in journals,
                homework={'text':homework['homework'],'date':homework['date'],'note_id':homework['id'],'booking':homework['booking'],'completed':bool((homework_saved or {}).get('completed_at')),'status':homework_status(homework_saved),'accepted':bool(accepted_homework(c,owner,homework['id']))} if homework else None,
                latest_document={'name':latest['name'],'page':latest['position_page']+1} if latest else None,
                recent_journal=recent_journal,
                last_material_read=latest_reading_position(c,owner,'material'),last_journal_read=latest_reading_position(c,owner,'journal'),
                recent_note={'booking':recent_note.get('booking'),'title':recent_note.get('title','Lesson Note'),'date':recent_note['date']} if recent_note else None,
                recent_material={'id':recent_material['id'],'title':recent_material.get('title','Lesson Material')} if recent_material else None,
                expiring_count=len(reader_library_expiring(c,owner,current.timestamp())),
                vocabulary=vocab,mistakes_due=mistake_progress['due'],mistake_progress=mistake_progress,
                progress=periods['month'],progress_periods=periods))
