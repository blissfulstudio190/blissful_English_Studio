"""Shared identity, review and size constraints for speaking exercises."""
import re

from studio_speaking_history import HISTORY_KEY

NEW = ('opic:related', 'toss:read', 'toss:opinion')
REASONS = ('wording', 'facts', 'duplicate', 'image', 'level')


def attempt_id(value):
    """A client-generated reference, scoped to the signed-in learner on every read."""
    if not isinstance(value, str) or not re.fullmatch('[a-z0-9-]{8,72}', value):
        raise ValueError('Invalid session')
    return value


# IDs combine an existing rotation key with the zero-based prompt position.
# A linked stimulus can contain three tasks, but a standalone prompt only has slot zero.


def identifier(value):
    if not isinstance(value,str) or len(value)>80:
        raise ValueError('Invalid question')
    group,_,slot = value.partition('#')
    if slot not in ('0','1','2') or (group!='opic:intro' and not HISTORY_KEY.fullmatch(group)):
        raise ValueError('Invalid question')
    limit = 3 if group.startswith(('opic:topic:', 'opic:role:', 'toss:response:', 'toss:info:')) else 1
    if int(slot) >= limit:
        raise ValueError('Invalid position')
    return value


def bounded(data,key,limit):
    value=data.get(key,'')
    if not isinstance(value,str) or len(value)>limit:
        raise ValueError('Invalid material')
    return value.strip()


def fields_for(data, key):
    if data.get('reviewed') is not True:
        raise ValueError('Review required')
    difficulty=data.get('difficulty',0)
    if type(difficulty) is not int or difficulty not in range(4):
        raise ValueError('Invalid difficulty')
    # Suppression links apply to whole sets. Never suppress the mandatory introduction.
    equivalent=data.get('equivalent')
    if not isinstance(equivalent, (str, type(None))):
        raise ValueError('Invalid equivalent')
    if equivalent:
        identifier(equivalent)
        if equivalent.split(':')[:2]!=key.split(':')[:2] or equivalent.split('#')[0]==key.split('#')[0]:
            raise ValueError('Invalid duplicate')
    disabled=data.get('disabled') is True
    if key.startswith('opic:intro') and (disabled or equivalent or data.get('prompt')):
        raise ValueError('Introduction required')
    # Keep an explicit allowlist. The review form and the draft response also
    # carry transient fields that have no place in the public student library.
    return dict(prompt=bounded(data,'prompt',1400),hint=bounded(data,'hint',600),
                example=bounded(data,'example',1200),difficulty=difficulty,disabled=disabled,
                equivalent=equivalent or '',reviewed=True)
