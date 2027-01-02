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
