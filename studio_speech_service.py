"""Reserve speech usage and obtain timed audio under the configured Azure region and quotas."""
import os
import re
import threading
import time
from datetime import date

import studio_mock_limits as mock_guests
import studio_request_context as context
import studio_settings as settings
import studio_paid_services as paid
import studio_pro
from studio_ai_budget import learning_intro_active
from studio_learning_rules import tts_word_positions
from studio_request_timing import ai_call
from studio_reader_usage import daily_speech_usage, ensure_speech_usage, monthly_speech_usage
from studio_speech_config import TTS_VOICES, plain_speech, tts_ssml
from studio_web import app


SPEECH_KEY=os.environ.get('AZURE_SPEECH_KEY','').strip()
SPEECH_REGION=os.environ.get('AZURE_SPEECH_REGION','').strip().lower()
SPEECH_READY=bool(SPEECH_KEY and re.fullmatch(r'[a-z0-9-]{2,40}',SPEECH_REGION))
TTS_DAILY_TOTAL=306000
TTS_DAILY_STUDENT=10000
TTS_MONTHLY_TOTAL=paid.SERVICES['azure_voice']['default']*paid.NANO//100//paid.VOICE_CHARACTER  # 2,400,000 until changed.


# Confirm paid-tier commercial output rights and processing region before public use.
TTS_PUBLIC_APPROVED=os.environ.get('AZURE_TTS_COMMERCIAL_APPROVED')=='1'
PRONUNCIATION_PUBLIC_APPROVED=os.environ.get('AZURE_PRONUNCIATION_APPROVED')=='1'


# Use the actual configured Speech region in the opt-in notice; unknown regions fail closed in public.
SPEECH_COUNTRIES={
    'koreacentral':'대한민국','koreasouth':'대한민국','japaneast':'일본','japanwest':'일본',
    'eastus':'미국','eastus2':'미국','westus':'미국','westus2':'미국','westus3':'미국',
    'centralus':'미국','northcentralus':'미국','southcentralus':'미국','westcentralus':'미국',
    'canadacentral':'캐나다','canadaeast':'캐나다','southeastasia':'싱가포르','eastasia':'홍콩',
    'australiaeast':'호주','australiasoutheast':'호주','australiacentral':'호주',
    'uksouth':'영국','ukwest':'영국','westeurope':'네덜란드','northeurope':'아일랜드',
    'francecentral':'프랑스','germanywestcentral':'독일','swedencentral':'스웨덴',
    'switzerlandnorth':'스위스','centralindia':'인도','southindia':'인도','westindia':'인도',
    'brazilsouth':'브라질','uaenorth':'아랍에미리트','southafricanorth':'남아프리카공화국',
    'italynorth':'이탈리아','spaincentral':'스페인','polandcentral':'폴란드','norwayeast':'노르웨이'}


def speech_processing_location():
    return (SPEECH_COUNTRIES[SPEECH_REGION]+' ('+SPEECH_REGION+')') if SPEECH_REGION in SPEECH_COUNTRIES else '처리 리전 확인 필요'


def tts_public_allowed(): return not settings.PUBLIC or (TTS_PUBLIC_APPROVED and SPEECH_REGION in SPEECH_COUNTRIES)


def pronunciation_allowed():
    return (not (settings.PUBLIC or settings.CORE_LAUNCH)) or (PRONUNCIATION_PUBLIC_APPROVED and SPEECH_REGION in SPEECH_COUNTRIES)


TTS_DAILY_TEACHER=6000
READER_DAILY_DOCUMENTS=5
READER_DAILY_ALL_DOCUMENTS=150


def tts_monthly_total(c):
    """Characters allowed this month under the administrator's limit."""
    top = paid.ceiling(c, 'azure_voice')
    return 10**12 if top is None else top//paid.VOICE_CHARACTER


def tts_reserve(owner, chars):
    # Combined app-wide daily character ceiling; counts attempted requests too.
    with context.db() as c:
        ensure_speech_usage(c)
        c.execute('BEGIN IMMEDIATE')
        day = context.now().date().isoformat()
        own, total = daily_speech_usage(c, owner, day)
        monthly = monthly_speech_usage(c, day)
        pro = bool(studio_pro.pro_status(c, owner))
        ceiling = tts_monthly_total(c)
        # The monthly limit covers everyone except Pro members. A limit of 0 pauses the service for all.
        if ceiling==0 or not pro and monthly-studio_pro.pro_voice_used(c, day[:7]+'-%')+chars>ceiling:
            paid.warn(c,'azure_voice',day)
            c.commit()
            raise ValueError('이번 달 새 음성 생성 한도에 도달했습니다. 저장된 음성이나 기기 음성을 이용해 주세요.')
        if mock_guests.is_guest(owner):
            used = c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day=? AND substr(owner,1,?)=?',
                             (day, len(mock_guests.PREFIX), mock_guests.PREFIX)).fetchone()[0]
            if used+chars>mock_guests.DAILY_SPEECH_CHARS:
                raise ValueError('오늘의 비회원 음성 한도에 도달했습니다. 화면의 문제를 보고 진행해 주세요.')
        if pro:
            studio_pro.record_pro_voice(c, owner, day, chars)
        elif studio_pro.has_free_voice(c, owner, day):
            # The last clip may pass the allowance, so a short remainder is never stuck.
            if studio_pro.free_voice_remaining(c, owner)<=0:
                raise ValueError(studio_pro.FREE_VOICE_MESSAGE)
            if total-studio_pro.pro_voice_used(c, day)+chars>TTS_DAILY_TOTAL:
                raise ValueError('오늘의 음성 생성 한도에 도달했습니다. 기기 음성을 이용하거나 내일 다시 시도해 주세요.')
        elif not learning_intro_active(date.fromisoformat(day)) and (total+chars>TTS_DAILY_TOTAL or own+chars>(TTS_DAILY_TEACHER if owner=='teacher' else TTS_DAILY_STUDENT)): raise ValueError('오늘의 음성 생성 한도에 도달했습니다. 기기 음성을 이용하거나 내일 다시 시도해 주세요.')
        c.execute('INSERT INTO tts_usage VALUES(?,?,?) ON CONFLICT(owner,day) DO UPDATE SET chars=chars+excluded.chars',(owner,day,chars))
        paid.warn(c,'azure_voice',day)
        c.commit()


MP3_BYTES_PER_SECOND=48000//8


class VoiceMaker:
    """One Azure connection for one voice, used by one request at a time."""
    def __init__(self, sdk, voice):
        self.sdk, self.voice, self.events, self.used = sdk, voice, [], 0
        config=sdk.SpeechConfig(subscription=SPEECH_KEY,region=SPEECH_REGION)
        config.set_speech_synthesis_output_format(sdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3)
        config.speech_synthesis_voice_name=TTS_VOICES[voice]
        config.set_property(sdk.PropertyId.SpeechServiceResponse_RequestWordBoundary,'true')
        config.set_property(sdk.PropertyId.SpeechServiceResponse_SynthesisEventsSyncToAudio,'false')
        self.synth=sdk.SpeechSynthesizer(speech_config=config,audio_config=None)
        self.synth.synthesis_word_boundary.connect(self.boundary)

    def boundary(self, evt):
        if evt.boundary_type==self.sdk.SpeechSynthesisBoundaryType.Word:
            self.events.append((evt.audio_offset/10000000.0,int(evt.text_offset),str(evt.text)))

    def speak(self, text, options, plain):
        """The finished MP3 and its word events, or None after logging why it failed."""
        self.events=[]
        with ai_call('speech'):
            result=(self.synth.speak_text_async(text) if plain else self.synth.speak_ssml_async(tts_ssml(text,options))).get()
        if result.reason==self.sdk.ResultReason.SynthesizingAudioCompleted:
            return bytes(result.audio_data), self.events
        # Log SDK enum codes only; cancellation details can contain sensitive material.
        details=getattr(result,'cancellation_details',None)
        code=getattr(getattr(details,'error_code',None),'name','unknown')
        safe_codes={'NoError','AuthenticationFailure','BadRequest','TooManyRequests','Forbidden','ConnectionFailure','ServiceTimeout','ServiceError','ServiceUnavailable','RuntimeError'}
        app.logger.warning('Azure TTS synthesis failed: code=%s',code if code in safe_codes else 'unknown')
        return None

    def close(self):
        self.synth.synthesis_word_boundary.disconnect_all()


class VoiceMakers:
    """Keep recently used connections open. Connecting again for every clip delays its start."""
    def __init__(self, keep=4, idle=240):
        self.keep, self.idle, self.rows, self.guard = keep, idle, [], threading.Lock()

    def take(self, voice):
        with self.guard:
            old=[row for row in self.rows if time.monotonic()-row.used>=self.idle]
            self.rows=[row for row in self.rows if row not in old]
            found=next((row for row in reversed(self.rows) if row.voice==voice),None)
            if found: self.rows.remove(found)
        for row in old: row.close()
        return found

    def give(self, maker):
        maker.used=time.monotonic()
        with self.guard:
            self.rows.append(maker)
            extra=self.rows.pop(0) if len(self.rows)>self.keep else None
        if extra: extra.close()


voice_makers=VoiceMakers()


def tts_audio_timed(text,options):
    """Azure's own MP3, so the small server neither receives nor converts a large WAV."""
    if not SPEECH_READY: raise ValueError('Azure Speech is not configured.')
    try:
        import azure.cognitiveservices.speech as speechsdk
    except (ImportError,OSError) as exc:
        raise RuntimeError('Azure 단어 동기화 SDK가 설치되지 않았습니다. 서버 설정을 확인해 주세요.') from exc
    # Plain text ensures unambiguous offsets for typical English material.
    plain=plain_speech(text,options)
    kept=voice_makers.take(options[0])
    # A kept connection may have been closed by Azure, so its failure gets one fresh try.
    for maker in ([kept] if kept else [])+[None]:
        maker=maker or VoiceMaker(speechsdk,options[0])
        made=None
        try:
            made=maker.speak(text,options,plain)
        finally:
            if made: voice_makers.give(maker)
            else: maker.close()
        if made: break
    else:
        raise RuntimeError('Azure 음성 생성에 실패했습니다. 잠시 후 다시 시도해 주세요.')
    raw,events=made
    duration=len(raw)/MP3_BYTES_PER_SECOND
    return raw,[w for w in tts_word_positions(text,events,plain) if w['time']<=duration],'audio/mpeg'
