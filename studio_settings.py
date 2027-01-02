"""Read deployment settings and validate production, staging, and reviewer isolation before startup."""
import hashlib
import os
import re
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


from studio_pass_catalog import BUNDLE_PRICES, PRICES, TRIAL_PRICE

KST=ZoneInfo('Asia/Seoul')
VALID_DURATIONS={25,30,50,60,90,100,120}
DB=os.environ.get('BOOKING_DB',os.path.join(os.path.dirname(__file__),'bookings.sqlite3'))
CLIENT=os.environ.get('TOSS_CLIENT_KEY',''); SECRET=os.environ.get('TOSS_SECRET_KEY','')
DEMO=not(CLIENT and SECRET); ADMIN=os.environ.get('ADMIN_KEY','')
PREVIEW_ADMIN_HASH='9e641b7866f3ad94a3f8738261fa94f7af6deb0f506aa9353750c6ace7c3f685'
PUBLIC=os.environ.get('PUBLIC_DEPLOYMENT')=='1' or not DEMO


# A Render demo must never be publicly accessible without a separate access key.
STAGING=os.environ.get('STAGING_MODE')=='1' or (os.environ.get('RENDER')=='true' and not PUBLIC)
STAGING_KEY=os.environ.get('STAGING_KEY','')
REVIEW_MODE=os.environ.get('REVIEW_MODE')=='1'


# Reviewer credentials and Toss sandbox keys are independent of normal staging.
REVIEW_PASSWORD=os.environ.get('REVIEW_LOGIN_PASSWORD','')
REVIEW_EMAIL='reviewer@blissful.example'
REVIEW_ID='toss_review_student_v1'
REVIEW_CLIENT=os.environ.get('TOSS_TEST_CLIENT_KEY','').strip()
REVIEW_SECRET=os.environ.get('TOSS_TEST_SECRET_KEY','').strip()
REVIEW_DB=str(Path(DB).with_name('toss-review.sqlite3'))
# Shows the Favbread connection to members. Keep it off until the app is out.
FAVBREAD_APP_LINK=os.environ.get('FAVBREAD_APP_LINK')=='1'
BANK_REQUESTED=os.environ.get('BANK_TRANSFER_ENABLED')=='1'
BANK_ACCOUNT={key:os.environ.get(env,'').strip() for key,env in [('bank','BANK_TRANSFER_BANK'),('account','BANK_TRANSFER_ACCOUNT'),('holder','BANK_TRANSFER_HOLDER')]}
BANK_ENABLED=BANK_REQUESTED and PUBLIC and not STAGING and not REVIEW_MODE and all(BANK_ACCOUNT.values())
# The payment-provider reviewer entry is retired. Keep staging isolation and legacy data intact.
REVIEW_ENABLED=False
REVIEW_CHECKOUT=REVIEW_ENABLED and bool(REVIEW_CLIENT and REVIEW_SECRET)

if REVIEW_ENABLED and (len(REVIEW_PASSWORD)<16 or len(REVIEW_PASSWORD)>128 or REVIEW_PASSWORD in (ADMIN,STAGING_KEY)): raise RuntimeError('Set a separate REVIEW_LOGIN_PASSWORD of 16–128 characters.')

if REVIEW_ENABLED and (REVIEW_CLIENT or REVIEW_SECRET) and not (REVIEW_CLIENT.startswith('test_gck_') and REVIEW_SECRET.startswith('test_gsk_')): raise RuntimeError('Use both Toss widget TEST keys: test_gck_ and test_gsk_. Never use live keys in review.')

BUSINESS={key:os.environ.get(key,'').strip() for key in ('BUSINESS_NAME','BUSINESS_REG_NO','BUSINESS_OWNER','BUSINESS_ADDRESS','BUSINESS_PHONE','BUSINESS_EMAIL','LESSON_LOCATION')}


# Registered business details are shared by the public landing, student UI and policy pages.
BUSINESS['BUSINESS_NAME']='블리스풀 스튜디오 (Blissful Studio)'


def corrected_business_address(address):
    # Preserve the configured street address; replace the previous floor designation only.
    return re.sub(r'(?<!\d)3\s*층(?:\s*\(\s*당산동\s*3\s*가\s*\))?', '316호 (당산동3가)', address)


BUSINESS['BUSINESS_ADDRESS']=corrected_business_address(BUSINESS['BUSINESS_ADDRESS'])

if BANK_REQUESTED and not BANK_ENABLED: raise RuntimeError('Bank transfer needs public production mode and all three bank account settings; never enable in staging.')

if PUBLIC and (Path(DB).name in ('staging.sqlite3','toss-review.sqlite3') or (DEMO and not BANK_ENABLED)): raise RuntimeError('Use a separate production database and configured payment method.')

if REVIEW_MODE and (not STAGING or PUBLIC or not DEMO): raise RuntimeError('Review mode requires private staging and no payment keys.')

if REVIEW_MODE and not all(BUSINESS.values()): raise RuntimeError('Set all seven business information variables before enabling REVIEW_MODE.')

if STAGING:
    if PUBLIC or not DEMO: raise RuntimeError('Staging cannot use public mode or payment keys.')
    if len(STAGING_KEY)<24 or len(ADMIN)<20 or len(os.environ.get('SESSION_SECRET',''))<32 or STAGING_KEY==ADMIN: raise RuntimeError('Configure separate strong STAGING_KEY, ADMIN_KEY and SESSION_SECRET.')
    if hashlib.sha256(ADMIN.encode()).hexdigest()==PREVIEW_ADMIN_HASH: raise RuntimeError('Replace preview admin password.')
    if Path(DB).name!='staging.sqlite3': raise RuntimeError('Staging requires a separate staging.sqlite3 database.')

if PUBLIC and (len(ADMIN)<20 or hashlib.sha256(ADMIN.encode()).hexdigest()==PREVIEW_ADMIN_HASH): raise RuntimeError('Set a strong unique ADMIN_KEY (20+ characters) before public deployment.')

BASE_URL=os.environ.get('PUBLIC_BASE_URL','').rstrip('/')
# Optional second address for the teacher. See docs/TEACHER_ADDRESS.md.
TEACHER_URL=os.environ.get('PUBLIC_TEACHER_URL','').strip().rstrip('/') if PUBLIC and not STAGING and not REVIEW_MODE else ''
SMTP_HOST=os.environ.get('SMTP_HOST',''); SMTP_PORT=int(os.environ.get('SMTP_PORT','587'))
SMTP_USER=os.environ.get('SMTP_USER',''); SMTP_PASSWORD=os.environ.get('SMTP_PASSWORD',''); MAIL_FROM=os.environ.get('MAIL_FROM','')
BREVO_API_KEY=os.environ.get('BREVO_API_KEY','').strip()
SMTP_READY=bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD)
MAIL_READY=bool(MAIL_FROM and BASE_URL and (BREVO_API_KEY or SMTP_READY))
POLICY_VERSION=os.environ.get('POLICY_VERSION','draft-1')
POLICY_DIR=Path(os.environ.get('POLICY_DIR',str(Path(__file__).parent/'policies')))
POLICY_APPROVED=os.environ.get('POLICIES_APPROVED')=='1'
CONTACT=os.environ.get('STUDIO_CONTACT','').strip() or BUSINESS['BUSINESS_EMAIL']
CORE_LAUNCH=os.environ.get('CORE_LAUNCH')=='1'

if bool(CLIENT)!=bool(SECRET): raise RuntimeError('Configure both Toss keys or neither.')

if PUBLIC:
    u=urlsplit(BASE_URL)
    if not (u.scheme=='https' and u.netloc and not u.path and not u.query and not u.fragment and MAIL_READY): raise RuntimeError('Configure HTTPS PUBLIC_BASE_URL and authenticated email delivery.')
    if not POLICY_APPROVED or POLICY_VERSION.startswith('draft') or not CONTACT or not all((POLICY_DIR/n).is_file() and not (POLICY_DIR/n).read_text(encoding='utf-8').lstrip().startswith('DRAFT') for n in ('privacy.txt','terms.txt','refund.txt')): raise RuntimeError('Publish reviewed policy files, set POLICY_VERSION, POLICIES_APPROVED=1 and STUDIO_CONTACT.')
    if not DEMO and (CLIENT.startswith('test_') != SECRET.startswith('test_')): raise RuntimeError('Use matching test or live payment keys.')

if TEACHER_URL:
    u=urlsplit(TEACHER_URL)
    if u.scheme!='https' or not u.netloc or u.username or u.password or u.path or u.query or u.fragment or u.netloc.lower()==urlsplit(BASE_URL).netloc.lower(): raise RuntimeError('PUBLIC_TEACHER_URL must be an HTTPS address different from PUBLIC_BASE_URL.')

SESSION_KEY=os.environ.get('SESSION_SECRET','')

if PUBLIC and len(SESSION_KEY)<32: raise RuntimeError('Set a persistent random SESSION_SECRET (32+ characters).')


# Optional SMS possession verification; not a carrier-backed legal identity check.
SOLAPI_API_KEY=os.environ.get('SOLAPI_API_KEY','').strip()
SOLAPI_API_SECRET=os.environ.get('SOLAPI_API_SECRET','').strip()
SOLAPI_SENDER_NUMBER=re.sub(r'[\s-]','',os.environ.get('SOLAPI_SENDER_NUMBER','').strip())

if re.fullmatch(r'\+8210[0-9]{8}',SOLAPI_SENDER_NUMBER):
    SOLAPI_SENDER_NUMBER='0'+SOLAPI_SENDER_NUMBER[3:]

SOLAPI_READY=bool(SOLAPI_API_KEY and SOLAPI_API_SECRET and re.fullmatch(r'0[0-9]{8,10}',SOLAPI_SENDER_NUMBER))
SMS_HOURLY_LIMIT=10
SMS_DAILY_LIMIT=50  # Rolling 24-hour cap across all recipients, including failed sends.
GUEST_TRIAL_ENABLED=os.environ.get('GUEST_TRIAL_ENABLED')=='1' and bool(SOLAPI_READY and SESSION_KEY and len(SESSION_KEY)>=32)


# Production defaults to SMS verification; an explicit emergency pause remains configurable.
GUEST_TRIAL_NO_SMS_ENABLED=os.environ.get('GUEST_TRIAL_NO_SMS_ENABLED','0' if PUBLIC else '1')=='1'


# Signup needs only a verified email. The phone is verified only for a trial pass.
# Never treat an unverified phone as verified or claim a guest's records.
# Members look around one another's gardens on the website too, within each owner's audience. 0 closes that page.
GARDEN_BROWSING=os.environ.get('GARDEN_BROWSING','1')=='1'
SIGNUP_PHONE_VERIFICATION_REQUIRED=os.environ.get('SIGNUP_PHONE_VERIFICATION_REQUIRED','0')=='1'
# Sign-in attempts on one account from all networks together, in five minutes.
ACCOUNT_ATTEMPT_LIMIT=60
BEHIND_RENDER=os.environ.get('RENDER')=='true'
ATTEMPTS=defaultdict(deque)
