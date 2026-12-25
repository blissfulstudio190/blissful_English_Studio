"""Snapshot notification recipients and recheck access when delivering private content."""
import json
import re
import time

from studio_board import board_post_access, daily_comment_access
import studio_lesson_reviews as lesson_reviews
import studio_request_context as context
import studio_review_rewards as review_rewards
import studio_settings as settings
from studio_items import studio_read
from studio_notification_state import NEW_NOTIFICATION_KINDS


# Capture recipients at creation; check opt-in and object access again at dispatch.
CONTENT_NOTIFICATION_TEXT={
    'student_board_notice':('회원 게시판에 새 글이 등록되었어요','회원 게시판에서 확인해 주세요.'),
    'beatitudes_notice':('The Beatitudes에 새 글이 등록되었어요','The Beatitudes에서 확인해 주세요.'),
    'lesson_note_notice':('새로운 수업 일지가 등록되었어요','수업 일지에서 확인해 주세요.'),
    'lesson_reply_notice':('수업 일지 질문에 답변이 도착했어요','수업 일지에서 질문과 답변을 확인해 주세요.'),
    'comment_reply_notice':('내 댓글에 답글이 달렸어요','게시판에서 답글을 확인해 주세요.'),
    'promotion_notice':('Blissful Studio 할인 및 이벤트 소식','The Beatitudes에서 새로운 소식을 확인해 주세요.'),
    'payment_notice':('결제 확인 및 수강권 지급이 완료되었어요','구매내역에서 확인하고 수업을 예약해 주세요.'),
    'refund_notice':('수강권 환불 처리가 완료됐어요','내 정보의 구매내역에서 확인해 주세요.'),
    'review_available_notice':('수업 후기를 작성할 수 있어요','수강후기에서 완료한 수업의 후기를 남겨주세요.'),
    'review_gift_select_notice':('Coffee on us. · 음료 선택 가능','홈페이지 오른쪽 상단 알림함에서 승인일로부터 7일 이내에 음료를 선택해 주세요.'),
    'review_gift_notice':('컴포즈커피 기프티콘 발송이 완료됐어요','수강후기에서 지급 내역을 확인해 주세요.'),
    'garden_growth_notice':('식물이 자랐어요!','Greenhouse에서 확인해 보세요.'), 'material_notice':('새 수업 자료','받은 수업 자료에서 확인해 주세요.'), 'contact_reply_notice':('고객센터 답변','고객센터에서 확인해 주세요.'),'direct_message_notice':('새 개인 메시지가 도착했어요','로그인 후 개인 메시지에서 확인해 주세요.'),
    'exam_comment_notice':('모의고사 리포트에 코멘트가 도착했어요','My Progress의 모의고사 결과에서 확인해 주세요.')}


def queue_content_notification(c,kind,object_id,owner=None,exclude=None):
    if kind not in NEW_NOTIFICATION_KINDS: raise ValueError('Invalid notification kind.')
    stamp=time.time()
    for r in c.execute(f"SELECT id,email FROM students WHERE verified=1 AND {kind}=1 AND (? IS NULL OR id=?)",(owner,owner)):
        ident=r['id']
        if ident==exclude or ident==settings.REVIEW_ID or ident.startswith('trialguest_') or not r['email'] or r['email'].endswith('.invalid'): continue
        event_key='content:'+kind+':'+object_id+':'+ident
        c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',(event_key,kind,ident,object_id,stamp))


def gift_notice_allowed(gift, kind):
    allowed = ('approved',) if kind == 'review_gift_select_notice' else ('sent','received')
    return bool(gift and review_rewards.gift_status(gift) in allowed)


def content_notification_allowed(c,r):
    kind,obj,owner=r['kind'],r['object_id'],r['student_id']
    if kind=='direct_message_notice':
        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='direct_message' AND owner=?",(obj,owner)).fetchone()
        return bool(row and json.loads(row['payload']).get('sender')=='teacher')
    if kind=='material_notice': return bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='lesson_material' AND owner=?",(obj,owner)).fetchone())
    if kind=='contact_reply_notice': return any(reply.get('id')==obj for item in studio_read(c,'customer_enquiry',owner) for reply in item.get('replies',[]))
    if kind=='student_board_notice': return board_post_access(c,obj)
    if kind in ('beatitudes_notice','promotion_notice'): return daily_comment_access(c,obj,False)
    if kind=='lesson_note_notice': return bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(obj,owner)).fetchone())
    if kind=='comment_reply_notice': return bool(visible_reply_post(c, obj, owner))
    if kind=='lesson_reply_notice':
        message=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='note_question' AND owner=?",(obj,owner)).fetchone()
        if not message: return False
        payload=json.loads(message['payload'])
        return payload.get('sender')=='teacher' and bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(payload.get('note_id'),owner)).fetchone())
    return account_notice_allowed(c, kind, obj, owner)


def visible_reply_post(c, reply, owner):
    row = c.execute("""SELECT reply.post_id, parent.student_id FROM board_comments reply
                       JOIN board_comments parent ON reply.parent_id=parent.id
                       AND reply.post_id=parent.post_id WHERE reply.id=?""", (reply,)).fetchone()
    if not row or row['student_id'] != owner:
        return None
    post = row['post_id']
    allowed = daily_comment_access(c, post[6:]) if post.startswith('daily:') else board_post_access(c, post)
    return post if allowed else None


def exam_comment_saved(c, attempt, owner):
    # Deleting the comment or its exam also withdraws an undelivered notice.
    table = c.execute("SELECT 1 FROM sqlite_master WHERE name='speaking_comments'").fetchone()
    return bool(table and c.execute('SELECT 1 FROM speaking_comments WHERE owner=? AND attempt=?',
                                    (owner, attempt)).fetchone())


def account_notice_allowed(c, kind, obj, owner):
    if kind=='exam_comment_notice': return exam_comment_saved(c, obj, owner)
    if kind=='garden_growth_notice': return bool(re.fullmatch(r'(?:0|[1-9][0-9]*)-(?:5|15|35|43|51|60|70|80|90|100)',obj) and c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone())
    if kind=='review_available_notice': return any(b['id']==obj for b,_ in lesson_reviews.available_review_bookings(c,owner,context.now(),True))
    if kind in ('review_gift_notice','review_gift_select_notice'):
        g=next((g for g in studio_read(c,'review_gift',owner) if g['id']==obj),None)
        return gift_notice_allowed(g, kind)
    if kind in ('payment_notice','refund_notice'):
        order=c.execute('SELECT status,amount FROM pass_orders WHERE id=? AND student_id=?',(obj,owner)).fetchone()
        return bool(order and order['amount']>0 and (order['status']=='paid' if kind=='payment_notice' else order['status']=='refunded'))
    return False
