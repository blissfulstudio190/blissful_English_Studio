"""Provider-neutral speech options, billing units and safe SSML/WAV helpers."""
from html import escape
from io import BytesIO
import re
import wave


# Standard and multilingual voices (no premium HD). Age labels are approximate prosody presets.
TTS_VOICES={'female': 'en-US-AvaMultilingualNeural', 'female2': 'en-US-EmmaMultilingualNeural', 'aria': 'en-US-AriaNeural', 'jenny': 'en-US-JennyNeural', 'sara': 'en-US-SaraNeural', 'ana': 'en-US-AnaNeural', 'male': 'en-US-AndrewMultilingualNeural', 'male2': 'en-US-BrianMultilingualNeural', 'guy': 'en-US-GuyNeural', 'davis': 'en-US-DavisNeural', 'tony': 'en-US-TonyNeural', 'sonia': 'en-GB-SoniaNeural', 'ryan': 'en-GB-RyanNeural', 'clara': 'en-CA-ClaraNeural', 'liam': 'en-CA-LiamNeural'}
TTS_MALE=('male', 'male2', 'guy', 'davis', 'tony', 'ryan', 'liam')
TTS_AGES={'young':(8,4),'adult':(0,0),'mature':(-8,-5)}
TTS_TONES={'natural':(0,0),'warm':(-3,-6),'bright':(5,8),'calm':(-4,-12),'professional':(-2,-3),'storytelling':(3,-8)}
def tts_options(x):
    voice=x.get('voice','female2'); age=x.get('age','adult'); tone=x.get('tone','natural')
    if voice not in TTS_VOICES or age not in TTS_AGES or tone not in TTS_TONES: raise ValueError('Invalid voice settings.')
    return voice,age,tone

def tts_ssml(text,options):
    voice,age,tone=options; p,r=TTS_AGES[age]; p2,r2=TTS_TONES[tone]
    # Strip invalid XML controls; escape user text rather than accepting arbitrary SSML.
    text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '',text)
    selected=TTS_VOICES[voice]
    # English-only neural voices cannot reliably speak Korean. Use a standard
    # Korean voice of the corresponding gender for Hangul spans, preserving English.
    def segment(name, value):
        return f'<voice name="{name}"><prosody pitch="{p+p2:+d}%" rate="{r+r2:+d}%">{escape(value)}</prosody></voice>'
    if 'MultilingualNeural' not in selected and re.search(r'[가-힣ㄱ-ㅎㅏ-ㅣ]',text):
        korean='ko-KR-InJoonNeural' if voice in TTS_MALE else 'ko-KR-SunHiNeural'
        chunks=re.split(r'([가-힣ㄱ-ㅎㅏ-ㅣ]+(?:[\s.,!?·…:;]+[가-힣ㄱ-ㅎㅏ-ㅣ]+)*[.,!?…]*)',text)
        content=''.join(segment(korean if re.search(r'[가-힣ㄱ-ㅎㅏ-ㅣ]',s) else selected,s) for s in chunks if s.strip())
    else:
        content=segment(selected,text)
    ssml=f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{selected[:5]}">{content}</speak>'
    return ssml

def plain_speech(text, options):
    return options[1:]==('adult','natural') and (
        'MultilingualNeural' in TTS_VOICES[options[0]] or not re.search(r'[가-힣ㄱ-ㅎㅏ-ㅣ]',text))


def speech_wave_duration(raw):
    with wave.open(BytesIO(raw),'rb') as audio:
        if (audio.getnchannels(),audio.getsampwidth(),audio.getframerate())!=(1,2,24000) or not 0<audio.getnframes()<=24000*180:
            raise ValueError('Unexpected audio format.')
        return audio.getnframes()/24000


def billable_speech_chars(text):
    return sum(2 if '\u3400'<=ch<='\u9fff' or '\U00020000'<=ch<='\U000323af' else 1 for ch in text)
