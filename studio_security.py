"""Pure account credential helpers; no Flask or database dependencies."""
import hashlib, hmac, re, secrets

def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
    return salt+':'+digest

def valid_password(password): return isinstance(password,str) and 8<=len(password)<=128

def password_matches(password,stored):
    return valid_password(password) and hmac.compare_digest(password_hash(password,stored.split(':')[0]),stored)

def validate_username(value):
    username=str(value or '').strip().lower()
    if not re.fullmatch(r'[a-z0-9_]{4,24}',username) or username in ('admin','teacher','administrator','moderator'):
        raise ValueError('아이디는 영문·숫자·밑줄 4–24자로 입력해 주세요. 관리자용 아이디는 사용할 수 없습니다.')
    return username

