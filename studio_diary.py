"""Private diaries with explicit member or public sharing."""
from studio_request_context import optional_post_object
import json
import os
import re
import sqlite3
import time
import uuid
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from flask import request, Response
from studio_http import PRIVATE_CACHE, private_json
from studio_journal_music import register_music_catalog
from studio_diary_design import current_design, public_card, valid_design, store_design
from studio_diary_entries import journal_entries
from studio_garden_routes import award_diary, award_review, garden_gain
from studio_garden_progress import growth_steps
from studio_learning_flow import credit_used_words
from studio_journal_stories import share_journal
from studio_diary_sharing import FEED_SCOPES, set_visibility
from studio_journal_tracks import music_clip, valid_music
from studio_diary_media import save_presentation
from studio_diary_saved import keep_saved_version, release_saved_version, shared_image_scope
from studio_diary_rich import clean_diary_rich, valid_rich_publication, set_rich_publication
from studio_diary_images import image_from_payload, image_position
from studio_diary_photos import own_photos, record_photo_uses, register_diary_photos
from studio_diary_community import CURRENT_DIARY_TEXT, TEACHER_DIARY_OWNER, diary_display_names, visible_post, register_diary_community
from studio_diary_search import record_search_publication
from studio_diary_comments import register_diary_comments
from studio_diary_reports import register_diary_reports
from studio_diary_topic_months import register_diary_topic_months
from studio_diary_topics import register_diary_topics
from studio_diary_correction_store import (
    apply_correction_if_unchanged, correction_usage, discard_comparison, find_correction, remember_correction,
    store_comparison, valid_comparison,
)
from studio_diary_recordings import register_diary_recordings
from studio_diary_schema import ensure_diary_schema as schema
# Compatibility export for existing application callers.
from studio_learning_rules import mistake_candidates
from studio_request_timing import ai_call
from studio_correction import proofreading_payload, parse_proofreading_response
from studio_correction_stream import read_events, stream_reply
from studio_ai_budget import OPENAI_LIMIT_MESSAGE, learning_intro_active, openai_allowed, record_openai_usage, warn_provider_quota


from datetime import date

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


def publication_media_error(c, owner, day, visibility, card, clip, *, rich_presentation=False):
    """Design autosaves can change the preview without changing the text revision."""
    if card is None and clip is None:
        return None
    # Only a mood shown in the reviewed post may be included. Older clients
    # omit it, even when the owner's current design contains one.
    include_mood = rich_presentation is True and isinstance(card, dict) and 'mood' in card
    if card is not None and (visibility not in FEED_SCOPES or
                             card != public_card(card, include_mood=include_mood)):
        return 400, '공개할 일기 디자인을 확인해 주세요.'
    if clip is not None and (visibility not in FEED_SCOPES or not valid_music(clip)):
        return 400, '공개할 음악을 확인해 주세요.'
    stored = c.execute("""SELECT layout,font,ratio,photo,alignment AS align,zoom,
        crop_x AS x,crop_y AS y,mood,track,clip_start,clip_length FROM diary_designs
        WHERE owner=? AND day=?""", (owner, day)).fetchone()
    if card is not None and (not stored or card != public_card(dict(stored), include_mood=include_mood)):
        return 409, '일기 디자인이 변경되었습니다. 다시 열어 확인해 주세요.'
    if clip is not None and (not stored or clip != music_clip(stored['track'], stored['clip_start'], stored['clip_length'])):
        return 409, '음악이 변경되었습니다. 다시 열어 확인해 주세요.'
    return None


def draft_text_fields(data, old_title, photos=None):
    """Validate editable content independently of persistence and sharing."""
    title = data.get('title', old_title)
    if not isinstance(title, str) or len(title)>200 or '\n' in title or '\r' in title:
        raise ValueError('제목은 한 줄, 200자 이내로 작성해 주세요.')
    original = data.get('original')
    if not isinstance(original, str) or not original.strip() or len(original)>DIARY_MAX_CHARS:
        raise ValueError(f'일기를 1–{DIARY_MAX_CHARS:,}자로 작성해 주세요.')
    rich = clean_diary_rich(data['rich'], photos) if 'rich' in data else None
    if 'free_topic' in data and type(data['free_topic']) is not bool:
        raise ValueError('주제 선택을 확인해 주세요.')
    return title.strip(), original, rich


def register_diary(app, db, member_id, now, teacher_allowed=lambda: False, teacher_display_name=lambda c: 'Blissful', author_photos=lambda c,owners: {}, save_important_mistakes=lambda c,owner,day,original,corrected,feedback: None):
    def diary_owner():
        return TEACHER_DIARY_OWNER if teacher_allowed() else member_id()

    def reply(status=200, **data):
        return private_json(**data), status

    register_music_catalog(app, diary_owner, reply)

    def ai_enabled():
        return bool(os.environ.get('DIARY_AI_APPROVED') == '1'
                    and os.environ.get('OPENAI_API_KEY'))


    def image_response(c, scope, owner, day):
        row=c.execute('SELECT image FROM diary_images WHERE scope=? AND owner=? AND day=?',(scope,owner,day)).fetchone()
        if not row:
            return reply(404,error='이미지가 없습니다.')
        return Response(row['image'],mimetype='image/jpeg',headers={
            'Cache-Control':PRIVATE_CACHE,'X-Content-Type-Options':'nosniff',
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
        viewer = diary_owner()
        with db() as c:
            schema(c)
            c.execute('BEGIN')
            post=visible_post(c,key,now().date().isoformat(),TEACHER_DIARY_OWNER,viewer=viewer)
            if not post:
                return reply(404,error='이미지가 없습니다.')
            return image_response(c,shared_image_scope(c,post['owner'],post['day']),post['owner'],post['day'])


    register_diary_topics(app, db, diary_owner, teacher_allowed, now, reply, valid_day,
                          DIARY_MAX_CHARS, lambda req, timeout: urlopen(req, timeout=timeout))
    register_diary_topic_months(app, db, teacher_allowed, now, reply, valid_day, DIARY_MAX_CHARS)
    register_diary_comments(app, db, diary_owner, teacher_allowed, teacher_display_name,
                            TEACHER_DIARY_OWNER, now, reply, author_photos)
    register_diary_reports(app, db, diary_owner, teacher_allowed, teacher_display_name,
                           TEACHER_DIARY_OWNER, now, reply)
    register_diary_community(app, db, diary_owner, teacher_display_name,
                             TEACHER_DIARY_OWNER, now, reply, valid_day, author_photos)


    register_diary_recordings(app, db, diary_owner, now, reply, diary_entry_key)
    register_diary_photos(app, db, diary_owner, now, reply, schema, lambda c, key, viewer: visible_post(
        c, key, now().date().isoformat(), TEACHER_DIARY_OWNER, viewer=viewer))


    def publish_diary(c, owner, day, data):
        visibility=data.get('visibility')
        if visibility != 'private' and visibility not in FEED_SCOPES:
            return reply(400,error='공개 범위를 확인해 주세요.')
        entry=c.execute('SELECT original,corrected,updated FROM private_diary WHERE owner=? AND day=?',(owner,day)).fetchone()
        if not entry or not entry['original'].strip():
            return reply(404,error='일기를 먼저 저장해 주세요.')
        if 'updated' in data and data['updated'] != entry['updated']:
            return reply(409,error='일기가 변경되었습니다. 다시 열어 확인해 주세요.')
        if visibility!='private':
            if data.get('share_consent') is not True:
                return reply(403,error='공유에 동의해 주세요.')
            if data.get('updated')!=entry['updated']:
                return reply(409,error='일기가 변경되었습니다. 다시 열어 확인해 주세요.')
        card, clip = data.get('card_design'), data.get('music')
        rich_presentation = data.get('rich_presentation', False)
        if not valid_rich_publication(rich_presentation, visibility in FEED_SCOPES, data.get('manual_review')):
            return reply(400,error='공개할 일기 서식을 확인해 주세요.')
        error = publication_media_error(c, owner, day, visibility, card, clip,
                                        rich_presentation=rich_presentation)
        if error:
            status, message = error
            return reply(status, error=message)
        # Choosing a song is agreeing to share it with the journal (owner request, December 31, 2026).
        with_music = visibility in FEED_SCOPES and c.execute(
            'SELECT 1 FROM diary_designs WHERE owner=? AND day=? AND track IS NOT NULL', (owner, day)).fetchone() is not None
        set_visibility(c, owner, day, visibility, with_music, now, card)
        release_saved_version(c, owner, day)
        set_rich_publication(c, owner, day, rich_presentation)
        if visibility in FEED_SCOPES:
            if data.get('manual_review') is True:
                c.execute('INSERT OR IGNORE INTO diary_manual_publications VALUES(?,?)', (owner,day))
            else:
                c.execute('DELETE FROM diary_manual_publications WHERE owner=? AND day=?', (owner,day))
        if visibility in FEED_SCOPES and owner != TEACHER_DIARY_OWNER:
            share_journal(c, owner, day)
        if visibility == 'public':
            record_search_publication(c, owner, day, data.get('search_policy'), now().isoformat())
        # Only the user's explicit Save (including Private) confirms the diary.
        # Editing/autosaving an already confirmed entry does not undo the fact
        # that it was written; deleting the entry removes its confirmation.
        first = c.execute('UPDATE private_diary SET completed_at=? WHERE owner=? AND day=? AND completed_at IS NULL',
                          (now().isoformat(), owner, day)).rowcount == 1
        gain = None
        if owner != TEACHER_DIARY_OWNER:
            gain = reward_writing(c, owner, day, entry['original'], first, data.get('used_words'))
        c.commit()
        return reply(ok=True,visibility=visibility,gain=gain)

    def reward_writing(c, owner, day, text, first, used):
        today = now().date()
        if not first and not used:
            return None
        # The diary is saved even when the garden or the word list cannot be.
        c.execute('SAVEPOINT writing_reward')
        try:
            before = growth_steps(c, owner)
            # A word used in the writing is a word reviewed, so it waters the plant as Review Path does.
            practised = bool(used) and credit_used_words(c, owner, used, text, today)
            gain = garden_gain(c, owner, before, sun=first and award_diary(c, owner, today.isoformat(), day),
                               water=practised and award_review(c, owner, today.isoformat(), 'recall'))
        except sqlite3.Error as exc:
            c.execute('ROLLBACK TO writing_reward')
            app.logger.warning('Writing reward was not recorded: %s', type(exc).__name__)
            gain = None
        c.execute('RELEASE writing_reward')
        return gain

    def save_diary(c, owner, day, data):
        if data.get('visibility','private')!='private':
            return reply(403,error='저장 버튼에서 공개 범위를 선택해 주세요.')
        try:
            picture=image_from_payload(data)
            position=image_position(data,DIARY_MAX_CHARS) if 'image_position' in data else None
        except ValueError as exc: return reply(400,error=str(exc))
        old_title_row=c.execute('SELECT title FROM diary_titles WHERE owner=? AND day=?',(owner,day)).fetchone()
        old_title=old_title_row['title'] if old_title_row else ''
        try:
            title, original, rich = draft_text_fields(data, old_title, own_photos(c, owner, data.get('rich')))
        except ValueError as exc:
            return reply(400, error=str(exc))
        return write_draft(c, owner, day, original, rich, picture, position, title, old_title, data)


    def write_draft(c, owner, day, original, rich, picture, position, title, old_title, data):
        old = c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?', (owner, day)).fetchone()
        if not old and c.execute('SELECT COUNT(*) FROM private_diary WHERE owner=?', (owner,)).fetchone()[0]>=366:
            return reply(409, error='일기는 최대 366개까지 저장할 수 있습니다.')
        # A shared journal keeps its audience, and its readers keep the saved version until 게시하기.
        keep_saved_version(c, owner, day, CURRENT_DIARY_TEXT)
        changed = not old or old['original'] != original
        if old and changed:
            remember_correction(c,owner,day,old['original'],old['corrected'],old['feedback'],now().isoformat())
        if data.get('comparison') is not None:
            store_comparison(c, owner, day, old, data['comparison'])
        elif changed:
            discard_comparison(c, owner, day)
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
        save_presentation(c, owner, day, picture, position, title, rich, changed)
        record_photo_uses(c, owner, day, now)
        if 'design' in data:
            store_design(c, owner, day, data['design'])
        if 'free_topic' in data:
            previous = c.execute('SELECT free_topic FROM diary_designs WHERE owner=? AND day=?',
                                 (owner, day)).fetchone()
            if bool(previous and previous[0]) != data['free_topic']:
                c.execute('''INSERT INTO diary_designs(owner,day,free_topic) VALUES(?,?,?)
                             ON CONFLICT(owner,day) DO UPDATE SET free_topic=excluded.free_topic''',
                          (owner, day, data['free_topic']))
        saved = next(journal_entries(c, owner, day))
        c.commit()
        return reply(ok=True, item=saved)

    def reserve_correction(c, owner, day, today):
        # A crashed worker cannot hold the day indefinitely. The token
        # prevents a late completion from releasing a newer reservation.
        if not openai_allowed(c, today):
            return None, reply(429, error=OPENAI_LIMIT_MESSAGE, code='openai_monthly_limit')
        stamp = time.time()
        c.execute('DELETE FROM diary_correction_requests WHERE started<?', (stamp - 120,))
        token = uuid.uuid4().hex
        claim = c.execute('INSERT OR IGNORE INTO diary_correction_requests VALUES(?,?,?,?)',
                          (owner, day, token, stamp))
        if not claim.rowcount:
            return None, reply(409, error='이미 글을 다듬고 있어요. 잠시 후 확인해 주세요.')
        own, total, failed = correction_usage(c, owner, today)
        limited = not learning_intro_active(date.fromisoformat(today))
        if limited and own>=DIARY_PERSONAL_DAILY_LIMIT:
            return None, reply(429, error=f'오늘의 개인 AI 다듬기 한도({DIARY_PERSONAL_DAILY_LIMIT}회)를 모두 사용했어요. 내일 다시 이용할 수 있어요.', code='diary_personal_limit')
        if limited and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
            app.logger.warning('Diary correction shared daily ceiling reached: successful_or_pending=%s failed=%s', total, failed)
            return None, reply(429, error='오늘 스튜디오 전체 AI 다듬기 서비스 이용 한도에 도달했어요. 개인 사용 횟수와는 별개이며, 내일 다시 이용할 수 있어요.', code='diary_studio_limit')
        c.execute('DELETE FROM diary_ai_usage WHERE day<?',(today,))
        c.execute('DELETE FROM diary_ai_failed_calls WHERE day<?',(today,))
        c.execute('INSERT INTO diary_ai_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET uses=uses+1',(owner,today))
        c.commit()
        return token, None

    def reserve_retry(today):
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            _, total, failed = correction_usage(c, None, today)
            if not learning_intro_active(date.fromisoformat(today)) and total+failed>=DIARY_STUDIO_DAILY_LIMIT:
                c.commit()
                return False
            c.execute('INSERT INTO diary_ai_failed_calls VALUES(?,1) ON CONFLICT(day) DO UPDATE SET uses=uses+1',(today,))
            c.commit()
        return True

    def request_correction(original, today, *, target_expression=None, on_text=None):
        # Reuse the previously configured Content Studio proofreading key,
        # model and Responses API. Never send student identity or metadata.
        return parse_proofreading_response(provider_request(
            lambda model: proofreading_payload(original, model, target_expression=target_expression), today, on_text))

    def provider_request(build_payload, today, on_text=None):
        payload = build_payload(os.environ.get('OPENAI_PROOFREAD_MODEL', '').strip() or 'gpt-4.1-mini')
        if on_text: payload['stream'] = True
        req = Request('https://api.openai.com/v1/responses',data=json.dumps(payload).encode(),
            headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'],'Content-Type':'application/json'},method='POST')
        # One retry only for a potentially transient upstream rejection.
        # Keep the request budget below the usual 30-second worker timeout.
        deadline = time.monotonic() + 28
        for attempt in range(2):
            try:
                with ai_call('diary_correction',payload['model']) as call:
                    with urlopen(req,timeout=min(20,max(1,deadline-time.monotonic()))) as res:
                        # The writer sees a streamed answer grow, so it may take longer.
                        result=read_events(res,call.watch(on_text),75) if on_text else json.loads(res.read(100000))
                        call['result']=result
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
        return result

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
            return reply(502,error='현재 AI 다듬기 서비스 이용 한도 또는 결제 설정에 문제가 있어요. 사용 횟수는 차감되지 않았습니다.',code='diary_provider_quota')
        if isinstance(exc, HTTPError) and exc.code in (429,503):
            return reply(502,error='현재 AI 다듬기 서비스가 일시적으로 응답하지 못하고 있어요. 사용 횟수는 차감되지 않았습니다. 잠시 후 다시 시도해 주세요.',code='diary_provider_busy')
        return reply(502,error='문장을 다듬지 못했어요. 사용 횟수는 차감되지 않았습니다. 다시 시도해 주세요.')

    def complete_correction(owner, day, today, original, token, manual_review=False, on_text=None):
        try:
            corrected, feedback = request_correction(original, today, on_text=on_text)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            return correction_failure(owner, day, today, token, exc)
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            released = c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                                 (owner, day, token))
            if not released.rowcount:
                return reply(409, error='일기가 변경되었습니다. 다시 시도해 주세요.')
            if not apply_correction_if_unchanged(c, owner, day, original, corrected, feedback):
                c.commit()
                return reply(409,error='일기가 변경되었습니다. 다시 시도해 주세요.')
            discard_comparison(c, owner, day)
            remember_correction(c,owner,day,original,corrected,feedback,now().isoformat())
            if manual_review:
                # The review is private advice, not authorization to replace public writing.
                c.execute('''INSERT OR IGNORE INTO diary_manual_publications
                    SELECT owner,day FROM diary_sharing WHERE owner=? AND day=?''', (owner,day))
            else:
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
            return reply(display_name=diary_display_names(c,teacher_display_name,TEACHER_DIARY_OWNER).get(owner, 'Member'))
        if action == 'publish':
            return publish_diary(c, owner, day, data)
        if 'design' in data:
            data['design'] = current_design(data['design'])
        if 'design' in data and not valid_design(data['design']):
            return reply(400, error='일기 디자인을 확인해 주세요.')
        if not valid_comparison(data.get('comparison')):
            return reply(400, error='교정 선택을 확인해 주세요.')
        if action in ('design', 'comparison'):
            if action not in data:
                return reply(400, error='저장할 내용을 확인해 주세요.' if action == 'comparison' else '일기 디자인을 선택해 주세요.')
            entry = c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?', (owner, day)).fetchone()
            if not entry:
                return reply(404, error='일기를 먼저 저장해 주세요.')
            if data.get('comparison') is not None:
                store_comparison(c, owner, day, entry, data['comparison'])
            if action == 'comparison':
                c.commit()
                return reply(ok=True)
            keep_saved_version(c, owner, day, CURRENT_DIARY_TEXT)
            store_design(c, owner, day, data['design'])
            c.commit()
            return reply(ok=True, design=data['design'])
        if action == 'save':
            return save_diary(c, owner, day, data)
        return reply(400, error='잘못된 요청입니다.')

    def prepare_correction(c, owner, day, today, data):
        if not ai_enabled():
            return None, None, reply(503, error='AI 다듬기 서비스 준비 중입니다.')
        if data.get('consent') is not True:
            return None, None, reply(403, error='AI 문장 전송에 동의해 주세요.')
        row = c.execute('SELECT original,corrected,feedback,updated FROM private_diary WHERE owner=? AND day=?', (owner,day)).fetchone()
        if not row:
            return None, None, reply(404, error='먼저 일기를 저장해 주세요.')
        if 'updated' in data and data['updated'] != row['updated']:
            return None, None, reply(409, error='일기가 다른 화면에서 변경되었습니다. 다시 열어 주세요.')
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
        data = optional_post_object()
        if data is None:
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
        def complete(on_text=None):
            return complete_correction(owner, day, today, original, token, data.get('manual_review') is True, on_text)
        return stream_reply(app, complete) if data.get('stream') is True else complete()

    # The writing workspace uses the same reservation, provider, cost ledger and
    # failure policy without creating diary entries or enabling diary AI.
    from studio_vocab_practice import register_vocab_practice
    register_vocab_practice(app, db, member_id, now, reply, schema,
                            reserve_correction, request_correction, correction_failure)

    # Private notes reuse the member check, provider and budget, not diary storage.
    from studio_note_routes import register_notes
    register_notes(app, db, member_id, now, reply, teacher_allowed, schema,
                   reserve_correction, provider_request, request_correction, correction_failure)

    # Content checkpoint writing uses the same provider and budget; no diary records.
    from studio_content_writing import register_content_writing
    register_content_writing(app, db, member_id, now, reply, schema,
                             reserve_correction, provider_request, correction_failure)
