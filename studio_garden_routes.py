import hashlib
import re
import sqlite3
import time

from flask import current_app, request

import studio_request_context as context
import studio_settings as settings
from studio_garden_progress import GARDEN_GIFTS, GARDEN_LIMIT, garden_progress, garden_level_progress, growth_steps
from studio_garden_care import care, garden_layouts, garden_look, garden_seeds, plant_seed, save_garden_layout, save_garden_look, settle_plant
from studio_garden_writing import own_sky
from studio_garden_messages import manage_water_messages, message_order, water_messages
from studio_friend_directory import profile
from studio_daily_question import party
from studio_garden_comments import comment_count, encouragement_count
from studio_garden_water_history import cycle_scope
from studio_http import private_json
from studio_items import StudioActionError
from studio_request_context import body, error, review_request


GARDEN_MILESTONE_TEXT={5:'작은 새싹이 돋았어요!',15:'새로운 잎이 자랐어요!',35:'꽃봉오리가 생겼어요!',43:'꽃이 피기 시작했어요!',51:'꽃이 활짝 피었어요!',60:'씨앗이 생기기 시작했어요!',70:'씨앗이 점점 커지고 있어요!',80:'씨앗이 여물고 있어요!',90:'씨앗이 다 여물었어요!',100:'새로운 씨앗을 심었어요!'}


def garden_notice_text(obj):
    _,threshold=map(int,obj.split('-'))
    return GARDEN_MILESTONE_TEXT[threshold],'My Learning에서 확인해 보세요.'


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
    # A busy day of study never keeps the plant from the day's first sunlight or soil.
    if used >= GARDEN_LIMIT and (activity not in GARDEN_GIFTS or c.execute(
            'SELECT 1 FROM learning_garden WHERE owner=? AND day=? AND activity=?', (owner, day, activity)).fetchone()):
        return False
    before = garden_level_progress(c, owner)
    awarded = c.execute('INSERT OR IGNORE INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                        (owner, day, activity, item_hash, time.time())).rowcount == 1
    if awarded:
        after = garden_level_progress(c, owner)
        settle_plant(c, owner, before, after)
        queue_garden_growth(c, owner, before, after)
    return awarded


def garden_gain(c, owner, before, **gifts):
    """What the member just gave the plant and how far it grew, for the moment shown right after. None when nothing counted."""
    given = [gift for gift, awarded in gifts.items() if awarded]
    return dict(gifts=given, grown=growth_steps(c, owner) - before) if given else None


def award_review(c, owner, day, activity):
    """One growth point a day for reviewing, whatever the member remembered."""
    digest = hashlib.sha256(('review:' + activity).encode()).hexdigest()
    return award_garden_activity(c, owner, day, activity, digest)


def award_content(c, owner, day, post):
    """Fresh soil for reading one public Toofish post, once a day for each post."""
    if not isinstance(post, str) or not c.execute("""SELECT 1 FROM studio_items WHERE id=? AND kind='daily_marketing'
            AND owner='public_marketing' AND json_extract(payload,'$.published')=1""", (post,)).fetchone():
        return None
    return award_garden_activity(c, owner, day, 'content', hashlib.sha256(('content:' + post).encode()).hexdigest())


def award_reader(c, owner, day):
    """Fresh soil once a day for a minute of reading in Reader."""
    read = c.execute("SELECT seconds FROM study_time WHERE owner=? AND day=? AND area='reader'", (owner, day)).fetchone()
    if not read or read[0] < 60:
        return False
    return award_garden_activity(c, owner, day, 'read', hashlib.sha256(b'reader').hexdigest())


def award_diary(c, owner, day, entry):
    """Sunlight for a diary finished today, once for each diary. The diary is saved even when the garden cannot be."""
    digest = hashlib.sha256(('diary:' + entry).encode()).hexdigest()
    c.execute('SAVEPOINT diary_food')
    try:
        awarded = award_garden_activity(c, owner, day, 'diary', digest, once=True)
    except sqlite3.Error as exc:
        c.execute('ROLLBACK TO diary_food')
        current_app.logger.warning('Diary food was not recorded: %s', type(exc).__name__)
        awarded = False
    c.execute('RELEASE diary_food')
    return awarded


def register_routes(app):
    @app.route('/api/admin/garden/water-messages', methods=['GET', 'POST'])
    @context.teacher_required('관리자 로그인 후 이용해 주세요.')
    def admin_garden_messages():
        data = context.optional_post_object()
        if data is None:
            return error('문구 관리 요청을 확인해 주세요.')
        result = {}
        with context.db() as c:
            if request.method == 'POST':
                c.execute('BEGIN IMMEDIATE')
                try:
                    result = manage_water_messages(c, data)
                except StudioActionError as exc:
                    return error(str(exc), exc.status)
            result.update(items=water_messages(c), order=message_order(c))
            c.commit()
            return private_json(ok=True, **result)

    @app.route('/api/studio/garden',methods=['GET','POST'])
    def learning_garden():
        if review_request(): return error('Unavailable in review mode.',403)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            owner=context.learning_member_id(c)
            if not owner: return error('Member sign-in required.',403)
            day=context.now().date().isoformat(); awarded=False; before=growth_steps(c,owner)
            if request.method=='POST':
                x=body(); activity=x.get('activity'); item=x.get('item_hash')
                if 'seed' in x:
                    if not plant_seed(c,owner,garden_level_progress(c,owner),x.get('cycle'),x['seed']):
                        return error('지금은 이 씨앗을 고를 수 없어요. 새로고침한 뒤 다시 골라 주세요.',409)
                elif 'look' in x:
                    if not save_garden_look(c,owner,x['look']): return error('선택을 저장하지 못했어요. 새로고침한 뒤 다시 골라 주세요.')
                elif 'layout' in x:
                    if not save_garden_layout(c,owner,garden_level_progress(c,owner),x['layout']):
                        return error('화분 위치를 저장하지 못했어요. 새로고침한 뒤 다시 옮겨 주세요.',409)
                elif 'post' in x:
                    awarded=award_content(c,owner,day,x['post'])
                    if awarded is None: return error('글을 찾을 수 없어요.',404)
                elif activity not in ('read','listen','shadow') or not isinstance(item,str) or not re.fullmatch(r'[a-f0-9]{64}',item): return error('Invalid learning activity.')
                else: awarded=award_garden_activity(c,owner,day,activity,item)
            progress=garden_progress(c,owner,day,persist=True)
            scope=cycle_scope(c,owner,progress['master_count'],progress['master_count'])
            progress.update(care(c,owner,day,owner,scope))
            progress['visitors']=c.execute('SELECT COUNT(*) FROM garden_water w WHERE w.owner=:owner AND w.day=:day AND w.visitor<>:owner AND '+scope.clause('w.owner','w.day','w.visitor'),dict(owner=owner,day=day,**scope.params())).fetchone()[0]
            progress['seeds']=garden_seeds(c,owner,progress)
            progress['layouts']=garden_layouts(c,owner)
            progress['look']=garden_look(c,owner)
            progress['writing_sky']=own_sky(c,owner,day)
            mine=profile(c,owner)
            progress.update(audience=mine['audience'],code=mine['code'],comments=comment_count(c,owner,owner),encouragements=encouragement_count(c,owner,owner,scope),party=party(c,owner,day))
            c.commit()
            return private_json(awarded=awarded,gain=garden_gain(c,owner,before,food=awarded),**progress)
