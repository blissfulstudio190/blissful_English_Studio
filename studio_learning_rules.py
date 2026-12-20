"""Pure learning progress, note title and speech-offset rules."""
from datetime import date
import math
import hashlib
import re

# One policy for every AI learning tip, not for the full corrected text or scores.
AI_TIP_LIMIT = 3
AI_TIP_STYLE = (
    f'Give only the {AI_TIP_LIMIT} most useful learning points at most; use fewer when enough. '
    'Rank meaning-changing and recurring errors before optional polish. Merge repeated advice. '
    'Use easy everyday Korean, one short actionable sentence per point (aim for 40 Korean characters). '
    'Do not add generic praise, grammar jargon, long explanations or unrelated examples. '
    'Include a short example only when needed to make the advice clear.'
)


def prioritize_correction_feedback(feedback):
    """Keep whole evidence/notes blocks; never truncate the corrected answer."""
    blocks = re.split(r'\n\s*\n', feedback.strip())
    required = [b for b in blocks if b.startswith('[필수 교정]')]
    optional = [b for b in blocks if b.startswith('[표현 제안]')]
    if required or optional:
        return '\n\n'.join(list(dict.fromkeys(required + optional))[:AI_TIP_LIMIT])
    return feedback


def default_lesson_note_title(name, lesson_date):
    months = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')
    d = date.fromisoformat(str(lesson_date)[:10])
    return f'{name or "Member"} · {months[d.month-1]} {d.day}, {d.year}'[:160]

GARDEN_LEVELS=('unassessed','A0','A1','A2','B1','B2','C1','C2')
# Growth points are independent of teacher assessments. Only the flowering and later gates require a level.
GARDEN_GATES=((35,'B1'),(60,'C1'),(100,'C2'))
def garden_growth_state(level,total,completed=0):
    level=level if level in GARDEN_LEVELS else 'unassessed'
    rank=GARDEN_LEVELS.index(level)
    total=max(0,int(total)); completed=max(0,min(int(completed),total//100))
    if level=='C2': completed=max(completed,total//100)
    cycle_points=total-completed*100
    growth=min(cycle_points,99); locked_level=None
    for threshold,required in GARDEN_GATES:
        if rank<GARDEN_LEVELS.index(required) and cycle_points>=threshold:
            growth=min(growth,threshold-1); locked_level=required; break
    return dict(level=level,cycle_points=cycle_points,growth_points=growth,locked_level=locked_level,master_count=completed)

def tts_word_positions(text, events, plain=True):
    """Map Azure WordBoundary event text to original UTF-16 positions for the browser.
    Use verified source offsets where possible; never estimate timestamps.
    """
    result=[]; cursor=0
    for seconds, offset, word in sorted(events,key=lambda e:e[0]):
        if not word or not any(ch.isalnum() for ch in word) or not math.isfinite(seconds) or seconds<0: continue
        # Azure offsets may be UTF-16 or SSML-relative. Verify the word against the
        # plain source; fall back to the next exact occurrence in spoken order.
        pos=-1
        for candidate in (offset, len(text.encode('utf-16-le')[:max(0,offset)*2].decode('utf-16-le',errors='ignore'))):
            if cursor<=candidate<len(text) and text[candidate:candidate+len(word)]==word:
                pos=candidate; break
        next_pos=text.find(word,cursor)
        if next_pos>=0 and (pos<0 or not plain): pos=next_pos
        if pos<0: continue
        cursor=pos+len(word)
        result.append({'time':round(seconds,6),'offset':len(text[:pos].encode('utf-16-le'))//2})
    return result


def mistake_candidates(original, corrected, feedback):
    """Only accept concrete before/after phrases from the saved correction."""
    norm=lambda s:' '.join(str(s).casefold().split())
    out=[]; seen=set()
    for block in re.split(r'\n\s*\n',feedback.strip()):
        lines=block.strip().splitlines()
        if not lines or '→' not in lines[0]: continue
        line=lines[0].strip()
        priority=line.startswith('[필수 교정]')
        line=re.sub(r'^\[(?:필수 교정|표현 제안)\]\s*','',line)
        before,after=(p.strip().strip('"“”') for p in line.split('→',1))
        if not before or not after or len(before)>500 or len(after)>500 or norm(before)==norm(after): continue
        if norm(before) not in norm(original) or norm(after) not in norm(corrected): continue
        key=hashlib.sha256((norm(before)+'\0'+norm(after)).encode()).hexdigest()
        if key in seen: continue
        seen.add(key)
        out.append(dict(key=key,before=before,after=after,explanation='\n'.join(lines[1:])[:1000],priority=priority))
        if len(out)>=8: break
    return out


def validate_correction_result(corrected, feedback):
    """Validate a provider-neutral correction pair without changing its text."""
    if (not isinstance(corrected, str) or not corrected.strip() or
            len(corrected) > 4000 or not isinstance(feedback, str) or
            len(feedback) > 3000):
        raise ValueError('Invalid correction')
    return corrected, feedback
