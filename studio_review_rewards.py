import json
import time
from datetime import date

from flask import jsonify, request

import studio_pass_orders as pass_orders
import studio_request_context as context
import studio_settings as settings
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import auth, body, error, review_request, teacher_required


# One review per ended confirmed booking. Reward units are based only on purchased regular passes.
# All submissions and payout records are serialized by BEGIN IMMEDIATE.
def review_completed_booking(c, owner, ident):
    r=c.execute("SELECT * FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo')",(ident,owner)).fetchone()
    return r if r and r['date']+'T'+r['end']<=context.now().strftime('%Y-%m-%dT%H:%M') else None


def review_reward_units(c,b):
    if settings.DEMO or settings.STAGING or settings.REVIEW_MODE or settings.CLIENT.startswith('test_') or not b or b['status']!='paid' or b['duration'] not in (25,50,100) or not b['pass_order']: return 0
    try:
        alloc=json.loads(b['pass_allocations']) if b['pass_allocations'] else [[b['pass_order'],1]]
        if not alloc or abs(sum(float(q) for _,q in alloc)-1)>1e-8 or any(float(q)<=0 for _,q in alloc): return 0
        for oid,_ in alloc:
            o=c.execute('SELECT * FROM pass_orders WHERE id=? AND student_id=?',(oid,b['student_id'])).fetchone()
            if not o or o['duration']!=b['duration'] or o['quantity'] not in (4,8) or o['amount']<=0 or not o['paymentKey'] or o['status'] not in ('paid','refund_pending','refunded'): return 0
    except (ValueError,TypeError,KeyError,IndexError): return 0
    return 1 if b['duration']==25 else 2


GIFT_DRINKS={'hotcoffee':'따뜻한 아메리카노','icedcoffee':'아이스 아메리카노','hottea':'따뜻한 티','icedtea':'아이스티'}
GIFT_SELECTION_SECONDS=7*24*3600


def gift_status(g):
    state=g.get('status','sent') # previous records represented already-sent gifts
    if state=='approved' and time.time()>=g.get('selection_expires',0): return 'expired'
    return state


def gift_public(g):
    state=gift_status(g)
    return dict(id=g['id'],status=state,review_ids=g.get('review_ids',[]),created=g['created'],approved_at=g.get('approved_at'),selection_expires=g.get('selection_expires'),drink=GIFT_DRINKS.get(g.get('drink'),'기존 지급 내역 · 음료 미기록' if state in ('sent','received') else ''),selected_at=g.get('selected_at'),sent_at=g.get('sent_at',g['created'] if state in ('sent','received') else None),received_at=g.get('received_at'),reference=g.get('reference',''),use_expires=g.get('use_expires'))


def gift_update(c,g,**changes):
    payload={k:v for k,v in g.items() if k not in ('id','owner','kind','created')}
    payload.update(changes)
    studio_save(c,'review_gift',g['owner'],payload,g['id'])


def gift_event(c,kind,owner,ident):
    c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',('content:'+kind+':'+ident+':'+owner,kind,owner,ident,time.time()))


def review_gift_state(c,owner):
    reviews=studio_read(c,'review',owner); gifts=studio_read(c,'review_gift',owner)
    used={ident for gift in gifts for ident in gift.get('review_ids',[])}
    eligible=[]
    for r in reviews:
        b=review_completed_booking(c,owner,r.get('booking')) if r.get('booking') else None
        units=review_reward_units(c,b) if r.get('reward_units') else 0
        if r.get('state')=='approved' and r['id'] not in used and units==r.get('reward_units') and units in (1,2): eligible.append(r)
    eligible.sort(key=lambda r:(r['created'],r['id']))
    halves=[r['id'] for r in eligible if r['reward_units']==1]
    groups=[[r['id']] for r in eligible if r['reward_units']==2]+[halves[i:i+2] for i in range(0,len(halves)-1,2)]
    return groups, len(halves)%2, gifts, used


def register_routes(app):
    @app.route('/api/admin/review-gifts',methods=['GET','POST'])
    @teacher_required('Teacher access required.')
    def review_gifts():
        try:
            with context.db() as c:
                if request.method=='POST':
                    x=body(); owner=studio_text(x,'owner',100); action=x.get('action')
                    c.execute('BEGIN IMMEDIATE')
                    if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
                    groups,_,gifts,_=review_gift_state(c,owner)
                    if action=='approve':
                        ids=x.get('review_ids')
                        if not isinstance(ids,list) or len(ids) not in (1,2) or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids): return error('Invalid reward.')
                        if not any(set(g)==set(ids) for g in groups): return error('이미 승인되었거나 지급 조건이 변경되었습니다.',409)
                        stamp=time.time()
                        ident=studio_save(c,'review_gift',owner,{'review_ids':ids,'status':'approved','approved_at':stamp,'selection_expires':stamp+GIFT_SELECTION_SECONDS})
                        gift_event(c,'review_gift_select_notice',owner,ident)
                    elif action in ('send','receive'):
                        g=next((g for g in gifts if g['id']==x.get('gift_id')),None)
                        if not g: return error('Gift not found.',404)
                        if action=='send':
                            if gift_status(g)!='selected': return error('음료 선택 완료 건만 발송 처리할 수 있습니다.',409)
                            if x.get('confirmed') is not True: return error('실제 발송을 확인해 주세요.')
                            reference=studio_text(x,'reference',200,False)
                            expiry=studio_text(x,'use_expires',10,False)
                            if expiry and (date.fromisoformat(expiry).isoformat()!=expiry or expiry<context.now().date().isoformat()): return error('사용 만료일을 확인해 주세요.')
                            gift_update(c,g,status='sent',sent_at=time.time(),reference=reference,use_expires=expiry)
                            gift_event(c,'review_gift_notice',owner,g['id'])
                        else:
                            if gift_status(g)!='sent' or x.get('confirmed') is not True: return error('실제 수신 확인 후 처리해 주세요.',409)
                            gift_update(c,g,status='received',received_at=time.time())
                    else: return error('Invalid action.')
                    c.commit(); return jsonify(ok=True)
                rows=[]
                requested=request.args.get('student_id'); names=pass_orders.admin_student_display_names(c)
                for s in c.execute('SELECT id,name,phone FROM students WHERE (? IS NULL OR id=?) ORDER BY name',(requested,requested)):
                    groups,half,gifts,_=review_gift_state(c,s['id'])
                    reviews=studio_read(c,'review',s['id'])
                    mapped={rid:g for g in gifts for rid in g.get('review_ids',[])}
                    if requested or groups or half or gifts:
                        rows.append(dict(owner=s['id'],name=s['name'],student_display_name=names.get(s['id'],s['name']),phone=s['phone'],groups=groups,half=half,gifts=[gift_public(g) for g in gifts],reviews=[dict(id=r['id'],created=r['created'],rating=r['rating'],text=r['text'],state=r['state'],gift_id=mapped[r['id']]['id'] if r['id'] in mapped else None) for r in reviews]))
                return jsonify(students=rows)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))

    @app.post('/api/studio/gift-selection')
    def gift_selection():
        if review_request() or auth(): return error('Member sign-in required.',403)
        try:
            x=body(); ident=studio_text(x,'gift_id',100); event=studio_text(x,'notification_id',300); drink=x.get('drink')
            if not isinstance(drink,str) or drink not in GIFT_DRINKS: return error('음료를 선택해 주세요.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE'); a=context.student(c)
                if not a or a['guest_trial']: return error('회원 로그인 후 이용해 주세요.',403)
                owner=a['id']; expected='content:review_gift_select_notice:'+ident+':'+owner
                if event!=expected or not c.execute('SELECT 1 FROM content_notification_events WHERE event_key=? AND student_id=? AND kind=? AND object_id=?',(event,owner,'review_gift_select_notice',ident)).fetchone(): return error('해당 알림을 확인해 주세요.',404)
                g=next((g for g in studio_read(c,'review_gift',owner) if g['id']==ident),None)
                if not g or gift_status(g)!='approved': return error('선택 기간이 만료되었거나 이미 선택했습니다.',409)
                gift_update(c,g,status='selected',drink=drink,selected_at=time.time())
                c.execute('INSERT OR IGNORE INTO site_notification_reads VALUES(?,?)',(owner,event))
                c.commit(); return jsonify(ok=True)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))
