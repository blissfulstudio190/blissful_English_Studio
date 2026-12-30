"""Serve timed speech from the consenting account’s cache or reserve and generate new audio."""
import base64

from flask import Response, jsonify, request

from studio_http import PRIVATE_CACHE
import studio_request_context as context
import studio_settings as settings
import studio_speech_service as speech_service
from studio_items import StudioActionError, studio_text
from studio_pro import FreeVoiceUsed
from studio_request_context import body, error
from studio_media_budget import WorkBudget
from studio_speech_cache import BUSY_MESSAGE, SpeechCache, SpeechCacheBusy
from studio_speech_config import billable_speech_chars, tts_options
from studio_web import app


# Voices are made by Azure, so a few can run together. The rest of the server's threads stay free.
VOICE_SLOTS=WorkBudget(4)


def cached_speech(owner, teacher, text, options):
    cache=SpeechCache(settings.DB,settings.SESSION_KEY or app.secret_key)
    # Hits only validate their own TTL/format. Full eviction happens on
    # insert and the scheduled backup maintenance job.
    key=cache.path(owner,text,options)
    hit=cache.read(key)
    if hit is not None:
        return hit, True
    if not speech_service.SPEECH_READY:
        raise StudioActionError('Azure 음성 서비스 준비 중입니다.',503)
    with cache.generating(key):
        hit=cache.read(key)
        if hit is not None:
            return hit, True
        with VOICE_SLOTS.lease(timeout=3) as acquired:
            if not acquired:
                raise SpeechCacheBusy(BUSY_MESSAGE)
            if context.throttled('tts'):
                raise StudioActionError('잠시 후 다시 시도해 주세요.',429)
            speech_service.tts_reserve(owner,billable_speech_chars(text))
            clip=speech_service.tts_audio_timed(text,options)
        store_speech(cache,key,owner,teacher,clip)
        return clip, False


def store_speech(cache, key, owner, teacher, clip):
    """Keep a paid clip. A full or busy cache never withholds it from the listener."""
    try:
        with cache.lock(wait=2), context.db() as c:
            # A concurrent withdrawal must not leave a new private audio file.
            c.execute('BEGIN IMMEDIATE')
            if teacher or c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone():
                cache.store(key,*clip)
            c.commit()
    except (OSError,SpeechCacheBusy):
        app.logger.warning('Speech cache write unavailable.')


def register_routes(app):
    @app.route('/api/studio/tts',methods=['GET','POST'])
    def studio_tts():
        if context.in_review_scope(): return error('Unavailable in review mode.',403)
        # Release the connection before generating speech.
        with context.db() as c:
            teacher, member = context.teacher_or_member(c)
            if not teacher and not member: return error('Sign in first.',403)
            owner='teacher' if teacher else member['id']
        if request.method=='GET': return jsonify(enabled=bool(speech_service.SPEECH_READY and speech_service.tts_public_allowed()),processing_location=speech_service.speech_processing_location())
        if not speech_service.tts_public_allowed():
            app.logger.warning('Azure TTS unavailable: commercial approval or processing region not configured')
            return error('Azure 음성 서비스 준비 중입니다. 기기 음성을 이용해 주세요.',503)
        try:
            x=body()
            if x.get('consent') is not True: return error('음성 생성용 문장 전송에 동의해 주세요.',403)
            text=studio_text(x,'text',1200); options=tts_options(x)
            if not teacher and options[0]=='ana': return error('다른 음성을 선택해 주세요.',400)
            (raw,words,mime), cached=cached_speech(owner,teacher,text,options)
            headers={'Cache-Control':PRIVATE_CACHE,'X-Speech-Cache':'hit' if cached else 'miss'}
            if x.get('word_timing') is True:
                response=jsonify(audio=base64.b64encode(raw).decode('ascii'),words=words,mime=mime,cached=cached)
                response.headers.update(headers)
                return response
            return Response(raw,mimetype=mime,headers=headers)
        except FreeVoiceUsed as e: return jsonify(error=str(e),reason='free_voice_used'),429
        except StudioActionError as e: return error(str(e),e.status)
        except SpeechCacheBusy as e: return error(str(e),429)
        except (ValueError,TypeError) as e: return error(str(e),400)
        except RuntimeError as e:
            app.logger.warning('Azure TTS runtime failure: %s',type(e).__name__)
            return error('음성을 불러오지 못했어요.',502)
        except OSError as e:
            app.logger.warning('Azure TTS audio failure: %s',type(e).__name__)
            return error('음성을 불러오지 못했어요.',502)
