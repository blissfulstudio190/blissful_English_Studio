import hashlib
import time
from datetime import datetime

import studio_order_requests as order_requests
import studio_invoice_cancel_notices as cancel_notices
import studio_diary_notices as diary_notices
import studio_friend_notices as friend_notices
import studio_garden_reports as garden_reports
import studio_garden_routes as garden_routes
import studio_lesson_reviews as lesson_reviews
import studio_notice_visibility as notice_visibility
import studio_member_names as member_names
import studio_request_context as context
import studio_review_rewards as review_rewards
import studio_settings as settings
import studio_stories as stories
from studio_conversations import lesson_question_rows
from studio_diary_reports_schema import report_notices
from studio_documents import READER_WARNING_SECONDS, reader_library_expiring
from studio_items import studio_read
from studio_notification_state import (
    NOTIFICATION_KINDS, teacher_event_title, dismissed_notice_ids, teacher_notice_prefs,
    INVOICE_NOTICE_PREFIX, INVOICE_CANCEL_REQUEST_PREFIX, invoice_notice_key,
)


# Authenticated, on-site notification center. External delivery choices are unchanged.
def append_questions(c, rows, teacher, owner, names):
    questions = lesson_question_rows(c, owner=None if teacher else owner, sender='student' if teacher else 'teacher')
    for row in questions:
        if teacher and row['owner'] not in names:
            continue
        title = row['title'] or 'Lesson notes'
        rows.append(dict(id='qa:' + row['id'], title='새로운 수업 일지 질문' if teacher else notice_visibility.CONTENT_NOTIFICATION_TEXT['lesson_reply_notice'][0],
                         detail=(names[row['owner']] + ' · ' + title) if teacher else title,
                         created=row['created'], read=bool(row['teacher_read' if teacher else 'student_read']),
                         target='note', note_id=row['note_id']))


def append_member_reminders(c, rows, owner, reads):
    for doc in reader_library_expiring(c,owner,time.time()):
        key='reader_expiry:'+doc['id']
        rows.append(dict(id=key,title='Reader 문서 보관 기간 만료 예정',detail=doc['name']+' · '+datetime.fromtimestamp(doc['expires'],settings.KST).date().isoformat()+' 만료 · 필요한 경우 미리 다운로드해 주세요.',created=doc['expires']-READER_WARNING_SECONDS,read=key in reads,target='reader',note_id=''))
    rows.extend(cancel_notices.rows(c, owner, reads))
    # In-site reminders are available even if external email/push is disabled.
    # Reviewed, cancelled and no-show lessons disappear from the actionable inbox.
    for b,ended in lesson_reviews.available_review_bookings(c,owner,context.now()):
        key=lesson_reviews.review_notice_key(owner,b['id'])
        rows.append(dict(id=key,title='수업 후기를 작성할 수 있어요',detail=f"{b['date']} {b['start']} · {b['duration']}분 수업의 솔직한 후기를 남겨주세요.",created=ended,read=key in reads,target='reviews',note_id=''))
    for b in c.execute("SELECT id,date,start,meeting_url,meeting_updated FROM bookings WHERE student_id=? AND lesson_mode='online' AND meeting_url<>'' AND status IN ('paid','demo') AND (date || 'T' || end)>?",(owner,context.now().strftime('%Y-%m-%dT%H:%M'))):
        key='meet:'+b['id']+':'+hashlib.sha256((b['date']+b['start']+b['meeting_url']+str(b['meeting_updated'])).encode()).hexdigest()[:16]
        rows.append(dict(id=key,title='온라인 수업 링크',detail=b['date']+' '+b['start']+' · Google Meet',created=b['meeting_updated'],read=key in reads,target='booking',note_id=''))
    for r in c.execute('SELECT * FROM site_reminders WHERE owner=? ORDER BY created DESC LIMIT 100',(owner,)):
        key=r['event_key']; target='profile' if key.startswith(('reward:','expiry:','low:','renewal:')) else 'booking'
        rows.append(dict(id=key,title=r['title'],detail=r['detail'].replace(' (한국 시간)','').replace(' (한국시간)','').replace(' (KST)',''),created=r['created'],read=key in reads,target=target,note_id=''))


def append_member_content(c, rows, owner, reads):
    gifts = None
    for r in c.execute("SELECT * FROM content_notification_events WHERE student_id=? ORDER BY (kind='review_gift_select_notice' AND created>?) DESC,created DESC LIMIT 250",(owner,time.time()-review_rewards.GIFT_SELECTION_SECONDS)):
        kind=r['kind']; obj=r['object_id']
        if kind in ('lesson_reply_notice','review_available_notice','material_notice','contact_reply_notice','direct_message_notice') or kind not in notice_visibility.CONTENT_NOTIFICATION_TEXT: continue
        gift = post_id = None
        if kind == 'comment_reply_notice':
            post_id = notice_visibility.visible_reply_post(c, obj, owner)
            if not post_id:
                continue
        elif kind in ('review_gift_select_notice', 'review_gift_notice'):
            if gifts is None:
                gifts = {g['id']:g for g in studio_read(c, 'review_gift', owner)}
            gift = gifts.get(obj)
            if not notice_visibility.gift_notice_allowed(gift, kind):
                continue
        elif not notice_visibility.content_notification_allowed(c, r):
            continue
        rows.append(member_content_row(r, reads, gift, post_id))


def member_content_row(r, reads, gift, post_id):
    kind, obj = r['kind'], r['object_id']
    title,detail=garden_routes.garden_notice_text(obj) if kind=='garden_growth_notice' else notice_visibility.CONTENT_NOTIFICATION_TEXT[kind]
    target={'lesson_note_notice':'note','student_board_notice':'board','beatitudes_notice':'daily','promotion_notice':'daily','payment_notice':'profile','refund_notice':'profile','review_gift_notice':'reviews','review_gift_select_notice':'gift_selection','garden_growth_notice':'garden','exam_comment_notice':'exam_report'}.get(kind,'board')
    if kind=='comment_reply_notice':
        if post_id.startswith('daily:'): target,detail='daily','Toofish에서 답글을 확인해 주세요.'
    row=dict(id=r['event_key'],title=title,detail=detail,created=r['created'],read=r['event_key'] in reads,target=target,note_id=obj if target in ('note','exam_report') else '')
    if post_id: row['post_id'] = post_id[6:] if target=='daily' else post_id
    if kind=='review_gift_select_notice':
        row.update(gift_id=obj,selection_expires=gift['selection_expires'])
    elif kind=='review_gift_notice':
        row['detail']=review_rewards.GIFT_DRINKS.get(gift.get('drink'),'컴포즈커피 기프티콘')+' 발송 완료'+(' · 사용기한 '+gift['use_expires'] if gift.get('use_expires') else '')
    return row


def append_studio_messages(c, rows, teacher, owner, names, reads):
    if teacher:
        for r in studio_read(c,'review'):
            if r.get('state')!='pending': continue
            key='review_pending:'+r['id']
            rows.append(dict(id=key,title='새 수강 후기 · 확인 필요',detail=names.get(r['owner'],'수강생')+' · '+'★'*int(r.get('rating',0)),created=r['created'],read=key in reads,target='reviews',note_id=''))
        for r in studio_read(c,'customer_enquiry',limit=100):
            # A requested handoff needs its own unread notice even if the original was seen.
            key='contact:'+r['id']+(':person' if r.get('handoff_at') else '')
            rows.append(dict(id=key,title='상담원 연결 요청' if r.get('handoff_at') else '고객센터 문의',
                             detail=r['title'],created=r.get('handoff_at',r['created']),
                             read=key in reads,target='contact',note_id=r['id']))
    else:
        # Titles only: this runs on every notice poll and materials carry attachments.
        for r in c.execute("""SELECT id,created,CASE WHEN json_valid(payload) THEN json_extract(payload,'$.title') END AS title FROM studio_items
                              WHERE kind='lesson_material' AND owner=? ORDER BY created DESC LIMIT 100""", (owner,)):
            key='material:'+r['id']; rows.append(dict(id=key,title='새로운 수업 자료',detail=r['title'],created=r['created'],read=key in reads,target='materials',note_id=r['id']))
        for r in studio_read(c,'customer_enquiry',owner,limit=100):
            for reply in r.get('replies',[]):
                if reply.get('author') in ('ai','faq'): continue
                key='contact_reply:'+reply['id']; rows.append(dict(id=key,title='고객센터 답변',detail=r['title'],created=reply['created'],read=key in reads,target='contact',note_id=r['id']))


def append_direct_messages(c, rows, teacher, owner, names, reads):
    for m in studio_read(c,'direct_message',None if teacher else owner,limit=300):
        if m.get('sender')!=('student' if teacher else 'teacher') or (teacher and m['owner'] not in names): continue
        key='dm:'+m['id']
        rows.append(dict(id=key,title='새 개인 메시지' if teacher else notice_visibility.CONTENT_NOTIFICATION_TEXT['direct_message_notice'][0],detail=names.get(m['owner'],'수강생') if teacher else '개인 메시지에서 확인해 주세요.',created=m['created'],read=key in reads or bool(m.get('teacher_read' if teacher else 'student_read')),target='direct_message',note_id=m['owner'] if teacher else ''))


def append_teacher_events(c, rows, names, reads):
    order_requests.append_open_notices(c, rows, names, reads)
    for event in c.execute("SELECT * FROM teacher_notice_events WHERE kind IN ('signup','booking','purchase','refund','cancellation','system_error') AND id NOT GLOB ? ORDER BY created DESC LIMIT 300", (INVOICE_CANCEL_REQUEST_PREFIX+'*',)):
        if event['kind'] not in ('cancellation','system_error') and event['owner'] not in names: continue
        key='teacher:'+event['id']; detail=' · '.join(v for v in (('시스템' if event['kind']=='system_error' else names.get(event['owner'],'이전 수강생')),event['detail']) if v)
        if event['id'].startswith('purchase:bank-request:'): continue
        target = 'teacher_students'
        if event['kind'] == 'system_error' and not event['id'].startswith(INVOICE_NOTICE_PREFIX):
            target = 'teacher_health'
        elif event['id'].startswith(invoice_notice_key('session', '')):
            target = 'payssam_connect'
        elif event['kind'] in ('booking', 'cancellation'):
            target = 'teacher_calendar'
        row = dict(id=key, title=teacher_event_title(event), detail=detail, created=event['created'],
                   read=key in reads, target=target, note_id='')
        if event['kind'] == 'purchase':
            row['order_owner'] = event['owner']
        rows.append(row)


def notification_preference(key):
    prefix, _, remainder = key.partition(':')
    if prefix == 'content':
        return remainder.partition(':')[0]
    return {'hourreminder':'booking_hour_reminder', 'slotwatch':'slot_notice',
            'reminder':'booking_reminder', 'low':'renewal_reminder', 'expiry':'renewal_reminder',
            'renewal':'renewal_reminder', 'adminchange':'admin_change_reminder'}.get(prefix)


def web_notice_visible(row, teacher, prefs):
    prefix, _, remainder = row['id'].partition(':')
    if teacher:
        kinds = {'dm':'direct_message', 'qa':'question', 'review_pending':'review', 'contact':'contact'}
        kind = remainder.partition(':')[0] if prefix == 'teacher' else kinds.get(prefix, '')
        return prefs.get(kind + '_web', True)
    # Gift choice remains actionable regardless of optional reminders.
    if row['target'] == 'gift_selection':
        return True
    kinds = {'qa':'lesson_reply_notice', 'dm':'direct_message_notice',
             'material':'material_notice', 'contact_reply':'contact_reply_notice'}
    if prefix in ('reviewavailable','review_available','review-available') or (
            row['target'] == 'reviews' and row['title'] == '수업 후기를 작성할 수 있어요'):
        kind = 'review_available_notice'
    elif prefix == 'hourreminder':
        # Hour reminders have an independent external channel, no website toggle.
        return True
    else:
        kind = kinds.get(prefix) or notification_preference(row['id'])
    return kind not in NOTIFICATION_KINDS or bool(prefs and prefs[kind + '_web'])


def site_notice_rows(c, teacher, owner, limit=100):
    rows=[]
    reads={r[0] for r in c.execute('SELECT event_key FROM site_notification_reads WHERE owner=?',(owner,))}
    names = member_names.admin_student_display_names(c) if teacher else {}
    append_questions(c, rows, teacher, owner, names)
    if not teacher:
        append_member_reminders(c, rows, owner, reads)
        append_member_content(c, rows, owner, reads)
        rows.extend(friend_notices.notice_rows(c, owner, reads))
        rows.extend(diary_notices.notice_rows(c, owner, reads))
        rows.extend(stories.notice_rows(c, owner, reads))
    append_studio_messages(c, rows, teacher, owner, names, reads)
    append_direct_messages(c, rows, teacher, owner, names, reads)
    if teacher:
        prefs = teacher_notice_prefs(c)
        append_teacher_events(c, rows, names, reads)
        rows.extend(report_notices(c, reads))
        rows.extend(garden_reports.report_notices(c, reads))
    else:
        web_columns = ','.join(kind + '_web' for kind in NOTIFICATION_KINDS)
        prefs = c.execute('SELECT ' + web_columns + ' FROM students WHERE id=?', (owner,)).fetchone()
    dismissed = dismissed_notice_ids(c, owner)
    visible = (row for row in rows if row['id'] not in dismissed and web_notice_visible(row, teacher, prefs))
    return sorted(visible, key=lambda row: (row['target']=='gift_selection', row['created'], row['id']),
                  reverse=True)[:limit]
