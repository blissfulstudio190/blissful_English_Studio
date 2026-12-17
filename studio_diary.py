"""Private diaries with explicit teacher or public sharing."""
import json
import os
import re
import hashlib
import time
import uuid
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from flask import jsonify, request, Response
from studio_journal_music import register_music_catalog
from studio_diary_design import valid_design, store_design, unpack_design
from studio_journal_tracks import valid_music, music_clip
from studio_diary_media import clean_diary_rich, save_presentation
from studio_diary_images import image_from_payload, image_position, set_image, stored_image_position, image_exists
from studio_diary_community import diary_display_names, visible_post, register_diary_community
from studio_diary_comments import register_diary_comments
from studio_diary_recordings import register_diary_recordings
from studio_diary_schema import ensure_diary_schema as schema
# Compatibility export for existing application callers.
from studio_learning_rules import mistake_candidates
from studio_correction import proofreading_payload, parse_proofreading_response
from studio_ai_budget import learning_intro_active, record_openai_usage, warn_provider_quota


from datetime import date, timedelta

DIARY_MAX_CHARS = 2000
DIARY_PERSONAL_DAILY_LIMIT = 10
DIARY_STUDIO_DAILY_LIMIT = 200

def diary_provider_diagnostics(app, exc):
    # Record only allowlisted categories and bounded numeric headers, not raw bodies,
    # error messages, credentials, diary content or arbitrary header values.
    provider_code = 'unknown'
    provider_type = 'unknown'
    provider_reason = 'unknown'
    safe_categories = ('invalid_api_key','insufficient_quota','rate_limit_exceeded',
        'model_not_found','invalid_request_error','billing_hard_limit_reached',
        'billing_not_active','requests','tokens','rate_limit_error','quota_exceeded')
    quota_categories = ('insufficient_quota','billing_hard_limit_reached',
        'billing_not_active','quota_exceeded')
    rate_categories = ('rate_limit_exceeded','requests','tokens','rate_limit_error')
    try:
        error = json.loads(exc.read(8192)).get('error', {})
        if error.get('code') in safe_categories:
            provider_code = error['code']
        if error.get('type') in safe_categories:
            provider_type = error['type']
        if provider_code in quota_categories or provider_type in quota_categories:
            provider_reason = 'quota_or_billing'
        elif provider_code in rate_categories or provider_type in rate_categories:
            provider_reason = 'rate_limit'
    except (OSError,ValueError,AttributeError,TypeError):
        pass
    finally:
        exc.close()
    numeric_headers = {}
    for name in ('retry-after','x-ratelimit-limit-requests','x-ratelimit-remaining-requests',
                 'x-ratelimit-limit-tokens','x-ratelimit-remaining-tokens'):
        value = (exc.headers or {}).get(name)
        if isinstance(value,str) and re.fullmatch(r'[0-9]{1,12}',value):
            numeric_headers[name] = int(value)
    app.logger.warning('Diary correction provider failure: HTTP %s; code=%s; type=%s; reason=%s; limits=%s',
        exc.code, provider_code, provider_type, provider_reason, numeric_headers)
    return provider_code, provider_type, provider_reason, numeric_headers


TEACHER_DIARY_OWNER = '__studio_teacher_private_diary__'


def valid_day(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def diary_entry_key(day, entry_id=None):
    """Resolve a calendar day plus an optional stable entry ID.

    Legacy records keep their YYYY-MM-DD key; new entries use YYYY-MM-DD~uuid.
    The existing owner/key joins and deletion triggers remain authoritative.
    """
    if not valid_day(day):
        return None
    if entry_id is None or entry_id == day:
        return day
    if isinstance(entry_id, str) and re.fullmatch(re.escape(day) + r'~[0-9a-f]{32}', entry_id):
        return entry_id
    return None


def register_diary(app, db, member_id, now, teacher_allowed=lambda: False, teacher_display_name=lambda c: 'Blissful', save_important_mistakes=lambda c,owner,day,original,corrected,feedback: None):
    def diary_owner():
        return TEACHER_DIARY_OWNER if teacher_allowed() else member_id()

    def reply(status=200, **data):
        r = jsonify(**data)
        r.headers['Cache-Control'] = 'private, no-store'
        return r, status

    register_music_catalog(app, diary_owner, reply)

    def remember_correction(c, owner, day, original, corrected, feedback):
        if not corrected:
            return
        key = hashlib.sha256(original.encode('utf-8')).hexdigest()
        c.execute("""INSERT INTO diary_correction_cache VALUES(?,?,?,?,?,?)
            ON CONFLICT(owner,day,text_hash) DO UPDATE SET corrected=excluded.corrected,
            feedback=excluded.feedback,saved_at=excluded.saved_at""",
            (owner,day,key,corrected,feedback,now().isoformat()))
        c.execute("""DELETE FROM diary_correction_cache WHERE owner=? AND day=? AND text_hash NOT IN
            (SELECT text_hash FROM diary_correction_cache WHERE owner=? AND day=?
            ORDER BY saved_at DESC,rowid DESC LIMIT 20)""",(owner,day,owner,day))

    def find_correction(c, owner, day, original):
        # Prefer existing saved entries, including corrections created before this feature.
        row = c.execute("""SELECT corrected,feedback FROM private_diary
            WHERE owner=? AND original=? AND corrected<>'' ORDER BY updated DESC LIMIT 1""",
            (owner,original)).fetchone()
        if row:
            return row
        key = hashlib.sha256(original.encode('utf-8')).hexdigest()
        return c.execute("""SELECT corrected,feedback FROM diary_correction_cache
            WHERE owner=? AND text_hash=? ORDER BY (day=?) DESC,saved_at DESC LIMIT 1""",
            (owner,key,day)).fetchone()


    def ai_enabled():
        return bool(os.environ.get('DIARY_AI_APPROVED') == '1'
                    and os.environ.get('OPENAI_API_KEY'))


    def image_response(c, scope, owner, day):
        row=c.execute('SELECT image FROM diary_images WHERE scope=? AND owner=? AND day=?',(scope,owner,day)).fetchone()
        if not row:
            return reply(404,error='이미지가 없습니다.')
        return Response(row['image'],mimetype='image/jpeg',headers={
            'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff',
            'Cross-Origin-Resource-Policy':'same-origin'})

    @app.get('/api/student/diary/image')
    def student_image():
        owner=diary_owner()
        day=request.args.get('day','')
        key=diary_entry_key(day,request.args.get('entry_id'))
        if not owner or not key or day>now().date().isoformat():
            return reply(404,error='이미지가 없습니다.')
        with db() as c:
            schema(c)
            return image_response(c,'student',owner,key)

    @app.get('/api/diary/topic/image')
    def approved_topic_image():
        day=request.args.get('day','')
        if not valid_day(day) or day>now().date().isoformat():
            return reply(404,error='이미지가 없습니다.')
        with db() as c:
            schema(c)
            if not c.execute('SELECT 1 FROM diary_topics WHERE day=?',(day,)).fetchone():
                return reply(404,error='이미지가 없습니다.')
            return image_response(c,'topic','',day)

    @app.get('/api/admin/diary/topic/image')
    def admin_topic_image():
        day=request.args.get('day','')
        scope=request.args.get('scope','')
        if not teacher_allowed() or not valid_day(day) or scope not in ('draft','topic'):
            return reply(404,error='이미지가 없습니다.')
        with db() as c:
            schema(c)
            return image_response(c,scope,'',day)

    @app.get('/api/diary/community/image')
    def shared_diary_image():
        key=request.args.get('post','')
        if not re.fullmatch(r'[0-9a-f]{64}',key):
            return reply(404,error='이미지가 없습니다.')
        with db() as c:
            schema(c)
            post=visible_post(c,key,now().date().isoformat(),TEACHER_DIARY_OWNER)
            if not post:
                return reply(404,error='이미지가 없습니다.')
            return image_response(c,'student',post['owner'],post['day'])

    def topic_for(c, day):
        row = c.execute('SELECT day,topic,hint,example FROM diary_topics WHERE day=?',(day,)).fetchone()
        if not row:
            return None
        result=dict(row,source='teacher')
        if image_exists(c,'topic','',day):
            result['image_url']='/api/diary/topic/image?day='+day
            result['image_position']=stored_image_position(c,'topic','',day)
        return result

    def teacher_topic(c, day):
        row=c.execute('SELECT day,topic,hint,example FROM diary_topic_drafts WHERE day=?',(day,)).fetchone()
        topic=topic_for(c,day)
        draft=dict(row) if row else None
        if topic and image_exists(c,'topic','',day):
            topic['image_url']='/api/admin/diary/topic/image?scope=topic&day='+day
        if draft and image_exists(c,'draft','',day):
            draft['image_url']='/api/admin/diary/topic/image?scope=draft&day='+day
            draft['image_position']=stored_image_position(c,'draft','',day)
        return dict(day=day,topic=topic,draft=draft,today=now().date().isoformat())

    def clean_topic(data):
        fields=[data.get(k,'') for k in ('topic','hint','example')]
        if not all(isinstance(x,str) for x in fields):
            raise ValueError('주제와 예문을 확인해 주세요.')
        topic,hint,example=(x.strip() for x in fields)
        if not 1<=len(topic)<=200 or len(hint)>300 or not 1<=len(example)<=500:
            raise ValueError('주제 200자, 한국어 설명 300자, 예문 500자 이내로 작성해 주세요.')
        return topic,hint,example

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


    register_diary_comments(app, db, diary_owner, teacher_allowed, teacher_display_name,
                            TEACHER_DIARY_OWNER, now, reply)
    register_diary_community(app, db, diary_owner, teacher_allowed, teacher_display_name,
                             TEACHER_DIARY_OWNER, now, reply, topic_for, image_response, valid_day)


    @app.route('/api/admin/diary/topic', methods=['GET','POST'])
    def teacher_diary_topic():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        today=now().date().isoformat()
        data=request.get_json(silent=True) if request.method=='POST' else {}
        if not isinstance(data,dict):
            return reply(400,error='잘못된 요청입니다.')
        day=data.get('day',request.args.get('day',today))
        if not valid_day(day):
            return reply(400,error='날짜를 확인해 주세요.')
        action=data.get('action','approve')
        if request.method=='POST' and action=='generate':
            start=valid_day(day)
            if start<date.fromisoformat(today) or start>date.fromisoformat(today)+timedelta(days=180):
                return reply(400,error='오늘부터 180일 이내의 시작 날짜를 선택해 주세요.')
            if not os.environ.get('OPENAI_API_KEY'):
                return reply(503,error='AI 추천 설정을 확인해 주세요.')
            with db() as c:
                schema(c)
                c.execute('BEGIN IMMEDIATE')
                uses=c.execute('SELECT uses FROM diary_topic_ai_usage WHERE day=?',(today,)).fetchone()
                if uses and uses[0]>=3:
                    return reply(429,error='오늘의 AI 주제 추천 한도에 도달했습니다.')
                c.execute('DELETE FROM diary_topic_ai_usage WHERE day<?',(today,))
                c.execute('INSERT INTO diary_topic_ai_usage VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
                c.commit()
            try:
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
                with urlopen(req,timeout=30) as res:
                    result=json.loads(res.read(100000))
                with db() as c:
                    record_openai_usage(c,today,payload['model'],result)
                if result.get('status')!='completed': raise ValueError('Incomplete recommendations')
                output=''.join(part['text'] for item in result.get('output',[]) if item.get('type')=='message'
                    for part in item.get('content',[]) if part.get('type')=='output_text')
                topics=json.loads(output)['topics']
                if not isinstance(topics,list) or len(topics)!=7: raise ValueError('Expected seven topics')
                cleaned=[clean_topic(item) for item in topics]
                if len({t[0].casefold() for t in cleaned})!=7: raise ValueError('Duplicate topics')
            except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
                return reply(502,error='AI 추천을 가져오지 못했습니다. 다시 시도해 주세요.')
            with db() as c:
                schema(c)
                c.execute('BEGIN IMMEDIATE')
                for i,(topic,hint,example) in enumerate(cleaned):
                    d=(start+timedelta(days=i)).isoformat()
                    c.execute("""INSERT INTO diary_topic_drafts VALUES(?,?,?,?,?)
                        ON CONFLICT(day) DO UPDATE SET topic=excluded.topic,hint=excluded.hint,
                        example=excluded.example,updated=excluded.updated""",(d,topic,hint,example,now().isoformat()))
                c.commit()
                return reply(ok=True,**teacher_topic(c,day))
        with db() as c:
            schema(c)
            if request.method=='GET':
                return reply(**teacher_topic(c,day))
            c.execute('BEGIN IMMEDIATE')
            if action=='delete':
                c.execute('DELETE FROM diary_topics WHERE day=?',(day,))
                set_image(c,'topic','',day,b'')
            elif action=='discard':
                c.execute('DELETE FROM diary_topic_drafts WHERE day=?',(day,))
                set_image(c,'draft','',day,b'')
            elif action in ('approve','save_draft'):
                try:
                    topic,hint,example=clean_topic(data)
                    picture=image_from_payload(data)
                    position=image_position(data,DIARY_MAX_CHARS) if 'image_position' in data else None
                except ValueError as exc: return reply(400,error=str(exc))
                table='diary_topics' if action=='approve' else 'diary_topic_drafts'
                c.execute(f"""INSERT INTO {table}(day,topic,hint,example,updated) VALUES(?,?,?,?,?)
                    ON CONFLICT(day) DO UPDATE SET topic=excluded.topic,hint=excluded.hint,
                    example=excluded.example,updated=excluded.updated""",(day,topic,hint,example,now().isoformat()))
                if action=='approve':
                    if picture is None:
                        draft_row=c.execute('SELECT 1 FROM diary_topic_drafts WHERE day=?',(day,)).fetchone()
                        if draft_row:
                            draft_picture=c.execute("SELECT image FROM diary_images WHERE scope='draft' AND owner='' AND day=?",(day,)).fetchone()
                            picture=draft_picture['image'] if draft_picture else b''
                            if position is None: position=stored_image_position(c,'draft','',day)
                    set_image(c,'topic','',day,picture,position)
                    c.execute('DELETE FROM diary_topic_drafts WHERE day=?',(day,))
                    set_image(c,'draft','',day,b'')
                else:
                    set_image(c,'draft','',day,picture,position)
            else:
                return reply(400,error='잘못된 요청입니다.')
            c.commit()
            return reply(ok=True,**teacher_topic(c,day))

    register_diary_recordings(app, db, diary_owner, now, reply, diary_entry_key)


    def journal_entries(c, owner, day=None):
        # Each optional join has one row per entry. The covering index counts
        # only this owner's recordings without loading audio or image content.
        query = """SELECT d.day, d.original, d.corrected, d.feedback, d.updated,
            CASE WHEN ts.owner IS NOT NULL THEN 'teacher_only'
                 WHEN s.visibility='public' THEN 'public' ELSE 'private' END AS visibility,
            COALESCE(t.title,'') AS custom_title,
            COALESCE(NULLIF(t.title,''),CASE WHEN style.free_topic THEN 'Free writing' ELSE topic.topic END,'') AS topic_title,
            style.layout, style.font, style.ratio, style.photo, style.track, style.clip_start, style.clip_length, style.free_topic, style.share_music,
            style.mood, style.alignment AS align, style.zoom, style.crop_x AS x, style.crop_y AS y,
            r.before_image, r.after_image, i.position,
            (SELECT COUNT(*) FROM diary_recordings a
             WHERE a.owner=d.owner AND a.day=d.day) AS recording_count
            FROM private_diary d
            LEFT JOIN diary_teacher_sharing ts USING(owner,day)
            LEFT JOIN diary_sharing s USING(owner,day)
            LEFT JOIN diary_designs style USING(owner,day)
            LEFT JOIN diary_titles t USING(owner,day)
            LEFT JOIN diary_rich_text r USING(owner,day)
            LEFT JOIN diary_images i ON i.scope='student' AND i.owner=d.owner AND i.day=d.day
            LEFT JOIN diary_topics topic ON topic.day=substr(d.day,1,10)
            WHERE d.owner=?"""
        params = (owner,)
        if day is not None:
            query += ' AND d.day=?'
            params = (owner, day)
        for row in c.execute(query + ' ORDER BY substr(d.day,1,10) DESC,d.updated DESC,d.day DESC LIMIT 366', params):
            item = dict(row)
            unpack_design(item)
            if item.pop('share_music') and item['visibility']=='public':
                item['share_music']=True
            if item.pop('free_topic'):
                item['free_topic'] = True
            item['entry_id']=item['day']
            item['day']=item['day'][:10]
            before, after = item.pop('before_image'), item.pop('after_image')
            item['rich'] = [before, after] if before is not None else None
            position = item.pop('position')
            if position is not None:
                item['image_url'] = '/api/student/diary/image?day=' + item['day'] + '&entry_id=' + item['entry_id']
                item['image_position'] = position
            if day is not None:
                del item['recording_count']
            yield item

    def publish_diary(c, owner, day, data):
        visibility=data.get('visibility')
        allowed_visibility=('private','public') if owner==TEACHER_DIARY_OWNER else ('private','teacher_only','public')
        if visibility not in allowed_visibility:
            return reply(400,error='공개 범위를 확인해 주세요.')
        entry=c.execute('SELECT original,corrected,updated FROM private_diary WHERE owner=? AND day=?',(owner,day)).fetchone()
        if not entry:
            return reply(404,error='일기를 먼저 저장해 주세요.')
        if visibility!='private':
            if data.get('share_consent') is not True:
                return reply(403,error='공유에 동의해 주세요.')
            if data.get('updated')!=entry['updated']:
                return reply(409,error='일기가 변경되었습니다. 다시 열어 확인해 주세요.')
        # Consent is bound to the exact clip the author reviewed. A design-only
        # autosave can change that clip without changing the text revision.
        clip=data.get('music')
        if clip is not None:
            if visibility!='public' or not valid_music(clip):
                return reply(400,error='공개할 음악을 확인해 주세요.')
            stored=c.execute('SELECT track,clip_start,clip_length FROM diary_designs WHERE owner=? AND day=?',
                             (owner,day)).fetchone()
            if not stored or clip!=music_clip(*stored):
                return reply(409,error='음악이 변경되었습니다. 다시 열어 확인해 주세요.')
        c.execute('UPDATE diary_designs SET share_music=? WHERE owner=? AND day=?',
                  (int(clip is not None),owner,day))
        c.execute('DELETE FROM diary_teacher_sharing WHERE owner=? AND day=?',(owner,day))
        if visibility in ('private','teacher_only'):
            c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?',(owner,day))
            if visibility=='teacher_only':
                c.execute('INSERT INTO diary_teacher_sharing VALUES(?,?,?)',(owner,day,now().isoformat()))
        else:
            c.execute("""INSERT INTO diary_sharing VALUES(?,?,?,?)
                ON CONFLICT(owner,day) DO UPDATE SET visibility=excluded.visibility,
                shared_at=CASE WHEN diary_sharing.visibility=excluded.visibility THEN diary_sharing.shared_at ELSE excluded.shared_at END""",
                (owner,day,visibility,now().isoformat()))
        c.commit()
        return reply(ok=True,visibility=visibility)

    def save_diary(c, owner, day, data):
        if data.get('visibility','private')!='private':
            return reply(403,error='저장 버튼에서 공개 범위를 선택해 주세요.')
        try:
            picture=image_from_payload(data)
            position=image_position(data,DIARY_MAX_CHARS) if 'image_position' in data else None
        except ValueError as exc: return reply(400,error=str(exc))
        old_title_row=c.execute('SELECT title FROM diary_titles WHERE owner=? AND day=?',(owner,day)).fetchone()
        old_title=old_title_row['title'] if old_title_row else ''
        title=data.get('title',old_title)
        if not isinstance(title,str) or len(title)>200 or '\n' in title or '\r' in title:
            return reply(400,error='제목은 한 줄, 200자 이내로 작성해 주세요.')
        title=title.strip()
        original = data.get('original')
        if not isinstance(original, str) or not original.strip() or len(original)>DIARY_MAX_CHARS:
            return reply(400, error=f'일기를 1–{DIARY_MAX_CHARS:,}자로 작성해 주세요.')
        try:
            rich=clean_diary_rich(data['rich']) if 'rich' in data else None
        except ValueError as exc:
            return reply(400,error=str(exc))
        if 'free_topic' in data and type(data['free_topic']) is not bool:
            return reply(400, error='주제 선택을 확인해 주세요.')
        return write_draft(c, owner, day, original, rich, picture, position, title, old_title, data)


    def write_draft(c, owner, day, original, rich, picture, position, title, old_title, data):
        old = c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?', (owner, day)).fetchone()
        if not old and c.execute('SELECT COUNT(*) FROM private_diary WHERE owner=?', (owner,)).fetchone()[0]>=366:
            return reply(409, error='일기는 최대 366개까지 저장할 수 있습니다.')
        changed = not old or old['original'] != original
        if old and changed:
            remember_correction(c,owner,day,old['original'],old['corrected'],old['feedback'])
        # Identical passages can have different feedback in different entries.
        cached = find_correction(c,owner,day,original) if changed else None
        c.execute("""INSERT INTO private_diary(owner,day,original,updated) VALUES(?,?,?,?)
            ON CONFLICT(owner,day) DO UPDATE SET
            corrected=CASE WHEN original=excluded.original THEN corrected ELSE '' END,
            feedback=CASE WHEN original=excluded.original THEN feedback ELSE '' END,
            original=excluded.original,updated=excluded.updated""", (owner,day,original,now().isoformat()))
        if cached:
            c.execute('UPDATE private_diary SET corrected=?,feedback=? WHERE owner=? AND day=?',
                (cached['corrected'],cached['feedback'],owner,day))
        presentation_changed = save_presentation(c, owner, day, picture, position, title, rich, changed)
        if 'design' in data:
            store_design(c, owner, day, data['design'])
        if 'free_topic' in data:
            previous = c.execute('SELECT free_topic FROM diary_designs WHERE owner=? AND day=?',
                                 (owner, day)).fetchone()
            if bool(previous and previous[0]) != data['free_topic']:
                c.execute('''INSERT INTO diary_designs(owner,day,free_topic) VALUES(?,?,?)
                             ON CONFLICT(owner,day) DO UPDATE SET free_topic=excluded.free_topic''',
                          (owner, day, data['free_topic']))
                presentation_changed = True
        # A changed draft must be explicitly published again.
        if changed or presentation_changed or title != old_title:
            c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?',(owner,day))
            c.execute('DELETE FROM diary_teacher_sharing WHERE owner=? AND day=?',(owner,day))
        saved = next(journal_entries(c, owner, day))
        c.commit()
        return reply(ok=True, item=saved)

    def reserve_correction(c, owner, day, today):
        # A crashed worker cannot hold the day indefinitely. The token
        # prevents a late completion from releasing a newer reservation.
        stamp = time.time()
        c.execute('DELETE FROM diary_correction_requests WHERE started<?', (stamp - 120,))
        token = uuid.uuid4().hex
        claim = c.execute('INSERT OR IGNORE INTO diary_correction_requests VALUES(?,?,?,?)',
                          (owner, day, token, stamp))
        if not claim.rowcount:
            return None, reply(409, error='이미 교정 중입니다. 잠시 후 확인해 주세요.')
        own = c.execute('SELECT COALESCE(SUM(uses),0) FROM diary_ai_usage WHERE owner=? AND day=?',(owner,today)).fetchone()[0]
        total = c.execute('SELECT COALESCE(SUM(uses),0) FROM diary_ai_usage WHERE day=?',(today,)).fetchone()[0]
        failed = c.execute('SELECT COALESCE(SUM(uses),0) FROM diary_ai_failed_calls WHERE day=?',(today,)).fetchone()[0]
        if not learning_intro_active(date.fromisoformat(today)) and own>=DIARY_PERSONAL_DAILY_LIMIT:
            return None, reply(429, error=f'오늘의 개인 교정 한도({DIARY_PERSONAL_DAILY_LIMIT}회)를 모두 사용했어요. 내일 다시 이용할 수 있어요.', code='diary_personal_limit')
        if not learning_intro_active(date.fromisoformat(today)) and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
            app.logger.warning('Diary correction shared daily ceiling reached: successful_or_pending=%s failed=%s', total, failed)
            return None, reply(429, error='오늘 스튜디오 전체 교정 서비스 이용 한도에 도달했어요. 개인 사용 횟수와는 별개이며, 내일 다시 이용할 수 있어요.', code='diary_studio_limit')
        c.execute('DELETE FROM diary_ai_usage WHERE day<?',(today,))
        c.execute('DELETE FROM diary_ai_failed_calls WHERE day<?',(today,))
        c.execute('INSERT INTO diary_ai_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET uses=uses+1',(owner,today))
        c.commit()
        return token, None

    def reserve_retry(today):
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            total = c.execute('SELECT COALESCE(SUM(uses),0) FROM diary_ai_usage WHERE day=?',(today,)).fetchone()[0]
            failed = c.execute('SELECT COALESCE(SUM(uses),0) FROM diary_ai_failed_calls WHERE day=?',(today,)).fetchone()[0]
            if not learning_intro_active(date.fromisoformat(today)) and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
                c.commit()
                return False
            c.execute('INSERT INTO diary_ai_failed_calls VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
            c.commit()
        return True

    def request_correction(original, today):
        # Reuse the previously configured Content Studio proofreading key,
        # model and Responses API. Never send student identity or metadata.
        payload = proofreading_payload(original, os.environ.get('OPENAI_PROOFREAD_MODEL', '').strip() or 'gpt-4.1-mini')
        req = Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),
            headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'},method='POST')
        # One retry only for a potentially transient upstream rejection.
        # Keep the request budget below the usual 30-second worker timeout.
        deadline = time.monotonic() + 28
        for attempt in range(2):
            try:
                with urlopen(req,timeout=min(20,max(1,deadline-time.monotonic()))) as res:
                    result=json.loads(res.read(100000))
                break
            except HTTPError as exc:
                provider_code, provider_type, provider_reason, limits = diary_provider_diagnostics(app, exc)
                exc.diary_reason = provider_reason
                permanent = ('invalid_api_key','model_not_found','invalid_request_error')
                retryable = (exc.code in (429,503) and provider_reason != 'quota_or_billing'
                    and provider_code not in permanent and provider_type not in permanent)
                delay = max(2, limits.get('retry-after',0))
                if attempt or not retryable or delay+2 > deadline-time.monotonic():
                    raise
                time.sleep(delay)
                if deadline-time.monotonic()<2:
                    raise
                # The existing reservation covers the eventual success or final failure.
                # Record the first failed attempt before issuing any additional API call.
                if not reserve_retry(today):
                    raise
                app.logger.info('Diary correction retry: HTTP %s; delay=%s',exc.code,delay)
        with db() as c:
            record_openai_usage(c,today,payload['model'],result)
        return parse_proofreading_response(result)

    def correction_failure(owner, day, today, token, exc):
        provider_reason = getattr(exc, 'diary_reason', 'unknown')
        if not isinstance(exc, HTTPError):
            app.logger.warning('Diary correction provider failure: %s', type(exc).__name__)
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                      (owner, day, token))
            restored = c.execute('UPDATE diary_ai_usage SET uses=uses-1 WHERE owner=? AND day=? AND uses>0',(owner,today))
            if restored.rowcount:
                c.execute('INSERT INTO diary_ai_failed_calls VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
            if provider_reason == 'quota_or_billing':
                warn_provider_quota(c,today)
            c.commit()
        if isinstance(exc, HTTPError) and provider_reason == 'quota_or_billing':
            return reply(502,error='현재 AI 교정 서비스 이용 한도 또는 결제 설정에 문제가 있어요. 사용 횟수는 차감되지 않았습니다.',code='diary_provider_quota')
        if isinstance(exc, HTTPError) and exc.code in (429,503):
            return reply(502,error='현재 AI 교정 서비스가 일시적으로 응답하지 못하고 있어요. 사용 횟수는 차감되지 않았습니다. 잠시 후 다시 시도해 주세요.',code='diary_provider_busy')
        return reply(502,error='문장 교정에 실패했어요. 사용 횟수는 차감되지 않았습니다. 다시 시도해 주세요.')

    def complete_correction(owner, day, today, original, token):
        try:
            corrected, feedback = request_correction(original, today)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            return correction_failure(owner, day, today, token, exc)
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            released = c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                                 (owner, day, token))
            if not released.rowcount:
                return reply(409, error='일기가 변경되었습니다. 다시 시도해 주세요.')
            result=c.execute('UPDATE private_diary SET corrected=?,feedback=? WHERE owner=? AND day=? AND original=?',(corrected,feedback,owner,day,original))
            if result.rowcount!=1:
                c.commit()
                return reply(409,error='일기가 변경되었습니다. 다시 시도해 주세요.')
            remember_correction(c,owner,day,original,corrected,feedback)
            if owner!=TEACHER_DIARY_OWNER:
                save_important_mistakes(c,owner,day,original,corrected,feedback)
            c.execute('UPDATE diary_sharing SET shared_at=? WHERE owner=? AND day=?',
                      (now().isoformat(),owner,day))
            c.commit()
        return reply(corrected=corrected,feedback=feedback)

    def update_diary(c, owner, day, action, data):
        if action == 'delete':
            c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?',(owner,day))
            c.execute('DELETE FROM private_diary WHERE owner=? AND day=?', (owner, day))
            c.commit()
            return reply(ok=True)
        if action == 'preview':
            return reply(display_name=diary_display_names(c,teacher_display_name,TEACHER_DIARY_OWNER).get(owner, 'Student'))
        if action == 'publish':
            return publish_diary(c, owner, day, data)
        if 'design' in data and not valid_design(data['design']):
            return reply(400, error='카드 디자인을 확인해 주세요.')
        if action == 'design':
            if 'design' not in data:
                return reply(400, error='카드 디자인을 선택해 주세요.')
            if not c.execute('SELECT 1 FROM private_diary WHERE owner=? AND day=?', (owner, day)).fetchone():
                return reply(404, error='일기를 먼저 저장해 주세요.')
            store_design(c, owner, day, data['design'])
            c.commit()
            return reply(ok=True, design=data['design'])
        if action == 'save':
            return save_diary(c, owner, day, data)
        return reply(400, error='잘못된 요청입니다.')

    def prepare_correction(c, owner, day, today, data):
        if not ai_enabled():
            return None, None, reply(503, error='AI 교정 서비스 준비 중입니다.')
        if data.get('consent') is not True:
            return None, None, reply(403, error='AI 문장 전송에 동의해 주세요.')
        row = c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?', (owner,day)).fetchone()
        if not row:
            return None, None, reply(404, error='먼저 일기를 저장해 주세요.')
        if row['corrected']:
            return None, None, reply(corrected=row['corrected'], feedback=row['feedback'])
        original = row['original']
        token, error = reserve_correction(c, owner, day, today)
        return original, token, error

    @app.route('/api/student/diary', methods=['GET', 'POST'])
    def private_diary():
        owner = diary_owner()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')
        today = now().date().isoformat()
        data = request.get_json(silent=True) if request.method == 'POST' else {}
        if not isinstance(data, dict):
            return reply(400, error='잘못된 요청입니다.')
        action = data.get('action', 'list')
        day = data.get('day', today)
        key = diary_entry_key(day, data.get('entry_id'))
        if not key:
            return reply(400, error='일기 날짜 또는 항목을 확인해 주세요.')
        if day > today:
            return reply(400, error='미래 날짜는 선택할 수 없습니다.')
        day = key
        with db() as c:
            schema(c)
            if request.method == 'GET':
                return reply(items=list(journal_entries(c, owner)), today=today, ai_enabled=ai_enabled())
            c.execute('BEGIN IMMEDIATE')
            if owner!=TEACHER_DIARY_OWNER and not c.execute('SELECT 1 FROM students WHERE id=?', (owner,)).fetchone():
                return reply(403, error='회원 로그인 후 이용해 주세요.')
            if action != 'correct':
                return update_diary(c, owner, day, action, data)
            original, token, error = prepare_correction(c, owner, day, today, data)
            if error is not None:
                return error
        return complete_correction(owner, day, today, original, token)
