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


def _growth(c, owner, total, *, record_cycle):
    latest = next(iter(studio_read(c, 'teacher_level_history', owner, limit=1)), {})
    old = c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?', (owner,)).fetchone()
    completed = old['completed'] if old else 0
    result = garden_growth_state(latest.get('level', 'unassessed'), total, completed)
    if record_cycle and result['master_count'] > completed:
        c.execute("""INSERT INTO learning_garden_cycles(owner,completed) VALUES(?,?)
                     ON CONFLICT(owner) DO UPDATE SET completed=MAX(completed,excluded.completed)""",
                  (owner, result['master_count']))
    return result


def garden_level_progress(c, owner):
    """Update completed cycles without loading the private activity breakdown."""
    total = c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=?', (owner,)).fetchone()[0]
    return _growth(c, owner, total, record_cycle=True)


def garden_summary(c, owner, *, day=None, record_cycle=False):
    """Private activity summary. Teacher views and previews are read-only."""
    rows = c.execute("""SELECT activity, COUNT(*) AS n, SUM(day=?) AS today
                        FROM learning_garden WHERE owner=? GROUP BY activity""", (day, owner)).fetchall()
    counts = {row['activity']: row['n'] for row in rows}
    total = sum(counts.values())
    summary = _growth(c, owner, total, record_cycle=record_cycle)
    summary.update(points=total, counts=counts)
    if day is not None:
        summary.update(today=sum(row['today'] for row in rows), limit=GARDEN_LIMIT)
    return summary


GARDEN_MILESTONE_TEXT={5:'작은 새싹이 돋았어요!',15:'새로운 잎이 자랐어요!',35:'꽃봉오리가 생겼어요!',43:'꽃이 피기 시작했어요!',51:'꽃이 활짝 피었어요!',60:'씨앗이 생기기 시작했어요!',70:'씨앗이 점점 커지고 있어요!',80:'씨앗이 여물고 있어요!',90:'씨앗이 다 여물었어요!',100:'새로운 씨앗을 심었어요!'}


def garden_notice_text(obj):
    _,threshold=map(int,obj.split('-'))
    return GARDEN_MILESTONE_TEXT[threshold],'Garden에서 확인해 보세요.'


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
            garden = garden_summary(c, owner, day=day, record_cycle=True)
            garden.update(care(c, owner, day, owner))
            c.commit()
            return jsonify(awarded=awarded, **garden)
