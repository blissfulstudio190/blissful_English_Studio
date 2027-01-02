"""Validation for original writing and personal-question learning extensions."""
import re

def clean_writing_fields(value, text, level):
    limits = {'translation':6000, 'personal_prompt':500, 'personal_question':200}
    fields = {}
    for name, limit in limits.items():
        raw = value.get(name)
        if not isinstance(raw, str) or not raw.strip() or len(raw)>limit:
            raise ValueError('Invalid writing task')
        fields[name]=raw.strip()
    if not all(re.search(r'[가-힣]', fields[name]) for name in ('translation','personal_prompt')):
        raise ValueError('Korean writing cues required')
    if not fields['personal_question'].endswith('?') or not re.search(r'[A-Za-z]', fields['personal_question']):
        raise ValueError('Invalid model question')
    fields.update(clean_alternate_questions(value, fields))
    hints=value.get('writing_hints')
    if not isinstance(hints,list) or not 1<=len(hints)<=6:
        raise ValueError('Invalid writing hints')
    spans=[]
    for hint in hints:
        if not isinstance(hint,str) or not hint.strip() or len(hint)>100:
            raise ValueError('Invalid writing hint')
        hint=hint.strip()
        words=re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*",hint)
        if not words or (level in ('easy','hard') and len(words)!=1):
            raise ValueError('Expected a single keyword')
        if level=='normal' and len(words)<2 and len(re.findall(r'[A-Za-z]+',text))>=2:
            raise ValueError('Expected a phrase')
        if not re.search(r'(?<![A-Za-z0-9])'+re.escape(hint)+r'(?![A-Za-z0-9])',text):
            raise ValueError('Hint not in source')
        if hint.casefold() in {s.casefold() for s in spans}:
            raise ValueError('Duplicate writing hint')
        spans.append(hint)
    fields['writing_hints']=spans
    return fields


def clean_alternate_questions(value, primary):
    """Validate aligned Korean/English alternatives; no duplicate primary or alternatives."""
    result={}
    for key,base,limit in (('alternate_prompts','personal_prompt',500),('alternate_questions','personal_question',200)):
        options=value.get(key)
        if not isinstance(options,list) or len(options)!=2:
            raise ValueError('Two alternative personal questions required')
        cleaned=[]
        for item in options:
            if not isinstance(item,str) or not item.strip() or len(item)>limit:
                raise ValueError('Invalid alternative personal question')
            item=item.strip()
            if key=='alternate_prompts' and not re.search(r'[가-힣]',item):
                raise ValueError('Korean question required')
            if key=='alternate_questions' and (not re.search(r'[A-Za-z]',item) or not item.endswith('?')):
                raise ValueError('English question required')
            cleaned.append(item)
        normalize=lambda text:re.sub(r'[^\w]+','',text.casefold())
        if len({normalize(item) for item in [primary[base],*cleaned]})!=3:
            raise ValueError('Duplicate personal question')
        result[key]=cleaned
    return result
