"""Teacher-managed private topic drafts and approved daily prompts."""
from studio_ai_response import response_text
from studio_request_context import optional_post_object
import json
import os
from datetime import date, timedelta
from urllib.request import Request

from flask import request
from studio_ai_budget import record_openai_usage
from studio_diary_images import image_from_payload, image_position, set_image
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_topic_plan import (
    ChangedTopic, duplicate_dates, move_drafts, pending_count, put_topic, reviewed_items,
    seven_days, teacher_items, teacher_topic, topic_for, weekly_plan,
)


def clean_topic(data):
    fields=[data.get(k,'') for k in ('topic','hint','example')]
    if not all(isinstance(x,str) for x in fields):
        raise ValueError('주제와 예문을 확인해 주세요.')
    topic,hint,example=(x.strip() for x in fields)
    if not 1<=len(topic)<=200 or len(hint)>300 or not 1<=len(example)<=500:
        raise ValueError('주제 200자, 한국어 설명 300자, 예문 500자 이내로 작성해 주세요.')
    return topic,hint,example


REFLECTION_LIMITS = dict(title=100, quote=500, reference=120, quote_ko=500,
                         reading_ko=700, thought=300, thought_ko=300)


def _reflection_starters(values):
    if not isinstance(values, list) or len(values) > 3 or any(
            not isinstance(text, str) or not 1 <= len(text.strip()) <= 160 for text in values):
        raise ValueError('첫 문장 힌트는 각각 160자 이내로 3개까지 입력해 주세요.')
    return [text.strip() for text in values]


def clean_reflection(value):
    """Only bounded teacher text belongs to a reflection. Plain prompts omit it."""
    if value is None:
        return None
    if not isinstance(value, dict) or value.keys() - REFLECTION_LIMITS.keys() - {'starters'}:
        raise ValueError('묵상 주제 형식을 확인해 주세요.')
    result = {}
    for name, limit in REFLECTION_LIMITS.items():
        text = value.get(name, '')
        if not isinstance(text, str) or len(text.strip()) > limit:
            raise ValueError('묵상 내용과 글자 수를 확인해 주세요.')
        if text.strip():
            result[name] = text.strip()
    if 'title' not in result:
        raise ValueError('묵상 제목을 입력해 주세요.')
    starters = _reflection_starters(value.get('starters', []))
    if starters:
        result['starters'] = starters
    return result


def reserve_topic_request(db, today):
    with db() as c:
        schema(c)
        c.execute('BEGIN IMMEDIATE')
        uses = c.execute('SELECT uses FROM diary_topic_ai_usage WHERE day=?',(today,)).fetchone()
        if uses and uses[0] >= 3:
            return False
        c.execute('DELETE FROM diary_topic_ai_usage WHERE day<?',(today,))
        c.execute('INSERT INTO diary_topic_ai_usage VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
        c.commit()
        return True


def recommend_topics(db, today, day, open_url):
    props={k:{'type':'string'} for k in ('topic','hint','example')}
    payload=dict(model=os.environ.get('OPENAI_PROOFREAD_MODEL','').strip() or 'gpt-4.1-mini',
        instructions=('Suggest seven distinct, welcoming daily English diary prompts for adult learners. '
            'Themes: gratitude, kindness, everyday joys, reflection, patience, hope and meaningful connections. '
            'Avoid intrusive personal questions, assumptions about religion, or pressure to disclose private experiences. '
            'Each topic is a short English question, hint is simple Korean, example is one or two short English sentences. '
            'Topic <=200 characters, hint <=300, example <=500. Return exactly seven distinct entries.'),
        input='Seven consecutive days starting '+day+'. No student information is provided.',
        text={'format':{'type':'json_schema','name':'weekly_diary_topics','strict':True,'schema':{
            'type':'object','properties':{'topics':{'type':'array','items':{'type':'object','properties':props,
            'required':list(props),'additionalProperties':False}}},'required':['topics'],'additionalProperties':False}}},
        max_output_tokens=3000,store=False)
    req=Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),
        headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'},method='POST')
    with open_url(req,timeout=30) as res:
        result=json.loads(res.read(100000))
    with db() as c:
        record_openai_usage(c,today,payload['model'],result)
    if result.get('status')!='completed': raise ValueError('Incomplete recommendations')
    output=response_text(result)
    topics=json.loads(output)['topics']
    if not isinstance(topics,list) or len(topics)!=7: raise ValueError('Expected seven topics')
    cleaned=[clean_topic(item) for item in topics]
    if len({t[0].casefold() for t in cleaned})!=7: raise ValueError('Duplicate topics')
    return cleaned


def save_topic(c, day, data, action, now, max_chars):
    values = clean_topic(data)
    reflection = clean_reflection(data.get('reflection'))
    picture = image_from_payload(data)
    position = image_position(data, max_chars) if 'image_position' in data else None
    saving_draft = action == 'save_draft'
    # Starting a revision of a published prompt should retain its photo. A
    # subsequent explicit removal uses the normal empty-image sentinel.
    if saving_draft and picture is None and not c.execute(
            'SELECT 1 FROM diary_topic_drafts WHERE day=?', (day,)).fetchone():
        published = c.execute("""SELECT image,position FROM diary_images
                                 WHERE scope='topic' AND owner='' AND day=?""", (day,)).fetchone()
        if published:
            picture = published['image']
            if position is None:
                position = published['position']
    put_topic(c, day, values, now().isoformat(), draft=saving_draft, reflection=reflection)
    if saving_draft:
        set_image(c, 'draft', '', day, picture, position)
        return
    if picture is None:
        draft = c.execute("""SELECT i.image,i.position FROM diary_topic_drafts d
            LEFT JOIN diary_images i ON i.scope='draft' AND i.owner='' AND i.day=d.day
            WHERE d.day=?""", (day,)).fetchone()
        if draft:
            picture = draft['image'] if draft['image'] is not None else b''
            if position is None:
                position = draft['position'] if draft['position'] is not None else -1
    set_image(c, 'topic', '', day, picture, position)
    c.execute('DELETE FROM diary_topic_drafts WHERE day=?', (day,))
    set_image(c, 'draft', '', day, b'')


def update_topic(c, day, action, data, now, max_chars):
    if action == 'delete':
        c.execute('DELETE FROM diary_topics WHERE day=?',(day,))
        set_image(c,'topic','',day,b'')
    elif action == 'discard':
        c.execute('DELETE FROM diary_topic_drafts WHERE day=?',(day,))
        set_image(c,'draft','',day,b'')
    elif action in ('approve','save_draft'):
        save_topic(c,day,data,action,now,max_chars)
    else:
        raise ValueError('잘못된 요청입니다.')


def _weekly_change(c, data, valid_day, now, max_chars):
    if data.get('action') == 'move':
        source, target = reviewed_items(c, [data.get('source'), data.get('target')], valid_day)
        move_drafts(c, source, target, now().isoformat())
    elif data.get('action') == 'approve_many':
        items = reviewed_items(c, data.get('days'), valid_day)
        if not all(item['draft'] for item in items):
            raise ValueError('승인할 초안이 없는 날짜가 있어요.')
        # Publish only the reviewed, server-stored versions. Never accept
        # replacement text or pictures from a bulk approval request.
        for item in items:
            save_topic(c, item['day'], item['draft'], 'approve', now, max_chars)
    else:
        raise ValueError('잘못된 요청입니다.')
    return dict(ok=True, pending_count=pending_count(c))


def _week_read(c, today, valid_day, data):
    if request.method == 'POST':
        day, topic = data.get('day'), data.get('topic')
        if not valid_day(day) or not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 200:
            raise ValueError('날짜와 주제를 확인해 주세요.')
        return dict(duplicates=duplicate_dates(c, {day: topic})[day])
    current = date.fromisoformat(today)
    monday = current - timedelta(days=current.weekday())
    return weekly_plan(c, valid_day(request.args.get('day', monday.isoformat())), today)


def _generation_snapshot(c, days, data):
    versions = [dict(day=item['day'], version=item['version']) for item in teacher_items(c, days)]
    if data.get('days', versions) != versions or data.get('version', versions[0]['version']) != versions[0]['version']:
        raise ChangedTopic()
    return versions


def register_diary_topics(app, db, diary_owner, teacher_allowed, now, reply, valid_day, max_chars, open_url):
    def generate_topics(today, day, data):
        start = valid_day(day)
        if start < date.fromisoformat(today) or start > date.fromisoformat(today)+timedelta(days=180):
            return reply(400,error='오늘부터 180일 이내의 시작 날짜를 선택해 주세요.')
        if not os.environ.get('OPENAI_API_KEY'):
            return reply(503,error='AI 추천 설정을 확인해 주세요.')
        days = seven_days(start)
        # Do not hold a SQLite transaction open across the external request.
        with db() as c:
            schema(c)
            c.execute('BEGIN')
            try:
                versions = _generation_snapshot(c, days, data)
            except ChangedTopic as exc:
                return reply(409, error=str(exc))
        if not reserve_topic_request(db,today):
            return reply(429,error='오늘의 AI 주제 추천 한도에 도달했습니다.')
        try:
            cleaned = recommend_topics(db,today,day,open_url)
        except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
            return reply(502,error='AI 추천을 가져오지 못했습니다. 다시 시도해 주세요.')
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            try:
                _generation_snapshot(c, days, dict(days=versions))
            except ChangedTopic as exc:
                return reply(409, error=str(exc))
            for key, values in zip(days, cleaned, strict=True):
                put_topic(c, key, values, now().isoformat(), draft=True)
                set_image(c, 'draft', '', key, b'')
            result = teacher_topic(c, day, today)
            c.commit()
            return reply(ok=True, **result)

    @app.route('/api/admin/diary/topics', methods=['GET', 'POST'])
    def teacher_diary_week():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        data = optional_post_object()
        if data is None:
            return reply(400,error='잘못된 요청입니다.')
        read = request.method == 'GET' or data.get('action') == 'duplicates'
        with db() as c:
            schema(c)
            c.execute('BEGIN' if read else 'BEGIN IMMEDIATE')
            try:
                if read:
                    result = _week_read(c, now().date().isoformat(), valid_day, data)
                else:
                    result = _weekly_change(c, data, valid_day, now, max_chars)
            except ValueError as exc:
                c.rollback()
                return reply(409 if isinstance(exc, ChangedTopic) else 400, error=str(exc))
            c.commit()
            return reply(**result)

    @app.get('/api/student/diary/topic')
    def student_diary_topic():
        if not diary_owner():
            return reply(403,error='회원 로그인 후 이용해 주세요.')
        today=now().date().isoformat()
        day=request.args.get('day',today)
        if not valid_day(day) or day>today:
            return reply(400,error='날짜를 확인해 주세요.')
        with db() as c:
            schema(c)
            return reply(topic=topic_for(c, day, include_reflection=True))


    @app.route('/api/admin/diary/topic', methods=['GET','POST'])
    def teacher_diary_topic():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        today = now().date().isoformat()
        data = optional_post_object()
        if data is None:
            return reply(400,error='잘못된 요청입니다.')
        day = data.get('day',request.args.get('day',today))
        if not valid_day(day):
            return reply(400,error='날짜를 확인해 주세요.')
        action = data.get('action','approve')
        if request.method=='POST' and action=='generate':
            return generate_topics(today,day,data)
        with db() as c:
            schema(c)
            if request.method=='GET':
                c.execute('BEGIN')
                return reply(**teacher_topic(c,day,today))
            c.execute('BEGIN IMMEDIATE')
            try:
                if 'version' in data:
                    reviewed_items(c, [dict(day=day, version=data['version'])], valid_day)
                update_topic(c,day,action,data,now,max_chars)
            except ValueError as exc:
                c.rollback()
                return reply(409 if isinstance(exc, ChangedTopic) else 400, error=str(exc))
            result = teacher_topic(c, day, today)
            c.commit()
            return reply(ok=True, **result)
