"""Convert pronunciation provider scores into the existing Korean practice feedback.

Keep feedback independent of Flask, recording storage, and provider transport.
Only describe target sounds actually present in the assessment.
"""
import math
from studio_learning_rules import AI_TIP_LIMIT


PHONEME_GUIDES = {
    'θ':'혀끝을 이 사이에 살짝 두고 바람을 내보내세요 (think).',
    'ð':'혀끝을 이 사이에 살짝 두고 목을 울리세요 (this).',
    'ɹ':'혀끝이 입천장에 닿지 않게 뒤로 당기세요 (red).',
    'r':'혀끝이 입천장에 닿지 않게 뒤로 당기세요 (red).',
    'l':'혀끝을 윗니 뒤에 대세요 (light).',
    'v':'윗니를 아랫입술에 대고 목을 울리세요 (very).',
    'f':'윗니를 아랫입술에 대고 바람만 내보내세요 (fine).',
    'æ':'입을 크게 벌리고 혀를 앞으로 낮게 두세요 (cat).',
    'ɪ':'혀를 앞쪽 위에 두고 힘을 빼세요 (sit).',
    'i':'혀를 앞쪽 위로 올리고 입꼬리를 펴세요 (seat).',
    'iː':'혀를 앞쪽 위로 올리고 입꼬리를 펴세요 (seat).',
    'ʃ':'입술을 살짝 둥글게 하고 바람을 내보내세요 (she).',
    'ʒ':'she의 첫소리 위치에서 목을 울리세요 (measure).',
    'z':'혀를 윗잇몸 가까이 두고 목을 울리세요 (zoo).',
    's':'혀를 윗잇몸 가까이 두고 바람만 내보내세요 (see).',
    'ə':'턱과 혀에 힘을 빼고 짧고 약하게 소리 내세요 (about).',
    'ʌ':'턱을 조금 내리고 혀를 입 가운데에 두세요 (cup).',
    'ʊ':'입술을 둥글게 하고 혀 뒤쪽에 힘을 빼세요 (book).',
    'u':'입술을 둥글게 모으고 혀 뒤쪽을 올리세요 (boot).',
    'uː':'입술을 둥글게 모으고 혀 뒤쪽을 올리세요 (boot).',
    'ɛ':'입을 적당히 벌리고 혀를 앞쪽에 두세요 (bed).',
    'ɑ':'턱을 충분히 내리고 혀를 낮게 두세요 (father).',
    'ɔ':'입술을 둥글게 하고 혀 뒤쪽을 조금 올리세요.',
    'ɝ':'혀를 뒤로 모으되 입천장에 닿지 않게 하세요 (bird).',
    'ɚ':'혀를 뒤로 살짝 당겨 약하게 소리 내세요 (teacher).',
    'eɪ':'혀를 앞쪽 중간에서 위로 움직이세요 (day).',
    'aɪ':'입을 벌린 뒤 혀를 앞쪽 위로 움직이세요 (time).',
    'aʊ':'입을 벌렸다가 입술을 둥글게 모으세요 (now).',
    'oʊ':'입술을 둥글게 했다가 조금 더 모으세요 (go).',
    'ɔɪ':'입술을 둥글게 했다가 혀를 앞쪽 위로 옮기세요 (boy).',
    'tʃ':'혀로 바람을 잠깐 막았다가 내보내세요 (chair).',
    'dʒ':'혀로 바람을 잠깐 막았다가 목을 울리며 내보내세요 (job).',
    'ŋ':'혀 뒤쪽을 입천장에 대고 코로 소리 내세요 (sing).',
    'n':'혀끝을 윗니 뒤에 대고 코로 소리 내세요 (nice).',
    'm':'입술을 닫고 코로 소리 내세요 (meet).',
    'p':'입술을 닫았다가 바람을 내보내세요 (pen).',
    'b':'입술을 닫았다가 목을 울리며 여세요 (Ben).',
    't':'혀끝을 윗니 뒤에 대었다가 떼세요 (ten).',
    'd':'혀끝을 윗니 뒤에 대었다가 목을 울리며 떼세요 (den).',
    'k':'혀 뒤쪽을 입천장에 대었다가 바람을 내보내세요 (key).',
    'g':'혀 뒤쪽을 입천장에 대었다가 목을 울리며 떼세요 (go).',
    'ɡ':'혀 뒤쪽을 입천장에 대었다가 목을 울리며 떼세요 (go).',
    'w':'입술을 둥글게 모았다가 빠르게 여세요 (wet).',
    'j':'혀를 앞쪽 위에 두고 다음 모음으로 이어 주세요 (yes).',
    'h':'목에 힘을 빼고 부드럽게 숨을 내보내세요 (hat).'}


def score(value):
    if type(value) in (int, float) and 0 <= value <= 100 and math.isfinite(value):
        return round(value)
    return None


def start_seconds(word):
    """The provider reports offsets in 100-nanosecond ticks from the start of the clip."""
    ticks = word.get('Offset')
    if type(ticks) in (int, float) and math.isfinite(ticks) and ticks >= 0:
        return round(ticks / 10_000_000, 2)
    return None


def flagged_words(results):
    words = []
    for w in results:
        p=w.get('PronunciationAssessment',w); word=str(w.get('Word',''))[:100]; n=score(p.get('AccuracyScore')); tag=p.get('ErrorType','None')
        phones=[]
        for ph in w.get('Phonemes',[]):
            symbol=str(ph.get('Phoneme',''))[:20]; ps=score(ph.get('PronunciationAssessment',ph).get('AccuracyScore'))
            if symbol and ps is not None and ps<75: phones.append({'sound':symbol,'score':ps})
        phones.sort(key=lambda v:v['score'])
        if word and (tag in ('Omission','Insertion','Mispronunciation') or (n is not None and n<75) or phones):
            words.append({'word':word,'score':n,'issue':tag,'phonemes':phones[:3]})
            start=start_seconds(w)
            if start is not None: words[-1]['start']=start
    return words


def practice_sounds(words):
    """Sounds with a known tip, for comparing several clips. Weakest first."""
    rows = [dict(sound=phone['sound'], guide=PHONEME_GUIDES[phone['sound']], score=phone['score'],
                 word=word['word'], start=word.get('start'))
            for word in words for phone in word['phonemes'] if phone['sound'] in PHONEME_GUIDES]
    return sorted(rows, key=lambda row: row['score'])[:20]


def practice_advice(words):
    """Group repeated advice, including every omission and insertion."""
    groups={}
    def add_tip(word, advice):
        names=groups.setdefault(advice,[])
        if word not in names: names.append(word)
    # Include every detected missing/extra word; focus detailed pronunciation corrections on the lowest scoring words.
    for w in words:
        if w['issue']=='Omission':
            add_tip(w['word'],'빠진 단어를 원문과 함께 천천히 다시 읽으세요.')
        elif w['issue']=='Insertion':
            add_tip(w['word'],'원문에 없는 단어를 빼고 다시 읽으세요.')
    pronunciation_words=[w for w in words if w['issue'] not in ('Omission','Insertion')]
    for w in sorted(pronunciation_words,key=lambda z:z['score'] if z['score'] is not None else 100)[:AI_TIP_LIMIT]:
        if w['phonemes']:
            for phone in w['phonemes'][:1]:
                symbol=phone['sound']
                guide=PHONEME_GUIDES.get(symbol)
                if guide:
                    add_tip(w['word'],f"연습할 소리 /{symbol}/: {guide}")
                else:
                    add_tip(w['word'],f"연습할 소리 /{symbol}/: 이 단어를 천천히 듣고 따라 읽으세요.")
        else:
            add_tip(w['word'],'이 단어를 천천히 듣고 음절별로 따라 읽으세요.')
    return [', '.join(names)+' — '+advice for advice,names in groups.items()]


def assessment_feedback(best, *, unscripted=False, partial=False):
    scores = best.get('PronunciationAssessment', best)
    metrics={label:score(scores.get(key)) for label,key in [('accuracy','AccuracyScore'),('fluency','FluencyScore'),('completeness','CompletenessScore')]}
    if metrics['accuracy'] is None:
        return None
    words = flagged_words(best.get('Words', []))
    if unscripted or partial:
        metrics['completeness'] = None
        words = [word for word in words if word['issue'] not in ('Omission', 'Insertion')]
    tips = practice_advice(words)
    if metrics['fluency'] is not None and metrics['fluency']<85: tips.append('유창성: 짧은 구절로 나누고 한 구절씩 이어 읽으세요.')
    if metrics['completeness'] is not None and metrics['completeness']<90: tips.append('완성도: 원문을 보며 한 단어도 빠뜨리지 않고 읽으세요.')
    if not tips: tips.append('뚜렷한 개선점은 없어요. 자연스럽게 한 번 더 '+('말해 보세요.' if unscripted else '읽어 보세요.'))
    return dict(metrics=metrics, words=words[:20], tips=tips, sounds=practice_sounds(words))
