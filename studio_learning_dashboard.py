from flask import jsonify, request

import studio_mistake_review as mistake_review
import studio_reader_uploads as reader_uploads
import studio_request_context as context
from studio_documents import reader_library_expiring
from studio_items import studio_read
from studio_learning_insights import (
    recent_lesson_note, recent_material_meta, student_insights, teacher_insights,
)
from studio_learning_rules import garden_growth_state
from studio_learning_tasks import learning_tasks
from studio_learning_position import latest_reading_position, register_routes as register_position_routes
from studio_student_homework import homework_record, homework_status, register_routes as register_homework_routes
from studio_notebook import notebook_items
from studio_request_context import error, teacher_required


def register_routes(app):
    register_homework_routes(app)
    register_position_routes(app)
    @app.get('/api/admin/student-learning')
    @teacher_required('Teacher access required.')
    def admin_student_learning():
        # Read only. Never expose the entire student population's personal notes through workspace().
        owner=request.args.get('owner','')
        with context.db() as c:
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
            items=[] if request.args.get('view')=='garden' else notebook_items(c, owner)
            counts={r['activity']:r['n'] for r in c.execute('SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
            total=sum(counts.values()); last=next(iter(studio_read(c,'teacher_level_history',owner,limit=1)),None)
            old=c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
            g=garden_growth_state((last or {}).get('level','unassessed'),total,old['completed'] if old else 0)
            recordings={} if request.args.get('view')=='garden' else {r['item_id']:dict(reference=r['reference'],duration=r['duration'],created=r['created']) for r in c.execute('SELECT r.item_id,r.reference,r.duration,r.created FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(owner,))}
            response=jsonify(items=items,recordings=recordings,garden=dict(g,points=total,counts=counts),insights=teacher_insights(c,owner,context.now()) if request.args.get('view')!='garden' else None);response.headers['Cache-Control']='private, no-store';return response

    @app.get('/api/learning/overview')
    def learning_overview():
        owner=reader_uploads.reader_student_id()
        if not owner: return error('Member sign-in required.',403)
        current=context.now(); day=current.date().isoformat(); month=day[:7]
        with context.db() as c:
            tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            topics=c.execute('SELECT topic FROM diary_topics WHERE day=?',(day,)).fetchone() if 'diary_topics' in tables else None
            journals=[r['day'] for r in c.execute("SELECT substr(day,1,10) AS day FROM private_diary WHERE owner=? AND day LIKE ? AND TRIM(original)<>''",(owner,month+'-%'))] if 'private_diary' in tables else []
            recent_journal=c.execute("SELECT day FROM private_diary WHERE owner=? AND TRIM(original)<>'' ORDER BY updated DESC LIMIT 1",(owner,)).fetchone() if 'private_diary' in tables else None
            lessons=list(c.execute("SELECT date,duration FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND date LIKE ? AND (date<? OR (date=? AND end<=?))",(owner,month+'-%',day,day,current.strftime('%H:%M'))))
            activities=list(c.execute("SELECT day,activity,COUNT(*) n FROM learning_garden WHERE owner=? AND day LIKE ? GROUP BY day,activity",(owner,month+'-%')))
            recent_note=recent_lesson_note(c,owner)
            homework=recent_lesson_note(c,owner,homework=True)
            homework_saved=homework_record(c,owner,homework['id']) if homework else None
            recent_material=recent_material_meta(c,owner)
            mistakes=studio_read(c,'mistake',owner)
            vocab=c.execute("SELECT COUNT(*) FROM studio_items WHERE owner=? AND kind='vocab'",(owner,)).fetchone()[0]
            latest=c.execute("SELECT name,position_page FROM reader_library WHERE owner=? AND (expires IS NULL OR expires>?) ORDER BY accessed DESC LIMIT 1",(owner,current.timestamp())).fetchone()
            days=set(journals)|{r['date'] for r in lessons}|{r['day'] for r in activities}
            response=jsonify(day=day,month=month,insights=student_insights(c,owner,current),tasks=learning_tasks(c,owner,day),topic=topics['topic'] if topics else None,journal_done=day in journals,
                homework={'text':homework['homework'],'date':homework['date'],'note_id':homework['id'],'booking':homework['booking'],'completed':bool((homework_saved or {}).get('completed_at')),'status':homework_status(homework_saved)} if homework else None,
                latest_document={'name':latest['name'],'page':latest['position_page']+1} if latest else None,
                recent_journal={'id':recent_journal['day']} if recent_journal else None,
                last_material_read=latest_reading_position(c,owner,'material'),last_journal_read=latest_reading_position(c,owner,'journal'),
                recent_note={'booking':recent_note.get('booking'),'title':recent_note.get('title','Lesson Note'),'date':recent_note['date']} if recent_note else None,
                recent_material={'id':recent_material['id'],'title':recent_material.get('title','Lesson Material')} if recent_material else None,
                expiring_count=len(reader_library_expiring(c,owner,current.timestamp())),
                vocabulary=vocab,mistakes_due=sum(mistake_review.mistake_review_day(r)<=day for r in mistakes if not r.get('mastered')),
                progress=dict(lessons=len(lessons),minutes=sum(r['duration'] or 0 for r in lessons),journals=len(journals),days=len(days),read=sum(r['n'] for r in activities if r['activity']=='read'),listen=sum(r['n'] for r in activities if r['activity']=='listen'),shadow=sum(r['n'] for r in activities if r['activity']=='shadow')))
            response.headers['Cache-Control']='private, no-store';return response
