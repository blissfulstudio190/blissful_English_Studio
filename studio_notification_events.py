import hashlib
from collections import defaultdict
from datetime import datetime, timedelta

import studio_garden_routes as garden_routes
import studio_lesson_reviews as lesson_reviews
import studio_notice_visibility as notice_visibility
import studio_request_context as context
import studio_settings as settings
from studio_request_context import parse_date


def booking_notification_events(c, current, stamp, owner_filter, params, add):
    bookings = """SELECT id,student_id,date,start,end,duration,created,
                         EXISTS (SELECT 1 FROM booking_events
                                 WHERE booking_id=bookings.id AND action='rescheduled') AS moved
                  FROM bookings WHERE status='paid' AND date BETWEEN :today AND :until"""
    for r in c.execute(bookings + owner_filter, params):
        starts=datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=settings.KST); left=(starts-current).total_seconds()
        if left<=0: continue
        detail=f"{r['date']} {r['start']}–{r['end']}, {r['duration']}분"
        if stamp-86400<=r['created']<=stamp and not r['moved']: add('booking:'+r['id'],r['student_id'],'예약이 완료됐어요!',detail+'\n예약 내역은 홈페이지에서 확인해 주세요.')
        if 0<left<=86400: add('reminder:'+r['id']+':'+r['date']+':'+r['start'],r['student_id'],'수업이 곧 시작돼요!',detail+'\n예약하신 수업이 24시간 이내에 진행됩니다.','booking_reminder')


def slot_notification_events(c, users, add):
    # A saved exact slot is watched once per selection; it is never booked automatically.
    context.expire(c)
    for owner,u in users.items():
        if not u['slot_notice'] or not u['watch_token']: continue
        try:
            d=parse_date(u['watch_date']); n=int(u['watch_duration']); start=u['watch_start']
            if n in settings.VALID_DURATIONS and start in context.slots(c,d,n):
                add('slotwatch:'+owner+':'+u['watch_token'],owner,'원하는 수업 시간에 예약할 수 있어요!',f'{d} {start} · {n}분. 선착순으로 예약 가능하며 자동 예약되지는 않습니다.','slot_notice')
        except (ValueError,TypeError): continue


def pass_notification_events(c, stamp, owner_filter, params, add):
    active=defaultdict(list)
    for r in c.execute("SELECT id,student_id,duration,remaining,expires_at,created FROM pass_orders WHERE status='paid' AND remaining>0 AND (expires_at IS NULL OR expires_at>:stamp)" + owner_filter, params):
        active[r['student_id']].append(r)
        if r['expires_at'] is not None and 0<r['expires_at']-stamp<=7*86400:
            expiry=datetime.fromtimestamp(r['expires_at'],settings.KST).strftime('%Y-%m-%d %H:%M')
            add('expiry:'+r['id']+':'+str(r['expires_at']),r['student_id'],'수강권 만료일을 확인해 주세요',f"{r['duration']}분 수강권 {r['remaining']:g}회 · 유효기간 {expiry}",'renewal_reminder')
    for owner,orders in active.items():
        total=sum(float(r['remaining']) for r in orders)
        if 0<total<=1:
            # Send once for the currently active set of orders, not every run.
            key=hashlib.sha256('|'.join(sorted(r['id'] for r in orders)).encode()).hexdigest()
            add('low:'+owner+':'+key,owner,'영어로 더 많은 이야기를 나눠요!',f'잔여 수강권이 {total:g}회입니다. My profile 또는 Purchase Pass에서 확인해 주세요.','renewal_reminder')
    return active


def renewal_notification_events(c, current, users, active, owner_filter, params, add):
    # One optional renewal reminder for the most recent completed lesson when
    # there are no usable paid credits and no future confirmed bookings.
    future=set(); latest={}
    for r in c.execute("SELECT id,student_id,date,start,end FROM bookings WHERE status='paid' AND date>=:week_ago" + owner_filter + " ORDER BY date DESC,end DESC,id DESC", params):
        owner=r['student_id']
        if owner not in users or not users[owner]['renewal_reminder']: continue
        ends=datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=settings.KST)
        if ends>current: future.add(owner)
        elif (current-ends).total_seconds()<=7*86400 and owner not in latest: latest[owner]=r['id']
    for owner,last in latest.items():
        if owner not in future and not active.get(owner):
            add('renewal:'+owner+':'+last,owner,'다시 영어로 이야기해요!','마지막 예약 수업이 끝났고 남은 수강권과 다음 예약이 없습니다. 원하시면 홈페이지에서 새 수강권을 확인해 주세요.','renewal_reminder')


def change_and_reward_notification_events(c, owner_filter, params, add):
    for r in c.execute("SELECT e.* FROM booking_events e WHERE e.actor='admin' AND e.action IN ('cancelled','rescheduled') AND e.created>=:yesterday AND NOT EXISTS (SELECT 1 FROM booking_events newer WHERE newer.booking_id=e.booking_id AND newer.id>e.id)" + owner_filter, params):
        title='스튜디오에서 예약을 취소했습니다' if r['action']=='cancelled' else '스튜디오에서 예약을 변경했습니다'
        detail=f"기존: {r['old_date']} {r['old_start']}"+(f" → 변경: {r['new_date']} {r['new_start']}" if r['action']=='rescheduled' else '')
        add('adminchange:'+str(r['id']),r['student_id'],title,detail,'admin_change_reminder')
    # Positive adjustments from studio_grant are recorded with the reward reason.
    for r in c.execute("SELECT id,student_id FROM pass_adjustments WHERE reason='Referral reward' AND delta>0 AND created>=:yesterday" + owner_filter, params):
        add('reward:'+r['id'],r['student_id'],'친구 추천 보상이 지급됐어요','추천해 주셔서 감사합니다. 수강권 내역에서 보상을 확인해 주세요.')


def review_notification_events(c, current, users, add):
    # A stable per-booking event key shares the existing per-channel delivery log.
    # Do not notify for old lessons, already-reviewed lessons or cancelled/no-show bookings.
    for owner,u in users.items():
        if not u['review_available_notice']: continue
        for b,_ in lesson_reviews.available_review_bookings(c,owner,current,True):
            subject,content=notice_visibility.CONTENT_NOTIFICATION_TEXT['review_available_notice']
            add(lesson_reviews.review_notice_key(owner,b['id']),owner,subject,content,'review_available_notice')


def content_notification_events(c, users, owner_filter, params, add):
    for r in c.execute('SELECT * FROM content_notification_events WHERE created BETWEEN :yesterday AND :stamp' + owner_filter + ' ORDER BY created,event_key', params):
        if r['kind'] in notice_visibility.CONTENT_NOTIFICATION_TEXT and r['student_id'] in users and users[r['student_id']][r['kind']] and notice_visibility.content_notification_allowed(c,r):
            subject,content=garden_routes.garden_notice_text(r['object_id']) if r['kind']=='garden_growth_notice' else notice_visibility.CONTENT_NOTIFICATION_TEXT[r['kind']]
            add(r['event_key'],r['student_id'],subject,content,r['kind'])


def notification_events(c, current, only_owner=None, *, include_content=True):
    stamp=current.timestamp(); candidates=[]
    member_filter = ' AND id=:owner' if only_owner is not None else ''
    owner_filter = ' AND student_id=:owner' if only_owner is not None else ''
    params = dict(owner=only_owner, today=current.date().isoformat(),
                  until=(current.date() + timedelta(days=90)).isoformat(),
                  week_ago=(current.date() - timedelta(days=7)).isoformat(),
                  yesterday=stamp - 86400, stamp=stamp)
    # Only confirmed, real bookings owned by a verified member with a real email.
    users={r['id']:dict(r) for r in c.execute("SELECT id,email,watch_date,watch_start,watch_duration,watch_token,booking_reminder,renewal_reminder,admin_change_reminder,student_board_notice,beatitudes_notice,lesson_note_notice,lesson_reply_notice,slot_notice,comment_reply_notice,promotion_notice,payment_notice,refund_notice,review_available_notice,review_gift_notice,review_gift_select_notice,garden_growth_notice,material_notice,contact_reply_notice,direct_message_notice FROM students WHERE verified=1 AND email IS NOT NULL AND email<>''" + member_filter, params) if not r['id'].startswith('trialguest_') and r['id']!=settings.REVIEW_ID and not r['email'].endswith('.invalid')}
    def add(key,owner,subject,content,preference=None):
        if owner in users and (not preference or users[owner][preference]): candidates.append((key,users[owner]['email'],subject,content))
    booking_notification_events(c, current, stamp, owner_filter, params, add)
    slot_notification_events(c, users, add)
    active = pass_notification_events(c, stamp, owner_filter, params, add)
    renewal_notification_events(c, current, users, active, owner_filter, params, add)
    change_and_reward_notification_events(c, owner_filter, params, add)
    review_notification_events(c, current, users, add)
    # The inbox projects content separately with its current visibility rules.
    if include_content:
        content_notification_events(c, users, owner_filter, params, add)
    return candidates
