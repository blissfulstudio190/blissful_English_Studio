"""Convert pronunciation provider scores into the existing Korean practice feedback.

Keep feedback independent of Flask, recording storage, and provider transport.
Only describe target sounds actually present in the assessment.
"""
import math


PHONEME_GUIDES = {
    'θ':'혀끝을 치아 사이에 살짝 내밀고 목을 울리지 않은 채 바람을 내보내세요. think로 연습하세요.',
    'ð':'혀끝을 치아 사이에 살짝 두고 목에 손을 대어 울림이 느껴지게 발음하세요. this로 연습하세요.',
    'ɹ':'혀끝이 입천장에 닿지 않도록 혀를 뒤로 살짝 당기고 입술을 조금 둥글게 하세요. red로 연습하세요.',
    'r':'혀끝이 입천장에 닿지 않도록 혀를 뒤로 살짝 당기세요. red로 연습하세요.',
    'l':'혀끝을 윗니 바로 뒤 잇몸에 대고 혀 양옆으로 공기를 보내세요. light로 연습하세요.',
    'v':'윗니를 아랫입술에 가볍게 대고 목을 울리며 공기를 내보내세요. very로 연습하세요.',
    'f':'윗니를 아랫입술에 가볍게 대고 목을 울리지 않은 채 바람을 내보내세요. fine으로 연습하세요.',
    'æ':'턱을 충분히 내리고 혀를 앞쪽에 낮게 두세요. cat과 cut을 번갈아 읽어 보세요.',
    'ɪ':'혀를 앞쪽 위에 두되 힘을 조금 빼세요. sit과 seat을 번갈아 읽어 차이를 느껴 보세요.',
    'i':'혀를 앞쪽 위로 올리고 입꼬리를 살짝 당기세요. seat과 sit을 번갈아 읽어 보세요.',
    'iː':'혀를 앞쪽 위로 올리고 입꼬리를 살짝 당기세요. seat으로 연습하세요.',
    'ʃ':'입술을 살짝 둥글게 하고 혀 앞부분을 윗잇몸 뒤쪽에 가까이 두세요. she로 연습하세요.',
    'ʒ':'she의 첫소리와 비슷한 혀 위치에서 목을 울리세요. measure 가운데 소리로 연습하세요.',
    'z':'혀를 윗잇몸 가까이 두고 공기를 내보내며 목을 울리세요. zoo로 연습하세요.',
    's':'혀를 윗잇몸 가까이 두고 목을 울리지 않은 채 바람을 내보내세요. see로 연습하세요.',
    'ə':'턱과 혀에 힘을 빼고 입을 살짝 벌려 짧고 약하게 소리 내세요. about의 첫 음절로 연습하세요.',
    'ʌ':'턱을 조금 내리고 혀를 입 가운데에 편하게 두세요. cup으로 연습하세요.',
    'ʊ':'입술을 가볍게 둥글게 하고 혀를 뒤쪽 위로 올리되 힘을 빼세요. book과 boot을 번갈아 읽어 보세요.',
    'u':'입술을 둥글게 모으고 혀를 위로 올리세요. boot으로 연습하세요.',
    'uː':'입술을 둥글게 모으고 혀를 위로 올리세요. boot으로 연습하세요.',
    'ɛ':'입을 적당히 벌리고 혀를 앞쪽 중간 높이에 두세요. bed로 연습하세요.',
    'ɑ':'턱을 충분히 내리고 혀를 낮게 두세요. father의 첫 모음으로 연습하세요.',
    'ɔ':'입술을 둥글게 하고 혀를 뒤쪽 중간 높이에 두세요. 이 소리를 구분하는 미국 영어 음성의 caught로 연습하세요.',
    'ɝ':'혀를 뒤로 당기거나 가운데를 모으되 입천장에 닿지 않게 하세요. bird로 연습하세요.',
    'ɚ':'혀를 뒤로 살짝 당겨 힘을 뺀 약한 소리를 내세요. teacher의 마지막 음절로 연습하세요.',
    'eɪ':'혀를 앞쪽 중간 높이에서 위로 움직여 두 모음을 한 음절로 이어 주세요. day로 연습하세요.',
    'aɪ':'입을 넓게 벌린 뒤 혀를 앞쪽 위로 움직이세요. time으로 연습하세요.',
    'aʊ':'입을 벌린 상태에서 입술을 둥글게 모으세요. now로 연습하세요.',
    'oʊ':'입술을 둥글게 하고 모음이 끝날 때 조금 더 모으세요. go로 연습하세요.',
    'ɔɪ':'입술을 둥글게 했다가 혀를 앞쪽 위로 움직이세요. boy로 연습하세요.',
    'tʃ':'혀 앞부분으로 공기를 잠깐 막았다가 마찰음과 함께 내보내세요. chair로 연습하세요.',
    'dʒ':'혀 앞부분으로 공기를 잠깐 막았다가 목을 울리며 내보내세요. job으로 연습하세요.',
    'ŋ':'혀 뒤쪽을 부드러운 입천장에 붙이고 코로 소리를 내세요. sing 끝에 별도의 g 소리를 덧붙이지 마세요.',
    'n':'혀끝을 윗니 뒤 잇몸에 대고 코로 소리를 내세요. nice로 연습하세요.',
    'm':'두 입술을 닫고 코로 소리를 내세요. meet로 연습하세요.',
    'p':'두 입술을 닫았다가 열어 공기를 내보내세요. pen으로 연습하세요.',
    'b':'두 입술을 닫았다가 목을 울리며 여세요. Ben으로 연습하세요.',
    't':'혀끝을 윗니 뒤 잇몸에 대었다가 떼세요. ten으로 연습하세요.',
    'd':'혀끝을 윗니 뒤 잇몸에 대었다가 목을 울리며 떼세요. den으로 연습하세요.',
    'k':'혀 뒤쪽을 입천장 뒤에 대었다가 떼며 공기를 내보내세요. key로 연습하세요.',
    'g':'혀 뒤쪽을 입천장 뒤에 대었다가 목을 울리며 떼세요. go로 연습하세요.',
    'ɡ':'혀 뒤쪽을 입천장 뒤에 대었다가 목을 울리며 떼세요. go로 연습하세요.',
    'w':'입술을 둥글게 모았다가 다음 모음으로 빠르게 여세요. wet으로 연습하세요.',
    'j':'혀를 앞쪽 위로 올린 상태에서 다음 모음으로 빠르게 이동하세요. yes로 연습하세요.',
    'h':'목에 힘을 주지 말고 다음 모음으로 부드럽게 숨을 내보내세요. hat으로 연습하세요.'}


def score(value):
    if type(value) in (int, float) and 0 <= value <= 100 and math.isfinite(value):
        return round(value)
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
    return words


def practice_advice(words):
    """Group repeated advice, including every omission and insertion."""
    groups={}
    def add_tip(word, advice):
        names=groups.setdefault(advice,[])
        if word not in names: names.append(word)
    # Include every detected missing/extra word; limit other detailed corrections to five.
    for w in words:
        if w['issue']=='Omission':
            add_tip(w['word'],'빠진 단어로 감지됐습니다. 원문에서 해당 단어를 확인하고 앞뒤 단어와 함께 3번 읽은 뒤 문장을 다시 녹음하세요.')
        elif w['issue']=='Insertion':
            add_tip(w['word'],'원문에 없는 단어로 감지됐습니다. 원문과 녹음을 비교하고 추가 단어 없이 다시 읽으세요.')
    pronunciation_words=[w for w in words if w['issue'] not in ('Omission','Insertion')]
    for w in sorted(pronunciation_words,key=lambda z:z['score'] if z['score'] is not None else 100)[:5]:
        if w['phonemes']:
            for phone in w['phonemes'][:2]:
                symbol=phone['sound']
                guide=PHONEME_GUIDES.get(symbol)
                if guide:
                    add_tip(w['word'],f"연습할 소리 /{symbol}/: {guide} 해당 소리 → 이 단어 → 원래 문장 순서로 따라 읽어 보세요.")
                else:
                    add_tip(w['word'],f"연습할 소리 /{symbol}/: 세부 발음 방법은 확정하기 어렵습니다. 이 단어를 0.75배속으로 듣고 다시 따라 읽어 보세요.")
        else:
            add_tip(w['word'],'이 단어의 세부 오류는 확정할 수 없습니다. 0.75배속으로 듣고 음절 단위로 3번 따라 읽은 뒤 정상 속도로 문장을 다시 녹음하세요.')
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
    if metrics['fluency'] is not None and metrics['fluency']<85: tips.append('유창성: 문장을 3–5단어씩 의미 단위로 나누고 구 안에서는 멈추지 마세요. 0.75배속으로 따라 읽은 후 1배속으로 한 번 더 녹음하세요.')
    if metrics['completeness'] is not None and metrics['completeness']<90: tips.append('완성도: 원문을 손가락으로 따라가며 빠뜨린 단어를 확인하세요. 천천히 한 번 완독한 후 다시 평가해 보세요.')
    if not tips: tips.append('뚜렷한 개선 대상이 발견되지 않았어요. 자연스러운 연결과 속도로 한 번 더 '+('말해 보세요.' if unscripted else '읽어 보세요.'))
    return dict(metrics=metrics, words=words[:20], tips=tips)
