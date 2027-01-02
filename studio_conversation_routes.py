import json
import time

from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_notice_visibility as notice_visibility
import studio_member_names as member_names
import studio_request_context as context
from studio_conversations import (
    conversation_version, direct_message_page, direct_message_students, direct_threads,
    mark_messages_read, question_threads, react_to_message, send_direct_messages, send_note_question,
)
from studio_notification_state import record_teacher_notice
from studio_items import StudioActionError, studio_read, studio_save, studio_text
from studio_lesson_note_store import attach_note_metadata
from studio_request_context import body, error, review_request, teacher_required


def lesson_reference(c, owner, booking, requested=False):
    """The lesson as it stood when the message was sent, so a later change never rewrites it.

    A cancellation, or a new time from the last week, is part of what the message is about.
    """
    row=c.execute('SELECT * FROM bookings WHERE id=? AND student_id=?',(booking,owner)).fetchone()
    if not row: raise StudioActionError('수업을 찾을 수 없습니다. 달력을 새로고침해 주세요.',404)
    lesson={key:row[key] for key in ('id','date','start','end')}
    if requested:
        if not booking_slots.admin_changeable(row): raise StudioActionError('예정된 수업만 변경을 요청할 수 있습니다.',409)
        if row['date']<=context.now().date().isoformat(): raise StudioActionError('수업 당일에는 강사가 직접 변경해 주세요.',409)
        return dict(lesson,requested=True)
    if row['status']=='cancelled': return dict(lesson,cancelled=True)
    moved=c.execute("""SELECT old_date,old_start,old_end FROM booking_events WHERE booking_id=? AND action='rescheduled'
                       AND created>? AND (old_date<>new_date OR old_start<>new_start) ORDER BY id DESC LIMIT 1""",
                    (booking,time.time()-7*86400)).fetchone()
    if moved: lesson['moved_from']=dict(date=moved['old_date'],start=moved['old_start'],end=moved['old_end'])
    return lesson


def register_routes(app):
    # Private lesson-note conversations. The note owner is always derived server-side.
    @app.route('/api/studio/direct-messages', methods=['GET','POST'])
    def direct_messages():
        if review_request(): return error('Unavailable in review mode.',403)
        try:
            with context.db() as c:
                teacher,a=context.teacher_or_member(c)
                if not teacher and not a: return error('Member sign-in required.',403)
                if request.method=='POST': c.execute('BEGIN IMMEDIATE')
                x=body() if request.method=='POST' else request.args
                if teacher and x.get('action')=='send_many':
                    send_direct_messages(c, x, context.throttled, notice_visibility.queue_content_notification)
                    c.commit()
                    return jsonify(ok=True)
                owner=studio_text(x,'owner',100,False) if teacher else a['id']
                if teacher and not owner and request.method=='GET':
                    names=member_names.admin_student_display_names(c)
                    return jsonify(students=direct_message_students(c, names))
                target=c.execute("SELECT id FROM students WHERE id=? AND verified=1 AND id NOT LIKE 'trial%'",(owner,)).fetchone()
                if not target: return error('Student not found.',404)
                # A tab opened before pages existed sends no limit and still gets every message.
                paged,older=request.method=='GET' and 'limit' in x,False
                if paged: messages,older=direct_message_page(c,owner,teacher,x['limit'],studio_text(x,'before',100,False))
                else: messages=studio_read(c,'direct_message',owner)
                if request.method=='POST':
                    if x.get('action')=='send':
                        text=studio_text(x,'text',3000)
                        booking=studio_text(x,'booking',100,False) if teacher else ''
                        lesson=dict(lesson=lesson_reference(c,owner,booking,x.get('request') is True)) if booking else {}
                        if len(messages)>=2000: return error('Conversation limit reached.',409)
                        if context.throttled('direct_message'): return error('Please try again later.',429)
                        message_id=studio_save(c,'direct_message',owner,dict(text=text,sender='teacher' if teacher else 'student',teacher_read=teacher,student_read=not teacher,**lesson))
                        if teacher:
                            notice_visibility.queue_content_notification(c,'direct_message_notice',message_id,owner=owner)
                        else:
                            record_teacher_notice(c,'direct_message:'+message_id,'direct_message',owner,'',time.time())
                    elif x.get('action')=='read':
                        mark_messages_read(c, 'direct_message', owner, messages, teacher, x.get('ids',[]), 2000)
                    elif x.get('action')=='react':
                        react_to_message(c, owner, messages, teacher, x.get('id'), x.get('reaction'), context.throttled)
                    else: return error('Invalid action.')
                    c.commit()
                    return jsonify(ok=True)
                about=studio_text(x,'booking',100,False) if teacher else ''
                for m in messages:
                    asked=m.get('lesson') or {}
                    if not asked.get('requested'): continue
                    row=c.execute('SELECT * FROM bookings WHERE id=? AND student_id=?',(asked['id'],owner)).fetchone()
                    m['change_open']=booking_slots.request_open(c,row) and (row['date'],row['start'])==(asked['date'],asked['start'])
                state={}
                if paged:
                    state=dict(older=older,version=conversation_version(messages,older))
                    if x.get('version')==state['version']: return jsonify(unchanged=True)
                return jsonify(messages=sorted(messages,key=lambda m:(m['created'],m['id'])),**state,
                               **(dict(lesson=lesson_reference(c,owner,about)) if about else {}))
        except StudioActionError as e: return error(str(e),e.status)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))

    @app.get('/api/studio/note-inbox')
    @teacher_required('Admin sign-in required.')
    def note_inbox():
        with context.db() as c:
            names=member_names.admin_student_display_names(c)
            threads,direct=question_threads(c, names),direct_threads(c, names)
            return jsonify(threads=threads,unread=sum(g['unread'] for g in threads),
                           direct=direct,direct_unread=sum(g['unread'] for g in direct))

    @app.route('/api/studio/note-conversation',methods=['GET','POST'])
    def note_conversation():
        if review_request(): return error('Unavailable in review mode.',403)
        try:
            x=body() if request.method=='POST' else {'note_id':request.args.get('note_id','')}
            ident=studio_text(x,'note_id',100)
            with context.db() as c:
                teacher,a=context.teacher_or_member(c)
                if not teacher and not a: return error('Member sign-in required.',403)
                if request.method=='POST': c.execute('BEGIN IMMEDIATE')
                row=c.execute("SELECT * FROM studio_items WHERE id=? AND kind='note'",(ident,)).fetchone()
                if not row or (not teacher and row['owner']!=a['id']): return error('Lesson note not found.',404)
                owner=row['owner']; target=c.execute('SELECT name FROM students WHERE id=?',(owner,)).fetchone()
                if not target: return error('Lesson note not found.',404)
                n=dict(json.loads(row['payload']),id=ident,owner=owner)
                attach_note_metadata(c, [n])
                messages=studio_read(c, 'note_question', owner, payload_match=('$.note_id', ident))
                if request.method=='POST':
                    action=x.get('action')
                    if action=='read':
                        mark_messages_read(c, 'note_question', owner, messages, teacher, x.get('ids',[]), 1000)
                    elif action=='send':
                        send_note_question(c, owner, ident, messages, teacher, x,
                                           context.throttled, notice_visibility.queue_content_notification)
                    else: raise ValueError('Invalid action.')
                    c.commit()
                    return jsonify(ok=True)
                messages.sort(key=lambda m:(m['created'],m['id']))
                return jsonify(note=n,student_name=member_names.admin_student_display_names(c).get(owner,target['name']) if teacher else target['name'],messages=[{**{k:m[k] for k in ('id','text','sender','created','teacher_read')},'student_read':bool(m.get('student_read'))} for m in messages])
        except StudioActionError as e: return error(str(e),e.status)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))
