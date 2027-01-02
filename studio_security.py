"""Pure credential and request-limit helpers; no Flask or database dependencies."""
import hashlib, hmac, re, secrets
from collections import deque
from threading import Lock
from time import monotonic


_attempt_lock = Lock()
ATTEMPT_WINDOW = 300
ATTEMPT_BUCKET_LIMIT = 8192


def rate_limited(buckets, key, limit, *, clock=monotonic, capacity=ATTEMPT_BUCKET_LIMIT):
    """Bound the process-local sliding window without evicting an active quota.

    Buckets are ordered by their most recent accepted attempt; blocked requests
    never refresh their position. A single lock covers pruning and admission.
    """
    with _attempt_lock:
        now = clock()
        cutoff = now - ATTEMPT_WINDOW
        while buckets:
            oldest = next(iter(buckets))
            if buckets[oldest] and buckets[oldest][-1] >= cutoff:
                break
            buckets.pop(oldest)
        attempts = buckets.get(key)
        if attempts is None:
            if len(buckets) >= capacity:
                return True
            attempts = deque()
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        if len(attempts) >= limit:
            return True
        attempts.append(now)
        buckets.pop(key, None)
        buckets[key] = attempts
        return False


def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
    return salt+':'+digest

def valid_password(password): return isinstance(password,str) and 8<=len(password)<=128

# Creation policy is deliberately separate from legacy login verification.
NEW_PASSWORD_MIN = 8
PASSWORD_LENGTH_ERROR = '비밀번호는 8자 이상 128자 이하로 입력해 주세요.'
PASSWORD_WEAK_ERROR = '너무 쉽게 추측할 수 있는 비밀번호입니다. 다른 비밀번호를 입력해 주세요.'
COMMON_PASSWORD_BASES = frozenset(('password','passwordpassword','qwerty','qwertyuiop','qwerty123','letmein','iloveyou','welcome','admin','administrator','blissfulstudio','blissfulenglishstudio','changeme','abc123','123456789','1234567890','0000000000','비밀번호','사랑해','asdfghjkl'))

def new_password_error(password, *, email='', username=''):
    if not isinstance(password,str) or not NEW_PASSWORD_MIN<=len(password)<=128:
        return PASSWORD_LENGTH_ERROR
    if not (re.search(r'[A-Z]',password) and re.search(r'[a-z]',password) and re.search(r'[0-9]',password) and re.search(r'[!-/:-@\[-`{-~]',password)):
        return '영문 대문자, 소문자, 숫자, 특수문자를 각각 1개 이상 포함해 주세요.'
    folded=password.strip().casefold()
    compact=re.sub(r'[\s_\-!@#$%^&*.,]+','',folded)
    stem=re.sub(r'[0-9]+$','',compact)
    identity={str(email).strip().casefold(),str(email).split('@',1)[0].strip().casefold(),str(username).strip().casefold()}-{''}
    # Reject a limited local set of common choices and obvious repeated sequences.
    if (not compact or compact in COMMON_PASSWORD_BASES or stem in COMMON_PASSWORD_BASES
        or folded in identity or stem in identity
        or re.fullmatch(r'(.{1,5})\1+',compact,re.DOTALL)
        or compact in ('012345678901234567890123456789','123456789012345678901234567890','987654321098765432109876543210')
        or compact in '0123456789'*13 or compact in '9876543210'*13
        or compact in 'abcdefghijklmnopqrstuvwxyz'*5 or compact in 'zyxwvutsrqponmlkjihgfedcba'*5):
        return PASSWORD_WEAK_ERROR
    return ''

def password_matches(password,stored):
    # Disabled placeholder accounts and damaged credentials must fail closed,
    # rather than raising during authentication or withdrawal.
    if not valid_password(password) or not isinstance(stored,str):
        return False
    if not re.fullmatch(r'[0-9a-f]{32}:[0-9a-f]{128}',stored):
        return False
    try:
        return hmac.compare_digest(password_hash(password,stored.split(':',1)[0]),stored)
    except (ValueError,TypeError,UnicodeError):
        return False

def validate_username(value):
    username=str(value or '').strip().lower()
    if not re.fullmatch(r'[a-z0-9_]{4,24}',username) or username in ('admin','teacher','administrator','moderator'):
        raise ValueError('아이디는 영문·숫자·밑줄 4–24자로 입력해 주세요. 관리자용 아이디는 사용할 수 없습니다.')
    return username



def validate_english_name(value):
    """Latin-script name, allowing spaces, hyphens and apostrophes."""
    import unicodedata
    if not isinstance(value,str): raise ValueError('Invalid English name.')
    value=' '.join(unicodedata.normalize('NFC',value).strip().split())
    parts=re.split(r"[ '\u2019-]",value)
    if not 1<=len(value)<=50 or not all(parts) or any(not all(ch.isalpha() and 'LATIN' in unicodedata.name(ch,'') for ch in part) for part in parts):
        raise ValueError('Invalid English name.')
    return value

def english_display_name(first,last,middle=None):
    if not first or not last: return None
    return ' '.join(part for part in (first,middle,last[0].upper()) if part)

def validate_middle_initial(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z]{1,5}',value.strip()):
        raise ValueError('한글 이름을 영문 이니셜 1~5자로 입력해 주세요. 예: HJ')
    return value.strip().upper()
