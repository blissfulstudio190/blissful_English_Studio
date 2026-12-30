import json
import sqlite3
from datetime import datetime, timedelta
from html import escape

from flask import jsonify, request

import studio_request_context as context
import studio_review_rewards as review_rewards
import studio_settings as settings
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import auth, body, error, review_request


def available_review_bookings(c, owner, current, recent_only=False):
    # A real member sees their own ended, not-yet-reviewed confirmed bookings.
    # External reminders are limited to the 24 hours following completion.
    reviewed={r.get('booking') for r in studio_read(c,'review',owner)}
    cutoff=(current-timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
    until=current.strftime('%Y-%m-%dT%H:%M')
    query="SELECT id,date,start,end,duration,status FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND date||'T'||end<=?"
    params=[owner,until]
    if recent_only:
        query+=" AND status='paid' AND date||'T'||end>=?"
        params.append(cutoff)
    for b in c.execute(query+' ORDER BY date DESC,end DESC,id DESC',params):
        if b['id'] in reviewed: continue
        try: ended=datetime.fromisoformat(b['date']+'T'+b['end']).replace(tzinfo=settings.KST)
        except (TypeError,ValueError): continue
        yield b,ended.timestamp()


def review_notice_key(owner,booking):
    return 'content:review_available_notice:'+booking+':'+owner


def published_reviews():
    with context.db() as c:
        paid={ident for g in studio_read(c,'review_gift') if review_rewards.gift_status(g) in ('sent','received') for ident in g.get('review_ids',[])}
        items=[]
        for r in studio_read(c,'review'):
            if r.get('state')!='approved': continue
            if r.get('booking') and not review_rewards.review_completed_booking(c,r['owner'],r['booking']): continue
            anonymous=bool(r['owner'].startswith('guest_'))
            items.append({'rating':r['rating'],'text':r['text'],'name':'Anonymous visitor · unverified' if anonymous else 'Verified student','anonymous':anonymous,'gift_notice': '컴포즈커피 기프티콘을 제공받은 후기입니다.' if r['id'] in paid else '컴포즈커피 기프티콘 제공 이벤트에 참여한 후기입니다.' if r.get('reward_units') else ''})
        return items


def public_reviews():
    return jsonify(items=published_reviews())


def home_reviews():
    """Newest verified, approved reviews for the public homepage; empty until one exists."""
    try:
        rows=[r for r in published_reviews() if not r['anonymous'] and r['text'].strip()][:3]
    except sqlite3.Error:
        return ''
    if not rows: return ''
    cards=''.join('<li><p class="home-review-stars" role="img" aria-label="별점 5점 만점에 {0}점">{1}</p><p class="home-review-text">{2}</p><p class="tiny">수강 인증 회원{3}</p></li>'.format(
        int(r['rating']),'★'*int(r['rating']),escape(r['text'].strip()),' · '+escape(r['gift_notice']) if r['gift_notice'] else '') for r in rows)
    return '<section class="card" id="homeReviews" data-home-panel="booking" aria-labelledby="homeReviewsTitle"><div class="home-reviews-heading"><h2 id="homeReviewsTitle">수강 후기</h2><a class="link" href="/?page=reviews">전체 보기</a></div><ul>'+cards+'</ul></section>'


def moderate_review(c, owner, data):
    ident = data.get('id')
    if not isinstance(ident, str):
        raise ValueError('Invalid review.')
    row = c.execute("SELECT payload FROM studio_items WHERE kind='review' AND owner=? AND id=?", (owner,ident)).fetchone()
    if not row or data.get('state') not in ('approved','rejected'):
        raise ValueError('Invalid review.')
    payload = json.loads(row['payload'])
    if data['state'] == 'approved' and payload.get('booking') and not review_rewards.review_completed_booking(c,owner,payload['booking']):
        raise ValueError('취소 또는 결석 수업 후기는 공개할 수 없습니다.')
    for key in ('id','kind','owner','created'):
        payload.pop(key, None)
    payload['state'] = data['state']
    studio_save(c, 'review', owner, payload, data['id'])


def register_routes(app):
    app.get('/api/studio/reviews')(public_reviews)

    @app.post('/api/studio/reviews')
    def anonymous_review():
        return error('수업을 완료한 계정으로 로그인한 후 후기를 작성해 주세요.',403)

    @app.route('/api/studio/lesson-reviews',methods=['GET','POST'])
    def lesson_reviews():
        if review_request(): return error('Unavailable in review mode.',403)
        try:
            with context.db() as c:
                a=context.student(c)
                if not a or auth(): return error('로그인 후 이용해 주세요.',401)
                owner=a['id']
                if request.method=='POST':
                    if context.throttled('lesson_review'): return error('잠시 후 다시 시도해 주세요.',429)
                    x=body(); ident=studio_text(x,'booking',100); rating=x.get('rating'); text=studio_text(x,'text',1500)
                    if type(rating) is not int or not 1<=rating<=5: return error('별점을 선택해 주세요.')
                    c.execute('BEGIN IMMEDIATE')
                    b=review_rewards.review_completed_booking(c,owner,ident)
                    if not b: return error('완료된 본인 수업만 후기 작성이 가능합니다.',409)
                    if any(r.get('booking')==ident for r in studio_read(c,'review',owner)): return error('이미 후기를 작성한 수업입니다.',409)
                    studio_save(c,'review',owner,{'booking':ident,'rating':rating,'text':text,'state':'pending','anonymous':False,'reward_units':review_rewards.review_reward_units(c,b)})
                    c.commit(); return jsonify(ok=True),201
                mine=studio_read(c,'review',owner); done={r.get('booking') for r in mine}; options=[]
                for b in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo') ORDER BY date DESC,start DESC",(owner,)):
                    if b['id'] not in done and review_rewards.review_completed_booking(c,owner,b['id']): options.append(dict(id=b['id'],date=b['date'],start=b['start'],duration=b['duration'],reward_units=review_rewards.review_reward_units(c,b)))
                groups,half,gifts,used=review_rewards.review_gift_state(c,owner)
                gift_by_review={rid:g for g in gifts for rid in g.get('review_ids',[])}
                history=[dict(id=r['id'],booking=r.get('booking'),rating=r['rating'],text=r['text'],state=r['state'],created=r['created'],gifted=r['id'] in gift_by_review and review_rewards.gift_status(gift_by_review[r['id']]) in ('sent','received'),gift_status=review_rewards.gift_status(gift_by_review[r['id']]) if r['id'] in gift_by_review else None,reward_units=r.get('reward_units',0),valid=bool(review_rewards.review_completed_booking(c,owner,r['booking'])) if r.get('booking') else True) for r in mine]
                return jsonify(options=options,reviews=history,pending=len(groups)+sum(review_rewards.gift_status(g) in ('approved','selected') for g in gifts),half=half,paid=sum(review_rewards.gift_status(g) in ('sent','received') for g in gifts))
        except (ValueError,TypeError,KeyError) as e: return error(str(e))
