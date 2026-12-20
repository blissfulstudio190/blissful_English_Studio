import re
import time

from flask import jsonify, request

import studio_request_context as context
import studio_settings as settings
from studio_items import studio_read
from studio_learning_rules import garden_growth_state
from studio_garden_care import care
from studio_request_context import auth, body, error, review_request


GARDEN_LIMIT=12


def garden_level_progress(c,owner):
    latest=next(iter(studio_read(c,'teacher_level_history',owner,limit=1)),None)
    level=(latest or {}).get('level','unassessed')
    total=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=?',(owner,)).fetchone()[0]
    old=c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
    result=garden_growth_state(level,total,old['completed'] if old else 0)
    if result['master_count'] and (not old or result['master_count']>old['completed']):
        c.execute('INSERT INTO learning_garden_cycles(owner,completed) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET completed=MAX(completed,excluded.completed)',(owner,result['master_count']))
    return result


GARDEN_MILESTONE_TEXT={5:'작은 새싹이 돋았어요!',15:'새로운 잎이 자랐어요!',35:'꽃봉오리가 생겼어요!',43:'꽃이 피기 시작했어요!',51:'꽃이 활짝 피었어요!',60:'첫 열매가 맺혔어요!',70:'열매가 점점 커지고 있어요!',80:'열매가 익어가고 있어요!',90:'열매가 탐스럽게 익었어요!',100:'Master · 새로운 씨앗이 생겼어요!'}


def garden_notice_text(obj):
    cycle,threshold=map(int,obj.split('-'))
    return GARDEN_MILESTONE_TEXT[threshold],('Master '+str(cycle+1)+'회 · ' if threshold==100 else '')+'나의 학습 정원에서 확인해 보세요.'


def queue_garden_growth(c,owner,before,after):
    # One notice per growth transition; if a level unlock skips stages, show the latest milestone.
    # An existing milestone (or later one in the same cycle) is never sent again.
    if owner==settings.REVIEW_ID or owner.startswith('trialguest_'): return False
    cycle=after['master_count']
    if cycle>before['master_count']:
        cycle-=1; threshold=100
    else:
        reached=[n for n in GARDEN_MILESTONE_TEXT if before['growth_points']<n<=after['growth_points']]
        if not reached: return False
        threshold=max(reached)
    for r in c.execute("SELECT object_id FROM content_notification_events WHERE kind='garden_growth_notice' AND student_id=?",(owner,)):
        prior_cycle,prior_threshold=map(int,r['object_id'].split('-'))
        if (prior_cycle,prior_threshold)>=(cycle,threshold): return False
    obj=f'{cycle}-{threshold}'
    key=f'content:garden_growth_notice:{obj}:{owner}'
    return c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',(key,'garden_growth_notice',owner,obj,time.time())).rowcount==1


def award_garden_activity(c, owner, day, activity, item_hash, *, once=False):
    """Award a validated activity inside the caller's write transaction."""
    if once and c.execute("SELECT 1 FROM learning_garden WHERE owner=? AND activity=? AND item_hash=?",
                          (owner, activity, item_hash)).fetchone():
        return False
    used = c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?', (owner, day)).fetchone()[0]
    if used >= GARDEN_LIMIT:
        return False
    before = garden_level_progress(c, owner)
    awarded = c.execute('INSERT OR IGNORE INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                        (owner, day, activity, item_hash, time.time())).rowcount == 1
    if awarded:
        queue_garden_growth(c, owner, before, garden_level_progress(c, owner))
    return awarded


def register_routes(app):
    @app.route('/api/studio/garden',methods=['GET','POST'])
    def learning_garden():
        if review_request(): return error('Unavailable in review mode.',403)
        with context.db() as c:
            a=context.student(c)
            if not a or a['guest_trial'] or auth(): return error('Member sign-in required.',403)
            owner=a['id']; day=context.now().date().isoformat(); awarded=False
            c.execute('BEGIN IMMEDIATE')
            if request.method=='POST':
                x=body(); activity=x.get('activity'); item=x.get('item_hash')
                if activity not in ('read','listen','shadow') or not isinstance(item,str) or not re.fullmatch(r'[a-f0-9]{64}',item): return error('Invalid learning activity.')
                awarded=award_garden_activity(c,owner,day,activity,item)
            counts={r['activity']:r['n'] for r in c.execute('SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
            used=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?',(owner,day)).fetchone()[0]
            growth=garden_level_progress(c,owner)
            growth.update(care(c,owner,day,owner))
            c.commit()
            return jsonify(points=sum(counts.values()),counts=counts,today=used,limit=GARDEN_LIMIT,awarded=awarded,**growth)
