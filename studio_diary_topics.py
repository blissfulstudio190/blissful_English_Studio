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

MAX_BULK_TOPICS = 100


def topic_for(c, day, *, admin=False, draft=False):
    table = 'diary_topic_drafts' if draft else 'diary_topics'
    scope = 'draft' if draft else 'topic'
    row = c.execute(f"""SELECT t.day,t.topic,t.hint,t.example,i.position AS image_position
        FROM {table} t LEFT JOIN diary_images i
        ON i.scope=? AND i.owner='' AND i.day=t.day WHERE t.day=?""", (scope,day)).fetchone()
    if not row:
        return None
    result = dict(row)
    position = result.pop('image_position')
    if not draft:
        result['source'] = 'teacher'
    if position is not None:
        result['image_url'] = ('/api/admin/diary/topic/image?scope='+scope+'&day='+day
                               if admin else '/api/diary/topic/image?day='+day)
        result['image_position'] = position
    return result


def teacher_topic(c, day, today):
    return dict(day=day, topic=topic_for(c, day, admin=True),
                draft=topic_for(c, day, admin=True, draft=True), today=today)


def clean_topic(data, example_required=True):
    fields=[data.get(k,'') for k in ('topic','hint','example')]
    if not all(isinstance(x,str) for x in fields):
        raise ValueError('주제와 예문을 확인해 주세요.')
    topic,hint,example=(x.strip() for x in fields)
    if not 1<=len(topic)<=200 or len(hint)>300 or len(example)>500 or (example_required and not example):
        raise ValueError('주제 200자, 한국어 설명 300자, 예문 500자 이내로 작성해 주세요.')
    return topic,hint,example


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


def save_topic(c, day, data, action, now, max_chars, *, example_required=True):
    topic, hint, example = clean_topic(data, example_required)
    picture = image_from_payload(data)
    position = image_position(data, max_chars) if 'image_position' in data else None
    table = 'diary_topics' if action == 'approve' else 'diary_topic_drafts'
    c.execute(f"""INSERT INTO {table}(day,topic,hint,example,updated) VALUES(?,?,?,?,?)
        ON CONFLICT(day) DO UPDATE SET topic=excluded.topic,hint=excluded.hint,
        example=excluded.example,updated=excluded.updated""", (day,topic,hint,example,now().isoformat()))
    if action == 'save_draft':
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


def month_topics(c, month, today):
    """Every configured date in a month, without loading examples or photo bytes."""
    items = {}
    for row in c.execute("SELECT day,topic,hint FROM diary_topics WHERE substr(day,1,7)=?", (month,)):
        items[row['day']] = dict(day=row['day'], topic=row['topic'], hint=row['hint'],
                                 status='published', pending=False)
    for row in c.execute("SELECT day,topic,hint FROM diary_topic_drafts WHERE substr(day,1,7)=?", (month,)):
        if row['day'] in items:
            items[row['day']]['pending'] = True
        else:
            items[row['day']] = dict(day=row['day'], topic=row['topic'], hint=row['hint'],
                                     status='draft', pending=False)
    return dict(month=month, today=today, items=[items[day] for day in sorted(items)])


def clean_month_items(items, valid_day):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BULK_TOPICS:
        raise ValueError(f'한 번에 {MAX_BULK_TOPICS}개 날짜까지 저장할 수 있습니다.')
    cleaned = {}
    for item in items:
        if not isinstance(item, dict) or not valid_day(item.get('day')) or item['day'] in cleaned:
            raise ValueError('날짜를 확인해 주세요.')
        if item.get('delete') is True:
            cleaned[item['day']] = None
            continue
        try:
            topic, hint, _ = clean_topic(dict(topic=item.get('topic', ''), hint=item.get('hint', '')), False)
        except ValueError as exc:
            raise ValueError(item['day']+' · '+str(exc)) from None
        cleaned[item['day']] = topic, hint
    return cleaned


def save_month_topics(c, cleaned, now, max_chars):
    """Publish each date. Examples and photos already on a date are kept."""
    for day, values in cleaned.items():
        if values is None:
            update_topic(c, day, 'delete', {}, now, max_chars)
            update_topic(c, day, 'discard', {}, now, max_chars)
            continue
        topic, hint = values
        updated = c.execute('UPDATE diary_topics SET topic=?,hint=?,updated=? WHERE day=?',
                            (topic, hint, now().isoformat(), day)).rowcount
        if updated:
            continue
        draft = c.execute('SELECT example FROM diary_topic_drafts WHERE day=?', (day,)).fetchone()
        data = dict(topic=topic, hint=hint, example=draft['example'] if draft else '')
        save_topic(c, day, data, 'approve', now, max_chars, example_required=False)


def register_diary_topics(app, db, diary_owner, teacher_allowed, now, reply, valid_day, max_chars, open_url):
    def generate_topics(today, day):
        start = valid_day(day)
        if start < date.fromisoformat(today) or start > date.fromisoformat(today)+timedelta(days=180):
            return reply(400,error='오늘부터 180일 이내의 시작 날짜를 선택해 주세요.')
        if not os.environ.get('OPENAI_API_KEY'):
            return reply(503,error='AI 추천 설정을 확인해 주세요.')
        if not reserve_topic_request(db,today):
            return reply(429,error='오늘의 AI 주제 추천 한도에 도달했습니다.')
        try:
            cleaned = recommend_topics(db,today,day,open_url)
        except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
            return reply(502,error='AI 추천을 가져오지 못했습니다. 다시 시도해 주세요.')
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            c.executemany("""INSERT INTO diary_topic_drafts VALUES(?,?,?,?,?)
                ON CONFLICT(day) DO UPDATE SET topic=excluded.topic,hint=excluded.hint,
                example=excluded.example,updated=excluded.updated""",
                [((start+timedelta(days=i)).isoformat(),topic,hint,example,now().isoformat())
                 for i,(topic,hint,example) in enumerate(cleaned)])
            c.commit()
            return reply(ok=True,**teacher_topic(c,day,today))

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
            return reply(topic=topic_for(c,day))


    @app.route('/api/admin/diary/topics', methods=['GET','POST'])
    def teacher_diary_month():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        today = now().date().isoformat()
        data = optional_post_object()
        if data is None:
            return reply(400,error='잘못된 요청입니다.')
        month = data.get('month',request.args.get('month',today[:7]))
        if not isinstance(month,str) or not valid_day(month+'-01'):
            return reply(400,error='월을 확인해 주세요.')
        with db() as c:
            schema(c)
            if request.method == 'POST':
                try:
                    cleaned = clean_month_items(data.get('items'),valid_day)
                    c.execute('BEGIN IMMEDIATE')
                    save_month_topics(c,cleaned,now,max_chars)
                except ValueError as exc:
                    return reply(400,error=str(exc))
                c.commit()
            return reply(**month_topics(c,month,today))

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
            return generate_topics(today,day)
        with db() as c:
            schema(c)
            if request.method=='GET':
                return reply(**teacher_topic(c,day,today))
            c.execute('BEGIN IMMEDIATE')
            try:
                update_topic(c,day,action,data,now,max_chars)
            except ValueError as exc:
                return reply(400,error=str(exc))
            c.commit()
            return reply(ok=True,**teacher_topic(c,day,today))
