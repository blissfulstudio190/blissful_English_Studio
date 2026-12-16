"""English lesson booking starter. Run behind HTTPS in production."""
from io import BytesIO
import studio_accounting as accounting
from studio_operations import operational_integrity, health_diagnostics, record_health_alerts
import studio_cash_receipts as cash_receipts
from studio_security import password_hash, valid_password, password_matches, validate_username, new_password_error, validate_english_name, english_display_name, validate_middle_initial
from studio_markup import RichCleaner, clean_rich
from studio_learning_rules import default_lesson_note_title, GARDEN_LEVELS, GARDEN_GATES, garden_growth_state, tts_word_positions
from studio_documents import (PDF_RENDER_LOCK, teacher_reader_document, reader_library_init, reader_library_prune, reader_library_limit, reader_library_store, reader_library_list, reader_library_policy, reader_library_expiring, reader_library_has_capacity, READER_FILE_MAX, READER_WARNING_SECONDS)
from studio_speech_cache import SpeechCache, SpeechCacheBusy, compress_speech
from studio_ai_budget import learning_intro_active, INTRO_END, warn_tts_budget
from studio_page import load_studio_page
from studio_sessions import StudentRememberSessionInterface, REMEMBER_SECONDS
from PIL import Image
import unicodedata
import os, sqlite3, secrets, hmac, re, base64, json, hashlib, time, smtplib, ssl, math
from html import escape
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit, urlencode, quote
from xml.etree import ElementTree as ET
from email.utils import formatdate
from collections import defaultdict, deque
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from contextlib import contextmanager, closing
import tempfile, shutil, fcntl, threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from flask import Flask, request, jsonify, redirect, send_from_directory, session, has_request_context, Response, abort

os.umask(0o077)
app=Flask(__name__,static_folder='static')
app.config['MAX_CONTENT_LENGTH']=5*1024*1024
KST=ZoneInfo('Asia/Seoul'); PRICES={25:25000,50:47500,100:90000}; BUNDLE_PRICES={(25,4):100000,(25,8):192000,(50,4):190000,(50,8):370000,(100,4):360000,(100,8):700000,(50,1):24000}; GRANT_EXPIRY_WEEKS={25:6,50:6,100:10}; BUNDLE_EXPIRY_WEEKS={4:6,8:10}; VALID_DURATIONS={25,30,50,60,90,100,120}
DB=os.environ.get('BOOKING_DB',os.path.join(os.path.dirname(__file__),'bookings.sqlite3'))
CLIENT=os.environ.get('TOSS_CLIENT_KEY',''); SECRET=os.environ.get('TOSS_SECRET_KEY','')
DEMO=not(CLIENT and SECRET); ADMIN=os.environ.get('ADMIN_KEY','')
PREVIEW_ADMIN_HASH='9e641b7866f3ad94a3f8738261fa94f7af6deb0f506aa9353750c6ace7c3f685'
PUBLIC=os.environ.get('PUBLIC_DEPLOYMENT')=='1' or not DEMO
# A Render demo must never be publicly accessible without a separate access key.
STAGING=os.environ.get('STAGING_MODE')=='1' or (os.environ.get('RENDER')=='true' and not PUBLIC)
STAGING_KEY=os.environ.get('STAGING_KEY','')
REVIEW_MODE=os.environ.get('REVIEW_MODE')=='1'
INQUIRY_LAUNCH=REVIEW_MODE and os.environ.get('PUBLIC_INQUIRY_LAUNCH')=='1'
# Reviewer credentials and Toss sandbox keys are independent of normal staging.
REVIEW_PASSWORD=os.environ.get('REVIEW_LOGIN_PASSWORD','')
REVIEW_EMAIL='reviewer@blissful.example'
REVIEW_ID='toss_review_student_v1'
REVIEW_CLIENT=os.environ.get('TOSS_TEST_CLIENT_KEY','').strip()
REVIEW_SECRET=os.environ.get('TOSS_TEST_SECRET_KEY','').strip()
REVIEW_DB=str(Path(DB).with_name('toss-review.sqlite3'))
BANK_REQUESTED=os.environ.get('BANK_TRANSFER_ENABLED')=='1'
BANK_ACCOUNT={key:os.environ.get(env,'').strip() for key,env in [('bank','BANK_TRANSFER_BANK'),('account','BANK_TRANSFER_ACCOUNT'),('holder','BANK_TRANSFER_HOLDER')]}
BANK_ENABLED=BANK_REQUESTED and PUBLIC and not STAGING and not REVIEW_MODE and all(BANK_ACCOUNT.values())
REVIEW_ENABLED=(REVIEW_MODE or BANK_ENABLED) and bool(REVIEW_PASSWORD)
REVIEW_CHECKOUT=REVIEW_ENABLED and bool(REVIEW_CLIENT and REVIEW_SECRET)
if REVIEW_ENABLED and (len(REVIEW_PASSWORD)<16 or len(REVIEW_PASSWORD)>128 or REVIEW_PASSWORD in (ADMIN,STAGING_KEY)): raise RuntimeError('Set a separate REVIEW_LOGIN_PASSWORD of 16–128 characters.')
if REVIEW_ENABLED and (REVIEW_CLIENT or REVIEW_SECRET) and not (REVIEW_CLIENT.startswith('test_gck_') and REVIEW_SECRET.startswith('test_gsk_')): raise RuntimeError('Use both Toss widget TEST keys: test_gck_ and test_gsk_. Never use live keys in review.')
def review_request():
    return REVIEW_ENABLED and has_request_context() and (request.path=='/review' or request.path.startswith('/review/'))
def checkout_enabled(): return REVIEW_CHECKOUT if review_request() else not DEMO and (not PUBLIC or (CLIENT.startswith('live_') and SECRET.startswith('live_')))
def real_pass_mode(): return not DEMO or (PUBLIC and not STAGING and not REVIEW_MODE)
def card_request_enabled():
    return bool(PUBLIC and not STAGING and not REVIEW_MODE and not review_request() and not session.get('review_scope'))

def bank_enabled():
    if not bank_auto_enabled() or review_request() or session.get('review_scope'): return False
    with db(DB) as c:
        r=c.execute('SELECT checked,mode FROM bankapi_sync_state WHERE id=1').fetchone()
        return bool(r and r['mode']=='automatic' and 0<=time.time()-r['checked']<=20*60)

def cash_receipts_enabled():
    return bool(PUBLIC and not STAGING and not REVIEW_MODE and not review_request() and not session.get('review_scope') and cash_receipts.configured())

def process_cash_receipt_queue():
    if not cash_receipts_enabled(): return
    try:
        with db(DB) as c: cash_receipts.process_one(c)
    except Exception:
        app.logger.warning('Cash receipt processing deferred; check administrator status.')
def bank_auto_enabled():
    return BANK_ENABLED and os.environ.get('BANKAPI_AUTO_ENABLED')=='1' and len(os.environ.get('BANKAPI_RELAY_TOKEN','').strip())>=32
def bank_test_allowed(c,owner):
    return bool(c.execute('SELECT 1 FROM bankapi_test_members WHERE owner=? AND enabled=1',(owner,)).fetchone())

def bank_display_name(value):
    return unicodedata.normalize('NFKC',value or '').strip()

def bank_match_name(value):
    # ASCII English case only; preserve Korean, punctuation and internal spaces.
    return bank_display_name(value).translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))

def bank_name_keys(value,token):
    display=bank_display_name(value)
    normalized=bank_match_name(display)
    sign=lambda name: hmac.new(token.encode(),name.encode(),hashlib.sha256).hexdigest()
    canonical='ci:'+sign('ci:'+normalized)
    # Old private relays send only the exact-case digest. Bounded compatibility
    # for short bank remitter names; never expand arbitrarily long names.
    complete=sum('a'<=ch<='z' for ch in normalized)<=12
    variants=[normalized] if complete else [display,normalized,normalized.translate(str.maketrans('abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'))]
    if complete:
        variants=['']
        for ch in normalized:
            variants=[v+letter for v in variants for letter in ((ch,ch.upper()) if 'a'<=ch<='z' else (ch,))]
    return canonical,{sign(v) for v in variants},complete

def bank_history_matches(history,keys):
    canonical,legacy,complete=keys
    # Pre-upgrade history contains irreversible exact-case hashes. For longer
    # names we cannot prove noncollision; reserve ambiguity instead of issuing.
    return canonical in history or bool(legacy.intersection(history)) or (not complete and any(not d.startswith('ci:') for d in history))

def bank_confirmed_predecessor(row,owner,created):
    # Only a reconciled live payment belonging to this student can be retired
    # as a candidate for a subsequent order. Legacy/manual and cross-owner
    # matches remain ambiguous, even if their order status says paid.
    return (row['student_id']==owner and row['status'] in ('paid','refund_pending','refunded','revoked')
            and row['bank_auto']==1 and bool(re.fullmatch(r'bankapi:[0-9a-f]{64}',row['bank_reference'] or ''))
            and row['paid_live']==1 and row['paid_at'] is not None
            and row['created']<row['paid_at']<created)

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
SESSION_KEY=os.environ.get('SESSION_SECRET','')
if PUBLIC and len(SESSION_KEY)<32: raise RuntimeError('Set a persistent random SESSION_SECRET (32+ characters).')
app.secret_key=SESSION_KEY or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=(PUBLIC or STAGING),PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
app.session_interface=StudentRememberSessionInterface()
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
# Require SMS possession verification during production signup.
# Never treat an unverified phone as verified or claim a guest's records.
SIGNUP_PHONE_VERIFICATION_REQUIRED=os.environ.get('SIGNUP_PHONE_VERIFICATION_REQUIRED','1' if PUBLIC else '0')=='1'
ATTEMPTS=defaultdict(deque)
def throttled(kind):
    q=ATTEMPTS[(kind,request.remote_addr)]; t=time.monotonic()
    while q and q[0]<t-300: q.popleft()
    if len(q)>=12: return True
    q.append(t); return False

@contextmanager
def db(database=None,timeout=15):
    c=sqlite3.connect(database or (REVIEW_DB if review_request() else DB),timeout=timeout,isolation_level=None); c.row_factory=sqlite3.Row; c.execute('PRAGMA busy_timeout='+str(max(0,int(timeout*1000)))); c.create_function('board_public_id',1,lambda ident: 'member-'+hashlib.sha256(('blissful-board-public:'+ident).encode()).hexdigest()[:12] if ident else 'teacher'); c.create_function('english_display_name',2,english_display_name); c.create_function('english_display_name',3,english_display_name); c.create_function('audit_actor',0,lambda: ('admin' if session.get('teacher') is True else 'student' if session.get('student_id') else 'system') if has_request_context() else 'system')
    try: yield c
    finally: c.close()
NEW_NOTIFICATION_KINDS=('student_board_notice', 'beatitudes_notice', 'lesson_note_notice', 'lesson_reply_notice', 'comment_reply_notice', 'promotion_notice', 'payment_notice', 'refund_notice', 'review_available_notice', 'review_gift_notice', 'review_gift_select_notice','garden_growth_notice','material_notice','contact_reply_notice','direct_message_notice')
NOTIFICATION_KINDS=('booking_reminder', 'renewal_reminder', 'admin_change_reminder','slot_notice')+NEW_NOTIFICATION_KINDS
NOTIFICATION_CHANNEL_KEYS=tuple(k+'_'+ch for k in NOTIFICATION_KINDS for ch in ('email','push','web'))
TEACHER_NOTICE_LABELS={'signup':'New student registration','booking':'New lesson booking','purchase':'New lesson pass purchase','refund':'Refund completed','cancellation':'Booking cancellation','question':'Student question','contact':'Customer contact message','review':'New review to check','direct_message':'New private message','system_error':'System error'}
TEACHER_CHANNELS=('email','push','web')
TEACHER_PREF_KEYS=tuple(k+'_'+ch for k in TEACHER_NOTICE_LABELS for ch in TEACHER_CHANNELS)


def new_order_display_number(c,first,last,created):
    # Human-friendly reference, separate from the payment provider's immutable order ID.
    initials=''.join(name[0].upper() for name in (str(first or '').strip(),str(last or '').strip()) if name and re.match(r'^[A-Za-z]',name))
    day=datetime.fromtimestamp(created,KST).strftime('%y%m%d') if created and created>0 else '000000'
    prefix=(initials or 'BS')+'-'+day+'-'
    while True:
        number=prefix+secrets.token_hex(2).upper()
        if not c.execute('SELECT 1 FROM pass_orders WHERE display_number=?',(number,)).fetchone(): return number

def init_schema(database):
  with db(database) as c:
    accounting.init(c)
    cash_receipts.init(c)
    c.execute('''CREATE TABLE IF NOT EXISTS bookings(id TEXT PRIMARY KEY,date TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,duration INTEGER,amount INTEGER,name TEXT,email TEXT,phone TEXT,focus TEXT,reason TEXT,status TEXT NOT NULL,expires REAL,customerKey TEXT,paymentKey TEXT,created REAL)''')
    c.execute('CREATE INDEX IF NOT EXISTS by_date ON bookings(date,status)')
    c.execute('CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,phone TEXT,password_hash TEXT NOT NULL,created REAL NOT NULL)')
    reader_library_init(c)
    reader_library_prune(c,time.time())
    if 'enrollment_status' not in {r['name'] for r in c.execute('PRAGMA table_info(students)')}:
        c.execute("ALTER TABLE students ADD COLUMN enrollment_status TEXT NOT NULL DEFAULT 'active' CHECK(enrollment_status IN ('active','inactive','withdrawn'))")
    c.execute("CREATE TABLE IF NOT EXISTS student_invitations(student_id TEXT PRIMARY KEY,email TEXT NOT NULL COLLATE NOCASE UNIQUE,created REAL NOT NULL,sent_at REAL,activated_at REAL,delivery_state TEXT NOT NULL DEFAULT 'sending')")
    c.execute("CREATE TRIGGER IF NOT EXISTS student_invitation_deleted AFTER DELETE ON students BEGIN DELETE FROM student_invitations WHERE student_id=OLD.id; END")
    if 'student_id' not in [r['name'] for r in c.execute('PRAGMA table_info(bookings)')]: c.execute('ALTER TABLE bookings ADD COLUMN student_id TEXT')
    c.execute('CREATE INDEX IF NOT EXISTS by_student ON bookings(student_id)')
    c.execute('CREATE TABLE IF NOT EXISTS student_calendar_subscriptions(owner TEXT PRIMARY KEY, nonce TEXT UNIQUE NOT NULL, last_fetched REAL)')
    if 'last_fetched' not in {r['name'] for r in c.execute('PRAGMA table_info(student_calendar_subscriptions)')}:
        c.execute('ALTER TABLE student_calendar_subscriptions ADD COLUMN last_fetched REAL')
    c.execute('CREATE TABLE IF NOT EXISTS lesson_note_drafts(id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, booking TEXT NOT NULL, payload TEXT NOT NULL, updated REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS lesson_note_draft_owner ON lesson_note_drafts(owner,booking,id DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS withdrawn_students(id TEXT PRIMARY KEY, name TEXT NOT NULL, withdrawn_at REAL NOT NULL, reason TEXT NOT NULL, detail TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS withdrawn_students_date ON withdrawn_students(withdrawn_at DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS learning_garden(owner TEXT NOT NULL, day TEXT NOT NULL, activity TEXT NOT NULL, item_hash TEXT NOT NULL, PRIMARY KEY(owner,day,activity,item_hash))')
    if 'created' not in {r['name'] for r in c.execute('PRAGMA table_info(learning_garden)')}: c.execute('ALTER TABLE learning_garden ADD COLUMN created REAL')
    c.execute('CREATE TABLE IF NOT EXISTS learning_garden_cycles(owner TEXT PRIMARY KEY, completed INTEGER NOT NULL DEFAULT 0)')
    booking_cols={r['name'] for r in c.execute('PRAGMA table_info(bookings)')}
    if 'lesson_mode' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN lesson_mode TEXT NOT NULL DEFAULT 'in_person'")
    if 'lesson_location' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN lesson_location TEXT NOT NULL DEFAULT 'yeongdeungpo'")
    if 'meeting_url' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN meeting_url TEXT NOT NULL DEFAULT ''")
    if 'meeting_updated' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN meeting_updated REAL NOT NULL DEFAULT 0")
    cols={r['name'] for r in c.execute('PRAGMA table_info(students)')}
    for name,typ in [('verified','INTEGER NOT NULL DEFAULT 0'),('session_version','INTEGER NOT NULL DEFAULT 0'),('policy_version','TEXT'),('consented_at','REAL'),('avatar','TEXT'),('phone_verified','INTEGER NOT NULL DEFAULT 0'),('username','TEXT'),('booking_reminder','INTEGER NOT NULL DEFAULT 0'),('renewal_reminder','INTEGER NOT NULL DEFAULT 0'),('email_notifications','INTEGER NOT NULL DEFAULT 1'),('push_notifications','INTEGER NOT NULL DEFAULT 0'),('admin_change_reminder','INTEGER NOT NULL DEFAULT 0')]:
        if name not in cols: c.execute(f'ALTER TABLE students ADD COLUMN {name} {typ}')
    if 'speech_voice' not in cols: c.execute("ALTER TABLE students ADD COLUMN speech_voice TEXT NOT NULL DEFAULT 'device:google'")
    # Migrate the old implicit Emma default once; subsequent explicit choices remain intact.
    if 'speech_voice_default_v2' not in cols:
        c.execute("ALTER TABLE students ADD COLUMN speech_voice_default_v2 INTEGER NOT NULL DEFAULT 1")
        c.execute("UPDATE students SET speech_voice='device:google' WHERE speech_voice='female2'")
    c.execute("UPDATE students SET speech_voice='device:google' WHERE speech_voice IN ('device','ana') OR speech_voice IS NULL OR speech_voice=''")
    # Older databases retain the original column default; normalize new rows only.
    c.execute("""CREATE TRIGGER IF NOT EXISTS students_google_voice_default AFTER INSERT ON students
        WHEN NEW.speech_voice='female2' BEGIN UPDATE students SET speech_voice='device:google' WHERE id=NEW.id; END""")
    if 'birth_date' not in cols: c.execute('ALTER TABLE students ADD COLUMN birth_date TEXT')
    for key in ('guest_contact_email','guest_focus','english_last_name','english_first_name','english_middle_initial'):
        if key not in cols: c.execute('ALTER TABLE students ADD COLUMN '+key+' TEXT')
    # Migrate each old event/channel combination without overriding later choices.
    c.execute('BEGIN IMMEDIATE')
    try:
        cols={r['name'] for r in c.execute('PRAGMA table_info(students)')}
        for kind in NOTIFICATION_KINDS:
            if kind not in cols:
                c.execute(f'ALTER TABLE students ADD COLUMN {kind} INTEGER NOT NULL DEFAULT 0')
            for channel in ('email','push','web'):
                key=kind+'_'+channel
                if key not in cols:
                    default=1 if channel=='web' and kind not in ('slot_notice','promotion_notice') else 0
                    c.execute(f'ALTER TABLE students ADD COLUMN {key} INTEGER NOT NULL DEFAULT {default}')
                    if channel!='web': c.execute(f'UPDATE students SET {key}=CASE WHEN {kind}=1 AND {channel}_notifications=1 THEN 1 ELSE 0 END')
        for key in ('watch_date','watch_start','watch_duration','watch_token'):
            if key not in cols: c.execute(f'ALTER TABLE students ADD COLUMN {key} TEXT')
        # Disable retired comment alerts without dropping existing database columns.
        retired=[k for k in ('post_comment_notice','post_comment_notice_email','post_comment_notice_push','booking_hour_reminder','booking_hour_reminder_email','booking_hour_reminder_push') if k in cols]
        if retired: c.execute('UPDATE students SET '+','.join(k+'=0' for k in retired))
        # Legacy event flags are retained for event generation; derive from the new choices.
        for kind in NOTIFICATION_KINDS:
            c.execute(f'UPDATE students SET {kind}=CASE WHEN {kind}_email=1 OR {kind}_push=1 OR {kind}_web=1 THEN 1 ELSE 0 END')
        c.commit()
    except Exception:
        c.rollback(); raise
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS students_username_unique ON students(username COLLATE NOCASE) WHERE username IS NOT NULL')
    c.execute('CREATE TABLE IF NOT EXISTS account_tokens(digest TEXT PRIMARY KEY, student_id TEXT NOT NULL, email TEXT NOT NULL, purpose TEXT NOT NULL, expires REAL NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS student_remember_sessions(digest TEXT PRIMARY KEY, student_id TEXT NOT NULL, version INTEGER NOT NULL, expires REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS remember_session_owner ON student_remember_sessions(student_id)')
    c.execute('CREATE INDEX IF NOT EXISTS token_owner ON account_tokens(student_id,purpose)')
    c.execute('CREATE TABLE IF NOT EXISTS referral_codes(student_id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE)')
    c.execute('CREATE TABLE IF NOT EXISTS signup_tokens(digest TEXT PRIMARY KEY, email TEXT NOT NULL, expires REAL NOT NULL, issued REAL NOT NULL, verified INTEGER NOT NULL DEFAULT 0)')
    signup_cols={r['name'] for r in c.execute('PRAGMA table_info(signup_tokens)')}
    if 'code_digest' not in signup_cols: c.execute('ALTER TABLE signup_tokens ADD COLUMN code_digest TEXT')
    if 'code_attempts' not in signup_cols: c.execute('ALTER TABLE signup_tokens ADD COLUMN code_attempts INTEGER NOT NULL DEFAULT 0')
    c.execute('CREATE INDEX IF NOT EXISTS signup_email ON signup_tokens(email,verified,issued)')
    c.execute('CREATE TABLE IF NOT EXISTS purchase_consents(order_id TEXT PRIMARY KEY, policy_version TEXT NOT NULL, accepted_at REAL NOT NULL)')
    if 'pass_order' not in [r['name'] for r in c.execute('PRAGMA table_info(bookings)')]: c.execute('ALTER TABLE bookings ADD COLUMN pass_order TEXT')
    c.execute("""CREATE TABLE IF NOT EXISTS pass_orders(id TEXT PRIMARY KEY,student_id TEXT NOT NULL,duration INTEGER NOT NULL,quantity INTEGER NOT NULL,remaining INTEGER NOT NULL DEFAULT 0,amount INTEGER NOT NULL,status TEXT NOT NULL,customerKey TEXT,paymentKey TEXT,created REAL NOT NULL)""")
    if 'pass_allocations' not in [r['name'] for r in c.execute('PRAGMA table_info(bookings)')]: c.execute('ALTER TABLE bookings ADD COLUMN pass_allocations TEXT')
    if 'expires_at' not in [r['name'] for r in c.execute('PRAGMA table_info(pass_orders)')]: c.execute('ALTER TABLE pass_orders ADD COLUMN expires_at REAL')
    for name in ('bank_depositor','bank_reference','payment_method','display_number'):
        if name not in [r['name'] for r in c.execute('PRAGMA table_info(pass_orders)')]:
            c.execute('ALTER TABLE pass_orders ADD COLUMN '+name+' TEXT')
    if 'bank_auto' not in [r['name'] for r in c.execute('PRAGMA table_info(pass_orders)')]:
        c.execute('ALTER TABLE pass_orders ADD COLUMN bank_auto INTEGER NOT NULL DEFAULT 0')
    if 'bank_cancel_requested_at' not in [r['name'] for r in c.execute('PRAGMA table_info(pass_orders)')]:
        c.execute('ALTER TABLE pass_orders ADD COLUMN bank_cancel_requested_at REAL')
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_sync_state(id INTEGER PRIMARY KEY CHECK(id=1),checked REAL NOT NULL,mode TEXT NOT NULL,received INTEGER NOT NULL,candidates INTEGER NOT NULL,issued INTEGER NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_test_members(owner TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))')
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_prior_names(order_id TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(order_id,digest))')
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS bank_reference_unique ON pass_orders(bank_reference) WHERE bank_reference IS NOT NULL")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS pass_display_number_unique ON pass_orders(display_number) WHERE display_number IS NOT NULL")
    for r in c.execute("SELECT p.id,p.created,s.english_first_name,s.english_last_name FROM pass_orders p LEFT JOIN students s ON s.id=p.student_id WHERE p.amount>0 AND p.display_number IS NULL ORDER BY p.created,p.id").fetchall():
        c.execute('UPDATE pass_orders SET display_number=? WHERE id=?',(new_order_display_number(c,r['english_first_name'],r['english_last_name'],r['created']),r['id']))
    c.execute('CREATE INDEX IF NOT EXISTS pass_owner ON pass_orders(student_id,duration,status)')
    c.execute('''CREATE TABLE IF NOT EXISTS pass_refund_events(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT NOT NULL,action TEXT NOT NULL,amount INTEGER NOT NULL DEFAULT 0,remaining REAL NOT NULL,reason TEXT NOT NULL,reference TEXT NOT NULL DEFAULT '',created REAL NOT NULL,prior_status TEXT NOT NULL)''')
    c.execute('CREATE TABLE IF NOT EXISTS pass_expiry_events(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT NOT NULL,old_expiry REAL,new_expiry REAL NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_expiry_order ON pass_expiry_events(order_id,id DESC)')
    c.execute("""CREATE TABLE IF NOT EXISTS manual_payment_receipts(id TEXT PRIMARY KEY,student_id TEXT NOT NULL,buyer TEXT NOT NULL,paid_on TEXT NOT NULL,item TEXT NOT NULL,amount INTEGER NOT NULL,method TEXT NOT NULL,issued_at REAL NOT NULL,issuer TEXT NOT NULL,request_id TEXT NOT NULL UNIQUE,voided_at REAL)""")
    receipt_columns={r['name'] for r in c.execute('PRAGMA table_info(manual_payment_receipts)')}
    for column in ('order_id','order_number'):
        if column not in receipt_columns:
            c.execute('ALTER TABLE manual_payment_receipts ADD COLUMN '+column+' TEXT')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS archived_receipt_order ON manual_payment_receipts(order_id) WHERE order_id IS NOT NULL')
    c.execute('CREATE INDEX IF NOT EXISTS manual_receipts_owner ON manual_payment_receipts(student_id,issued_at DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_refund_order ON pass_refund_events(order_id,id DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_refund_created ON pass_refund_events(created,action)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_order_created ON pass_orders(created,status)')
    c.execute("CREATE TABLE IF NOT EXISTS backup_restore_evidence(name TEXT PRIMARY KEY,state TEXT NOT NULL CHECK(state IN ('passed','failed')),checked_at REAL NOT NULL)")
    c.execute('CREATE TABLE IF NOT EXISTS system_incidents(bucket INTEGER NOT NULL,endpoint TEXT NOT NULL,status INTEGER NOT NULL,count INTEGER NOT NULL DEFAULT 1,last_seen REAL NOT NULL,PRIMARY KEY(bucket,endpoint,status))')
    c.execute('CREATE TABLE IF NOT EXISTS trial_guest_phones(phone TEXT PRIMARY KEY, student_id TEXT UNIQUE NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS trial_sms_attempts(phone TEXT NOT NULL, issued REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS trial_sms_time ON trial_sms_attempts(phone,issued)')
    c.execute('CREATE TABLE IF NOT EXISTS trial_sms_challenges(id TEXT PRIMARY KEY, phone TEXT NOT NULL, digest TEXT NOT NULL, expires REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0, ready INTEGER NOT NULL DEFAULT 0)')
    c.execute("CREATE TABLE IF NOT EXISTS board_posts(id TEXT PRIMARY KEY,title TEXT NOT NULL,content TEXT NOT NULL,category TEXT NOT NULL,pinned INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL)")

    # Existing posts retain their original member-only visibility; new posts default to public.
    board_cols={r[1] for r in c.execute('PRAGMA table_info(board_posts)')}
    for key,decl in [('visibility',"TEXT NOT NULL DEFAULT 'members'"),('shareable','INTEGER NOT NULL DEFAULT 1'),('rich','TEXT'),('attachment','TEXT'),('author_id','TEXT')]:
        if key not in board_cols: c.execute('ALTER TABLE board_posts ADD COLUMN '+key+' '+decl)
    c.execute("CREATE TABLE IF NOT EXISTS board_comments(id TEXT PRIMARY KEY,post_id TEXT NOT NULL,student_id TEXT,name TEXT NOT NULL,content TEXT NOT NULL,created REAL NOT NULL)")
    if 'parent_id' not in {r['name'] for r in c.execute('PRAGMA table_info(board_comments)')}: c.execute('ALTER TABLE board_comments ADD COLUMN parent_id TEXT')
    c.execute("CREATE INDEX IF NOT EXISTS board_comments_post ON board_comments(post_id,created)")
    c.execute("CREATE TABLE IF NOT EXISTS board_comment_likes(comment_id TEXT NOT NULL,student_id TEXT NOT NULL,PRIMARY KEY(comment_id,student_id))")
    c.execute("CREATE INDEX IF NOT EXISTS board_comment_likes_owner ON board_comment_likes(student_id)")
    c.execute("CREATE TRIGGER IF NOT EXISTS clean_comment_likes AFTER DELETE ON board_comments BEGIN DELETE FROM board_comment_likes WHERE comment_id=OLD.id; END")
    c.execute("CREATE TRIGGER IF NOT EXISTS clean_student_comment_likes AFTER DELETE ON students BEGIN DELETE FROM board_comment_likes WHERE student_id=OLD.id; END")
    c.execute("CREATE TABLE IF NOT EXISTS booking_events(id INTEGER PRIMARY KEY AUTOINCREMENT,booking_id TEXT NOT NULL,student_id TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,created REAL NOT NULL,old_date TEXT,old_start TEXT,old_end TEXT,new_date TEXT,new_start TEXT,new_end TEXT,duration INTEGER)")
    c.execute('CREATE INDEX IF NOT EXISTS booking_events_owner ON booking_events(student_id,created DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS push_subscriptions(endpoint TEXT PRIMARY KEY,student_id TEXT NOT NULL,p256dh TEXT NOT NULL,auth_key TEXT NOT NULL,created REAL NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS teacher_question_preferences(id INTEGER PRIMARY KEY CHECK(id=1),email INTEGER NOT NULL DEFAULT 0,push INTEGER NOT NULL DEFAULT 0)')
    c.execute('INSERT OR IGNORE INTO teacher_question_preferences(id,email,push) VALUES(1,0,0)')
    c.execute("CREATE TABLE IF NOT EXISTS teacher_notice_preferences(kind TEXT PRIMARY KEY,email INTEGER NOT NULL DEFAULT 0,push INTEGER NOT NULL DEFAULT 0,web INTEGER NOT NULL DEFAULT 1)")
    for kind in TEACHER_NOTICE_LABELS:
        c.execute("INSERT OR IGNORE INTO teacher_notice_preferences(kind,email,push,web) SELECT ?,CASE WHEN ?='question' THEN email ELSE 0 END,CASE WHEN ?='question' THEN push ELSE 0 END,1 FROM teacher_question_preferences WHERE id=1",(kind,kind,kind))
    c.execute('CREATE TABLE IF NOT EXISTS teacher_notice_events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,owner TEXT NOT NULL,detail TEXT NOT NULL,created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS teacher_notice_recent ON teacher_notice_events(created DESC)')
    c.execute("CREATE TRIGGER IF NOT EXISTS clear_withdrawn_teacher_notices AFTER DELETE ON students BEGIN DELETE FROM teacher_notice_events WHERE owner=OLD.id; END")

    c.execute("CREATE TABLE IF NOT EXISTS teacher_identity(id INTEGER PRIMARY KEY CHECK(id=1),username TEXT NOT NULL DEFAULT 'Blissful',avatar TEXT)")
    if 'note_template' not in {r['name'] for r in c.execute('PRAGMA table_info(teacher_identity)')}:
        c.execute("ALTER TABLE teacher_identity ADD COLUMN note_template TEXT NOT NULL DEFAULT ''")
    if 'speech_voice' not in {r['name'] for r in c.execute('PRAGMA table_info(teacher_identity)')}:
        c.execute("ALTER TABLE teacher_identity ADD COLUMN speech_voice TEXT NOT NULL DEFAULT 'device:google'")
    c.execute("INSERT OR IGNORE INTO teacher_identity(id,username) VALUES(1,'Blissful')")
    # Migrate the legacy default without overwriting a subsequently customized username.
    c.execute("UPDATE teacher_identity SET username='Blissful' WHERE id=1 AND username='teacher' AND NOT EXISTS (SELECT 1 FROM students WHERE username='Blissful' COLLATE NOCASE)")
    c.execute('CREATE INDEX IF NOT EXISTS push_owner ON push_subscriptions(student_id)')
    # Only current state of legacy bookings is known. Never invent past reschedules.
    c.execute("""INSERT INTO booking_events(booking_id,student_id,action,actor,created,new_date,new_start,new_end,duration)
      SELECT b.id,b.student_id,CASE b.status WHEN 'cancelled' THEN 'legacy_cancelled' WHEN 'no_show' THEN 'legacy_no_show' ELSE 'legacy_booked' END,'legacy',COALESCE(b.created,0),b.date,b.start,b.end,b.duration FROM bookings b WHERE b.student_id IS NOT NULL AND b.status IN ('paid','demo','cancelled','no_show') AND NOT EXISTS (SELECT 1 FROM booking_events e WHERE e.booking_id=b.id)""")
    c.executescript("""
      CREATE TRIGGER IF NOT EXISTS audit_booking_insert AFTER INSERT ON bookings WHEN NEW.student_id IS NOT NULL AND NEW.status IN ('paid','demo') BEGIN
        INSERT INTO booking_events(booking_id,student_id,action,actor,created,new_date,new_start,new_end,duration) VALUES(NEW.id,NEW.student_id,'booked',audit_actor(),(julianday('now')-2440587.5)*86400,NEW.date,NEW.start,NEW.end,NEW.duration);
      END;
      CREATE TRIGGER IF NOT EXISTS audit_booking_update AFTER UPDATE OF status,date,start,end ON bookings WHEN NEW.student_id IS NOT NULL AND ((OLD.status IN ('paid','demo') AND (NEW.status IN ('cancelled','no_show') OR (NEW.status IN ('paid','demo') AND (OLD.date<>NEW.date OR OLD.start<>NEW.start OR OLD.end<>NEW.end)))) OR (OLD.status NOT IN ('paid','demo') AND NEW.status IN ('paid','demo'))) BEGIN
        INSERT INTO booking_events(booking_id,student_id,action,actor,created,old_date,old_start,old_end,new_date,new_start,new_end,duration) VALUES(NEW.id,NEW.student_id,CASE WHEN NEW.status='cancelled' THEN 'cancelled' WHEN NEW.status='no_show' THEN 'no_show' WHEN OLD.status NOT IN ('paid','demo') THEN 'booked' ELSE 'rescheduled' END,audit_actor(),(julianday('now')-2440587.5)*86400,OLD.date,OLD.start,OLD.end,NEW.date,NEW.start,NEW.end,NEW.duration);
      END;
      CREATE TRIGGER IF NOT EXISTS audit_booking_owner AFTER UPDATE OF student_id ON bookings WHEN OLD.student_id IS NOT NEW.student_id BEGIN
        UPDATE booking_events SET student_id=NEW.student_id WHERE booking_id=NEW.id AND NEW.student_id IS NOT NULL;
      END;
    """)
    c.execute("CREATE TABLE IF NOT EXISTS content_notification_events(event_key TEXT PRIMARY KEY,kind TEXT NOT NULL,student_id TEXT NOT NULL,object_id TEXT NOT NULL,created REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS content_notification_recent ON content_notification_events(created)")
    c.execute("CREATE TABLE IF NOT EXISTS site_notification_reads(owner TEXT NOT NULL,event_key TEXT NOT NULL,PRIMARY KEY(owner,event_key))")
    c.execute("CREATE TABLE IF NOT EXISTS site_reminders(event_key TEXT PRIMARY KEY,owner TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL,created REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS site_reminder_owner ON site_reminders(owner,created DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS board_scrap_events(student_id TEXT NOT NULL,post_id TEXT NOT NULL,PRIMARY KEY(student_id,post_id))")

init_schema(DB)
if PUBLIC:
    with db(DB) as production:
        if [row[0] for row in production.execute('PRAGMA quick_check')]!=['ok']:
            raise RuntimeError('Production database integrity check failed')
    app.logger.warning('Production database quick check passed.')
if REVIEW_ENABLED: init_schema(REVIEW_DB)
# Prepare the isolated production database without copying any staging or reviewer records.
if STAGING and REVIEW_MODE and os.environ.get('PREPARE_PRODUCTION_DB')=='1':
    production_path=Path(DB).with_name('bookings.sqlite3')
    if production_path.is_symlink() or production_path.resolve() in (Path(DB).resolve(),Path(REVIEW_DB).resolve()):
        raise RuntimeError('Unsafe production database path')
    init_schema(str(production_path))
    with db(str(production_path)) as production:
        if [row[0] for row in production.execute('PRAGMA integrity_check')]!=['ok']:
            raise RuntimeError('Production database integrity check failed')
    app.logger.warning('Isolated production database schema prepared; integrity check passed.')

def init_calendar_outbox():
    with db(DB) as c:
        c.execute("CREATE TABLE IF NOT EXISTS calendar_outbox(booking_id TEXT PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 1, synced INTEGER NOT NULL DEFAULT 0, touched REAL NOT NULL, error TEXT NOT NULL DEFAULT '')")
        if 'last_synced' not in {r['name'] for r in c.execute('PRAGMA table_info(calendar_outbox)')}:
            c.execute('ALTER TABLE calendar_outbox ADD COLUMN last_synced REAL')
        c.executescript("""
        CREATE TRIGGER IF NOT EXISTS calendar_queue_insert AFTER INSERT ON bookings WHEN NEW.student_id IS NOT NULL AND NEW.status IN ('paid','demo') BEGIN
          INSERT INTO calendar_outbox(booking_id,touched) VALUES(NEW.id,(julianday('now')-2440587.5)*86400) ON CONFLICT(booking_id) DO UPDATE SET revision=revision+1,touched=excluded.touched,error='';
        END;
        CREATE TRIGGER IF NOT EXISTS calendar_queue_update AFTER UPDATE OF date,start,end,status,lesson_mode,lesson_location,meeting_url,name,student_id ON bookings WHEN (OLD.student_id IS NOT NULL OR NEW.student_id IS NOT NULL) AND (OLD.status IN ('paid','demo','no_show') OR NEW.status IN ('paid','demo','no_show')) BEGIN
          INSERT INTO calendar_outbox(booking_id,touched) VALUES(NEW.id,(julianday('now')-2440587.5)*86400) ON CONFLICT(booking_id) DO UPDATE SET revision=revision+1,touched=excluded.touched,error='';
        END;
        CREATE TRIGGER IF NOT EXISTS calendar_queue_delete AFTER DELETE ON bookings WHEN OLD.student_id IS NOT NULL AND OLD.status IN ('paid','demo','no_show') BEGIN
          INSERT INTO calendar_outbox(booking_id,touched) VALUES(OLD.id,(julianday('now')-2440587.5)*86400) ON CONFLICT(booking_id) DO UPDATE SET revision=revision+1,touched=excluded.touched,error='';
        END;
        """)
        c.execute("INSERT OR IGNORE INTO calendar_outbox(booking_id,touched) SELECT id,? FROM bookings WHERE student_id IS NOT NULL AND status IN ('paid','demo') AND date>=?",(time.time(),datetime.now(KST).date().isoformat()))
init_calendar_outbox()


def error(message,status=400): return jsonify(error=message),status
def now(): return datetime.now(KST)
def expire(c): c.execute("UPDATE bookings SET status='failed' WHERE status='pending' AND expires<=?",(now().timestamp(),))
def parse_date(s):
    d=date.fromisoformat(s)
    if d.isoformat()!=s or not now().date()<=d<=now().date()+timedelta(days=90): raise ValueError('Choose a date within the next 90 days.')
    return d
def mins(s):
    if not isinstance(s,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',s): raise ValueError('Invalid time.')
    h,m=map(int,s.split(':')); return 60*h+m
def hm(n): return f'{n//60:02}:{n%60:02}'
from studio_schedule import WEEKLY_HOURS, hours, lesson_location, restricted_location, is_blocked
def lesson_location_text(r):
    if r['lesson_mode']=='online': return '온라인 · Google Meet'
    return '서초 대면 수업' if r['lesson_location']=='bangbae' else '영등포 대면 수업' 
def overlaps(c,d,a,b,exclude=""):
    return c.execute("SELECT 1 FROM bookings WHERE date=? AND start<? AND end>? AND id<>? AND status IN ('pending','processing','paid','demo','blocked','review') LIMIT 1",(d,b,a,exclude)).fetchone() is not None
def slots(c,d,n,exclude="",lead=5):
    a,b=hours(d); out=[]
    for t in range(a,b-n+1,30):
        if is_blocked(d,t,t+n): continue
        if datetime.fromisoformat(f'{d}T{hm(t)}:00').replace(tzinfo=KST)<now()+timedelta(hours=lead): continue
        if not overlaps(c,str(d),hm(t),hm(t+n),exclude): out.append(hm(t))
    return out

def body():
    x=request.get_json(silent=True)
    if not isinstance(x,dict): raise ValueError('Invalid request.')
    return x

def auth(): return not review_request() and not session.get('review_scope') and not session.get('student_id') and session.get('teacher') is True

def student(c):
    if bool(session.get('review_scope')) != bool(review_request()): return None
    r=c.execute('SELECT id,name,email,phone,guest_contact_email,guest_focus,verified,session_version,policy_version,avatar,phone_verified,username,english_last_name,english_first_name,english_middle_initial,speech_voice,booking_reminder,renewal_reminder,email_notifications,push_notifications,admin_change_reminder,booking_reminder_email,booking_reminder_push,renewal_reminder_email,renewal_reminder_push,admin_change_reminder_email,admin_change_reminder_push,student_board_notice,student_board_notice_email,student_board_notice_push,beatitudes_notice,beatitudes_notice_email,beatitudes_notice_push,lesson_note_notice,lesson_note_notice_email,lesson_note_notice_push,lesson_reply_notice,lesson_reply_notice_email,lesson_reply_notice_push,slot_notice,slot_notice_email,slot_notice_push,comment_reply_notice,comment_reply_notice_email,comment_reply_notice_push,promotion_notice,promotion_notice_email,promotion_notice_push,payment_notice,payment_notice_email,payment_notice_push,refund_notice,refund_notice_email,refund_notice_push,review_available_notice,review_available_notice_email,review_available_notice_push,review_gift_notice,review_gift_notice_email,review_gift_notice_push,review_gift_select_notice,review_gift_select_notice_email,review_gift_select_notice_push,garden_growth_notice,garden_growth_notice_email,garden_growth_notice_push,watch_date,watch_start,watch_duration,watch_token, '+','.join([k+'_web' for k in NOTIFICATION_KINDS]+[k for kind in ('material_notice','contact_reply_notice','direct_message_notice') for k in (kind,kind+'_email',kind+'_push')])+', COALESCE(english_display_name(english_first_name,english_last_name,english_middle_initial),username,board_public_id(id)) AS public_id, (substr(id,1,11)="trialguest_") AS guest_trial FROM students WHERE id=?',(session.get('student_id'),)).fetchone()
    if not r or r['email'].endswith('@invite.blissful.invalid') or r['session_version']!=session.get('student_version',0) or (PUBLIC and not r['verified']): return None
    if session.get('remember_token'):
        digest=hashlib.sha256(session['remember_token'].encode()).hexdigest()
        if not c.execute('SELECT 1 FROM student_remember_sessions WHERE digest=? AND student_id=? AND version=? AND expires>?',(digest,r['id'],r['session_version'],time.time())).fetchone(): return None
    return r

def set_student(ident,version=0,*,permanent=True,remember_token=None,remember_until=None):
    session.clear()
    session.update(student_id=ident,student_version=version,review_scope=bool(review_request()))
    session.permanent=bool(permanent)
    if remember_token is not None:
        session.update(remember_token=remember_token,remember_until=remember_until,remember_duration=REMEMBER_SECONDS)

def trial_phone(value):
    raw=re.sub(r'[\s-]','',str(value))
    if re.fullmatch(r'010[0-9]{8}',raw): return '+82'+raw[1:]
    if re.fullmatch(r'\+8210[0-9]{8}',raw): return raw
    raise ValueError('한국 휴대폰 번호(010)를 확인해 주세요.')

SIGNUP_PHONE_TAKEN = '이미 가입된 휴대폰 번호입니다. 로그인해 주세요.'

def registered_member_phone(c, phone):
    # Include legacy local-format numbers, but not trial guests or pending invitations.
    local='0'+phone[3:]
    return c.execute("""SELECT 1 FROM students
        WHERE verified=1 AND substr(id,1,11)!='trialguest_'
        AND email NOT LIKE '%@invite.blissful.invalid'
        AND REPLACE(REPLACE(phone,'-',''),' ','') IN (?,?)
        LIMIT 1""",(phone,local)).fetchone() is not None

def sms_digest(challenge, phone, code):
    # Keyed hash prevents offline guessing of six-digit codes from the database.
    return hmac.new(SESSION_KEY.encode(), f'guest-sms:{challenge}:{phone}:{code}'.encode(), hashlib.sha256).hexdigest()

def send_solapi_sms(phone, code):
    # Only the existing verification workflow may call this sender. Never send from /review.
    if not GUEST_TRIAL_ENABLED or review_request(): return False
    try:
        recipient='0'+trial_phone(phone)[3:]
        if not re.fullmatch(r'[0-9]{6}',str(code)): return False
        timestamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
        salt=secrets.token_hex(16)
        signature=hmac.new(SOLAPI_API_SECRET.encode(),(timestamp+salt).encode(),hashlib.sha256).hexdigest()
        authorization=f'HMAC-SHA256 apiKey={SOLAPI_API_KEY}, date={timestamp}, salt={salt}, signature={signature}'
        # Keep the verification message within the 90-byte SMS limit, even as UTF-8.
        text=f'[Blissful Studio] 인증번호: {code} (5분 이내 입력)'
        payload={'messages':[{'from':SOLAPI_SENDER_NUMBER,'to':recipient,'country':'82','type':'SMS','text':text}]}
        req=Request('https://api.solapi.com/messages/v4/send-many/detail',data=json.dumps(payload,ensure_ascii=False).encode('utf-8'),headers={'Authorization':authorization,'Content-Type':'application/json','Accept':'application/json'},method='POST')
        with urlopen(req,timeout=15) as response:
            result=json.loads(response.read(65536))
            if not isinstance(result,dict):
                app.logger.warning('SOLAPI SMS unexpected response type: %s',type(result).__name__)
                return False
            accepted=result.get('messageList'); failed=result.get('failedMessageList')
            group=result.get('groupInfo'); group=group if isinstance(group,dict) else {}
            counts=group.get('count'); counts=counts if isinstance(counts,dict) else {}
            # The official SDK also uses registeredSuccess/registeredFailed.
            # Only accept a single registered message and no reported failures.
            items=list(accepted.values()) if isinstance(accepted,dict) else accepted
            good_codes={'2000','3000','4000'}
            item_ok=(isinstance(items,list) and len(items)==1 and isinstance(items[0],dict)
                     and str(items[0].get('statusCode')) in good_codes and bool(items[0].get('messageId')))
            group_ok=(bool(group.get('groupId')) and counts.get('total')==1
                      and counts.get('registeredSuccess')==1 and counts.get('registeredFailed')==0
                      and counts.get('sentFailed',0)==0)
            no_failures=isinstance(failed,(list,dict)) and not failed
            no_conflict=(counts.get('registeredFailed',0)==0 and counts.get('sentFailed',0)==0
                         and (accepted is None or (isinstance(items,list) and (not items or item_ok))))
            if 200<=response.status<300 and no_failures and no_conflict and (item_ok or group_ok):
                app.logger.info('SOLAPI SMS accepted (delivery not yet confirmed)')
                return True
            # Log only safe, predefined fields. Never log phone, OTP, full body or keys.
            def safe_status(item):
                if not isinstance(item,dict): return 'unknown'
                value=str(item.get('statusCode',''))
                return value if re.fullmatch(r'[0-9]{4}',value) else 'unknown'
            failures=list(failed.values()) if isinstance(failed,dict) else failed
            first_failure=failures[0] if isinstance(failures,list) and failures else {}
            first_item=items[0] if isinstance(items,list) and items else {}
            def safe_count(key):
                value=counts.get(key)
                return value if type(value) is int and 0<=value<=10000 else 'missing'
            app.logger.warning('SOLAPI SMS not accepted: HTTP %s; failed_status=%s; message_status=%s; registered_success=%s; registered_failed=%s; sent_failed=%s; message_list=%s; failed_list=%s',response.status,safe_status(first_failure),safe_status(first_item),safe_count('registeredSuccess'),safe_count('registeredFailed'),safe_count('sentFailed'),type(accepted).__name__,type(failed).__name__)
    except HTTPError as exc:
        app.logger.warning('SOLAPI SMS API failed: HTTP %s (details withheld)',exc.code)
    except (OSError,ValueError,TypeError) as exc:
        app.logger.warning('SOLAPI SMS API failed: %s (details withheld)',type(exc).__name__)
    return False

@app.post('/api/guest-trial/send')
def guest_trial_send():
    if not GUEST_TRIAL_ENABLED or review_request() or session.get('review_scope'): return error('휴대폰 인증 서비스 준비 중입니다.',503)
    if throttled('guest_sms'): return error('잠시 후 다시 시도해 주세요.',429)
    try:
        x=body(); phone=trial_phone(x.get('phone','')); purpose=x.get('purpose','guest'); challenge=secrets.token_hex(24)
        # Signup proofs are browser-bound and do not authenticate or change the current account.
        if auth() and purpose!='signup': return error('먼저 로그아웃해 주세요.',403)
        with db() as c:
            account=student(c)
            if purpose=='signup':
                if x.get('consent') is not True: return jsonify(error='개인정보 처리방침과 이용약관에 동의해 주세요.',field='consent'),403
                if x.get('policy_version')!=POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
                if registered_member_phone(c,phone):
                    return jsonify(error=SIGNUP_PHONE_TAKEN,field='phone'),409
            if purpose=='guest' and session.get('student_id'): return error('먼저 로그아웃해 주세요.',403)
            if purpose=='member' and (not account or account['guest_trial']): return error('회원 로그인 후 이용해 주세요.',403)
            if purpose not in ('guest','signup','member'): return error('Invalid request.')
            binding=account['id'] if purpose=='member' else (challenge if purpose=='signup' else '')
        if x.get('consent') is not True: return jsonify(error='개인정보 처리방침과 이용약관에 동의해 주세요.',field='consent'),403
        if x.get('policy_version')!=POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
        t=time.time(); code=f'{secrets.randbelow(1000000):06d}'
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM trial_sms_attempts WHERE issued<?',(t-86400,))
            c.execute('DELETE FROM trial_sms_challenges WHERE expires<=?',(t,))
            attempts=c.execute('SELECT issued FROM trial_sms_attempts WHERE phone=? AND issued>? ORDER BY issued DESC',(phone,t-3600)).fetchall()
            retry_at=max(attempts[0]['issued']+60 if attempts else t, attempts[SMS_HOURLY_LIMIT-1]['issued']+3600 if len(attempts)>=SMS_HOURLY_LIMIT else t)
            if retry_at>t:
                return jsonify(error='시간당 최대 10회 발송 가능합니다.' if len(attempts)>=SMS_HOURLY_LIMIT else '인증번호 재발송 대기 중입니다.',retry_after=math.ceil(retry_at-t)),429
            next_retry_at=max(t+60, attempts[SMS_HOURLY_LIMIT-2]['issued']+3600 if len(attempts)>=SMS_HOURLY_LIMIT-1 else t)
            if c.execute('SELECT COUNT(*) FROM trial_sms_attempts').fetchone()[0]>=SMS_DAILY_LIMIT: return error('오늘의 인증 문자 발송 한도에 도달했습니다. 스튜디오에 문의해 주세요.',429)
            c.execute('INSERT INTO trial_sms_attempts VALUES(?,?)',(phone,t))
            c.execute('DELETE FROM trial_sms_challenges WHERE phone=?',(phone,))
            c.execute('INSERT INTO trial_sms_challenges(id,phone,digest,expires) VALUES(?,?,?,?)',(challenge,phone,sms_digest(challenge,phone,code),t+300));c.commit()
        session.pop('trial_challenge',None)
        if not send_solapi_sms(phone,code):
            with db() as c: c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(challenge,))
            return jsonify(error='인증번호를 발송하지 못했습니다. 잠시 후 다시 시도해 주세요.',retry_after=max(0,math.ceil(next_retry_at-time.time())),challenge_invalidated=True),502
        with db() as c:
            c.execute('UPDATE trial_sms_challenges SET ready=1 WHERE id=?',(challenge,))
        session['trial_challenge']={'id':challenge,'version':POLICY_VERSION,'purpose':purpose,'binding':binding}
        return jsonify(ok=True,expires_in=max(0,math.floor(t+300-time.time())),retry_after=max(0,math.ceil(next_retry_at-time.time())))
    except ValueError as e: return error(str(e))
    except Exception: return error('인증번호를 발송하지 못했습니다. 잠시 후 다시 시도해 주세요.',502)

def guest_trial_application_error(email,focus):
    if len(email)>200 or email.endswith('.invalid') or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): return '올바른 이메일 주소를 입력해 주세요.'
    if len(focus)>80: return '원하는 수업 내용을 80자 이내로 입력해 주세요.'
    return None

@app.post('/api/guest-trial/start')
def guest_trial_start():
    if not GUEST_TRIAL_NO_SMS_ENABLED or not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope'):
        return error('현재 비회원 체험 신청을 이용할 수 없습니다.',503)
    if session.get('student_id') or auth(): return error('먼저 로그아웃해 주세요.',403)
    if throttled('guest_trial_start'): return error('잠시 후 다시 시도해 주세요.',429)
    x=body(); name=str(x.get('name','')).strip(); email=str(x.get('email','')).strip().lower(); focus=str(x.get('focus','')).strip()
    if not 1<=len(name)<=100: return error('이름을 입력해 주세요.')
    problem=guest_trial_application_error(email,focus)
    if problem: return error(problem)
    if x.get('consent') is not True or x.get('policy_version')!=POLICY_VERSION: return error('최신 개인정보 처리방침과 이용약관에 동의해 주세요.',403)
    try: phone=trial_phone(x.get('phone',''))
    except ValueError as e: return error(str(e))
    ident='trialguest_'+secrets.token_hex(16)
    # A new isolated session, not proof of ownership of the submitted phone or email.
    # Never look up, link or authenticate an existing account from unverified input.
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at,phone_verified,guest_contact_email,guest_focus) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                  (ident,name,ident+'@guest.blissful.invalid',phone,password_hash(secrets.token_urlsafe(32)),time.time(),1,POLICY_VERSION,time.time(),0,email,focus))
        c.commit()
    set_student(ident)
    with db() as c: return jsonify(student=dict(student(c)))

@app.post('/api/guest-trial/verify')
def guest_trial_verify():
    if not GUEST_TRIAL_ENABLED or review_request(): return error('휴대폰 인증 서비스 준비 중입니다.',503)
    if session.get('student_id') or auth(): return error('먼저 로그아웃해 주세요.',403)
    if throttled('guest_verify'): return error('잠시 후 다시 시도해 주세요.',429)
    try:
        x=body(); ch=session.get('trial_challenge') or {}; phone=trial_phone(x.get('phone','')); code=str(x.get('code','')).strip(); name=str(x.get('name','')).strip()
        if not ch.get('id') or ch.get('version')!=POLICY_VERSION or ch.get('purpose','guest')!='guest': return error('인증번호를 다시 요청해 주세요.',403)
        if not re.fullmatch(r'[0-9]{6}',code) or not 1<=len(name)<=100 or x.get('consent') is not True or x.get('policy_version')!=POLICY_VERSION: return error('이름, 6자리 인증번호, 동의 여부를 확인해 주세요.')
        application=x.get('application') is True
        email=str(x.get('email','')).strip().lower(); focus=str(x.get('focus','')).strip()
        if application:
            if not PUBLIC or STAGING or REVIEW_MODE or session.get('review_scope'): return error('현재 비회원 체험 신청을 이용할 수 없습니다.',503)
            problem=guest_trial_application_error(email,focus)
            if problem: return error(problem)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM trial_sms_challenges WHERE id=? AND phone=?',(ch['id'],phone)).fetchone()
            if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5: return error('인증번호가 만료되었거나 입력 횟수를 초과했습니다. 다시 요청해 주세요.',403)
            if not hmac.compare_digest(row['digest'],sms_digest(ch['id'],phone,code)):
                c.execute('UPDATE trial_sms_challenges SET tries=tries+1 WHERE id=?',(ch['id'],));c.commit()
                return error('인증번호가 올바르지 않습니다. 남은 입력 기회: '+str(4-row['tries'])+'회',403)
            # Consume atomically with the guest identity creation, preventing replay.
            c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(ch['id'],))
            existing=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
            if existing:
                ident=existing['student_id']
                if not ident.startswith('trialguest_') or not c.execute('SELECT 1 FROM students WHERE id=?',(ident,)).fetchone():
                    c.commit();return error('이미 회원 계정에 연결된 번호입니다. 회원 로그인 후 이용해 주세요.',409)
                c.execute('UPDATE students SET policy_version=?,consented_at=?,phone_verified=1 WHERE id=?',(POLICY_VERSION,time.time(),ident))
            else:
                if not application:
                    c.commit();return error('문자 인증으로 연결된 기존 체험 기록이 없습니다. 새 체험 신청 또는 고객센터를 이용해 주세요.',404)
                ident='trialguest_'+secrets.token_hex(16)
                # Internal owner record, not a registered member. No usable email or password.
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at) VALUES(?,?,?,?,?,?,?,?,?)',(ident,name,ident+'@guest.blissful.invalid',phone,password_hash(secrets.token_urlsafe(32)),time.time(),1,POLICY_VERSION,time.time()))
                c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(phone,ident))
                c.execute('UPDATE students SET phone_verified=1 WHERE id=?',(ident,))
            if application:
                c.execute('UPDATE students SET guest_contact_email=?,guest_focus=? WHERE id=?',(email,focus,ident))
            version=c.execute('SELECT session_version FROM students WHERE id=?',(ident,)).fetchone()['session_version'];c.commit()
        set_student(ident,version)
        with db() as c: return jsonify(student=dict(student(c)))
    except ValueError as e: return error(str(e))
    except Exception: return error('인증을 완료하지 못했습니다. 다시 시도해 주세요.',502)

def account_email_link(purpose, token):
    # Keep the one-time token in the fragment so it is not sent in GET requests.
    # The actual studio route is /studio, not /studio/.
    base=urlsplit(BASE_URL)
    origin=base.scheme+'://'+base.netloc
    page='/studio' if REVIEW_MODE else '/'
    return origin+page+('?page=signup' if purpose=='signup' else '')+'#'+purpose+'='+quote(token,safe='')

def send_token(ident,email,purpose):
    if str(ident).startswith('trialguest_'): return False
    if not MAIL_READY: return False
    token=secrets.token_urlsafe(32); digest=hashlib.sha256(token.encode()).hexdigest()
    with db() as c:
        c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM account_tokens WHERE expires<=? OR (student_id=? AND purpose=?)',(time.time(),ident,purpose));c.execute('INSERT INTO account_tokens VALUES(?,?,?,?,?)',(digest,ident,email,purpose,time.time()+(86400 if purpose=='verify' else 1800)));c.commit()
    msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 이메일 인증 안내' if purpose=='verify' else 'Blissful English Studio — Reset your password'
    link=account_email_link(purpose,token)
    if purpose=='verify':
        msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n아래 링크를 클릭하여 이메일 인증을 완료해 주세요. 인증이 완료되면 로그인하실 수 있습니다.\n\n'+link+'\n\n인증 링크는 발송 후 24시간 동안 유효하며 한 번만 사용할 수 있습니다.\n본인이 요청하지 않은 경우 이 메일을 무시해 주세요.\n\n감사합니다.\nBlissful English Studio')
    else:
        msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n아래 링크에서 새 비밀번호를 설정해 주세요.\n\n'+link+'\n\n링크는 30분 동안 유효하며 한 번만 사용할 수 있습니다. 본인이 요청하지 않은 경우 이 메일을 무시해 주세요.\n\nBlissful English Studio')
    delivered=deliver_email(msg)
    if not delivered:
        with db() as c: c.execute('DELETE FROM account_tokens WHERE digest=?',(digest,))
    return delivered

def deliver_email(msg):
    if not MAIL_READY:
        app.logger.warning('Account email not sent: missing mail configuration')
        return False
    if BREVO_API_KEY:
        # Explicit API configuration takes precedence; never retry via SMTP after
        # an uncertain API outcome, since that could deliver duplicate links.
        payload={'sender':{'name':'Blissful English Studio','email':str(msg['From'].addresses[0].addr_spec)},'to':[{'email':str(msg['To'].addresses[0].addr_spec)}],'subject':str(msg['Subject']),'textContent':msg.get_content()}
        try:
            req=Request('https://api.brevo.com/v3/smtp/email',data=json.dumps(payload).encode('utf-8'),headers={'api-key':BREVO_API_KEY,'Content-Type':'application/json','Accept':'application/json'},method='POST')
            with urlopen(req,timeout=15) as response:
                result=json.loads(response.read(65536))
                if response.status not in (200,201,202) or not result.get('messageId'):
                    app.logger.error('Account email API returned unexpected response (HTTP %s)',response.status)
                    return False
            app.logger.info('Account email accepted by Brevo API')
            return True
        except HTTPError as exc:
            app.logger.error('Account email API failed: HTTP %s (details withheld)',exc.code)
            return False
        except (OSError,ValueError,TypeError) as exc:
            app.logger.error('Account email API failed: %s (details withheld)',type(exc).__name__)
            return False
    try:
        ctx=ssl.create_default_context()
        with (smtplib.SMTP_SSL(SMTP_HOST,SMTP_PORT,timeout=10,context=ctx) if SMTP_PORT==465 else smtplib.SMTP(SMTP_HOST,SMTP_PORT,timeout=10)) as mail:
            if SMTP_PORT!=465: mail.starttls(context=ctx)
            if SMTP_USER: mail.login(SMTP_USER,SMTP_PASSWORD)
            mail.send_message(msg)
        app.logger.info('Account email accepted by SMTP relay')
        return True
    except smtplib.SMTPResponseException as exc:
        app.logger.error('Account email delivery failed: %s (SMTP status %s; details withheld)', type(exc).__name__, exc.smtp_code)
        return False
    except (OSError,smtplib.SMTPException) as exc:
        app.logger.error('Account email delivery failed: %s (details withheld)', type(exc).__name__)
        return False

def signup_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def signup_code_digest(digest, code):
    return hmac.new(app.secret_key.encode() if isinstance(app.secret_key,str) else app.secret_key,
                    ('signup-email-code:'+digest+':'+code).encode(),hashlib.sha256).hexdigest()

def signup_grant(c):
    proof=session.get('signup_proof')
    if not isinstance(proof,str): return None
    return c.execute('SELECT t.* FROM signup_tokens t WHERE t.digest=? AND t.verified=1 AND t.expires>? AND NOT EXISTS (SELECT 1 FROM students s WHERE s.email=t.email COLLATE NOCASE)',(signup_digest(proof),time.time())).fetchone()

@app.post('/api/student/signup-email')
def signup_email():
    if throttled('signup-mail'): return error('Too many attempts. Try again in five minutes.',429)
    email=str(body().get('email','')).strip().lower()
    if len(email)>200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): return error('Enter a valid email address.')
    token=secrets.token_urlsafe(32); digest=signup_digest(token); t=time.time()
    code=f'{secrets.randbelow(1000000):06d}'
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM signup_tokens WHERE expires<=?',(t,))
        existing=c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone()
        if existing:
            c.rollback()
            app.logger.info('Signup email skipped: existing account')
            return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
        if not MAIL_READY:
            c.rollback()
            app.logger.warning('Signup email not sent: missing authenticated mail configuration')
            return error('Email verification is not available yet. Contact the studio.',503)
        # A new verification request replaces any prior proof in this browser.
        # Registration must always match the newly verified email exactly.
        old_proof=session.get('signup_proof')
        if isinstance(old_proof,str):
            c.execute('DELETE FROM signup_tokens WHERE digest=? AND verified=1',(signup_digest(old_proof),))
        if c.execute('SELECT 1 FROM signup_tokens WHERE email=? AND verified=0 AND issued>?',(email,t-60)).fetchone():
            c.commit();session.pop('signup_proof',None);session.pop('signup_link_digest',None)
            app.logger.info('Signup email skipped: resend cooldown');return jsonify(ok=True)
        c.execute('DELETE FROM signup_tokens WHERE email=? AND verified=0',(email,))
        c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified,code_digest,code_attempts) VALUES(?,?,?,?,0,?,0)',(digest,email,t+1800,t,signup_code_digest(digest,code)));c.commit()
    session.pop('signup_proof',None)
    session.pop('signup_link_digest',None)
    msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 회원가입 이메일 인증 안내'
    msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n회원가입을 신청해 주셔서 감사합니다.\n\n이메일 인증번호: '+code+'\n\n회원가입 화면에 위 6자리 인증번호를 입력하거나 아래 링크를 클릭해 주세요.\n\n'+account_email_link('signup',token)+'\n\n인증번호와 링크는 발송 후 30분 동안 유효하며 둘 중 하나만 사용하면 됩니다. 인증번호를 5회 잘못 입력한 경우 새 인증메일을 요청하거나 인증 링크를 이용해 주세요.\n본인이 요청하지 않은 경우 이 메일을 무시해 주세요. 인증번호와 링크를 다른 사람에게 공유하지 마세요.\n\n감사합니다.\nBlissful English Studio')
    if not deliver_email(msg):
        with db() as c: c.execute('DELETE FROM signup_tokens WHERE digest=?',(digest,))
        return error('Unable to send the verification email. Please try again or contact the studio.',503)
    return jsonify(ok=True)

@app.post('/api/student/signup-verify')
def signup_verify():
    if throttled('signup-verify'): return error('인증 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
    x=body(); token=x.get('token'); code=x.get('code'); email=str(x.get('email','')).strip().lower()
    by_code=token is None
    if by_code:
        if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code) or len(email)>200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):
            return error('이메일과 6자리 인증번호를 확인해 주세요.')
    elif not isinstance(token,str) or not 30<=len(token)<=100 or code is not None:
        return error('유효하지 않은 인증 링크입니다.')
    proof=secrets.token_urlsafe(32);t=time.time()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if by_code:
            r=c.execute('SELECT * FROM signup_tokens WHERE email=? AND verified=0 AND expires>? ORDER BY issued DESC LIMIT 1',(email,t)).fetchone()
            if not r or not r['code_digest']:
                c.rollback();return error('인증번호가 만료되었거나 이미 사용되었습니다. 인증메일을 다시 요청해 주세요.')
            if r['code_attempts']>=5:
                c.rollback();return error('인증번호 입력 횟수를 초과했습니다. 새 인증메일을 요청하거나 인증 링크를 이용해 주세요.',429)
            if not hmac.compare_digest(r['code_digest'],signup_code_digest(r['digest'],code)):
                c.execute('UPDATE signup_tokens SET code_attempts=code_attempts+1 WHERE digest=?',(r['digest'],));c.commit()
                return error('인증번호가 올바르지 않습니다. 다시 확인해 주세요.')
        else:
            r=c.execute('SELECT * FROM signup_tokens WHERE digest=? AND verified=0 AND expires>?',(signup_digest(token),t)).fetchone()
            if not r:
                # A consumed link may only resume its own existing browser proof.
                # Never issue a new proof or extend its lifetime for a replay.
                grant=signup_grant(c)
                source=session.get('signup_link_digest')
                if grant and isinstance(source,str) and hmac.compare_digest(source,signup_digest(token)):
                    phone_status=signup_phone_status(c)
                    c.rollback()
                    return jsonify(email=grant['email'],verified=True,phone_verification=phone_status)
                c.rollback();return error('인증 링크가 만료되었거나 이미 사용되었습니다. 인증메일을 다시 요청해 주세요.')
        if c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(r['email'],)).fetchone():
            c.rollback();return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
        c.execute('DELETE FROM signup_tokens WHERE digest=?',(r['digest'],))
        c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified) VALUES(?,?,?,?,1)',(signup_digest(proof),r['email'],t+1800,t));c.commit()
    session['signup_proof']=proof
    if by_code: session.pop('signup_link_digest',None)
    else: session['signup_link_digest']=r['digest']
    with db() as c: phone_status=signup_phone_status(c)
    return jsonify(email=r['email'],verified=True,phone_verification=phone_status)

@app.get('/api/student/signup-status')
def signup_status():
    with db() as c:
        r=signup_grant(c)
        return jsonify(verified=bool(r),email=r['email'] if r else '',phone_verification=signup_phone_status(c))

@app.post('/api/student/signup-clear')
def signup_clear():
    proof=session.pop('signup_proof',None)
    session.pop('signup_link_digest',None)
    if isinstance(proof,str):
        with db() as c: c.execute('DELETE FROM signup_tokens WHERE digest=?',(signup_digest(proof),))
    return jsonify(ok=True)

@app.post('/api/student/request-link')
def request_link():
    if throttled('account-mail'): return error('Too many attempts. Try again in five minutes.',429)
    x=body(); email=str(x.get('email','')).strip().lower(); purpose=x.get('purpose')
    if purpose not in ('verify','reset'): return error('Invalid request.')
    if not MAIL_READY: return error('현재 이메일 발송을 이용할 수 없습니다. 고객센터로 문의해 주세요.',503)
    with db() as c: r=c.execute('SELECT id,email,verified FROM students WHERE email=?',(email,)).fetchone()
    if r and ((purpose=='verify' and not r['verified']) or (purpose=='reset' and r['verified'])): send_token(r['id'],r['email'],purpose)
    return jsonify(ok=True)

@app.post('/api/student/consume-link')
def consume_link():
    if throttled('account-token'): return error('Too many attempts. Try again in five minutes.',429)
    x=body();token=x.get('token');purpose=x.get('purpose');password=x.get('password')
    if not isinstance(token,str) or not 30<=len(token)<=100 or purpose not in ('verify','reset'): return error('유효하지 않은 링크입니다.')
    if purpose=='reset':
        problem=new_password_error(password)
        if problem: return error(problem)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT t.*,s.verified,s.username FROM account_tokens t JOIN students s ON s.id=t.student_id AND s.email=t.email WHERE digest=? AND purpose=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),purpose,time.time())).fetchone()
        if not r or (purpose=='reset' and not r['verified']): c.rollback();return error('This link has expired or is invalid. Request a new link.')
        if purpose=='reset':
            problem=new_password_error(password,email=r['email'],username=r['username'] or '')
            if problem: c.rollback();return error(problem)
        if purpose=='verify' and r['verified']:
            c.rollback();return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
        if purpose=='verify': c.execute('UPDATE students SET verified=1 WHERE id=?',(r['student_id'],))
        else: c.execute('UPDATE students SET password_hash=?,session_version=session_version+1 WHERE id=?',(password_hash(password),r['student_id']))
        c.execute('DELETE FROM account_tokens WHERE student_id=? AND purpose=?',(r['student_id'],purpose));c.commit()
    session.clear();return jsonify(ok=True)

@app.get('/api/policies')
def policies():
    return jsonify(version=POLICY_VERSION,approved=PUBLIC and POLICY_APPROVED,contact=CONTACT,**{n:policy_text(n) for n in POLICY_TITLES})

@app.post('/api/student/accept-policies')
def accept_policies():
    if body().get('version')!=POLICY_VERSION: return error('Review the current policies.')
    with db() as c:
        r=student(c)
        if not r: return error('Sign in first.',401)
        c.execute('UPDATE students SET policy_version=?,consented_at=? WHERE id=?',(POLICY_VERSION,time.time(),r['id']))
        return jsonify(student=dict(student(c)))

@app.get('/healthz')
def staging_health():
    # Bounded, read-only readiness probe. Never create a new DB on a typo,
    # run migrations, write records or contact external providers here.
    connection=None
    try:
        connection=sqlite3.connect(Path(DB).resolve().as_uri()+'?mode=ro',uri=True,timeout=1)
        connection.execute('PRAGMA busy_timeout=1000')
        for table in ('students','pass_orders','bookings'):
            connection.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone()
        return 'OK', 200, {'Cache-Control':'no-store'}
    except (sqlite3.Error,OSError,ValueError):
        return 'Service temporarily unavailable', 503, {'Cache-Control':'no-store'}
    finally:
        if connection is not None: connection.close()

@app.before_request
def staging_access():
    if not STAGING or (request.path=='/healthz' and request.method in ('GET','HEAD')):
        return None
    if REVIEW_MODE and request.method in ('GET','HEAD') and request.endpoint in SEO_ENDPOINTS:
        return None
    if REVIEW_MODE and request.method in ('GET','HEAD') and request.path in ('/','/analytics-client.js','/analytics-frame','/static/top-banner.webp','/static/teacher-karen.webp','/static/blissful-icon-192.png','/review-policy/privacy','/review-policy/terms','/review-policy/refund','/policy/privacy','/policy/terms','/policy/refund'):
        return None
    # Only the existing public landing alias and fixed branding assets are public.
    # Keep the real studio, private APIs, test checkout and service worker protected.
    if REVIEW_MODE and request.method in ('GET','HEAD'):
        if request.path in ('/home-screen','/blissful-studio.webmanifest') or request.path in REVIEW_SHORTCUT_BRANDING_PATHS:
            return None
        if request.path.rstrip('/')=='/studio' and not request.args:
            return None
    if review_request(): return None
    credentials=request.authorization
    if credentials and credentials.type=='basic' and credentials.username=='studio' and hmac.compare_digest((credentials.password or '').encode(),STAGING_KEY.encode()):
        return None
    return 'Private test site. Sign in to continue.', 401, {'WWW-Authenticate':'Basic realm="Blissful English Studio test"', 'Cache-Control':'no-store'}

@app.before_request
def protect_posts():
    # Content Studio is retired. Keep existing published media and normal post editing intact.
    if request.path.startswith('/api/admin/content-studio/') or request.path in ('/api/admin/content-studio','/studio-advanced-editor') or request.path.startswith('/static/shotstack-editor/'):
        return error('Not found.',404)
    if request.method=='POST' and (not request.is_json or request.headers.get('X-Booking-Request')!='1'):
        return error('Invalid request.',403)

@app.before_request
def restrict_trial_guest():
    if not str(session.get('student_id','')).startswith('trialguest_') or not request.path.startswith('/api/'): return None
    allowed={'/api/config','/api/policies','/api/slots','/api/student/me','/api/student/logout','/api/student/accept-policies','/api/student/passes','/api/student/history','/api/passes/purchase','/api/book','/api/student/change','/api/studio/reviews','/api/studio/lesson-reviews','/api/daily-beatitudes','/api/board','/api/studio/contact','/api/social-share/config'}
    if request.path=='/api/admin/login' and request.method=='POST': return None
    if request.path not in allowed or (request.path=='/api/studio/reviews' and request.method!='GET'): return error('비회원 체험 이용에는 제공되지 않는 기능입니다.',403)

@app.post('/api/admin/login')
def admin_login():
    if review_request() or session.get('review_scope'): return error('Admin login unavailable in review mode.',403)
    x=body(); owner=session.get('student_id'); switching=bool(owner)
    if throttled('teacher'): return error('로그인 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
    password=x.get('password','')
    if not isinstance(password,str) or len(password)>256: return error('관리자 비밀번호가 올바르지 않습니다.',401)
    expected=hashlib.sha256(ADMIN.encode()).hexdigest() if ADMIN else PREVIEW_ADMIN_HASH
    if not hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(),expected): return error('관리자 비밀번호가 올바르지 않습니다.',401)
    # The server session, not a potentially stale client role, determines whether
    # this authenticated admin login switches accounts. Do not change the student
    # session before the password is verified and its remember token revoked.
    token=session.get('remember_token')
    if switching and token:
        try:
            with db(timeout=3) as c:
                c.execute('DELETE FROM student_remember_sessions WHERE digest=? AND student_id=?',(hashlib.sha256(token.encode()).hexdigest(),owner))
        except sqlite3.Error:
            app.logger.warning('Admin switch: student remember-token revocation unavailable.')
            return error('계정 전환을 확인하지 못했습니다. 다시 시도해 주세요.',503)
    session.clear()
    session['teacher']=True; session.permanent=True
    endpoint=x.get('push_endpoint')
    if switching and push_endpoint_valid(endpoint):
        try:
            with db(timeout=0.5) as c:
                c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',(owner,endpoint))
        except sqlite3.Error:
            app.logger.warning('Admin switch: optional push subscription cleanup failed.')
    return jsonify(ok=True,switched_student=switching)

# Daily SQLite snapshots triggered by GitHub Actions. No database data is sent to GitHub.
BACKUP_KEY=os.environ.get('BACKUP_KEY','').strip()
BACKUP_NAME=re.compile(r'blissful-(?:daily-\d{4}-\d{2}-\d{2}|weekly-\d{4}-W\d{2})\.sqlite3')

def backup_enabled():
    return len(BACKUP_KEY)>=32 and not STAGING and not REVIEW_MODE

def backup_directory():
    path=Path(DB).resolve().parent/'private-db-backups'
    static=Path(app.static_folder).resolve()
    if path.is_symlink() or path.resolve().is_relative_to(static):
        raise ValueError('Unsafe backup directory')
    path.mkdir(mode=0o700,exist_ok=True)
    return path

def backup_files(folder):
    return sorted((p for p in folder.iterdir() if BACKUP_NAME.fullmatch(p.name) and p.is_file() and not p.is_symlink()),key=lambda p:p.name,reverse=True)

def backup_integrity(c):
    if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
        raise sqlite3.DatabaseError('Backup integrity check failed')

def database_snapshot(path):
    if not Path(DB).is_file(): raise FileNotFoundError('Database missing')
    deadline=time.monotonic()+20
    def progress(status,remaining,total):
        if time.monotonic()>deadline: raise sqlite3.OperationalError('Backup timed out')
    with db(DB) as source, closing(sqlite3.connect(path,timeout=5)) as dest:
        size=source.execute('PRAGMA page_count').fetchone()[0]*source.execute('PRAGMA page_size').fetchone()[0]
        if shutil.disk_usage(Path(path).parent).free<max(32*1024*1024,2*size):
            raise OSError('Insufficient free disk space for backup')
        source.backup(dest,pages=256,sleep=.05,progress=progress)
        dest.execute('PRAGMA journal_mode=DELETE')
        dest.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
        backup_integrity(dest)
    with open(path,'rb') as f: os.fsync(f.fileno())

def publish_backup(folder,target,source=None):
    fd,name=tempfile.mkstemp(prefix='.backup-',suffix='.tmp',dir=folder); os.close(fd)
    path=Path(name)
    try:
        if source is None: database_snapshot(path)
        else:
            if shutil.disk_usage(folder).free<max(32*1024*1024,2*source.stat().st_size): raise OSError('Insufficient disk space')
            shutil.copyfile(source,path)
            with open(path,'rb') as f: os.fsync(f.fileno())
        os.replace(path,target)
        fd=os.open(folder,os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
    finally: path.unlink(missing_ok=True)

def verify_retained_backup(path):
    """Check retained files read-only, with a bounded verification budget."""
    if path.is_symlink() or not path.is_file(): raise ValueError('Invalid backup file')
    deadline=time.monotonic()+20
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
        c.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
        if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
            raise sqlite3.DatabaseError('Retained backup integrity check failed')
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='students'").fetchone():
            raise sqlite3.DatabaseError('Retained backup missing required schema')

def isolated_restore_drill(source):
    """Copy and exercise a retained backup, never writing into the live DB."""
    if not source.is_file() or source.is_symlink(): raise ValueError('Invalid backup file')
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='restore-check-',dir=backup_directory()) as temp:
        dest=Path(temp)/'restored.sqlite3'
        if shutil.disk_usage(temp).free<max(32*1024*1024,2*source.stat().st_size):
            raise OSError('Insufficient disk space')
        shutil.copyfile(source,dest)
        with closing(sqlite3.connect(dest,timeout=5)) as check:
            check.set_progress_handler(lambda: int(time.monotonic()-started>20),10000)
            backup_integrity(check)
            required=('students','bookings','pass_orders','studio_items','accounting_payments','bank_cash_receipts')
            tables={r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not set(required)<=tables: raise sqlite3.DatabaseError('Backup schema incomplete')
            counts={table:check.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in required+tuple(name for name in ('reader_library','reader_library_policy','manual_payment_receipts','accounting_entries','private_diary','learning_garden') if name in tables)}
            check.execute('BEGIN')
            check.execute('CREATE TABLE restore_drill_probe(value TEXT)')
            check.execute("INSERT INTO restore_drill_probe VALUES('ok')")
            if check.execute('SELECT value FROM restore_drill_probe').fetchone()!=('ok',):
                raise sqlite3.DatabaseError('Restore write check failed')
            check.rollback()
    return counts,round(time.monotonic()-started,2)

def record_restore_evidence(name,state):
    with db(DB,timeout=2) as c:
        c.execute("INSERT INTO backup_restore_evidence VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET state=excluded.state,checked_at=excluded.checked_at",
                  (name,state,time.time()))
        c.execute('DELETE FROM backup_restore_evidence WHERE checked_at<?',(time.time()-90*86400,))

def verify_weekly_restore(source):
    # Already under the daily backup lock. Repeat a failed check on the next
    # scheduled run, but never block a successful backup on the drill result.
    try:
        with db(DB,timeout=2) as c:
            prior=c.execute('SELECT state FROM backup_restore_evidence WHERE name=?',(source.name,)).fetchone()
        if prior and prior[0]=='passed': return
        try:
            isolated_restore_drill(source)
            state='passed'
        except (sqlite3.Error,OSError,ValueError):
            state='failed'
            app.logger.warning('Weekly isolated restore verification failed')
        record_restore_evidence(source.name,state)
    except (sqlite3.Error,OSError,ValueError):
        app.logger.warning('Unable to record weekly restore evidence')

def run_daily_backup(current):
    folder=backup_directory()
    with open(folder/'.backup.lock','a+b') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return {'state':'busy'}
        with db(DB) as c:
            prune_withdrawn(c)
        day=current.date(); year,week,_=day.isocalendar()
        daily=folder/f'blissful-daily-{day.isoformat()}.sqlite3'
        weekly=folder/f'blissful-weekly-{year}-W{week:02}.sqlite3'
        created=not daily.exists()
        if daily.is_symlink() or weekly.is_symlink(): raise ValueError('Invalid backup path')
        if created: publish_backup(folder,daily)
        else: verify_retained_backup(daily)
        if not weekly.exists(): publish_backup(folder,weekly,daily)
        else: verify_retained_backup(weekly)
        verify_weekly_restore(weekly)
        for kind,keep in [('daily',7),('weekly',4)]:
            files=[p for p in backup_files(folder) if p.name.startswith('blissful-'+kind+'-')]
            for p in files[keep:]: p.unlink()
        return {'state':'created' if created else 'already_saved','date':day.isoformat()}

@app.post('/api/admin/database/automatic')
def automatic_database_backup():
    if not backup_enabled(): return error('Not found.',404)
    if not hmac.compare_digest(request.headers.get('Authorization','').encode(),('Bearer '+BACKUP_KEY).encode()): return error('Not permitted.',403)
    if throttled('automatic-backup'): return error('Too many requests.',429)
    try:
        with db(DB) as c: prune_withdrawn(c)
        try:
            cache=SpeechCache(DB,SESSION_KEY or app.secret_key)
            with cache.lock(): cache.prune()
        except (OSError,SpeechCacheBusy): pass
        result=run_daily_backup(now())
        if result['state']!='busy': safe_calendar_sync(seconds=10)
        refresh_operational_alerts(now())
        return jsonify(result),503 if result['state']=='busy' else 200
    except (OSError,sqlite3.Error,ValueError):
        app.logger.exception('Automatic database backup failed')
        return error('Backup failed.',503)

@app.get('/api/admin/database/backups')
def admin_database_backups():
    if not auth() or not ADMIN or session.get('student_id'): return error('관리자 로그인이 필요합니다.',403)
    try:
        files=[{'name':p.name,'size':p.stat().st_size,'created':p.stat().st_mtime} for p in backup_files(backup_directory())]
        files.sort(key=lambda x:x['created'],reverse=True)
        return jsonify(enabled=backup_enabled(),files=files)
    except (OSError,ValueError): return error('백업 목록을 불러오지 못했습니다.',503)

@app.post('/api/admin/database/backup')
def admin_database_backup():
    if not auth() or not ADMIN or session.get('student_id'): return error('관리자 로그인이 필요합니다.',403)
    if throttled('database-backup'): return error('잠시 후 다시 시도해 주세요.',429)
    data=request.get_json(silent=True)
    if not isinstance(data,dict): return error('Invalid request.',400)
    password=data.get('password')
    if not isinstance(password,str) or len(password)>256 or not hmac.compare_digest(password.encode(),ADMIN.encode()): return error('관리자 비밀번호를 확인해 주세요.',401)
    name=data.get('name','')
    if not isinstance(name,str) or (name and not BACKUP_NAME.fullmatch(name)): return error('Invalid backup name.',400)
    path=None
    def cleanup():
        if path: Path(path).unlink(missing_ok=True)
    try:
        fd,path=tempfile.mkstemp(prefix='blissful-db-',suffix='.sqlite3'); os.close(fd)
        if name:
            saved=backup_directory()/name
            if not saved.is_file() or saved.is_symlink():
                cleanup(); return error('백업 파일을 찾을 수 없습니다.',404)
            shutil.copyfile(saved,path)
            with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True)) as check: backup_integrity(check)
        else:
            database_snapshot(path)
            name='blissful-backup-'+now().strftime('%Y%m%d-%H%M%S')+'.sqlite3'
        size=os.path.getsize(path)
    except (OSError,sqlite3.Error,ValueError):
        cleanup(); app.logger.exception('Database backup failed')
        return error('백업을 만들지 못했습니다. 다시 시도해 주세요.',503)
    def stream():
        try:
            with open(path,'rb') as f:
                while chunk:=f.read(256*1024): yield chunk
        finally: cleanup()
    response=Response(stream(),mimetype='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{name}"','Content-Length':str(size),'Cache-Control':'no-store, private, max-age=0','Pragma':'no-cache','X-Content-Type-Options':'nosniff'})
    response.call_on_close(cleanup)
    return response

@app.post('/api/admin/logout')
def admin_logout():
    # Session revocation must not depend on optional notification cleanup.
    was_teacher=auth()
    session.pop('teacher',None)
    x=request.get_json(silent=True)
    endpoint=x.get('push_endpoint') if isinstance(x,dict) else None
    if was_teacher and isinstance(endpoint,str) and 0<len(endpoint)<=4096:
        try:
            with db() as c:
                c.execute('PRAGMA busy_timeout=1000')
                c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',('__teacher_questions__',endpoint))
        except sqlite3.Error:
            app.logger.warning('Admin logout: optional push subscription cleanup failed.')
    return jsonify(ok=True)


def verify_link_code(c, x, phone, purpose, binding):
    ch=session.get('trial_challenge') or {}; code=str(x.get('code','')).strip()
    if not GUEST_TRIAL_ENABLED or review_request(): return '휴대폰 인증 서비스 준비 중입니다.'
    if ch.get('purpose')!=purpose or ch.get('binding')!=binding or ch.get('version')!=POLICY_VERSION or not re.fullmatch(r'[0-9]{6}',code): return '휴대폰 인증번호를 요청해 주세요.'
    row=c.execute('SELECT * FROM trial_sms_challenges WHERE id=? AND phone=?',(ch.get('id'),phone)).fetchone()
    if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5: return '인증번호가 만료되었거나 입력 횟수를 초과했습니다.'
    if not hmac.compare_digest(row['digest'],sms_digest(ch['id'],phone,code)):
        c.execute('UPDATE trial_sms_challenges SET tries=tries+1 WHERE id=?',(ch['id'],));c.commit()
        return '인증번호가 올바르지 않습니다.'
    return None

def claim_verified_phone(c, ident, phone, name, email):
    # Never merge two member accounts automatically; only a verified guest owner may be transferred.
    current=c.execute('SELECT phone,phone_verified FROM students WHERE id=?',(ident,)).fetchone()
    if current and current['phone_verified'] and current['phone']!=phone: raise ValueError('인증된 번호 변경은 관리자에게 문의해 주세요.')
    link=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
    if link and link['student_id']!=ident:
        old=link['student_id']
        if not old.startswith('trialguest_') or not c.execute('SELECT 1 FROM students WHERE id=?',(old,)).fetchone(): raise ValueError('이미 다른 회원 계정에 연결된 번호입니다. 관리자에게 문의해 주세요.')
        if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND status IN ('processing','review')",(old,)).fetchone(): raise ValueError('체험 결제가 처리 중입니다. 관리자에게 문의해 주세요.')
        c.execute('UPDATE pass_orders SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE manual_payment_receipts SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE accounting_entries SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE bookings SET student_id=?,name=?,email=?,phone=? WHERE student_id=?',(ident,name,email,phone,old))
        c.execute('UPDATE studio_items SET owner=? WHERE owner=?',(ident,old))
        c.execute('UPDATE pass_adjustments SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('DELETE FROM account_tokens WHERE student_id=?',(old,))
        c.execute('DELETE FROM referral_codes WHERE student_id=?',(old,))
        c.execute('DELETE FROM lesson_note_drafts WHERE owner=?',(old,))
        c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(old,))
        c.execute('DELETE FROM students WHERE id=?',(old,))
        c.execute('UPDATE trial_guest_phones SET student_id=? WHERE phone=?',(ident,phone))
    elif not link:
        c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(phone,ident))
    c.execute('UPDATE students SET phone=?,phone_verified=1 WHERE id=?',(phone,ident))
    c.execute('DELETE FROM trial_sms_challenges WHERE id=?',((session.get('trial_challenge') or {}).get('id'),))

def signup_phone_status(c):
    # The signed anonymous browser session binds the challenge independently of email.
    ch=session.get('trial_challenge') or {}
    if not GUEST_TRIAL_ENABLED or review_request() or session.get('review_scope'):
        return None
    if ch.get('purpose')!='signup' or not ch.get('id') or ch.get('binding')!=ch.get('id') or ch.get('version')!=POLICY_VERSION or ch.get('verified') is not True:
        return None
    row=c.execute('SELECT phone,expires,ready,tries FROM trial_sms_challenges WHERE id=?',(ch['id'],)).fetchone()
    if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5:
        return None
    return dict(phone=row['phone'],expires_in=max(0,math.floor(row['expires']-time.time())),version=POLICY_VERSION)

@app.post('/api/student/signup-phone-verify')
def signup_phone_verify():
    # Verify without consuming the challenge. Registration rechecks and consumes it
    # in the same transaction that creates the account and claims the verified phone.
    if review_request() or session.get('review_scope'):
        return error('회원가입 화면에서 이용해 주세요.',403)
    if throttled('signup_phone_verify'):
        return error('잠시 후 다시 시도해 주세요.',429)
    try:
        x=body(); phone=trial_phone(x.get('phone',''))
        if x.get('consent') is not True or x.get('policy_version')!=POLICY_VERSION:
            return error('최신 개인정보 처리방침과 이용약관에 동의해 주세요.',403)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            ch=session.get('trial_challenge') or {}
            problem=verify_link_code(c,x,phone,'signup',ch.get('id'))
            if problem:
                return error(problem,403)
            if registered_member_phone(c,phone):
                c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(ch['id'],))
                c.commit()
                session.pop('trial_challenge',None)
                return jsonify(error=SIGNUP_PHONE_TAKEN,field='phone'),409
            row=c.execute('SELECT expires FROM trial_sms_challenges WHERE id=?',
                          ((session.get('trial_challenge') or {}).get('id'),)).fetchone()
            session['trial_challenge']={**ch,'verified':True}
            return jsonify(verified=True,expires_in=max(0,math.floor(row['expires']-time.time())))
    except (ValueError,TypeError):
        return error('한국 휴대폰 번호(010)를 확인해 주세요.')

@app.post('/api/student/phone-verify')
def member_phone_verify():
    if throttled('member_phone_verify'): return error('잠시 후 다시 시도해 주세요.',429)
    try:
        x=body();phone=trial_phone(x.get('phone',''))
        if x.get('consent') is not True: return jsonify(error='약관에 동의해 주세요.',field='consent'),403
        if x.get('policy_version')!=POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
        with db() as c:
            c.execute('BEGIN IMMEDIATE'); account=student(c)
            if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',403)
            problem=verify_link_code(c,x,phone,'member',account['id'])
            if problem: return error(problem,403)
            claim_verified_phone(c,account['id'],phone,account['name'],account['email']); c.commit()
        session.pop('trial_challenge',None)
        with db() as c: return jsonify(student=dict(student(c)))
    except (ValueError,sqlite3.IntegrityError) as e: return error(str(e) if isinstance(e,ValueError) else '번호 연결을 완료하지 못했습니다. 관리자에게 문의해 주세요.',409)

@app.post('/api/student/public-id')
def set_public_id():
    if review_request(): return error('Not available in review mode.',403)
    if throttled('public-id'): return error('잠시 후 다시 시도해 주세요.',429)
    try:
        username=validate_username(body().get('username'))
        with db() as c:
            c.execute('BEGIN IMMEDIATE'); account=student(c)
            if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',403)
            if account['username']: return error('이미 공개 아이디가 설정되어 있습니다.',409)
            if c.execute('SELECT 1 FROM teacher_identity WHERE username=? COLLATE NOCASE',(username,)).fetchone(): return error('이미 사용 중인 아이디입니다.',409)
            c.execute('UPDATE students SET username=? WHERE id=?',(username,account['id'])); c.commit()
            return jsonify(student=dict(student(c)))
    except ValueError as e: return error(str(e))
    except sqlite3.IntegrityError: return error('이미 사용 중인 아이디입니다.',409)

def choose_student_middle_initial(c,first,last,value,owner=None,previous=None):
    """Called inside BEGIN IMMEDIATE; names are not account identifiers."""
    base=english_display_name(first,last).casefold()
    occupied=set()
    duplicate=False
    for row in c.execute('SELECT english_first_name,english_last_name,english_middle_initial FROM students WHERE id<>? AND english_first_name IS NOT NULL AND english_last_name IS NOT NULL',(owner or '',)):
        other=english_display_name(row['english_first_name'],row['english_last_name'])
        label=english_display_name(row['english_first_name'],row['english_last_name'],row['english_middle_initial'])
        if other and other.casefold()==base: duplicate=True
        if label: occupied.add(label.casefold())
    # Keep a previously assigned initial when saving the same base name.
    if not duplicate and base not in occupied and not previous: return None
    if not value:
        raise ValueError('같은 댓글 표시 이름이 있습니다. 한글 이름의 영문 이니셜을 입력해 주세요. 예: HJ')
    middle=validate_middle_initial(value)
    if english_display_name(first,last,middle).casefold() in occupied:
        raise ValueError('같은 이니셜까지 사용 중입니다. 한글 성을 포함한 이니셜을 입력해 보시거나 고객센터에 문의해 주세요.')
    return middle

@app.post('/api/student/english-name')
def set_student_english_name():
    if review_request() or REVIEW_MODE: return error('심사용 화면에서는 이용할 수 없습니다.',403)
    if throttled('english-name'): return error('잠시 후 다시 시도해 주세요.',429)
    with db() as c:
        c.execute('BEGIN IMMEDIATE'); account=student(c)
        if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',403)
        x=body()
        try: last=validate_english_name(x.get('english_last_name'))
        except ValueError: return error('영문 성(Last name)을 올바르게 입력해 주세요.')
        try: first=validate_english_name(x.get('english_first_name'))
        except ValueError: return error('영문 이름(First name)을 올바르게 입력해 주세요.')
        same=english_display_name(first,last).casefold()==(english_display_name(account['english_first_name'],account['english_last_name']) or '').casefold()
        previous=account['english_middle_initial'] if same else None
        try: middle=choose_student_middle_initial(c,first,last,x.get('english_middle_initial') or previous,account['id'],previous)
        except ValueError as e: return jsonify(error=str(e),field='english_middle_initial'),409
        c.execute('UPDATE students SET english_last_name=?,english_first_name=?,english_middle_initial=? WHERE id=?',(last,first,middle,account['id']))
        c.commit()
        return jsonify(student=dict(student(c)))

@app.post('/api/student/signup-username-check')
def signup_username_check():
    if review_request(): return error('심사용 화면에서는 이용할 수 없습니다.',403)
    if throttled('signup-username'): return error('잠시 후 다시 확인해 주세요.',429)
    with db() as c:
        if not signup_grant(c): return error('먼저 이메일 인증을 완료해 주세요.',403)
        try: username=validate_username(body().get('username'))
        except ValueError as e: return error(str(e))
        taken=bool(c.execute('SELECT 1 FROM students WHERE username=? COLLATE NOCASE',(username,)).fetchone() or c.execute('SELECT 1 FROM teacher_identity WHERE username=? COLLATE NOCASE',(username,)).fetchone())
        return jsonify(available=not taken)

@app.post('/api/student/register')
def register():
    if throttled('registration'): return error('가입 요청이 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
    def invalid(field,message,status=400):
        # Record only the rejected field, never signup values or credentials.
        app.logger.info('Signup validation rejected field=%s',field)
        return jsonify(error=message,field=field),status
    x=body(); name=str(x.get('name','')).strip(); email=str(x.get('email','')).strip().lower(); phone=str(x.get('phone','')).strip(); password=x.get('password')
    if email.endswith(('@guest.blissful.invalid','@invite.blissful.invalid')) or len(email)>200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):
        return invalid('email','올바른 이메일 주소를 입력해 주세요.')
    if x.get('consent')!='on':
        return invalid('consent','개인정보 처리방침과 이용약관을 확인하고 동의해 주세요.')
    if x.get('policy_version')!=POLICY_VERSION:
        return invalid('policy_version','약관 정보가 최신 버전과 일치하지 않습니다. 최신 약관을 확인하고 다시 동의해 주세요.',409)
    if not name or len(name)>100:
        return invalid('name','이름을 1자 이상 100자 이하로 입력해 주세요.')
    if len(phone)>40:
        return invalid('phone','휴대폰 번호를 확인해 주세요.')
    problem=new_password_error(password,email=email,username=x.get('english_first_name',''))
    if problem: return invalid('password',problem)
    birthday=x.get('birth_date')
    if birthday is None or birthday=='': return invalid('birth_date','생년월일은 필수 입력 항목입니다.')
    try:
        if not isinstance(birthday,str): raise ValueError('Invalid birth date.')
        born=date.fromisoformat(birthday)
        if born.isoformat()!=birthday or born.year<1900 or born>now().date(): raise ValueError('Invalid birth date.')
    except (ValueError,TypeError): return invalid('birth_date','올바른 생년월일을 입력해 주세요.')
    try:
        phone=trial_phone(phone)
    except (ValueError,TypeError): return invalid('phone','한국 휴대폰 번호(010)를 확인해 주세요.')
    try: english_last=validate_english_name(x.get('english_last_name'))
    except ValueError: return invalid('english_last_name','영문 성(Last name)을 올바르게 입력해 주세요.')
    try: english_first=validate_english_name(x.get('english_first_name'))
    except ValueError: return invalid('english_first_name','영문 이름(First name)을 올바르게 입력해 주세요.')
    ident=secrets.token_hex(16)
    hashed=password_hash(password)
    previous_session=dict(session)
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone():
                c.rollback();return invalid('email','이미 회원가입 하셨습니다. 로그인해주세요.',409)
            grant=signup_grant(c)
            if not grant or grant['email']!=email:
                c.rollback();return invalid('email_verification','이메일 인증이 만료되었거나 일치하지 않습니다. 다시 인증해 주세요.',403)
            if registered_member_phone(c,phone):
                return invalid('phone',SIGNUP_PHONE_TAKEN,409)
            try: middle=choose_student_middle_initial(c,english_first,english_last,x.get('english_middle_initial'))
            except ValueError as e: return invalid('english_middle_initial',str(e),409)
            if SIGNUP_PHONE_VERIFICATION_REQUIRED:
                verified_phone=signup_phone_status(c)
                if not verified_phone or verified_phone['phone']!=phone:
                    return invalid('code','휴대폰 인증을 완료해 주세요.',403)
            invite=c.execute("SELECT i.student_id FROM student_invitations i JOIN students s ON s.id=i.student_id WHERE i.email=? AND i.activated_at IS NULL AND s.verified=0 AND s.email LIKE '%@invite.blissful.invalid'",(email,)).fetchone() if not review_request() else None
            if invite:
                ident=invite['student_id']
                c.execute("UPDATE students SET name=?,email=?,phone=?,password_hash=?,created=?,verified=1,policy_version=?,consented_at=?,english_last_name=?,english_first_name=?,english_middle_initial=?,birth_date=? WHERE id=?",(name,email,phone,hashed,now().timestamp(),POLICY_VERSION,time.time(),english_last,english_first,middle,birthday,ident))
                c.execute('UPDATE student_invitations SET activated_at=? WHERE student_id=?',(time.time(),ident))
                c.execute('UPDATE bookings SET name=?,email=?,phone=? WHERE student_id=?',(name,email,phone,ident))
                c.execute("INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)",('signup:'+ident,'signup',ident,'',time.time()))
            else:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at,english_last_name,english_first_name,english_middle_initial,birth_date) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,name,email,phone,hashed,now().timestamp(),1,POLICY_VERSION,time.time(),english_last,english_first,middle,birthday))
            c.execute("UPDATE students SET speech_voice='device:google' WHERE id=?",(ident,))
            # Transactional payment/issuance and upcoming lesson reminders are on by default for new members.
            # Do not overwrite existing members' saved notification choices.
            c.execute("UPDATE students SET booking_reminder_email=1,payment_notice_email=1,email_notifications=1 WHERE id=?",(ident,))
            c.execute('UPDATE students SET '+','.join(k+'=CASE WHEN '+k+'_email=1 OR '+k+'_push=1 OR '+k+'_web=1 THEN 1 ELSE 0 END' for k in NOTIFICATION_KINDS)+' WHERE id=?',(ident,))
            if SIGNUP_PHONE_VERIFICATION_REQUIRED:
                claim_verified_phone(c,ident,phone,name,email)
            else:
                c.execute('UPDATE students SET phone_verified=0 WHERE id=?',(ident,))
            c.execute('DELETE FROM signup_tokens WHERE email=?',(email,))
            set_student(ident)
            account=student(c)
            if not account:
                c.rollback()
                session.clear();session.update(previous_session)
                return error('회원가입을 확인하지 못했습니다. 입력 내용을 유지한 채 다시 시도해 주세요.',503)
            c.commit()
    except ValueError as e:
        session.clear();session.update(previous_session)
        return error(str(e),409)
    except sqlite3.IntegrityError:
        session.clear();session.update(previous_session)
        return error('회원가입을 완료하지 못했습니다. 이미 가입한 계정인지 확인하거나 고객센터로 문의해 주세요.',409)
    except sqlite3.Error:
        session.clear();session.update(previous_session)
        app.logger.warning('Registration transaction failed.')
        return error('회원가입을 확인하지 못했습니다. 다시 시도해 주세요.',503)
    return jsonify(student=dict(account))

@app.post('/api/student/login')
def student_login():
    if throttled('student'): return error('Too many attempts. Try again in five minutes.',429)
    x=body();email=str(x.get('email','')).strip().lower();password=x.get('password')
    with db() as c:
        r=c.execute('SELECT * FROM students WHERE email=?',(email,)).fetchone()
        if not r or r['id'].startswith('trialguest_') or r['email'].endswith('@invite.blissful.invalid'): return error('없는 아이디입니다. 회원가입 해주세요.',401)
        if not password_matches(password,r['password_hash']): return error('비밀번호가 올바르지 않습니다.',401)
        if not r['verified']: return error('Please select Create account first and verify your email before signing in.',403)
        remember=x.get('remember_login') is True and not review_request() and not session.get('review_scope') and not STAGING and not REVIEW_MODE and r['id']!=REVIEW_ID
        token=deadline=None
        previous_session=dict(session)
        try:
            # Only remembered logins need a write transaction. Do not hold a
            # database write lock during password verification.
            c.execute('BEGIN IMMEDIATE' if remember else 'BEGIN')
            current=c.execute('SELECT password_hash,verified,session_version FROM students WHERE id=? AND email=?',(r['id'],email)).fetchone()
            if not current or not current['verified'] or current['password_hash']!=r['password_hash'] or current['session_version']!=r['session_version']:
                c.rollback()
                return error('계정 정보가 변경되었습니다. 다시 로그인해 주세요.',409)
            if remember:
                token=secrets.token_urlsafe(32); deadline=int(time.time())+REMEMBER_SECONDS
                c.execute('DELETE FROM student_remember_sessions WHERE expires<=? OR (student_id=? AND version<>?)',(time.time(),r['id'],r['session_version']))
                c.execute('INSERT INTO student_remember_sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),r['id'],r['session_version'],deadline))
            set_student(r['id'],r['session_version'],permanent=remember,remember_token=token,remember_until=deadline)
            account=student(c)
            if not account:
                c.rollback()
                session.clear();session.update(previous_session)
                return error('로그인 상태를 확인하지 못했습니다. 다시 로그인해 주세요.',503)
            c.commit()
        except sqlite3.Error:
            c.rollback()
            session.clear();session.update(previous_session)
            app.logger.warning('Student login session transaction failed.')
            return error('로그인을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        return jsonify(student=dict(account))

@app.post('/api/student/logout')
def student_logout():
    payload=request.get_json(silent=True)
    endpoint=payload.get('push_endpoint') if isinstance(payload,dict) else None
    owner=session.get('student_id') if bool(session.get('review_scope')) == bool(review_request()) else None
    token=session.get('remember_token')
    # Remember-token revocation is mandatory; optional push cleanup is not.
    if token:
        try:
            with db(timeout=3) as c:
                c.execute('DELETE FROM student_remember_sessions WHERE digest=?',(hashlib.sha256(token.encode()).hexdigest(),))
        except sqlite3.Error:
            app.logger.warning('Student logout: remember-token revocation unavailable.')
            return error('로그아웃을 확인하지 못했습니다. 다시 시도해 주세요.',503)
    session.clear()
    if owner and push_endpoint_valid(endpoint):
        try:
            with db(timeout=0.5) as c:
                c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',(owner,endpoint))
        except sqlite3.Error:
            app.logger.warning('Student logout: optional push subscription cleanup failed.')
    return jsonify(ok=True)

@app.get('/api/student/me')
def student_me():
    try:
        return jsonify(studio_session_snapshot())
    except (sqlite3.Error, OSError):
        app.logger.warning('Student session lookup temporarily unavailable.')
        return error('로그인 상태를 일시적으로 확인할 수 없습니다. 다시 시도해 주세요.',503)

def studio_session_snapshot():
    # Guests do not require a database lookup; teacher preferences are private.
    if not session.get('student_id'):
        if auth():
            with db(timeout=3) as c:
                row=c.execute('SELECT speech_voice FROM teacher_identity WHERE id=1').fetchone()
                return {'student':None,'teacher':True,'teacher_speech_voice':row['speech_voice'] if row else 'device:google'}
        return {'student':None,'teacher':False}
    with db(timeout=3) as c:
        r=student(c)
        return {'student':dict(r) if r else None,'teacher':auth() and not r}

def add_studio_bootstrap(page, *, initial_member_route=False):
    # The HTML is no-store. Serialize with the existing script-safe JSON
    # helper; never include credentials, raw cookies or remember tokens.
    try:
        payload={'config':config().get_json(),'me':studio_session_snapshot()}
    except (sqlite3.Error, OSError):
        app.logger.warning('Studio session bootstrap unavailable; client will retry.')
        return page
    if initial_member_route and payload['me']['student']:
        # Render the verified member's requested section before optional scripts run.
        # The normal API ownership checks still protect all private data.
        route=request.args.get('page')
        member_views={'booking':'student','my-lessons':'myLessons','passes':'passes'}
        if not payload['me']['student'].get('guest_trial'):
            member_views['profile']='profile'
        if route in member_views:
            page=select_initial_studio_view(page,member_views[route])
    return page.replace('</head>','<script type="application/json" id="studioBootstrap">'+seo_json(payload)+'</script></head>',1)

@app.post('/api/student/notification-preferences')
def notification_preferences():
    x=body()
    scope=x.get('scope','all')
    if scope not in ('all','profile','slot'): return error('알림 설정을 확인해 주세요.')
    keys=tuple(k for k in NOTIFICATION_CHANNEL_KEYS if scope=='all' or (k.startswith('slot_notice_') if scope=='slot' else not k.startswith('slot_notice_')))
    if any(type(x.get(key)) is not bool for key in keys if not key.endswith('_web') or key in x): return error('알림 설정을 확인해 주세요. 페이지를 새로고침한 후 다시 시도해 주세요.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        a=student(c)
        if not a or a['guest_trial'] or review_request(): return error('회원 로그인 후 이용해 주세요.',403)
        prefs={key:x[key] if key in keys and key in x else bool(a[key]) for key in NOTIFICATION_CHANNEL_KEYS}
        prefs['review_gift_select_notice_web']=True
        for kind in NOTIFICATION_KINDS:
            prefs[kind]=any(prefs[kind+'_'+ch] for ch in ('email','push','web'))
        for channel in ('email','push'):
            prefs[channel+'_notifications']=any(prefs[k+'_'+channel] for k in NOTIFICATION_KINDS)
        watch=(None,None,None,None)
        if scope=='profile':
            watch=tuple(a[k] for k in ('watch_date','watch_start','watch_duration','watch_token'))
        elif prefs['slot_notice']:
            try:
                date_value=x.get('watch_date',''); start=x.get('watch_start',''); duration=int(x.get('watch_duration',0))
                if (date_value,start,str(duration))==(a['watch_date'],a['watch_start'],a['watch_duration']) and a['watch_token']:
                    watch=(date_value,start,str(duration),a['watch_token'])
                else:
                    d=parse_date(date_value); t=mins(start); lo,hi=hours(d)
                    if duration not in (25,50,100) or t<lo or t+duration>hi or (t-lo)%30 or is_blocked(d,t,t+duration) or datetime.fromisoformat(str(d)+'T'+start).replace(tzinfo=KST)<now()+timedelta(hours=5): raise ValueError('예약 가능한 날짜, 시작 시간 및 수업 시간을 선택해 주세요.')
                    watch=(str(d),start,str(duration),secrets.token_hex(16))
            except (TypeError,ValueError): return error('빈자리 알림은 앞으로 90일 이내, 5시간 이상 남은 운영 시간의 날짜·시간·수업 길이를 선택해 주세요.')
        c.execute('UPDATE students SET '+','.join(key+'=?' for key in prefs)+',watch_date=?,watch_start=?,watch_duration=?,watch_token=? WHERE id=?',(*[int(v) for v in prefs.values()],*watch,a['id']))
        if not prefs['push_notifications']: c.execute('DELETE FROM push_subscriptions WHERE student_id=?',(a['id'],))
        c.commit()
        return jsonify(preferences=dict(prefs,**dict(zip(('watch_date','watch_start','watch_duration','watch_token'),watch))))

@app.post('/api/student/profile')
def update_profile():
    x=body(); name=str(x.get('name','')).strip(); email=str(x.get('email','')).strip().lower(); phone=str(x.get('phone','')).strip()
    if not name or len(name)>100 or len(email)>200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(phone)>40: return error('Check your contact details.')
    try:
        with db() as c:
            account=student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN IMMEDIATE')
            if not student(c): return error('Please sign in.',401)
            r=c.execute('SELECT * FROM students WHERE id=?',(account['id'],)).fetchone()
            if r['phone_verified']:
                try: phone=trial_phone(phone)
                except ValueError as e: return error(str(e))
                if phone!=r['phone']: return error('인증된 번호 변경은 관리자에게 문의해 주세요.',403)
            if email!=r['email']:
                if throttled('profile-email'): c.rollback();return error('Too many attempts. Try again in five minutes.',429)
                if not password_matches(x.get('password'),r['password_hash']): c.rollback();return error('Enter your current password to change your email.',403)
            changed=email!=r['email'] and MAIL_READY
            c.execute('UPDATE students SET name=?,email=?,phone=?,verified=CASE WHEN ? THEN 0 ELSE verified END,session_version=session_version+? WHERE id=?',(name,email,phone,int(changed),int(changed),r['id']))
            if changed: c.execute('DELETE FROM account_tokens WHERE student_id=?',(r['id'],))
            c.commit()
            if changed:
                session.clear();sent=send_token(r['id'],email,'verify');return jsonify(verificationRequired=True,delivery=sent)
            return jsonify(student=dict(student(c)))
    except sqlite3.IntegrityError: return error('That email is unavailable.',409)

WITHDRAW_REASONS={'schedule','price','goals','lesson','personal','other','prefer_not'}
WITHDRAW_RETENTION_SECONDS=365*86400

def prune_withdrawn(c):
    c.execute('DELETE FROM withdrawn_students WHERE withdrawn_at<?',(time.time()-WITHDRAW_RETENTION_SECONDS,))
    c.execute("UPDATE withdrawn_students SET name='Former student', detail='' WHERE name!='Former student' OR detail!=''")

@app.get('/api/admin/withdrawn-students')
def admin_withdrawn_students():
    if not auth() or session.get('student_id') or review_request(): return error('Teacher access required.',403)
    try: page=max(1,min(100000,int(request.args.get('page','1'))))
    except (ValueError,TypeError): return error('Invalid page.')
    with db() as c:
        prune_withdrawn(c)
        total=c.execute('SELECT COUNT(*) FROM withdrawn_students').fetchone()[0]
        page=min(page,max(1,(total+19)//20))
        rows=[dict(r) for r in c.execute('SELECT name,withdrawn_at,reason,detail FROM withdrawn_students ORDER BY withdrawn_at DESC,id DESC LIMIT 20 OFFSET ?',(20*(page-1),))]
    response=jsonify(items=rows,total=total,page=page,pages=max(1,(total+19)//20))
    response.headers['Cache-Control']='no-store, private'
    return response

@app.post('/api/student/withdraw')
def student_withdraw():
    if throttled('account-withdraw'): return error('Too many attempts. Try again in five minutes.',429)
    x=body()
    if x.get('confirm') is not True: return error('Confirm that you wish to permanently close your account.')
    reason=x.get('withdraw_reason') or 'prefer_not'; detail=x.get('withdraw_detail','')
    if not isinstance(reason,str) or reason not in WITHDRAW_REASONS or not isinstance(detail,str) or len(detail)>500:
        return error('탈퇴 사유를 확인해 주세요. (최대 500자)')
    detail=detail.strip() if reason!='prefer_not' else ''
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('Please sign in.',401)
        ident=account['id']
        r=c.execute('SELECT password_hash FROM students WHERE id=?',(ident,)).fetchone()
        if not password_matches(x.get('password'),r['password_hash']): return error('Incorrect current password.',403)
        expire(c)
        # Only discard unpaid demo credits in the isolated staging database.
        # These updates roll back if any real payment/booking guard below fails.
        if STAGING and DEMO:
            c.execute("UPDATE bookings SET status='cancelled' WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')='' AND (date || 'T' || end)>? AND (pass_order IS NULL OR pass_order IN (SELECT id FROM pass_orders WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')=''))",(ident,now().strftime('%Y-%m-%dT%H:%M'),ident))
            c.execute("UPDATE pass_orders SET remaining=0 WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')=''",(ident,))
        if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND status IN ('pending','bank_pending','card_pending','processing','review','refund_pending')",(ident,)).fetchone():
            return error('A payment is pending or under review. Contact the studio before closing your account.',409)
        if c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('pending','processing','review')",(ident,)).fetchone():
            return error('A reservation is awaiting payment review. Contact the studio first.',409)
        if c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND (date || 'T' || end)>?",(ident,now().strftime('%Y-%m-%dT%H:%M'))).fetchone():
            return error('You have upcoming or ongoing lessons. Please contact the studio to settle your reservations first.',409)
        if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND remaining>0 AND status IN ('paid','demo') AND (expires_at IS NULL OR expires_at>=?)",(ident,time.time())).fetchone():
            return error('You have unused passes. Please contact the studio to settle them before closing your account.',409)
        if c.execute("SELECT 1 FROM bank_cash_receipts b JOIN pass_orders p ON p.id=b.order_id WHERE p.student_id=? AND b.status IN ('queued','submitting','uncertain')",(ident,)).fetchone():
            return error('현금영수증 발급을 확인한 후 탈퇴할 수 있습니다. 고객센터로 문의해 주세요.',409)
        # Log only the disclosed minimal exit feedback, after all withdrawal guards succeed.
        # The entry and account deletion are committed atomically.
        prune_withdrawn(c)
        c.execute('INSERT INTO withdrawn_students(id,name,withdrawn_at,reason,detail) VALUES(?,?,?,?,?)',(secrets.token_hex(16),'Former student',time.time(),reason,''))
        # Keep minimal pseudonymous transaction records for accounting/reconciliation.
        # Delete account credentials, contact details and personal workspace content.
        c.execute("UPDATE bookings SET name='Former student',email='',phone='',focus='',reason='' WHERE student_id=?",(ident,))
        c.execute("UPDATE manual_payment_receipts SET buyer='Former student' WHERE student_id=?",(ident,))
        c.execute('DELETE FROM account_tokens WHERE student_id=?',(ident,))
        c.execute('DELETE FROM student_remember_sessions WHERE student_id=?',(ident,))
        c.execute('DELETE FROM signup_tokens WHERE email=?',(account['email'],))
        c.execute('DELETE FROM board_comments WHERE student_id=?',(ident,))
        c.execute('DELETE FROM board_scrap_events WHERE student_id=?',(ident,))
        c.execute('DELETE FROM studio_items WHERE owner=?',(ident,))
        c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
        c.execute('DELETE FROM speech_daily WHERE owner=?',(ident,))
        c.execute('DELETE FROM learning_garden WHERE owner=?',(ident,))
        c.execute('DELETE FROM learning_garden_cycles WHERE owner=?',(ident,))
        for item in studio_read(c,'referral'):
            if item.get('referrer')==ident: c.execute('DELETE FROM studio_items WHERE id=?',(item['id'],))
        c.execute("UPDATE pass_adjustments SET reason='Account closed' WHERE student_id=?",(ident,))
        c.execute('DELETE FROM referral_codes WHERE student_id=?',(ident,))
        c.execute('DELETE FROM push_subscriptions WHERE student_id=?',(ident,))
        c.execute('DELETE FROM lesson_note_drafts WHERE owner=?',(ident,))
        c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(ident,))
        c.execute('DELETE FROM students WHERE id=?',(ident,))
        c.commit()
    try: SpeechCache(DB,SESSION_KEY or app.secret_key).delete_owner(ident)
    except OSError: app.logger.warning('Speech cache deletion unavailable.')
    session.clear()
    return jsonify(ok=True,loggedOut=True)

@app.post('/api/student/avatar')
def update_avatar():
    photo=body().get('avatar')
    with db() as c:
        account=student(c)
        if not account: return error('Please sign in.',401)
        if photo is not None:
            try:
                prefix='data:image/jpeg;base64,'
                if not isinstance(photo,str) or not photo.startswith(prefix) or len(photo)>150000: raise ValueError()
                raw=base64.b64decode(photo[len(prefix):],validate=True)
                with Image.open(BytesIO(raw)) as im:
                    if im.format!='JPEG' or im.size!=(256,256): raise ValueError()
                    out=BytesIO(); im.convert('RGB').save(out,format='JPEG',quality=85)
                photo=prefix+base64.b64encode(out.getvalue()).decode('ascii')
            except Exception: return error('Invalid profile photo.')
        c.execute('UPDATE students SET avatar=? WHERE id=?',(photo,account['id']))
        return jsonify(student=dict(student(c)))

@app.get('/api/student/history')
def student_history():
    with db() as c:
        r=student(c)
        if not r: return error('Please sign in.',401)
        expire(c)
        return jsonify(records=[dict(x) for x in c.execute("SELECT id,date,start,end,duration,amount,focus,status,pass_order,lesson_mode,lesson_location,CASE WHEN status IN ('paid','demo') THEN meeting_url ELSE '' END AS meeting_url FROM bookings WHERE student_id=? ORDER BY date DESC,start DESC",(r['id'],))],events=booking_events(c,r['id']))

def booking_events(c,owner):
    return [dict(r) for r in c.execute('SELECT * FROM booking_events WHERE student_id=? ORDER BY created DESC,id DESC',(owner,))]

@app.get('/api/admin/booking-history')
def admin_booking_history():
    if not auth(): return error('Admin login required.',403)
    with db() as c: return jsonify(events=booking_events(c,request.args.get('student_id','')))

@app.post('/api/admin/no-show')
def mark_no_show():
    if not auth(): return error('Admin login required.',403)
    ident=body().get('id')
    if not isinstance(ident,str): return error('Invalid booking.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
        if not r or not r['student_id'] or r['status'] not in ('paid','demo') or datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=KST)>now(): return error('Only ended confirmed lessons can be marked No show.',409)
        c.execute("UPDATE bookings SET status='no_show' WHERE id=?",(ident,)); c.commit()
    return jsonify(ok=True)

# Restrict outbound push endpoints to supported browser push services, never arbitrary URLs.
def push_endpoint_valid(endpoint):
    if not isinstance(endpoint,str) or len(endpoint)>2048: return False
    try:
        u=urlsplit(endpoint); host=u.hostname or ''
        return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and not u.fragment and bool(u.path) and (host in ('fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com','wns.windows.com') or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com'))
    except ValueError: return False

def b64_size(value,n):
    try: return isinstance(value,str) and len(value)<150 and bool(re.fullmatch(r'[A-Za-z0-9_-]+={0,2}',value)) and len(base64.urlsafe_b64decode(value+'='*(-len(value)%4)))==n
    except Exception: return False

@app.post('/api/student/push-subscription')
def push_subscription():
    x=body(); endpoint=x.get('endpoint'); keys=x.get('keys')
    if not push_ready(): return error('휴대폰 알림 발송이 아직 설정되지 않았습니다.',503)
    if not push_endpoint_valid(endpoint) or not isinstance(keys,dict) or not b64_size(keys.get('p256dh'),65) or not b64_size(keys.get('auth'),16): return error('지원되는 브라우저의 휴대폰 알림 연결 정보가 필요합니다.')
    with db() as c:
        a=student(c)
        if not a or a['guest_trial'] or review_request(): return error('회원 로그인 후 이용해 주세요.',403)
        if throttled('push-subscription'): return error('잠시 후 다시 시도해 주세요.',429)
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=? AND endpoint<>?',(a['id'],endpoint)).fetchone()[0]>=10: return error('연결할 수 있는 기기 수를 초과했습니다.',409)
        c.execute('INSERT OR REPLACE INTO push_subscriptions VALUES(?,?,?,?,?)',(endpoint,a['id'],keys['p256dh'],keys['auth'],time.time()))
        c.commit()
    return jsonify(ok=True)

def board_public_id(ident):
    return 'member-'+hashlib.sha256(('blissful-board-public:'+ident).encode()).hexdigest()[:12] if ident else 'teacher'

def teacher_identity(c):
    r=c.execute('SELECT username,avatar FROM teacher_identity WHERE id=1').fetchone()
    return dict(r) if r else {'username':'Blissful','avatar':None}

@app.route('/api/admin/note-template',methods=['GET','POST'])
def admin_note_template():
    if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
    with db() as c:
        if request.method=='POST':
            value=body().get('text')
            if not isinstance(value,str) or len(value)>4000: return error('Template is too long.')
            c.execute("UPDATE teacher_identity SET note_template=? WHERE id=1",(value,))
        row=c.execute("SELECT note_template FROM teacher_identity WHERE id=1").fetchone()
        response=jsonify(text=row['note_template'] if row else '');response.headers['Cache-Control']='private, no-store';return response

@app.route('/api/admin/teacher-profile',methods=['GET','POST'])
def teacher_profile_identity():
    if not auth() or session.get('student_id'): return error('Teacher access required.',403)
    with db() as c:
        if request.method=='GET': return jsonify(teacher_identity(c))
        if throttled('teacher-identity'): return error('잠시 후 다시 시도해 주세요.',429)
        x=request.get_json(silent=True)
        if not isinstance(x,dict): return error('Invalid request.')
        c.execute('BEGIN IMMEDIATE')
        old=teacher_identity(c); username=old['username']; photo=old['avatar']
        if 'username' in x:
            try:
                username='Blissful' if isinstance(x['username'],str) and x['username'].strip().casefold()=='blissful' else validate_username(x['username'])
            except ValueError as e: return error(str(e))
            if c.execute('SELECT 1 FROM students WHERE username=? COLLATE NOCASE',(username,)).fetchone(): return error('이미 사용 중인 아이디입니다.',409)
        if 'avatar' in x:
            photo=x['avatar']
            if photo is not None:
                try:
                    prefix='data:image/jpeg;base64,'
                    if not isinstance(photo,str) or not photo.startswith(prefix) or len(photo)>150000: raise ValueError()
                    raw=base64.b64decode(photo[len(prefix):],validate=True)
                    with Image.open(BytesIO(raw)) as im:
                        if im.format!='JPEG' or im.size!=(256,256): raise ValueError()
                        dest=BytesIO(); im.convert('RGB').save(dest,format='JPEG',quality=85)
                    photo=prefix+base64.b64encode(dest.getvalue()).decode('ascii')
                except Exception: return error('Invalid profile photo.')
        c.execute('UPDATE teacher_identity SET username=?,avatar=? WHERE id=1',(username,photo)); c.commit()
        return jsonify(teacher_identity(c))

@app.get('/api/board')
def board_list():
    with db() as c:
        account=student(c)
        member=bool(auth() or (account and not account['guest_trial']))
        saved={r['post_id'] for r in studio_read(c,'scrap',account['id'])} if account else set()
        posts=[dict(r) for r in c.execute('SELECT * FROM board_posts ORDER BY pinned DESC,created DESC,id DESC')]
        posts=[p for p in posts if auth() or p['visibility']=='public' or (member and p['visibility']=='members')]
        studio_video_table(c)
        video_ids={r['post_id'][6:] for r in c.execute("SELECT post_id FROM studio_post_videos WHERE post_id LIKE 'board:%'")}
        for p in posts:
            p['studio_video']=p['id'] in video_ids
            p['mine']=bool(account and not account['guest_trial'] and p.get('author_id')==account['id'])
            p['studio_authored']=not bool(p.get('author_id'));p.pop('author_id',None)
            p['attachment']=json.loads(p['attachment']) if p['attachment'] else None
            p['scrapped']=p['id'] in saved
            p.update(post_thanks_fields(c,p['id'],account))
            p['comments']=comment_rows(c,p['id'],account) if member else []
            if not member: p['comments']=[]
        return jsonify(posts=posts)

def board_post_access(c, ident, administrator=False):
    row=c.execute('SELECT visibility FROM board_posts WHERE id=?',(ident,)).fetchone()
    return bool(row and (administrator or row['visibility'] in ('public','members')))

def daily_comment_access(c, post, administrator=False):
    r=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(post,)).fetchone()
    return bool(r and (administrator or json.loads(r['payload']).get('published') is True))

def post_thanks_fields(c,post_key,account=None):
    count=c.execute('SELECT COUNT(*) FROM post_thanks WHERE post_key=?',(post_key,)).fetchone()[0]
    thanked=bool(account and c.execute('SELECT 1 FROM post_thanks WHERE post_key=? AND student_id=?',(post_key,account['id'])).fetchone())
    return dict(thanks_count=count,thanked=thanked)

@app.post('/api/daily-beatitudes/thanks',defaults={'daily':True})
@app.post('/api/board/thanks')
def post_thanks(daily=False):
    try: x=body(); post=studio_text(x,'post_id',100)
    except ValueError as e: return error(str(e))
    selected=x.get('thanked')
    if type(selected) is not bool: return error('Invalid reaction.')
    if throttled('post-thanks'): return error('잠시 후 다시 시도해 주세요.',429)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if auth() or not account or account['guest_trial'] or review_request() or session.get('review_scope'): return error('회원 로그인이 필요합니다.',403)
        if not (daily_comment_access(c,post) if daily else board_post_access(c,post)): return error('Post not found.',404)
        key='daily:'+post if daily else post
        if selected:
            if not any(r.get('post_id')==key for r in studio_read(c,'scrap',account['id'])): return error('먼저 게시글을 스크랩해 주세요.',403)
            c.execute('INSERT OR IGNORE INTO post_thanks(post_key,student_id) VALUES(?,?)',(key,account['id']))
        else:
            c.execute('DELETE FROM post_thanks WHERE post_key=? AND student_id=?',(key,account['id']))
        result=post_thanks_fields(c,key,account)
        c.commit()
        return jsonify(**result)

def comment_rows(c,post_key,account):
    owner=account['id'] if account else ''
    teacher=teacher_identity(c)
    rows=[]
    for r in c.execute("""SELECT bc.*,s.avatar,s.username,s.english_first_name,s.english_last_name,s.english_middle_initial,(SELECT count(*) FROM board_comment_likes l WHERE l.comment_id=bc.id) AS like_count,EXISTS(SELECT 1 FROM board_comment_likes l WHERE l.comment_id=bc.id AND l.student_id=?) AS liked FROM board_comments bc LEFT JOIN students s ON bc.student_id=s.id WHERE bc.post_id=? ORDER BY bc.created,bc.id""",(owner,post_key)):
        is_teacher=r['student_id'] is None and r['name']=='teacher'
        ident=teacher['username'] if is_teacher else english_display_name(r['english_first_name'],r['english_last_name'],r['english_middle_initial']) or r['username'] or board_public_id(r['student_id'])
        rows.append(dict(id=r['id'],name=ident,public_id=ident,content=r['content'],parent_id=r['parent_id'],created=r['created'],avatar=teacher['avatar'] if is_teacher else r['avatar'],teacher=is_teacher,mine=bool(owner and r['student_id']==owner),like_count=r['like_count'],liked=bool(r['liked'])))
    return rows

def daily_comments(c, post, account):
    if not auth() and (not account or account['guest_trial']): return []
    return comment_rows(c,'daily:'+post,account)

@app.post('/api/daily-beatitudes/comment/like',defaults={'daily':True})
@app.post('/api/board/comment/like')
def comment_like(daily=False):
    try: x=body()
    except ValueError as e: return error(str(e))
    ident=x.get('id'); liked=x.get('liked')
    if not isinstance(ident,str) or type(liked) is not bool: return error('Invalid like.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        a=student(c)
        if not a or a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
        r=c.execute('SELECT post_id FROM board_comments WHERE id=?',(ident,)).fetchone()
        if not r or r['post_id'].startswith('daily:')!=daily: return error('Comment not found.',404)
        if daily:
            if not daily_comment_access(c,r['post_id'][6:]): return error('Comment not found.',404)
        elif not board_post_access(c,r['post_id']): return error('Comment not found.',404)
        if liked: c.execute('INSERT OR IGNORE INTO board_comment_likes VALUES(?,?)',(ident,a['id']))
        else: c.execute('DELETE FROM board_comment_likes WHERE comment_id=? AND student_id=?',(ident,a['id']))
        count=c.execute('SELECT count(*) FROM board_comment_likes WHERE comment_id=?',(ident,)).fetchone()[0]
        c.commit()
    return jsonify(liked=liked,like_count=count)

@app.post('/api/daily-beatitudes/comment/add',defaults={'daily':True})
@app.post('/api/board/comment/add')
def comment_add(daily=False):
    try: x=body()
    except ValueError as e: return error(str(e))
    post=x.get('post_id'); content=x.get('content')
    if not isinstance(post,str) or not isinstance(content,str) or not content.strip() or len(content.strip())>1000: return error('Enter a comment of up to 1,000 characters.')
    with db() as c:
        account=student(c)
        if not auth() and (not account or account['guest_trial']): return error('Member sign-in required.',403)
        if throttled('board-comment'): return error('Too many comments. Try again in five minutes.',429)
        c.execute('BEGIN IMMEDIATE')
        if not student(c) and not auth(): return error('Please sign in.',401)
        if daily:
            if not daily_comment_access(c,post,auth()): return error('Post not found.',404)
        elif not board_post_access(c,post,auth()): return error('Post not found.',404)
        post_key='daily:'+post if daily else post
        parent_id=x.get('parent_id') or None
        parent=None
        if parent_id:
            if not isinstance(parent_id,str): return error('Invalid reply.')
            parent=c.execute('SELECT id,student_id,parent_id FROM board_comments WHERE id=? AND post_id=?',(parent_id,post_key)).fetchone()
            if not parent: return error('Comment not found.',404)
            if parent['parent_id']: return error('대댓글에는 답글을 달 수 없습니다.',400)
        comment_id=secrets.token_hex(16)
        owner=account['id'] if account else None
        c.execute('INSERT INTO board_comments(id,post_id,student_id,name,content,created,parent_id) VALUES(?,?,?,?,?,?,?)',(comment_id,post_key,owner,account['public_id'] if account else 'teacher',content.strip(),now().timestamp(),parent_id))
        if parent and parent['student_id'] and parent['student_id']!=owner:
            recipient=parent['student_id']
            if c.execute('SELECT 1 FROM students WHERE id=?',(recipient,)).fetchone():
                c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',('content:comment_reply_notice:'+comment_id+':'+recipient,'comment_reply_notice',recipient,comment_id,time.time()))
        c.commit()
    return jsonify(ok=True)

@app.post('/api/daily-beatitudes/comment/delete',defaults={'daily':True})
@app.post('/api/board/comment/delete')
def comment_delete(daily=False):
    try: x=body()
    except ValueError as e: return error(str(e))
    ident=x.get('id')
    if not isinstance(ident,str): return error('Invalid comment.')
    with db() as c:
        account=student(c)
        if not auth() and (not account or account['guest_trial']): return error('Member sign-in required.',403)
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT student_id,post_id FROM board_comments WHERE id=?',(ident,)).fetchone()
        if not r or r['post_id'].startswith('daily:')!=daily: return error('Comment not found.',404)
        if daily and not daily_comment_access(c,r['post_id'][6:],auth()): return error('Comment not found.',404)
        if not daily and not board_post_access(c,r['post_id'],auth()): return error('Comment not found.',404)
        if not auth() and (not account or r['student_id']!=account['id']): return error('You can only delete your own comments.',403)
        c.execute('DELETE FROM board_comments WHERE id=?',(ident,));c.commit()
    return jsonify(ok=True)

@app.post('/api/admin/board/save')
def board_save():
    if not auth(): return error('Teacher access required.',403)
    request.max_content_length=34*1024*1024
    try: x=body(); video=regular_video_input(x)
    except ValueError as e: return error(str(e))
    title=x.get('title'); content=x.get('content'); category=x.get('category'); ident=x.get('id',''); pinned=x.get('pinned',False)
    if not isinstance(title,str) or not isinstance(content,str) or not isinstance(ident,str) or not isinstance(pinned,bool) or category not in ('Notice','Lesson materials','English tips','General'):
        return error('Invalid post.')
    title=title.strip(); content=content.strip()
    if not title or len(title)>120 or not content or len(content)>3000: return error('Enter a title (up to 120 characters) and post (up to 3,000 characters).')
    visibility=x.get('visibility','public'); shareable=x.get('shareable',True)
    if visibility not in ('public','members','private') or type(shareable) is not bool: return error('Invalid visibility or sharing setting.')
    if visibility=='private': shareable=False
    try: rich=clean_rich(x.get('rich')); attachment=studio_attachment(x)
    except (ValueError,TypeError) as e: return error(str(e))
    t=now().timestamp()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if ident:
            old=c.execute('SELECT visibility FROM board_posts WHERE id=?',(ident,)).fetchone()
            r=c.execute('UPDATE board_posts SET title=?,content=?,category=?,pinned=?,updated=?,visibility=?,shareable=?,rich=?,attachment=COALESCE(?,attachment) WHERE id=?',(title,content,category,int(pinned),t,visibility,int(shareable),rich,json.dumps(attachment) if attachment else None,ident))
            if not r.rowcount: return error('Post not found.',404)
            if old and old['visibility']=='private' and visibility!='private': queue_content_notification(c,'student_board_notice',ident)
        else:
            ident=secrets.token_hex(16)
            c.execute('INSERT INTO board_posts(id,title,content,category,pinned,created,updated,visibility,shareable,rich,attachment) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,title,content,category,int(pinned),t,t,visibility,int(shareable),rich,json.dumps(attachment) if attachment else None))
            if visibility!='private': queue_content_notification(c,'student_board_notice',ident)
        if video is not None: regular_store_video(c,'board',ident,video)
        c.commit()
    return jsonify(ok=True,id=ident)

@app.post('/api/admin/board/delete')
def board_delete():
    if not auth(): return error('Teacher access required.',403)
    try: x=body()
    except ValueError as e: return error(str(e))
    ident=x.get('id')
    if not isinstance(ident,str) or not ident: return error('Invalid post.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('DELETE FROM board_posts WHERE id=?',(ident,))
        if not r.rowcount: return error('Post not found.',404)
        c.execute('DELETE FROM board_comments WHERE post_id=?',(ident,));studio_video_table(c);c.execute('DELETE FROM studio_post_videos WHERE post_id=?',('board:'+ident,));c.commit()
    return jsonify(ok=True)

# Optional, consent-gated analytics. The Google tag runs only inside a blank,
# same-site statistics frame, not on the account/learning/payment DOM.
GA_CLIENT_JS = '(function(){\'use strict\';\nif(location.protocol!==\'https:\'||location.pathname.startsWith(\'/review\')||window.parent!==window)return;\n// Analytics only receives allowlisted fields, never form values or raw URLs.\nconst GA_ID=\'G-YWMWYKKNP3\';\nconst GA_VIEWS={account:[\'/\',\'Home\'],about:[\'/public/about\',\'About Blissful Studio\'],board:[\'/public/student-board\',\'Student Board\'],dailyBeatitudes:[\'/public/beatitudes\',\'The Beatitudes\'],reviews:[\'/public/reviews\',\'Reviews\'],loginPage:[\'/?page=login\',\'Sign in\'],signupPage:[\'/?page=signup\',\'Create account\'],guestTrialPage:[\'/?page=trial\',\'Trial lesson\'],student:[\'/?page=booking\',\'Book a lesson\'],myLessons:[\'/?page=learning\',\'Learning\'],profile:[\'/?page=profile\',\'Account\'],passes:[\'/?page=passes\',\'Lesson passes\'],cart:[\'/?page=cart\',\'Cart\'],checkout:[\'/?page=order\',\'Checkout\']};\nconst GA_TOPICS={business_english:[\'business english\',\'business\',\'비즈니스 영어\',\'비지니스 영어\',\'비즈니스\',\'비지니스\',\'직장인 영어\',\'비즈니스 회화\'],opic:[\'opic\',\'o pic\',\'오픽\'],toeic_speaking:[\'toeic speaking\',\'toeic\',\'토익스피킹\',\'토익 스피킹\',\'토스\',\'토쓰\',\'toss\'],conversation:[\'english conversation\',\'conversation\',\'일상 회화\',\'영어회화\',\'일상 영어\',\'일상 영어회화\'],movie_english:[\'movie english\',\'movie\',\'film\',\'영화 영어\',\'영화\'],reading:[\'reading\',\'book recommendations\',\'책\',\'영어 원서\',\'원서 읽기\'],vocabulary:[\'vocabulary\',\'vocab\',\'단어\',\'어휘\'],pronunciation:[\'pronunciation\',\'shadowing\',\'쉐도잉\',\'발음\'],grammar:[\'grammar\',\'문법\'],listening:[\'listening\',\'듣기\'],speaking:[\'speaking\',\'말하기\']};\nconst GA_EXTENSIONS=[\'pdf\',\'png\',\'jpg\',\'jpeg\',\'txt\',\'docx\',\'xlsx\',\'pptx\',\'mp3\',\'wav\',\'m4a\',\'webm\',\'ogg\'];\nconst GA_AREAS=[\'beatitudes\',\'student_board\',\'lesson_material\',\'lesson_note\',\'other\'];\nconst GA_CHANNELS=[\'google\',\'naver\',\'daangn\',\'instagram\',\'facebook\',\'youtube\',\'kakao\',\'tiktok\',\'bing\',\'threads\',\'x\'];\nconst GA_MEDIA=[\'organic\',\'social\',\'referral\',\'cpc\',\'qr\',\'email\'];\nconst GA_REF_HOSTS={google:\'www.google.com\',naver:\'www.naver.com\',daangn:\'www.daangn.com\',instagram:\'www.instagram.com\',facebook:\'www.facebook.com\',youtube:\'www.youtube.com\',kakao:\'www.kakao.com\',tiktok:\'www.tiktok.com\',bing:\'www.bing.com\',threads:\'www.threads.com\',x:\'x.com\'};\nconst GA_PRICES={\'25:4\':100000,\'25:8\':192000,\'50:4\':190000,\'50:8\':370000,\'100:4\':360000,\'100:8\':700000,\'50:1\':24000};\nfunction gaTopic(value,exact=false){const text=String(value||\'\').normalize(\'NFKC\').toLowerCase().replace(/[_-]+/g,\' \').replace(/\\s+/g,\' \').trim();for(const [key,aliases] of Object.entries(GA_TOPICS))if(aliases.some(a=>exact?text===a:text.includes(a)))return key;return \'other\';}\nfunction gaNumber(v,min,max){return Number.isInteger(v)&&v>=min&&v<=max;}\nfunction gaClean(name,p={}){if(!p||typeof p!==\'object\')return null;switch(name){\n case \'page_view\':case \'trial_interest\':case \'generate_lead\':case \'sign_up\':case \'scroll\':return {};\n case \'view_search_results\':return [\'beatitudes\',\'student_board\'].includes(p.search_area)&&([...Object.keys(GA_TOPICS),\'other\'].includes(p.search_term))?{search_area:p.search_area,search_term:p.search_term}:null;\n case \'file_download\':return GA_EXTENSIONS.includes(p.file_extension)&&[...Object.keys(GA_TOPICS),\'other\'].includes(p.material_topic)&&GA_AREAS.includes(p.material_area)?{file_extension:p.file_extension,file_name:p.material_topic+\'.\'+p.file_extension,material_topic:p.material_topic,material_area:p.material_area}:null;\n case \'lesson_booked\':case \'trial_booked\':return [25,30,50,60,90,100,120].includes(p.duration)&&gaNumber(p.lesson_count,1,13)&&[\'online\',\'in_person\'].includes(p.lesson_mode)&&[\'online\',\'yeongdeungpo\',\'bangbae\',\'mixed\'].includes(p.lesson_location)?{duration:p.duration,lesson_count:p.lesson_count,lesson_mode:p.lesson_mode,lesson_location:p.lesson_location}:null;\n case \'purchase\':{const sku=p.duration+\':\'+p.quantity;return GA_PRICES[sku]===p.value&&/^[a-f0-9]{64}$/.test(p.transaction_id||\'\')?{transaction_id:p.transaction_id,currency:\'KRW\',value:p.value,items:[{item_id:\'pass_\'+sku.replace(\':\',\'_\'),item_name:p.quantity===1?\'50 min trial lesson\':p.duration+\' min lesson pass / \'+p.quantity+\' sessions\',price:p.value,quantity:1}]}:null;}\n case \'outbound_click\':return GA_CHANNELS.includes(p.provider)?{provider:p.provider}:null;\n case \'studio_engagement\':return gaNumber(p.engagement_time_msec,1000,1800000)?{engagement_time_msec:p.engagement_time_msec}:null;\n default:return null;\n}}\nfunction gaChannel(host){host=String(host||\'\').toLowerCase();const names={google:[\'google.com\',\'google.co.kr\'],naver:[\'naver.com\'],daangn:[\'daangn.com\',\'karrotmarket.com\',\'karrot.com\'],instagram:[\'instagram.com\'],facebook:[\'facebook.com\',\'fb.com\'],youtube:[\'youtube.com\',\'youtu.be\'],kakao:[\'kakao.com\',\'daum.net\'],tiktok:[\'tiktok.com\'],bing:[\'bing.com\'],threads:[\'threads.com\',\'threads.net\'],x:[\'x.com\',\'twitter.com\']};for(const [k,domains] of Object.entries(names))if(domains.some(d=>host===d||host.endsWith(\'.\'+d)))return k;return \'\';}\n\nconst storageKey=\'blissful.analytics.consent.v1\';let consent=\'\';try{consent=localStorage.getItem(storageKey)||\'\';}catch(_){}\nlet current=\'\',excluded=true,signed=false,frame=null,ready=false,queue=[],panel=null,settings=null,lastView=\'\',searchTimers={},lastSearch={},viewStarted=0,scrolled=false;\nlet source=\'\',medium=\'\',ref=\'\';try{const r=new URL(document.referrer);if(r.origin!==location.origin){const c=gaChannel(r.hostname);if(c)ref=\'https://\'+GA_REF_HOSTS[c]+\'/\';}}catch(_){}try{const q=new URLSearchParams(location.search);const s=(q.get(\'utm_source\')||\'\').toLowerCase(),m=(q.get(\'utm_medium\')||\'\').toLowerCase();if(GA_CHANNELS.includes(s))source=s;if(GA_MEDIA.includes(m))medium=m;}catch(_){}\nfunction stop(){if(frame)frame.remove();frame=null;ready=false;queue=[];lastView=\'\';viewStarted=0;for(const id of Object.values(searchTimers))clearTimeout(id);searchTimers={};}\nfunction allowed(){return consent===\'yes\'&&!excluded&&!!GA_VIEWS[current];}\nfunction ensureFrame(){if(frame||!allowed()||!document.body)return;frame=document.createElement(\'iframe\');frame.src=\'/analytics-frame\';frame.title=\'Optional website statistics\';frame.setAttribute(\'aria-hidden\',\'true\');frame.tabIndex=-1;frame.referrerPolicy=\'no-referrer\';frame.style.cssText=\'position:absolute;width:1px;height:1px;left:-10000px;top:0;border:0;pointer-events:none;\';document.body.append(frame);}\nwindow.addEventListener(\'message\',e=>{if(e.origin!==location.origin||!frame||e.source!==frame.contentWindow||e.data?.type!==\'blissful-ga-ready\'||!allowed())return;ready=true;const pending=queue;queue=[];for(const message of pending)frame.contentWindow.postMessage(message,location.origin);});\nfunction send(name,params={},view=current){if(!allowed()||!GA_VIEWS[view])return false;const safe=gaClean(name,params);if(!safe)return false;if(name===\'purchase\'){safe.duration=params.duration;safe.quantity=params.quantity;}const m={type:\'blissful-ga-event\',name,params:safe,view,source,medium,ref};ensureFrame();if(!frame)return false;if(ready)frame.contentWindow.postMessage(m,location.origin);else if(queue.length<50)queue.push(m);return true;}\nfunction page(){if(allowed()&&lastView!==current){lastView=current;viewStarted=Date.now();scrolled=false;send(\'page_view\');}}\nfunction engagement(){if(allowed()&&viewStarted){const ms=Math.min(1800000,Date.now()-viewStarted);if(ms>=1000)send(\'studio_engagement\',{engagement_time_msec:ms});viewStarted=0;}}\nfunction setConsent(v){consent=v;try{localStorage.setItem(storageKey,v)}catch(_){}if(v!==\'yes\'){stop();for(const c of document.cookie.split(\';\')){const n=c.split(\'=\')[0].trim();if(/^_ga(?:_[A-Za-z0-9]+)?$/.test(n))document.cookie=n+\'=; Max-Age=0; Path=/; Secure; SameSite=Lax\';}}else page();if(panel)panel.hidden=true;if(settings)settings.textContent=\'방문 통계 설정 · \'+(v===\'yes\'?\'허용\':\'사용 안 함\');}\nfunction mount(){if(!document.body||settings)return;const host=document.querySelector(\'footer\')||document.body;settings=document.createElement(\'button\');settings.type=\'button\';settings.textContent=\'방문 통계 설정\'+(consent?\' · \'+(consent===\'yes\'?\'허용\':\'사용 안 함\'):\'\');settings.style.cssText=\'background:transparent;border:0;color:inherit;font:inherit;text-decoration:underline;cursor:pointer;padding:6px;\';host.append(settings);panel=document.createElement(\'div\');panel.hidden=true;panel.setAttribute(\'role\',\'region\');panel.setAttribute(\'aria-label\',\'선택 방문 통계\');panel.style.cssText=\'position:fixed;bottom:72px;left:50%;transform:translateX(-50%);z-index:9000;width:min(520px,calc(100% - 24px));padding:14px;background:#fff;color:#352b48;border:1px solid #e8dff2;border-radius:12px;box-shadow:0 4px 24px #352b4820;font:14px/1.55 Georgia,"Gowun Dodum",sans-serif;text-align:left;\';const text=document.createElement(\'p\');text.textContent=\'선택 방문 통계: Google Analytics로 방문 경로, 페이지 이용, 학습자료 유형 및 예약·구매 통계를 측정합니다. 허용하지 않아도 수업과 예약을 이용할 수 있어요.\';const link=document.createElement(\'a\');link.href=\'/policy/privacy\';link.textContent=\'개인정보 처리방침\';link.style.cssText=\'display:block;color:#795ca7;margin:5px 0;\';panel.append(text,link);for(const [v,label] of [[\'yes\',\'통계 허용\'],[\'no\',\'사용 안 함\']]){const b=document.createElement(\'button\');b.type=\'button\';b.textContent=label;b.style.cssText=\'padding:8px 12px;margin:4px 6px 0 0;border:1px solid #e8dff2;border-radius:8px;background:\'+(v===\'yes\'?\'#795ca7\':\'#fff\')+\';color:\'+(v===\'yes\'?\'#fff\':\'#352b48\')+\';font:inherit;cursor:pointer;\';b.onclick=()=>setConsent(v);panel.append(b);}settings.onclick=()=>{if(!excluded)panel.hidden=!panel.hidden;};document.body.append(panel);}\nfunction view(id,options={}){const nextExcluded=!!options.excluded||!Object.prototype.hasOwnProperty.call(GA_VIEWS,id);if(current!==id)engagement();current=id;excluded=nextExcluded;signed=!!options.signed;if(excluded){stop();if(settings)settings.hidden=true;if(panel)panel.hidden=true;return;}mount();if(settings)settings.hidden=false;if(panel&&!consent&&!signed&&[\'account\',\'about\',\'board\',\'dailyBeatitudes\',\'reviews\',\'guestTrialPage\'].includes(id))panel.hidden=false;page();}\nfunction download(name,area){const ext=String(name||\'\').split(\'.\').pop().toLowerCase();send(\'file_download\',{file_extension:ext,material_topic:gaTopic(name),material_area:GA_AREAS.includes(area)?area:\'other\'});}\nasync function purchase(record){if(!allowed()||!record||record.status!==\'paid\'||!/^bundle_[0-9a-f]{32}$/.test(record.id||\'\'))return;const value=Number(record.amount),duration=Number(record.duration),quantity=Number(record.quantity);if(GA_PRICES[duration+\':\'+quantity]!==value)return;try{const digest=await crypto.subtle.digest(\'SHA-256\',new TextEncoder().encode(\'blissful-ga4-purchase-v1:\'+record.id));const id=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,\'0\')).join(\'\');const key=\'blissful.ga4.purchase.\'+id;try{if(sessionStorage.getItem(key))return;}catch(_){}if(send(\'purchase\',{transaction_id:id,value,duration,quantity}))try{sessionStorage.setItem(key,\'1\')}catch(_){} }catch(_){} }\ndocument.addEventListener(\'input\',e=>{const id=e.target?.id;if(![\'dailySearch\',\'boardSearch\'].includes(id)||signed||!allowed())return;clearTimeout(searchTimers[id]);const value=e.target.value.trim();if(!value){lastSearch[id]=\'\';return;}const area=id===\'dailySearch\'?\'beatitudes\':\'student_board\';const expected=id===\'dailySearch\'?\'dailyBeatitudes\':\'board\';const topic=gaTopic(value,true);searchTimers[id]=setTimeout(()=>{if(current!==expected||signed||!allowed()||lastSearch[id]===value)return;lastSearch[id]=value;send(\'view_search_results\',{search_area:area,search_term:topic});},900);});\ndocument.addEventListener(\'click\',e=>{if(!allowed()||signed)return;const a=e.target.closest?.(\'a[href]\');if(!a)return;try{const u=new URL(a.href);if(u.origin!==location.origin){const provider=gaChannel(u.hostname);if(provider)send(\'outbound_click\',{provider});}}catch(_){}},true);\nwindow.addEventListener(\'scroll\',()=>{if(!allowed()||signed||scrolled)return;const h=document.documentElement.scrollHeight;if(h>innerHeight+100&&scrollY+innerHeight>=h*.9){scrolled=true;send(\'scroll\');}},{passive:true});\ndocument.addEventListener(\'visibilitychange\',()=>{if(document.hidden)engagement();else if(allowed())viewStarted=Date.now();});\nwindow.blissfulAnalytics={view,send,download,purchase};\nconst script=document.currentScript;if(script?.dataset.landing===\'1\')document.addEventListener(\'DOMContentLoaded\',()=>view(\'account\'),{once:true});\n})();\n'
GA_FRAME_JS = "(function(){'use strict';\n// Analytics only receives allowlisted fields, never form values or raw URLs.\nconst GA_ID='G-YWMWYKKNP3';\nconst GA_VIEWS={account:['/','Home'],about:['/public/about','About Blissful Studio'],board:['/public/student-board','Student Board'],dailyBeatitudes:['/public/beatitudes','The Beatitudes'],reviews:['/public/reviews','Reviews'],loginPage:['/?page=login','Sign in'],signupPage:['/?page=signup','Create account'],guestTrialPage:['/?page=trial','Trial lesson'],student:['/?page=booking','Book a lesson'],myLessons:['/?page=learning','Learning'],profile:['/?page=profile','Account'],passes:['/?page=passes','Lesson passes'],cart:['/?page=cart','Cart'],checkout:['/?page=order','Checkout']};\nconst GA_TOPICS={business_english:['business english','business','비즈니스 영어','비지니스 영어','비즈니스','비지니스','직장인 영어','비즈니스 회화'],opic:['opic','o pic','오픽'],toeic_speaking:['toeic speaking','toeic','토익스피킹','토익 스피킹','토스','토쓰','toss'],conversation:['english conversation','conversation','일상 회화','영어회화','일상 영어','일상 영어회화'],movie_english:['movie english','movie','film','영화 영어','영화'],reading:['reading','book recommendations','책','영어 원서','원서 읽기'],vocabulary:['vocabulary','vocab','단어','어휘'],pronunciation:['pronunciation','shadowing','쉐도잉','발음'],grammar:['grammar','문법'],listening:['listening','듣기'],speaking:['speaking','말하기']};\nconst GA_EXTENSIONS=['pdf','png','jpg','jpeg','txt','docx','xlsx','pptx','mp3','wav','m4a','webm','ogg'];\nconst GA_AREAS=['beatitudes','student_board','lesson_material','lesson_note','other'];\nconst GA_CHANNELS=['google','naver','daangn','instagram','facebook','youtube','kakao','tiktok','bing','threads','x'];\nconst GA_MEDIA=['organic','social','referral','cpc','qr','email'];\nconst GA_REF_HOSTS={google:'www.google.com',naver:'www.naver.com',daangn:'www.daangn.com',instagram:'www.instagram.com',facebook:'www.facebook.com',youtube:'www.youtube.com',kakao:'www.kakao.com',tiktok:'www.tiktok.com',bing:'www.bing.com',threads:'www.threads.com',x:'x.com'};\nconst GA_PRICES={'25:4':100000,'25:8':192000,'50:4':190000,'50:8':370000,'100:4':360000,'100:8':700000,'50:1':24000};\nfunction gaTopic(value,exact=false){const text=String(value||'').normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\\s+/g,' ').trim();for(const [key,aliases] of Object.entries(GA_TOPICS))if(aliases.some(a=>exact?text===a:text.includes(a)))return key;return 'other';}\nfunction gaNumber(v,min,max){return Number.isInteger(v)&&v>=min&&v<=max;}\nfunction gaClean(name,p={}){if(!p||typeof p!=='object')return null;switch(name){\n case 'page_view':case 'trial_interest':case 'generate_lead':case 'sign_up':case 'scroll':return {};\n case 'view_search_results':return ['beatitudes','student_board'].includes(p.search_area)&&([...Object.keys(GA_TOPICS),'other'].includes(p.search_term))?{search_area:p.search_area,search_term:p.search_term}:null;\n case 'file_download':return GA_EXTENSIONS.includes(p.file_extension)&&[...Object.keys(GA_TOPICS),'other'].includes(p.material_topic)&&GA_AREAS.includes(p.material_area)?{file_extension:p.file_extension,file_name:p.material_topic+'.'+p.file_extension,material_topic:p.material_topic,material_area:p.material_area}:null;\n case 'lesson_booked':case 'trial_booked':return [25,30,50,60,90,100,120].includes(p.duration)&&gaNumber(p.lesson_count,1,13)&&['online','in_person'].includes(p.lesson_mode)&&['online','yeongdeungpo','bangbae','mixed'].includes(p.lesson_location)?{duration:p.duration,lesson_count:p.lesson_count,lesson_mode:p.lesson_mode,lesson_location:p.lesson_location}:null;\n case 'purchase':{const sku=p.duration+':'+p.quantity;return GA_PRICES[sku]===p.value&&/^[a-f0-9]{64}$/.test(p.transaction_id||'')?{transaction_id:p.transaction_id,currency:'KRW',value:p.value,items:[{item_id:'pass_'+sku.replace(':','_'),item_name:p.quantity===1?'50 min trial lesson':p.duration+' min lesson pass / '+p.quantity+' sessions',price:p.value,quantity:1}]}:null;}\n case 'outbound_click':return GA_CHANNELS.includes(p.provider)?{provider:p.provider}:null;\n case 'studio_engagement':return gaNumber(p.engagement_time_msec,1000,1800000)?{engagement_time_msec:p.engagement_time_msec}:null;\n default:return null;\n}}\nfunction gaChannel(host){host=String(host||'').toLowerCase();const names={google:['google.com','google.co.kr'],naver:['naver.com'],daangn:['daangn.com','karrotmarket.com','karrot.com'],instagram:['instagram.com'],facebook:['facebook.com','fb.com'],youtube:['youtube.com','youtu.be'],kakao:['kakao.com','daum.net'],tiktok:['tiktok.com'],bing:['bing.com'],threads:['threads.com','threads.net'],x:['x.com','twitter.com']};for(const [k,domains] of Object.entries(names))if(domains.some(d=>host===d||host.endsWith('.'+d)))return k;return '';}\n\nif(window.parent===window)return;\nlet started=false, first=true;\nfunction init(locationValue,title,referrer){if(started)return;started=true;window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments);};gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});gtag('js',new Date());gtag('config',GA_ID,{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false,page_location:locationValue,page_title:title,page_referrer:referrer,cookie_domain:location.hostname});const script=document.createElement('script');script.async=true;script.src='https://www.googletagmanager.com/gtag/js?id='+GA_ID;script.referrerPolicy='no-referrer';document.head.append(script);}\nwindow.addEventListener('message',e=>{if(e.origin!==location.origin||e.source!==window.parent||e.data?.type!=='blissful-ga-event')return;const m=e.data;if(!Object.prototype.hasOwnProperty.call(GA_VIEWS,m.view))return;let params=gaClean(m.name,m.params);if(!params)return;const [path,title]=GA_VIEWS[m.view];const u=new URL(path,location.origin);if(first){if(GA_CHANNELS.includes(m.source))u.searchParams.set('utm_source',m.source);if(GA_MEDIA.includes(m.medium))u.searchParams.set('utm_medium',m.medium);}const referrer=first&&Object.values(GA_REF_HOSTS).some(h=>m.ref==='https://'+h+'/')?m.ref:'';init(u.href,title,referrer);first=false;gtag('event',m.name,{...params,page_location:u.href,page_title:title,page_referrer:referrer,send_to:GA_ID});});\nwindow.parent.postMessage({type:'blissful-ga-ready'},location.origin);\n})();\n"

@app.get('/analytics-client.js')
def analytics_client():
    return Response('' if CORE_LAUNCH else GA_CLIENT_JS,mimetype='application/javascript')

@app.get('/analytics-frame')
def analytics_frame():
    if CORE_LAUNCH or not seo_enabled(): abort(404)
    return Response('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer"><title>Blissful Studio statistics</title><script>'+GA_FRAME_JS+'</script></head><body></body></html>',mimetype='text/html')

@app.after_request
def headers(resp):
    if PUBLIC or STAGING: resp.headers['Strict-Transport-Security']='max-age=31536000'
    resp.headers['X-Content-Type-Options']='nosniff';resp.headers['Referrer-Policy']='no-referrer';resp.headers['Cache-Control']='no-store';resp.headers['X-Frame-Options']='SAMEORIGIN' if request.endpoint in ('analytics_frame','teacher_student_preview') else 'DENY'
    resp.headers['Permissions-Policy']='camera=(), geolocation=(), microphone=(self)'
    # Only known public branding assets are cacheable; API, HTML and private files remain no-store.
    if not STAGING and request.method in ('GET','HEAD') and resp.status_code in (200,304) and request.endpoint=='static' and request.view_args and request.view_args.get('filename') in ('top-banner.webp','teacher-karen.webp','blissful-icon-192.png','blissful-icon-512.png','blissful-home-v3-180.png','blissful-home-v3-192.png','blissful-home-v3-512.png','blissful-home-v3-512-maskable.png'):
        resp.headers['Cache-Control']='public, max-age=86400'
    if not STAGING and request.endpoint in ('studio_shortcut_icon','studio_apple_touch_icon','studio_favicon','studio_footer_wordmark') and request.method in ('GET','HEAD') and resp.status_code in (200,304):
        resp.headers['Cache-Control']='public, max-age=86400'
    if request.endpoint in ('analytics_frame',): resp.headers['Content-Security-Policy']="frame-ancestors 'self'"
    # Googlebot-Image may crawl only these fixed public favicon assets; never private staging.
    public_favicon = (not STAGING or REVIEW_MODE) and request.method in ('GET','HEAD') and resp.status_code in (200,304) and request.path in ('/favicon.ico','/blissful-bookmark-icon.png','/blissful-studio-icon-192.png','/blissful-studio-icon-512.png','/blissful-studio-icon-180.png','/apple-touch-icon.png','/apple-touch-icon-precomposed.png')
    if not public_favicon and request.endpoint not in SEO_ENDPOINTS and (request.path != '/' or resp.status_code != 200 or request.args.get('page') or request.args.get('post') or request.args.get('shortcut')=='1' or (STAGING and not REVIEW_MODE)):
        resp.headers['X-Robots-Tag']='noindex, nofollow'
    if request.endpoint in SEO_ENDPOINTS and (resp.status_code != 200 or not seo_enabled()):
        resp.headers['X-Robots-Tag']='noindex'
    return resp
def public_business_details():
    labels=(('BUSINESS_NAME','상호명'),('BUSINESS_REG_NO','사업자등록번호'),('BUSINESS_PHONE','전화번호'),('BUSINESS_ADDRESS','사업장 주소'),('BUSINESS_OWNER','대표자명'),('BUSINESS_EMAIL','이메일'))
    return [{'label':label,'value':BUSINESS[key]} for key,label in labels if BUSINESS[key]]

def select_initial_studio_view(page,view):
    # The homepage is the default visible section in the source template.
    # Direct links must not display its availability calendar above another page,
    # even before JavaScript runs or when an account API is temporarily unavailable.
    if view not in ('board','dailyBeatitudes','about','teacher','signupPage','loginPage','student','myLessons','profile','passes'):
        return page
    display='authPage' if view in ('signupPage','loginPage') else view
    page=page.replace('<section id="account">','<section class="hidden" id="account">',1).replace(
        '<section class="hidden" id="'+display+'">','<section id="'+display+'">',1)
    if display=='authPage':
        page=page.replace('id="authStartupStatus" role="status" hidden','id="authStartupStatus" role="status"',1)
        page=page.replace('id="studentSubmit"','id="studentSubmit" disabled',1)
        if view=='signupPage':
            page=page.replace('<h1 id="authHeading">로그인</h1>','<h1 id="authHeading">회원가입</h1>',1)
            page=page.replace('id="authSubtitle">학생 로그인','id="authSubtitle">회원가입 · 이메일 인증',1)
    return page


def studio_page_with_business():
    # Public registered business fields are visible even before JavaScript or /api/config loads.
    page=load_studio_page()
    # Render the current Korean month before any JavaScript or API request.
    # These placeholder dates become interactive in the independent calendar script.
    from calendar import Calendar
    from studio_schedule import SCHEDULE
    current=now().date()
    month_label=current.strftime('%B %Y')
    dates=['<span class="dow">'+day+'</span>' for day in ('Sun','Mon','Tue','Wed','Thu','Fri','Sat')]
    for day in Calendar(firstweekday=6).itermonthdays(current.year,current.month):
        if day==0:
            dates.append('<span></span>')
            continue
        value=current.replace(day=day).isoformat()
        classes='day'+(' today active' if day==current.day else '')+(' studio-public-holiday' if value in SCHEDULE['holidays'] else '')
        dates.append('<button type="button" class="'+classes+'" disabled aria-label="'+value+'">'+str(day)+'</button>')
    page=page.replace('<b id="homeMonth"></b>','<b id="homeMonth">'+month_label+'</b>',1)
    page=page.replace('<div class="calendar" id="homeCalendar"></div>','<div class="calendar" id="homeCalendar">'+''.join(dates)+'</div>',1)
    def footer_value(r):
        value=escape(r['value'])
        if r['label']=='상호명' and not REVIEW_MODE and not review_request():
            value=value.replace('Blissful Studio','<a href="/admin-login" class="business-name-admin" aria-label="Blissful Studio · 관리자 로그인">Blissful Studio</a>',1)
        return value
    details=''.join('<div data-field="'+escape(r['label'],quote=True)+'"><dt>'+escape(r['label'])+'</dt><dd>'+footer_value(r)+'</dd></div>' for r in public_business_details())
    if not details: return page
    return page.replace('<section class="business-footer hidden" id="businessFooter"','<section class="business-footer" id="businessFooter"',1).replace('<dl id="businessDetails"></dl>','<dl id="businessDetails">'+details+'</dl>',1)

POLICY_TITLES = {'privacy': '개인정보 처리방침', 'terms': '이용약관', 'refund': '환불규정'}
KOREAN_POLICY_DRAFTS = {'privacy': '1. 개인정보 처리 목적 및 항목\n스튜디오는 회원관리, 이메일 인증, 수강권 구매, 수업 예약, 학습관리 및 문의 처리에 필요한 개인정보를 처리합니다.\n• 회원가입: 이름, 이메일, 비밀번호(일방향 암호화 저장), 휴대폰 번호(문자 인증 및 체험 기록 연결)\n• 비회원 체험 수업: 이름, 휴대폰 번호, 문자 인증 기록 및 결제·예약 정보\n• 수업 및 결제: 예약 일시, 수업 시간, 학습 목표, 수강권 구매·사용 내역, 결제 식별정보 및 결제 상태\n• 선택 제공 정보: 프로필 사진, 게시판 댓글, 후기, 추천 정보, 개인 표현 노트, 수업 일지 및 첨부자료\n• 서비스 운영: 세션 쿠키, 인증 기록, 접속 및 보안 관련 정보\n선택 정보는 제공하지 않아도 해당 정보가 필요한 기능 외의 기본 서비스를 이용할 수 있습니다.\n\n2. 보유 및 이용기간\n회원정보는 서비스 제공 목적이 달성되거나 회원탈퇴 시 지체 없이 삭제하는 것을 원칙으로 합니다. 법령상 보존이 필요한 거래정보는 해당 법정 기간 동안 필요한 범위에서 별도로 보존합니다. 전자상거래법령이 적용되는 기록의 보존기간은 표시·광고 6개월, 계약·청약철회 및 대금결제·서비스 공급 5년, 소비자 불만·분쟁처리 3년입니다.\n\n3. 개인정보의 제공 및 처리위탁\n스튜디오는 법률상 근거 또는 별도 동의가 있는 경우를 제외하고 개인정보를 임의로 제3자에게 제공하지 않습니다. 서비스 운영에는 다음 외부 서비스가 사용됩니다.\n• Render: 웹사이트 및 데이터베이스 호스팅\n• Brevo: 회원가입 인증 및 비밀번호 재설정 이메일 발송, 수업 예약·수강권·수업 일지·추천 보상 관련 안내 이메일 발송, 비회원 체험 수강권 휴대폰 인증 문자 발송 (전화번호 및 인증 문자 내용)\n• 토스페이먼츠: 결제창 제공, 결제 승인 및 결제 관련 업무\n• Google Fonts: 홈페이지 글꼴 제공(브라우저의 외부 서버 접속)\n카드번호 등 결제수단의 민감한 인증정보는 결제 서비스의 결제창에서 처리되며 스튜디오의 자체 결제 데이터베이스에는 카드번호 전체를 저장하지 않습니다. 해외 사업자의 서비스 이용에 따른 국외 이전의 구체적 국가, 이전 항목, 기간 및 법적 근거는 정식 운영 전 확인하여 안내할 예정입니다.\n\n4. 공개되는 정보\n게시판 댓글 작성 시 다른 로그인 회원에게 표시 이름, 댓글 및 선택 등록한 프로필 사진이 보일 수 있습니다. 승인된 후기는 홈페이지에 공개될 수 있습니다. 개인별 수업 일지와 첨부자료는 공개 게시판에 게시하지 않습니다. 민감정보나 다른 사람의 개인정보를 게시하지 마세요.\n\n5. 파기 및 안전조치\n보존 목적이 종료된 전자적 정보는 복구가 어렵도록 삭제하는 것을 원칙으로 합니다. 비밀번호는 일방향 암호화 방식으로 저장하고, HTTPS 연결 및 접근권한 제한 등 안전조치를 적용합니다. 법정 보존 대상 기록은 별도 관리합니다.\n\n6. 이용자의 권리 및 행사 방법\n이용자는 개인정보 열람, 정정, 삭제, 처리정지 및 동의 철회를 요청할 수 있습니다. 회원정보 수정 또는 회원탈퇴 기능을 이용하거나 홈페이지의 전화번호·이메일로 신청할 수 있습니다. 법령에 따른 제한이 있는 경우 그 사유를 안내합니다.\n\n7. 쿠키 및 개인정보 관련 문의\n로그인 상태와 보안을 유지하기 위해 세션 쿠키를 사용합니다. 브라우저에서 쿠키를 제한하면 로그인 등 일부 기능이 작동하지 않을 수 있습니다. 개인정보 관련 문의는 홈페이지에 표시된 사업자 연락처로 접수해 주세요. 개인정보 보호책임자 및 처리방침 시행일 등은 정식 운영 전 확정하여 공개합니다.', 'terms': '1. 서비스 안내\n블리스풀 스튜디오 (Blissful Studio)(이하 스튜디오)는 성인을 대상으로 맞춤형 1:1 영어회화 수업을 제공합니다. 수업 장소와 운영시간은 홈페이지에 안내합니다.\n\n2. 회원가입 및 계정 관리\n회원은 본인의 정보를 정확하게 입력하고 이메일 인증을 완료해야 합니다. 계정과 비밀번호는 타인과 공유하지 않습니다. 회원은 개인정보를 수정하거나 회원탈퇴를 신청할 수 있습니다. 진행 중인 결제, 예약 또는 잔여 수강권은 탈퇴 전 스튜디오와 정산해 주세요.\n\n3. 수강권 구매 및 이용기간\n모든 표시 가격은 부가가치세를 포함합니다. 결제 승인 후 수강권이 회원 계정에 지급되며, 실물 배송은 없습니다.\n• 25분: 4회 100,000원 (6주) / 8회 192,000원 (10주)\n• 50분: 4회 190,000원 (6주) / 8회 370,000원 (10주)\n• 100분: 4회 360,000원 (6주) / 8회 700,000원 (10주)\n• 50분 체험 수업: 24,000원 (3주, 계정당 1회)\n유효기간은 결제 완료일부터 계산하며, 수업 종료 시각이 유효기간 이내여야 합니다. 기존 구매 수강권은 최초 부여된 유효기간을 유지합니다. 유효기간 만료가 법령상 환불 권리의 소멸을 의미하지는 않습니다.\n\n4. 수업 예약 및 변경\n수업 시작 최소 5시간 전까지 예약할 수 있으며, 해당 시간의 유효한 수강권 1회분이 차감됩니다. 예약 변경은 기존 수업 시작 48시간 전까지 가능하고 새 수업에도 5시간 전 예약 기준이 적용됩니다. 취소 시 수강권 반환은 환불규정에 따릅니다. 반환된 수강권은 기존 유효기간을 유지하며 같은 수업 시간의 반회권은 합산할 수 있습니다.\n\n5. 계약 해지·환불 및 교환\n회원은 홈페이지에 안내된 전화번호 또는 이메일로 환불 및 계약 해지를 신청할 수 있습니다. 세부 기준은 환불규정 페이지에 따르며, 관련 법령에 따른 소비자의 권리를 제한하지 않습니다.\n\n6. 추천 혜택 및 후기\n추천받은 학생이 정규 수강권으로 수업을 1회 완료하고 강사가 승인하면 추천인에게 50분 수강권 1회가 지급됩니다. 무상 수강권은 원칙적으로 현금으로 교환되지 않습니다. 게시판 및 후기에는 타인의 개인정보, 허위 사실 또는 불법·모욕적 내용을 게시하지 않습니다. 후기는 검토 후 공개되며, 비회원 후기는 수강 여부가 확인되지 않은 후기로 표시됩니다.\n\n7. 수업 운영 및 문의\n강사 사정으로 수업을 진행할 수 없는 경우 수강권 반환, 일정 변경 또는 필요한 환불을 제공합니다. 서비스 관련 문의 및 분쟁은 홈페이지의 사업자 연락처를 통해 접수할 수 있습니다. 약관 변경 시 적용일과 내용을 안내하며 관련 법령에 따른 절차를 준수합니다.', 'refund': '1. 서비스 이용기간: 결제 완료일부터 정규 4회권은 6주, 정규 8회권은 10주, 50분 체험 수강권은 3주입니다. 유효기간 내 수업을 완료해 주세요. 결제 승인 후 회원 계정에 지급되는 교육 서비스로 실물 배송은 없습니다.\n\n2. 환불 기준: 수업 이용 전 미사용 수강권은 전액 환불합니다. 이용 후에는 실제 결제금액에서 사용한 수강권에 해당하는 금액(실제 결제금액 ÷ 구매 횟수 × 사용 횟수)을 차감하여 남은 금액을 환불합니다. 별도 위약금은 부과하지 않습니다. 유효기간이 지났더라도 법령에 따른 환불 권리는 제한되지 않습니다. 관련 법령상 더 유리한 기준이 적용되는 경우 해당 기준을 우선합니다.\n\n3. 교환: 실물 상품 교환은 해당하지 않습니다. 수업 시간 또는 수강권 종류 변경을 원하면 스튜디오에 문의해 주세요. 미사용 수강권은 환불 후 원하는 상품으로 다시 구매할 수 있습니다.\n\n4. 예약 취소·변경: 시작 48시간 전까지 취소하면 1회, 48시간 미만부터 수업 시작 전까지 취소하면 25분 수강권은 반환되지 않고, 그 외 수강권은 0.5회가 반환됩니다. 수업 시작 이후 취소 또는 No show 시 모든 수강권은 반환되지 않습니다. 예약 변경은 시작 48시간 전까지 가능합니다. 반환된 수강권의 유효기간은 기존과 같습니다. 예약 취소 규정과 계약 해지에 따른 금액 환불은 별개이며, 관련 법령을 우선합니다.\n\n5. 강사 사정으로 수업을 취소하는 경우 수강권 전액 반환 또는 협의 후 일정 변경을 진행하며 필요한 경우 환불합니다.\n\n6. 신청 및 처리: 홈페이지 하단 고객센터 전화번호 또는 이메일로 신청해 주세요. 원칙적으로 기존 결제수단으로 환불하며 법정 처리 기한을 준수합니다. 카드사 등에 따라 실제 입금 시점이 다를 수 있습니다.\n\n7. 법정 청약철회\n전자상거래법 등 관련 법령에 따른 청약철회권과 환급 의무가 적용되는 경우 그 기준 및 법정 처리 기한을 준수합니다.'}
REFUND_REVIEW_TEXT = KOREAN_POLICY_DRAFTS['refund']

def policy_text(name):
    p=POLICY_DIR/(name+'.txt')
    text=p.read_text(encoding='utf-8') if PUBLIC and POLICY_APPROVED and p.is_file() else KOREAN_POLICY_DRAFTS[name]
    if name=='privacy' and PUBLIC and POLICY_APPROVED:
        text=text.replace('[AZURE_SPEECH_LOCATION]',speech_processing_location())
    if CORE_LAUNCH: return text
    return text+'\n\n[선택 방문 통계 — Google Analytics 4]\n이용자가 방문 통계를 허용하는 경우에만 Google Analytics를 사용합니다. 방문·유입 경로, 기기 및 브라우저 정보, 쿠키 식별자, 페이지 유형, 공개 게시판 검색 주제, 자료 유형별 다운로드 및 예약·구매 통계를 분석합니다. 이름, 연락처, 개인 학습 내용, 원본 검색어·파일명, 결제 인증정보는 통계 이벤트에 포함하지 않습니다. Google 서비스 이용 시 통계 데이터가 국외에서 처리될 수 있습니다. 통계를 거부해도 회원가입·예약·수업 이용에 제한이 없으며, 홈페이지 하단 방문 통계 설정에서 허용을 철회할 수 있습니다. Google의 데이터 처리 안내: https://policies.google.com/privacy' if name=='privacy' else text

REVIEW_SHORTCUT_BRANDING_PATHS=frozenset((
    '/favicon.ico','/blissful-bookmark-icon.png','/apple-touch-icon.png','/apple-touch-icon-precomposed.png',
    '/blissful-studio-icon-180.png','/blissful-studio-icon-192.png',
    '/blissful-studio-icon-512.png','/blissful-studio-icon-512-maskable.png','/blissful-footer-wordmark.png',
))
REVIEW_SHORTCUT_HEAD=(
    '<link rel="manifest" href="/blissful-studio.webmanifest">'
    '<meta name="application-name" content="Blissful Studio">'
    '<meta name="apple-mobile-web-app-title" content="Blissful Studio">'
    '<meta name="theme-color" content="#f6f0fc">'
    '<link rel="icon" type="image/png" sizes="192x192" href="/blissful-bookmark-icon.png">'
    '<link rel="icon" type="image/x-icon" href="/favicon.ico">'
    '<link rel="apple-touch-icon" sizes="180x180" href="/blissful-studio-icon-180.png">'
    '<link rel="apple-touch-icon" sizes="192x192" href="/blissful-studio-icon-192.png">'
)

def shortcut_launcher_icon(page):
    # Browsers that use a favicon rather than the manifest or Apple touch icon
    # for a home-screen shortcut must still receive the original studio logo.
    return re.sub(r'<link rel="icon"[^>]*>',lambda match: '<link rel="icon" type="image/png" sizes="192x192" href="/blissful-studio-icon-192.png">' if 'image/png' in match.group(0) else '',page)

def review_page(shortcut=False):
    details=''.join('<div data-field="'+escape(item['label'])+'"><dt>'+escape(item['label'])+'</dt><dd>'+escape(item['value'])+'</dd></div>' for item in public_business_details())
    rows=''.join(f'<tr><th>{n}분</th><td>{BUNDLE_PRICES[n,4]:,}원</td><td>{BUNDLE_PRICES[n,8]:,}원</td><td>4회권 {BUNDLE_EXPIRY_WEEKS[4]}주 / 8회권 {BUNDLE_EXPIRY_WEEKS[8]}주</td></tr>' for n in (25,50,100))
    page=REVIEW_HTML.replace('%%DETAILS%%',details).replace('%%ROWS%%',rows).replace('%%LOCATION%%',escape(BUSINESS['LESSON_LOCATION']))
    if INQUIRY_LAUNCH:
        contacts=[]
        if BUSINESS['BUSINESS_PHONE']:
            phone=re.sub(r'[^0-9+]','',BUSINESS['BUSINESS_PHONE'])
            if phone: contacts.append('<a href="tel:'+escape(phone,quote=True)+'">전화 문의</a>')
        if BUSINESS['BUSINESS_EMAIL']:
            contacts.append('<a href="mailto:'+escape(BUSINESS['BUSINESS_EMAIL'],quote=True)+'">이메일 문의</a>')
        notice='<p class="notice">블리스풀 스튜디오 수업 문의를 받고 있습니다. 수업 상담과 일정 문의는 고객센터로 연락해 주세요. 회원가입, 웹 예약 및 결제는 준비 중입니다. 입금은 수업 및 환불 조건을 개별 안내받은 뒤 진행해 주세요.</p><nav>'+(' · '.join(contacts))+'</nav><p><small>문의 시 연락처와 필요한 상담 내용만 제공해 주세요. 민감정보는 보내지 마세요. 회원용 개인정보처리방침과 약관은 정식 서비스 개시 전에 확정됩니다.</small></p>'
        page=page.replace('<p class="notice">정식 오픈 준비 중입니다. 현재 수업 안내와 가격을 확인할 수 있으며, 회원가입·예약·온라인 결제는 아직 공개되지 않았습니다.</p>',notice,1)
        page=re.sub(r'<link rel="stylesheet" href="https://fonts.googleapis.com/[^\"]+">','',page,count=1)
    if REVIEW_ENABLED and not INQUIRY_LAUNCH: page=page.replace('</div><section class="card"><h2>Lesson information', '<p><a href="/review?page=login">심사 전용 학생 로그인 · Review login</a> (테스트 결제, 실제 청구 없음)</p></div><section class="card"><h2>Lesson information',1)
    page=page.replace('</body>',SEO_FOOTER+('' if INQUIRY_LAUNCH else '<script src="/analytics-client.js" data-landing="1"></script>')+'</body>',1)
    page=page.replace('<meta charset="utf-8">','<meta charset="utf-8">'+REVIEW_SHORTCUT_HEAD,1)
    page=seo_apply_head(page,'Blissful Studio' if shortcut else SEO_TITLE,SEO_DESCRIPTION,'/home-screen' if shortcut else '/',kind='home')
    if shortcut:
        page=page.replace('name="robots" content="index, follow, max-image-preview:large"','name="robots" content="noindex, nofollow"',1)
        page=shortcut_launcher_icon(page)
    return page

@app.route('/')
@app.route('/home-screen')
@app.get('/admin-login')
def index():
    if REVIEW_MODE:
        return review_page(shortcut=request.path=='/home-screen' or request.args.get('shortcut')=='1')
    page=studio_page_with_business()
    admin_entry=request.path=='/admin-login' or request.args.get('page')=='admin'
    shortcut=not admin_entry and (request.path=='/home-screen' or request.args.get('shortcut')=='1')
    # Keep the regular homepage and all public content SEO unchanged. The dedicated
    # launcher URL serves the real homepage without a redirect and uses a consistent
    # title in HTML and social metadata; avoid canonicalizing the launcher to the
    # differently named homepage. It is excluded from indexing and the sitemap.
    if shortcut:
        page=seo_apply_head(page,'Blissful Studio',SEO_DESCRIPTION,'/home-screen',kind='home')
        page=page.replace('name="robots" content="index, follow, max-image-preview:large"','name="robots" content="noindex, nofollow"',1)
        page=shortcut_launcher_icon(page)
        # Shortcut discovery may scan only the early head; move title/site metadata
        # ahead of styles and scripts alongside the existing manifest and PNG links.
        for tag in ('<meta property="og:title" content="Blissful Studio">','<meta name="twitter:title" content="Blissful Studio">'):
            page=page.replace(tag,'',1)
            page=page.replace('<script src="/analytics-client.js">',tag+'<script src="/analytics-client.js">',1)
    else:
        page=seo_apply_head(page,SEO_TITLE,SEO_DESCRIPTION,'/',kind='home')
        initial_view='teacher' if admin_entry else {'board':'board','daily-beatitudes':'dailyBeatitudes','content-studio':'dailyBeatitudes','about':'about','signup':'signupPage','login':'loginPage'}.get(request.args.get('page'))
        page=select_initial_studio_view(page,initial_view)
    response=Response(add_studio_bootstrap(page,initial_member_route=True),mimetype='text/html')
    response.vary.add('Cookie')
    if admin_entry or request.args.get('page') in ('signup','login'):
        response.headers['Cache-Control']='no-store'
        response.headers['X-Robots-Tag']='noindex, nofollow'
    return response

# Reuse the exact studio wordmark from the local banner, without remote assets.
from functools import lru_cache

@lru_cache(maxsize=1)
def studio_wordmark_image():
    with Image.open(Path(app.static_folder)/'top-banner.webp') as banner:
        w,h=banner.size
        logo=banner.crop((round(w*.386),round(h*.012),round(w*.617),round(h*.89))).convert('RGBA')
    # Remove the pale banner background while retaining the original purple,
    # lavender and golden artwork. The square itself uses studio ivory.
    pixels=[]
    for r,g,b,a in logo.getdata():
        chroma=max(r,g,b)-min(r,g,b)
        opacity=max(0,min(255,max((chroma-23)*6,(220-max(r,g,b))*6)))
        pixels.append((r,g,b,opacity))
    logo.putdata(pixels)
    bounds=logo.getbbox()
    if bounds: logo=logo.crop(bounds)
    return logo

@lru_cache(maxsize=1)
def studio_footer_wordmark_png():
    logo=studio_wordmark_image()
    width=480
    height=max(1,round(logo.height*width/logo.width))
    out=BytesIO()
    logo.resize((width,height),Image.Resampling.LANCZOS).save(out,format='PNG',optimize=True)
    return out.getvalue()

@app.get('/blissful-footer-wordmark.png')
def studio_footer_wordmark():
    return Response(studio_footer_wordmark_png(),mimetype='image/png')

@lru_cache(maxsize=4)
def studio_shortcut_png(size,maskable=False):
    logo=studio_wordmark_image()
    canvas=Image.new('RGBA',(size,size),'#faf7ed')
    width=round(size*(.75 if maskable else .90))
    height=max(1,round(logo.height*width/logo.width))
    logo=logo.resize((width,height),Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo,((size-width)//2,(size-height)//2))
    out=BytesIO()
    canvas.convert('RGB').save(out,format='PNG',optimize=True)
    return out.getvalue()

# Versioned, ordinary PNG files for browsers that discover icons without JS.
SHORTCUT_ICON_VARIANTS={'180':(180,False),'192':(192,False),'512':(512,False),'512-maskable':(512,True)}
def prepare_studio_shortcut_icons():
    folder=Path(app.static_folder)
    for variant,dimensions in SHORTCUT_ICON_VARIANTS.items():
        target=folder/f'blissful-home-v3-{variant}.png'
        temp=None
        try:
            data=studio_shortcut_png(*dimensions)
            if target.is_file() and target.read_bytes()==data: continue
            with tempfile.NamedTemporaryFile(dir=folder,prefix='.shortcut-',suffix='.tmp',delete=False) as handle:
                temp=Path(handle.name)
                handle.write(data)
            os.chmod(temp,0o644)
            os.replace(temp,target)
        except Exception:
            app.logger.warning('Could not prepare shortcut icon %s; serving directly instead.',variant)
        finally:
            if temp is not None: temp.unlink(missing_ok=True)

prepare_studio_shortcut_icons()

@app.get('/blissful-studio-icon-<variant>.png')
@app.get('/studio-shortcut-icon/<variant>.png')
@app.get('/static/blissful-home-v3-<variant>.png')
def studio_shortcut_icon(variant):
    if variant not in SHORTCUT_ICON_VARIANTS: abort(404)
    filename=f'blissful-home-v3-{variant}.png'
    if (Path(app.static_folder)/filename).is_file():
        return send_from_directory(app.static_folder,filename,mimetype='image/png')
    try:
        return Response(studio_shortcut_png(*SHORTCUT_ICON_VARIANTS[variant]),mimetype='image/png')
    except Exception:
        # Retain a recognizable icon even on a damaged or incomplete deployment.
        return send_from_directory(app.static_folder,'blissful-icon-512.png' if variant.startswith('512') else 'blissful-icon-192.png',mimetype='image/png')

@app.get('/apple-touch-icon.png')
@app.get('/apple-touch-icon-precomposed.png')
def studio_apple_touch_icon():
    return studio_shortcut_icon('180')

@lru_cache(maxsize=2)
def studio_favicon_bytes(png):
    """Lavender browser icon matching the three-leaf Studio introduction symbol."""
    from PIL import ImageDraw
    side=768
    background='#eee6f5'
    ink='#684687'
    image=Image.new('RGB',(side,side),background)
    draw=ImageDraw.Draw(image)
    scale=side/24
    width=round(1.8*scale)
    radius=width/2
    def cubic(p0,p1,p2,p3):
        return [tuple((1-t)**3*p0[j]+3*(1-t)**2*t*p1[j]+3*(1-t)*t*t*p2[j]+t**3*p3[j] for j in (0,1))
                for t in (i/48 for i in range(49))]
    def stroke(points):
        points=[(round(x*scale),round(y*scale)) for x,y in points]
        draw.line(points,fill=ink,width=width,joint='curve')
        for x,y in (points[0],points[-1]):
            draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=ink)
    stroke([(12,21),(12,12)])
    stroke(cubic((12,16),(6,16),(3,12),(3,7))+cubic((3,7),(8,7),(12,10),(12,16))[1:])
    stroke(cubic((12,12),(12,7),(15,3),(20,3))+cubic((20,3),(20,8),(17,12),(12,12))[1:])
    stroke(cubic((12,19),(12,15),(15,12),(20,12))+cubic((20,12),(20,16),(17,19),(12,19))[1:])
    icon=image.resize((192,192),Image.Resampling.LANCZOS)
    out=BytesIO()
    if png:
        icon.save(out,format='PNG',optimize=True)
    else:
        icon.save(out,format='ICO',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(192,192)])
    return out.getvalue()

@app.get('/favicon.ico')
@app.get('/blissful-bookmark-icon.png')
def studio_favicon():
    png=request.path.endswith('.png')
    return Response(studio_favicon_bytes(png),mimetype='image/png' if png else 'image/x-icon')

@app.get('/blissful-studio.webmanifest')
@app.get('/manifest.webmanifest')
def pwa_manifest():
    if REVIEW_MODE and request.path!='/blissful-studio.webmanifest': return error('Not found.',404)
    return send_from_directory(app.static_folder,'manifest.webmanifest',mimetype='application/manifest+json')

@app.get('/service-worker.js')
def pwa_worker():
    if REVIEW_MODE: return error('Not found.',404)
    response=send_from_directory(app.static_folder,'service-worker.js',mimetype='application/javascript')
    response.headers['Service-Worker-Allowed']='/'
    return response

@app.get('/static/index.html')
def assembled_static_index():
    response=Response(add_studio_bootstrap(studio_page_with_business()),mimetype='text/html')
    response.vary.add('Cookie')
    return response

@app.get('/studio', strict_slashes=False)
def private_studio():
    # Old bare shortcut URLs always open the canonical homepage. Private review
    # preview routes with query parameters still require staging authentication.
    if not REVIEW_MODE or not request.args: return redirect('/',code=302)
    response=Response(add_studio_bootstrap(studio_page_with_business()),mimetype='text/html')
    response.vary.add('Cookie')
    return response

@app.get('/policy/<name>')
@app.get('/review-policy/<name>')
def review_policy(name):
    if name not in POLICY_TITLES: return error('Not found.',404)
    title=POLICY_TITLES[name]; content=policy_text(name)
    # Only accept known same-site return destinations. Never redirect to supplied external URLs.
    back=request.args.get('return','/')
    if back not in {p+q for p in ('/','/studio','/review') for q in ('','?page=login','?page=signup','?page=order','?page=cart','?page=passes','?page=booking','?page=my-lessons','?page=profile','?page=materials','?page=home')}: back='/'
    if back.startswith('/review') and not REVIEW_ENABLED: back='/'
    navigation=''.join('<a href="/review-policy/'+key+'?return='+escape(back,quote=True)+'"'+(' aria-current="page"' if key==name else '')+'>'+label+'</a>' for key,label in POLICY_TITLES.items())
    details=''.join('<div><b>'+escape(item['label'])+'</b> '+escape(item['value'])+'</div>' for item in public_business_details())
    notice='' if PUBLIC and POLICY_APPROVED else '<p class="notice">심사용 정책 안내 · 정식 운영 전 검토 및 확정 예정</p>'
    return ('''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+''' | Blissful English Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&amp;family=Nanum+Gothic:wght@400;700&amp;family=Noto+Sans+KR:wght@400;500;600;700&amp;display=swap"><style>
/* English letters remain regular Georgia; Korean uses Gowun Dodum. */
*{box-sizing:border-box}body{margin:0;background:#f8f4fb;color:#352b48;font:14px/1.85 "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}header img{display:block;width:100%;height:auto}main,footer{max-width:960px;margin:auto;padding:24px}h1{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:clamp(28px,4vw,36px);font-weight:400;line-height:1.15;letter-spacing:-1px;margin:14px 0}a{color:#795ca7;text-decoration:none}a:hover{text-decoration:underline}nav{display:flex;gap:20px;flex-wrap:wrap;margin:10px 0 22px}nav a[aria-current]{font-weight:400;text-decoration:underline}.card{background:#fff;border:1px solid #e6dceb;border-radius:16px;padding:28px}.notice{font-size:12px;color:#776b82}.policy{white-space:pre-wrap;overflow-wrap:anywhere;word-break:keep-all;font:inherit;margin:0}footer{border-top:1px solid #e6dceb;font-size:11px;color:#776b82}.details{display:grid;grid-template-columns:1.35fr 1fr 1fr;gap:4px 18px}.details>div{overflow-wrap:anywhere}@media(max-width:620px){main,footer{padding:16px}.card{padding:18px}.details{grid-template-columns:1fr}}
</style><style id="blissful-unified-typography">
/* Site-wide typography. Preserve sizes, spacing, italic and underline, but never bold. */
/* Restrict serif fonts to English letters; Hangul, digits and symbols use Gowun Dodum. */
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0030-0039}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0030-0039}
[data-studio-number-font="english"]{--studio-font:"Studio Georgia Digits","Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}
:root { --studio-font: "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif; }
html, body, body *, body *::before, body *::after,
body *::placeholder, body input::file-selector-button {
  font-family: var(--studio-font) !important;
  font-weight: 400 !important;
  font-synthesis: none !important;
}
</style><script defer src="/static/studio-typography.js"></script></head><body><header><a href="/"><img src="/static/top-banner.webp" alt="Blissful English Studio"></a></header><main><a href="'''+escape(back,quote=True)+'''">← 이전 화면으로 돌아가기</a><h1>'''+title+'</h1><nav>'+navigation+'</nav>'+notice+'<article class="card"><div class="policy">'+escape(content)+'</div></article></main><footer><div class="details">'+details+'</div><p>Blissful English Studio</p></footer></body></html>')

REVIEW_HTML = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="naver-site-verification" content="93f2ee8e3f5c473a3f549068199b8c0d641fd4d4" /><meta name="viewport" content="width=device-width,initial-scale=1"><title>Blissful English Studio</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&amp;family=Nanum+Gothic:wght@400;700&amp;family=Noto+Sans+KR:wght@400;500;600;700&amp;display=swap"><style>
/* English letters remain regular Georgia; Korean uses Gowun Dodum. */
*{box-sizing:border-box}body{margin:0;background:#f8f4fb;color:#352b48;font:16px/1.65 "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}header img{display:block;width:100%;height:auto}main,footer{max-width:1080px;margin:auto;padding:24px}h1,h2{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-weight:400;line-height:1.2}h1{font-size:clamp(30px,4vw,44px);margin:12px 0}h2{font-size:26px;margin:0 0 16px}.intro{margin:12px 0 26px}.card{background:white;border:1px solid #e6dceb;border-radius:16px;padding:24px;margin-bottom:20px}table{width:100%;border-collapse:collapse;text-align:center}th,td{padding:12px 6px;border-bottom:1px solid #eee7f2}th{font-weight:400}tbody tr:nth-child(1) th{background:#fff5df}tbody tr:nth-child(2) th{background:#dcefe8}tbody tr:nth-child(3) th{background:#dceafa}.trial{background:#fff0df;border-radius:12px;padding:14px;margin-top:20px}a{color:#795ca7}small{color:#716780}dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 16px;font-size:14px}dd{margin:0;overflow-wrap:anywhere}dt{font-weight:400}.notice{background:#eee6f5;padding:12px 16px;border-radius:10px;color:#5d4776}footer{border-top:1px solid #e6dceb}nav{display:flex;gap:18px;flex-wrap:wrap;margin:12px 0}@media(max-width:500px){main,footer{padding:16px}.card{padding:16px}th,td{font-size:13px}dl{grid-template-columns:1fr;gap:2px}dd{margin-bottom:8px}}
.intro>p:not(.notice){font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:18px;line-height:1.9;word-break:keep-all}
footer{padding-top:12px;padding-bottom:22px;color:#716780}footer h2{font-size:12px;color:#5d4776;margin:0 0 6px}footer small{font-family:"Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;font-size:11px;display:block;margin-top:10px}
footer dl{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr) minmax(0,1fr);gap:4px 18px;margin:0;font-size:11px;line-height:1.55;align-items:start}
footer dl>div{display:flex;flex-wrap:wrap;gap:0 5px;min-width:0;max-width:100%;align-items:baseline}
footer dt{font-weight:400;flex:none}footer dt::after{content:":"}footer dd{margin:0;min-width:0;max-width:100%;overflow-wrap:anywhere;flex:1 1 auto}
footer dl>[data-field="상호명"]{grid-column:1;grid-row:1}
footer dl>[data-field="사업자등록번호"]{grid-column:2;grid-row:1}
footer dl>[data-field="전화번호"]{grid-column:3;grid-row:1}
footer dl>[data-field="사업장 주소"]{grid-column:1;grid-row:2}
footer dl>[data-field="대표자명"]{grid-column:2;grid-row:2}
footer dl>[data-field="이메일"]{grid-column:3;grid-row:2}
@media(max-width:600px){footer dl{grid-template-columns:minmax(0,1fr);gap:3px}footer dl>[data-field]{grid-column:1;grid-row:auto}}
.refund-summary{border-top:1px solid #e6dceb;padding-top:18px;margin-top:18px;font-size:14px}.refund-summary h2{font-size:22px}.refund-summary p{margin:8px 0}</style><style id="blissful-unified-typography">
/* Site-wide typography. Preserve sizes, spacing, italic and underline, but never bold. */
/* Restrict serif fonts to English letters; Hangul, digits and symbols use Gowun Dodum. */
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Latin";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0041-005A,U+0061-007A,U+00C0-00D6,U+00D8-00F6,U+00F8-024F,U+1E00-1EFF}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia"),local("Georgia Regular"),local("Libre Baskerville Regular"),local("Libre Baskerville"),local("Noto Serif Regular"),local("Noto Serif"),local("NotoSerif-Regular"),local("Droid Serif"),local("Droid Serif Regular"),local("DroidSerif-Regular"),local("Times New Roman"),local("Liberation Serif");font-style:normal;font-weight:400;unicode-range:U+0030-0039}
@font-face{font-family:"Studio Georgia Digits";src:local("Georgia Italic"),local("Libre Baskerville Italic"),local("Noto Serif Italic"),local("NotoSerif-Italic"),local("Droid Serif Italic"),local("DroidSerif-Italic"),local("Times New Roman Italic"),local("Liberation Serif Italic");font-style:italic;font-weight:400;unicode-range:U+0030-0039}
[data-studio-number-font="english"]{--studio-font:"Studio Georgia Digits","Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif}
:root { --studio-font: "Studio Georgia Latin","Gowun Dodum","Nanum Gothic","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif; }
html, body, body *, body *::before, body *::after,
body *::placeholder, body input::file-selector-button {
  font-family: var(--studio-font) !important;
  font-weight: 400 !important;
  font-synthesis: none !important;
}
</style><script defer src="/static/studio-typography.js"></script></head><body><header><img src="/static/top-banner.webp" alt="Blissful English Studio"></header><main><div class="intro"><small>BLISSFUL ENGLISH STUDIO</small><h1>Express yourself in English.</h1><p>영어에 자신감을<br>억지로 배우는 영어가 아닌 재미있게 자신을 표현하는 영어.<br>일상 회화부터 비지니스 영어, 오픽, 토익스피킹 까지 자신의 목표에 맞춰 공부해 보세요.</p><p class="notice">정식 오픈 준비 중입니다. 현재 수업 안내와 가격을 확인할 수 있으며, 회원가입·예약·온라인 결제는 아직 공개되지 않았습니다.</p></div><section class="card"><h2>Lesson information · 수업 안내</h2><p>영등포구청역, 방배역 인근 성인 1:1 개인 영어회화. 대면 수업과 온라인 화상 영어회화(Google Meet)를 안내합니다.</p><p>일상 영어회화(English Conversation), 비즈니스 영어 및 비즈니스 회화(Business English), OPIc(오픽), TOEIC Speaking(토익스피킹·토스·토쓰), 영어 원서 읽기 등 개인의 목표에 맞춘 수업입니다.</p><p><a href="/public/about">Karen 강사 소개 및 수업 안내</a></p><p>소그룹 영어회화는 운영 여부를 문의해 주세요.</p><p>수업 장소 및 방식: %%LOCATION%%</p><p>대면 수업 장소는 예약 시 선택할 수 있습니다. 2026년 12월 15일부터 2027년 1월 31일까지는 영등포에서만 대면 수업을 진행합니다. Google Meet 온라인 1:1 수업은 모든 운영시간에 선택할 수 있습니다.</p><p>수업 시간 · 월·화·목 12:00–22:00 · 수·금 14:00–22:00 · 토·일 11:00–22:00 (2026년 12월까지)</p><p>2027년 1월부터 수업 시간 (KST) · 월–금 12:00–22:00 · 토–일 11:00–20:00</p><p>영등포·방배 대면 수업은 요일별 제한 없이 예약 가능 (2026년 12월 15일~2027년 1월 31일 특별 일정 제외) / 모든 운영일 온라인 가능</p></section><section class="card"><h2>Lesson passes · 수강권 안내</h2><table><thead><tr><th>수업 시간</th><th>4회권</th><th>8회권</th><th>유효기간</th></tr></thead><tbody>%%ROWS%%</tbody></table><div class="trial"><b>50분 체험 수업 · 24,000원</b> — 계정당 1회, 유효기간 3주</div><p><small>모든 금액은 VAT 포함이며 유효기간은 결제 완료일부터 계산합니다.</small></p></section><section class="card"><h2>Booking policy · 예약 안내</h2><p>수업 시작 5시간 전까지 예약, 48시간 전까지 예약 변경이 가능합니다. 48시간 이상 남은 시점에 취소하면 수강권 1회, 48시간 미만 남은 시점에 수업 시작 전 취소하면 25분 수강권은 반환되지 않고, 그 외 수강권은 0.5회가 반환됩니다. No show 또는 수업 시작 이후 취소 시 모든 수강권은 반환되지 않습니다. 관련 법령에 따른 환불 권리는 별도로 적용됩니다.</p><div class="refund-summary"><h2>서비스 이용기간 및 환불·교환 규정</h2><p><b>서비스 이용기간:</b> 결제 완료일부터 정규 4회권 6주, 정규 8회권 10주, 50분 체험 수강권 3주. 유효기간 내 수업 완료. 실물 배송 없음.</p><p><b>환불 기준:</b> 미사용 수강권 전액 환불. 사용 후 실제 결제금액에서 사용분(실제 결제금액 ÷ 구매 횟수 × 사용 횟수)을 차감한 잔액 환불. 별도 위약금 없음. 관련 법령상 더 유리한 환불 기준 우선 적용.</p><p><b>교환:</b> 실물 교환 해당 없음. 미사용 수강권 환불 후 재구매 가능. 변경·환불은 하단 전화번호 또는 이메일로 문의해 주세요.</p><p><b>예약 취소:</b> 시작 48시간 전까지 1회 반환, 시작 전 48시간 미만은 25분 수강권 반환 없음, 그 외 0.5회 반환, 시작 이후·No show 반환 없음. 계약 해지 환불과 별개입니다.</p></div><nav><a href="/review-policy/terms">이용약관</a><a href="/review-policy/privacy">개인정보 처리방침</a><a href="/review-policy/refund">환불규정</a></nav></section></main><footer><h2>Business information · 사업자 정보</h2><dl>%%DETAILS%%</dl><small>Blissful English Studio</small></footer></body></html>'''

@app.get('/teacher/student-preview')
def teacher_student_preview():
    if not auth():
        return error('Teacher login required.',403)
    # No real account, payment key or session switching. The iframe cannot access
    # the parent origin or network APIs; its data lives only in memory.
    preview_student=dict(id='preview-student',name='Sample Student',english_first_name='Alex',
        english_last_name='Sample',english_middle_initial='',username='preview_student',
        email='sample@example.invalid',phone='010-0000-0000',phone_verified=1,verified=1,
        guest_trial=False,policy_version=POLICY_VERSION,public_id='Alex S',avatar=None,
        email_notifications=False,push_notifications=False,bank_test_allowed=False)
    settings=dict(demo=False,test=False,review=False,public=True,policyVersion=POLICY_VERSION,
        clientKey='',checkoutEnabled=False,cardRequestEnabled=True,bankTransferEnabled=True,
        bankAutoEnabled=True,bankAccount=dict(bank='샘플은행',account='000-0000',holder='미리보기'),
        cashReceiptEnabled=False,emailEnabled=False,notificationsEnabled=False,pushEnabled=False,
        contact=CONTACT,business=public_business_details())
    payload=dict(config=settings,me=dict(student=preview_student,teacher=False))
    page=studio_page_with_business().replace('<script src="/analytics-client.js"></script>','',1)
    # Inject before all page scripts so even early authentication code sees the mock identity.
    preview_source=(Path(__file__).resolve().parent/'frontend/js/student-preview-runtime.js').read_text(encoding='utf-8')
    boot='<script type="application/json" id="studioBootstrap">'+seo_json(payload)+'</script><script>'+preview_source+'</script>'
    page=page.replace('</head>',boot+'</head>',1)
    response=Response(page,mimetype='text/html')
    response.headers['X-Robots-Tag']='noindex, nofollow'
    response.headers['Content-Security-Policy']="sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; media-src blob: data:; connect-src 'none'; form-action 'none'; frame-src 'none'; base-uri 'none'; object-src 'none'; frame-ancestors 'self'"
    return response

@app.get('/api/config')
def config():
    if review_request(): return jsonify(demo=False,test=True,clientKey=REVIEW_CLIENT if REVIEW_CHECKOUT else '',checkoutEnabled=REVIEW_CHECKOUT,emailEnabled=False,public=False,policyVersion=POLICY_VERSION,contact=BUSINESS['BUSINESS_EMAIL'],review=True,business=public_business_details())
    return jsonify(speechProcessingLocation=speech_processing_location(),signupPhoneVerificationRequired=SIGNUP_PHONE_VERIFICATION_REQUIRED,guestTrialEnabled=bool((GUEST_TRIAL_NO_SMS_ENABLED or GUEST_TRIAL_ENABLED) and PUBLIC and not STAGING and not REVIEW_MODE),guestTrialPhoneVerificationRequired=not GUEST_TRIAL_NO_SMS_ENABLED,guestTrialSmsRecovery=GUEST_TRIAL_ENABLED,demo=not real_pass_mode(),test=CLIENT.startswith('test_') and checkout_enabled(),clientKey=CLIENT if checkout_enabled() else '',checkoutEnabled=checkout_enabled(),cardRequestEnabled=card_request_enabled(),bankTransferEnabled=bank_enabled(),bankAutoEnabled=bank_enabled() and bank_auto_enabled(),cashReceiptEnabled=cash_receipts_enabled(),bankAccount=BANK_ACCOUNT if bank_enabled() else None,emailEnabled=MAIL_READY,notificationsEnabled=notification_ready(),pushEnabled=push_ready(),pushPublicKey=VAPID_PUBLIC if push_ready() else '',public=PUBLIC,policyVersion=POLICY_VERSION,contact=CONTACT,business=public_business_details())
# The frontend treats demo=true as a simulated booking, so test API keys must use checkout mode.
@app.get('/api/slots')
def get_slots():
    try:
        d=parse_date(request.args.get('date','')); n=int(request.args.get('duration','0'))
        if n not in VALID_DURATIONS: raise ValueError('Invalid duration.')
        with db() as c:
            expire(c); exclude=request.args.get('reschedule','')
            if exclude:
                account=student(c); r=c.execute('SELECT * FROM bookings WHERE id=?',(exclude,)).fetchone()
                if not account or not r or r['student_id']!=account['id'] or r['duration']!=n or not changeable(r): return error('This booking cannot be changed.',403)
            times=slots(c,d,n,exclude)
            if exclude: times=[s for s in times if allocations_valid(c,r,d,s)]
            if not exclude and request.args.get('first_available')=='1':
                # Look only within the displayed month and the existing 90-day horizon.
                # Every candidate uses the same real booking/block/lead-time checks.
                first=d
                while not times:
                    candidate=first+timedelta(days=1)
                    if candidate.month!=d.month or candidate>now().date()+timedelta(days=90):
                        return jsonify(date=d.isoformat(),slots=[])
                    first=candidate
                    times=slots(c,first,n)
                return jsonify(date=first.isoformat(),slots=times)
            return jsonify(slots=times)
    except (ValueError,TypeError) as e: return error(str(e))
def changeable(r):
    return bool(r['pass_order'] and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=KST)-now()>=timedelta(hours=48))

def cancellable(r):
    return bool(r and r['pass_order'] and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=KST)>now())

def expiry_at(n,issued=None,trial=False,quantity=None):
    if n not in GRANT_EXPIRY_WEEKS: return None
    weeks=3 if trial else BUNDLE_EXPIRY_WEEKS[quantity] if quantity is not None else GRANT_EXPIRY_WEEKS[n]
    return (time.time() if issued is None else issued)+weeks*7*86400

def lesson_end(d,s,n):
    return (datetime.fromisoformat(str(d)+'T'+s).replace(tzinfo=KST)+timedelta(minutes=n)).timestamp()

def usable_orders(c,owner,n,status,until=None):
    cutoff=max(time.time(),until or 0)
    return c.execute('SELECT * FROM pass_orders WHERE student_id=? AND duration=? AND remaining>0 AND amount<>1 AND status=? AND (expires_at IS NULL OR expires_at>=?) ORDER BY expires_at IS NULL,expires_at,created,id',(owner,n,status,cutoff)).fetchall()

def allocations_valid(c,r,d,s):
    if not r['pass_order']: return True
    alloc=json.loads(r['pass_allocations']) if r['pass_allocations'] else [[r['pass_order'],1]]
    end=lesson_end(d,s,r['duration'])
    for oid,_ in alloc:
        o=c.execute('SELECT expires_at FROM pass_orders WHERE id=? AND student_id=?',(oid,r['student_id'])).fetchone()
        if not o or (o['expires_at'] is not None and o['expires_at']<end): return False
    return True

def debit_pass(c,owner,n,status,until=None):
    orders=usable_orders(c,owner,n,status,until)
    if sum(o['remaining'] for o in orders)<1: raise ValueError('You need one full matching pass valid through the lesson end.')
    left=1; alloc=[]
    for o in orders:
        take=min(left,o['remaining']); c.execute('UPDATE pass_orders SET remaining=remaining-? WHERE id=?',(take,o['id'])); alloc.append([o['id'],take]);left-=take
        if not left: break
    return alloc

def refund_pass(c,r,fraction):
    alloc=json.loads(r['pass_allocations']) if r['pass_allocations'] else [[r['pass_order'],1]]
    # Credit the first allocation(s) up to the refund amount; credits stay in half-pass units.
    left=fraction
    for oid,used in alloc:
        amount=min(left,used)
        if not amount: break
        changed=c.execute("UPDATE pass_orders SET remaining=remaining+? WHERE id=? AND student_id=? AND duration=? AND remaining+?<=quantity AND status IN ('paid','demo')",(amount,oid,r['student_id'],r['duration'],amount))
        if changed.rowcount!=1: raise ValueError('Pass balance needs reconciliation. Contact the studio.')
        left-=amount
    if left: raise ValueError('Pass balance needs reconciliation. Contact the studio.')

def order_rows(c,ident):
    return [dict(r) for r in c.execute("SELECT p.id,p.display_number,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,p.payment_method,p.bank_depositor,p.bank_auto,p.bank_cancel_requested_at,(SELECT paid_at FROM accounting_payments a WHERE a.order_id=p.id) AS paid_at,(SELECT method FROM accounting_payments a WHERE a.order_id=p.id) AS payment_detail,(SELECT live FROM accounting_payments a WHERE a.order_id=p.id) AS payment_live,(SELECT amount FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_amount FROM pass_orders p WHERE p.student_id=? ORDER BY p.created DESC",(ident,))]

@app.get('/api/student/passes')
def student_passes():
    with db() as c:
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        orders=order_rows(c,account['id'])
        for order in orders:
            order['cash_receipt']=cash_receipts.summary(c,order['id'])
        return jsonify(orders=orders,manual_receipts=manual_receipt_rows(c,account['id']),manual_transactions=accounting.student_manual_entries(c,account['id']),bank_test_allowed=not account['guest_trial'] and bank_test_allowed(c,account['id']))

def manual_receipt_rows(c, owner, include_voided=False):
    sql="SELECT id,buyer,paid_on,item,amount,method,issued_at,issuer,voided_at,order_id,order_number FROM manual_payment_receipts WHERE student_id=?"
    if not include_voided: sql+=" AND order_id IS NULL"
    if not include_voided: sql+=" AND voided_at IS NULL"
    return [dict(r) for r in c.execute(sql+" ORDER BY issued_at DESC,id DESC",(owner,))]

@app.get('/api/admin/manual-receipts')
def admin_manual_receipts():
    if not auth(): return error('Teacher login required.',403)
    owner=request.args.get('owner','')
    with db() as c:
        if 'search' in request.args:
            if review_request() or session.get('review_scope'): return error('Teacher access required.',403)
            query=request.args.get('search','').strip()[:100]
            rows=[] if not query else [dict(r) for r in c.execute("""SELECT r.id,r.student_id,r.buyer,r.paid_on,r.item,r.amount,r.order_number,r.voided_at,s.name AS student_name
                FROM manual_payment_receipts r JOIN students s ON s.id=r.student_id
                WHERE instr(lower(COALESCE(r.buyer,'')||' '||COALESCE(r.item,'')||' '||COALESCE(r.order_number,'')||' '||r.id||' '||s.name||' '||r.paid_on||' '||r.amount),lower(?))>0
                ORDER BY r.issued_at DESC LIMIT 25""",(query,))]
            response=jsonify(receipts=rows);response.headers['Cache-Control']='private, no-store';return response
        if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('학생을 찾을 수 없습니다.',404)
        response=jsonify(receipts=manual_receipt_rows(c,owner,True))
        response.headers['Cache-Control']='private, no-store'
        return response

@app.post('/api/admin/manual-receipts')
def admin_issue_manual_receipt():
    if not auth(): return error('Teacher login required.',403)
    try:
        x=body(); action=x.get('action','issue'); owner=x.get('owner')
        if not isinstance(owner,str) or not owner or len(owner)>200: return error('학생을 확인해 주세요.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=c.execute('SELECT name FROM students WHERE id=?',(owner,)).fetchone()
            if not account: return error('학생을 찾을 수 없습니다.',404)
            if action=='void':
                ident=x.get('id')
                if not isinstance(ident,str) or c.execute('UPDATE manual_payment_receipts SET voided_at=? WHERE id=? AND student_id=? AND order_id IS NULL AND voided_at IS NULL',(time.time(),ident,owner)).rowcount!=1:
                    return error('발행된 영수증을 찾을 수 없습니다.',404)
                c.commit()
                return jsonify(ok=True,receipts=manual_receipt_rows(c,owner,True))
            if action!='issue' or x.get('confirmed') is not True: return error('실제 수납 사실을 확인해 주세요.')
            buyer=x.get('buyer'); item=x.get('item'); paid=x.get('paid_on'); method=x.get('method'); amount=x.get('amount'); request_id=x.get('request_id')
            if not isinstance(buyer,str) or not 1<=len(buyer.strip())<=100 or not isinstance(item,str) or not 1<=len(item.strip())<=160 or type(amount) is not int or not 1<=amount<=100000000 or method not in ('계좌이체','카드결제','현금','기타') or not isinstance(paid,str) or len(paid)!=10 or not isinstance(request_id,str) or not re.fullmatch(r'[a-zA-Z0-9-]{16,100}',request_id):
                return error('영수증 입력 내용을 확인해 주세요.')
            day=date.fromisoformat(paid)
            if day.isoformat()!=paid or day>now().date(): return error('결제일은 오늘 또는 이전 날짜여야 합니다.')
            prior=c.execute('SELECT * FROM manual_payment_receipts WHERE request_id=?',(request_id,)).fetchone()
            if prior:
                if prior['student_id']!=owner or prior['buyer']!=buyer.strip() or prior['item']!=item.strip() or prior['paid_on']!=paid or prior['amount']!=amount or prior['method']!=method or prior['voided_at'] is not None:
                    return error('발행 요청을 다시 확인해 주세요.',409)
                ident=prior['id']
            else:
                ident='MR-'+now().strftime('%Y%m%d')+'-'+secrets.token_hex(6).upper()
                issuer=json.dumps([r for r in public_business_details() if r['label'] in ('상호명','사업자등록번호','전화번호','사업장 주소','이메일')]+[{'label':'카카오톡','value':'blissful_English'},{'label':'인스타그램','value':'@blissful_studio_190'}],ensure_ascii=False)
                c.execute('INSERT INTO manual_payment_receipts(id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,owner,buyer.strip(),paid,item.strip(),amount,method,time.time(),issuer,request_id))
            c.commit()
            return jsonify(ok=True,id=ident,receipts=manual_receipt_rows(c,owner,True))
    except (ValueError,TypeError,OverflowError): return error('영수증 입력 내용을 확인해 주세요.')

@app.post('/api/student/order-receipts')
def student_order_receipt():
    """Persist the first genuine payment receipt; previews and reprints reuse its data."""
    try:
        x=body(); ident=x.get('id')
        if not isinstance(ident,str) or not ident or len(ident)>150: return error('주문을 확인해 주세요.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=student(c)
            if not account: return error('로그인해 주세요.',401)
            row=c.execute("SELECT * FROM manual_payment_receipts WHERE order_id=? AND student_id=?",(ident,account['id'])).fetchone()
            if not row:
                order=c.execute("""SELECT p.*,a.paid_at,a.method AS payment_detail,a.live AS payment_live FROM pass_orders p
                    LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.id=? AND p.student_id=?""",(ident,account['id'])).fetchone()
                if not order or order['status']!='paid' or order['amount']<=0 or order['payment_live']==0:
                    return error('발행 가능한 영수증을 찾을 수 없습니다.',404)
                if order['payment_live']!=1 and not (order['paymentKey'] or (order['payment_method']=='bank' and order['bank_reference'])):
                    return error('실제 결제 확인이 필요합니다.',409)
                stamp=now()
                day=datetime.fromtimestamp(order['paid_at'] or order['created'],stamp.tzinfo).date().isoformat()
                raw_method='Bank transfer' if order['payment_method']=='bank' else order['payment_detail']
                method={'Card':'카드결제','Bank transfer':'계좌이체','Cash':'현금','Other':'기타','Virtual account':'가상계좌','Mobile phone':'휴대폰결제','Easy pay':'간편결제','카드':'카드결제','휴대폰':'휴대폰결제','간편결제':'간편결제'}.get(raw_method,raw_method or '결제수단 기록 없음')
                item=('1원 결제 테스트 수강권 · 실제 수업 예약 불가' if order['amount']==1 else '영어 수업')+' '+str(order['duration'])+'분 × '+str(order['quantity'])+'회'
                rid='PR-'+stamp.strftime('%Y%m%d')+'-'+secrets.token_hex(6).upper()
                display=order['display_number'] or ('BES-'+ident[-12:].upper() if re.fullmatch(r'(?:bank|bundle)_[a-fA-F0-9]{32}',ident) else ident)
                issuer=json.dumps([r for r in public_business_details() if r['label'] in ('상호명','사업자등록번호','전화번호','사업장 주소','이메일')]+[{'label':'카카오톡','value':'blissful_English'},{'label':'인스타그램','value':'@blissful_studio_190'}],ensure_ascii=False)
                c.execute("""INSERT INTO manual_payment_receipts(id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id,order_id,order_number)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(rid,account['id'],account['name'],day,item,order['amount'],method,stamp.timestamp(),issuer,'order-receipt:'+rid,ident,display))
                row=c.execute('SELECT * FROM manual_payment_receipts WHERE id=?',(rid,)).fetchone()
            receipt={k:row[k] for k in ('id','buyer','paid_on','item','amount','method','issued_at','issuer','voided_at','order_id','order_number')}
            c.commit()
        response=jsonify(receipt=receipt)
        response.headers['Cache-Control']='private, no-store'
        return response
    except (ValueError,TypeError,OverflowError): return error('영수증 내용을 확인해 주세요.')

@app.get('/api/student/bank-order/status')
def student_bank_order_status():
    ident=request.args.get('id','')
    if not ident or len(ident)>100: return error('주문을 확인해 주세요.')
    with db() as c:
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        order=c.execute("SELECT id,status,bank_auto,bank_depositor,created,amount,duration,quantity,bank_cancel_requested_at FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
        if not order: return error('주문을 찾을 수 없습니다.',404)
        response=jsonify(order=dict(order))
        response.headers['Cache-Control']='no-store'
        return response

@app.post('/api/student/bank-order/cancel-request')
def student_bank_order_cancel_request():
    if not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope'):
        return error('정식 운영 주문에서만 취소를 요청할 수 있습니다.',403)
    x=body(); ident=x.get('id')
    if not isinstance(ident,str) or not ident or len(ident)>100 or x.get('not_transferred') is not True:
        return error('입금하지 않은 주문인지 확인해 주세요.')
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        order=c.execute("SELECT status,bank_cancel_requested_at FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
        if not order: return error('주문을 찾을 수 없습니다.',404)
        if order['status']!='bank_pending': return error('이미 처리된 주문입니다. 충전 내역을 확인해 주세요.',409)
        # A transfer can be in flight even if the student reports no deposit.
        # Keep the order matchable until staff verify the bank ledger.
        c.execute("UPDATE pass_orders SET bank_cancel_requested_at=COALESCE(bank_cancel_requested_at,?) WHERE id=? AND status='bank_pending'",(time.time(),ident))
        c.commit()
    return jsonify(ok=True)

@app.post('/api/student/bank-order/delete')
def student_bank_order_delete():
    # Immediate soft-cancel: retain order history and reconciliation ambiguity.
    if not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope'):
        return error('정식 운영 주문에서만 삭제할 수 있습니다.',403)
    x=body(); ident=x.get('id')
    if not isinstance(ident,str) or not ident or len(ident)>100:
        return error('주문을 확인해 주세요.')
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        order=c.execute("SELECT status,bank_reference FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
        if not order: return error('주문을 찾을 수 없습니다.',404)
        if order['status']=='bank_rejected': return jsonify(ok=True,status='bank_rejected')
        if order['status']!='bank_pending' or order['bank_reference'] or c.execute("SELECT 1 FROM accounting_payments WHERE order_id=?",(ident,)).fetchone():
            return error('이미 결제되었거나 처리된 주문은 삭제할 수 없습니다.',409)
        c.execute("UPDATE pass_orders SET status='bank_rejected',remaining=0,bank_cancel_requested_at=COALESCE(bank_cancel_requested_at,?) WHERE id=? AND status='bank_pending'",(time.time(),ident))
        cash_receipts.reject(c,ident)
        c.commit()
    return jsonify(ok=True,status='bank_rejected')

@app.post('/api/student/card-order/delete')
def student_card_order_delete():
    if not card_request_enabled(): return error('정식 운영 주문에서만 삭제할 수 있습니다.',403)
    ident=body().get('id')
    if not isinstance(ident,str) or not ident: return error('주문을 확인해 주세요.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        row=c.execute("SELECT status FROM pass_orders WHERE id=? AND student_id=? AND payment_method='card'",(ident,account['id'])).fetchone()
        if not row: return error('주문을 찾을 수 없습니다.',404)
        if row['status']=='card_cancelled': return jsonify(ok=True,status='card_cancelled')
        if row['status']!='card_pending' or c.execute("SELECT 1 FROM accounting_payments WHERE order_id=?",(ident,)).fetchone():
            return error('이미 결제되었거나 처리된 주문입니다.',409)
        c.execute("UPDATE pass_orders SET status='card_cancelled',remaining=0 WHERE id=?",(ident,))
        c.commit()
    return jsonify(ok=True,status='card_cancelled')

@app.post('/api/student/bank-order/depositor')
def student_bank_order_depositor():
    if not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope'):
        return error('정식 운영 주문에서만 수정할 수 있습니다.',403)
    x=body(); ident=x.get('id'); raw=x.get('depositor')
    if not isinstance(ident,str) or not isinstance(raw,str): return error('입금자명을 입력해 주세요.')
    name=bank_display_name(raw)
    if not 1<=len(name)<=60 or any(unicodedata.category(ch).startswith('C') for ch in name):
        return error('입금자명을 확인해 주세요.')
    token=os.environ.get('BANKAPI_RELAY_TOKEN','').strip()
    if len(token)<32: return error('현재 입금 확인 설정을 점검 중입니다.',503)
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        order=c.execute("SELECT * FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
        if not order: return error('주문을 찾을 수 없습니다.',404)
        if order['status']!='bank_pending' or order['bank_auto']!=1 or time.time()>order['created']+86400:
            return error('입금 확인 대기 중인 24시간 이내 주문만 수정할 수 있습니다.',409)
        old=bank_display_name(order['bank_depositor'])
        if old==name: return jsonify(ok=True,depositor=name)
        if bank_match_name(old)==bank_match_name(name):
            c.execute("UPDATE pass_orders SET bank_depositor=? WHERE id=? AND status='bank_pending'",(name,ident))
            c.commit()
            return jsonify(ok=True,depositor=name)
        keys=bank_name_keys(name,token)
        for prior in c.execute("SELECT p.*,a.paid_at,a.live AS paid_live FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.id<>? AND p.payment_method='bank' AND p.amount=? AND (p.status='bank_pending' OR p.created>=?)",(ident,order['amount'],time.time()-86400)):
            current_match=bank_match_name(prior['bank_depositor'])==bank_match_name(name)
            history={r[0] for r in c.execute('SELECT digest FROM bankapi_prior_names WHERE order_id=?',(prior['id'],))}
            historical_match=bank_history_matches(history,keys)
            if prior['student_id']==account['id'] and prior['status']=='bank_rejected' and not prior['bank_reference'] and prior['paid_at'] is None: continue
            if current_match and bank_confirmed_predecessor(prior,account['id'],order['created']): continue
            if current_match or historical_match:
                return error('입금 확인이 겹칠 수 있는 다른 주문이 있습니다. 고객센터에 문의해 주세요.',409)
        if old:
            c.execute('INSERT OR IGNORE INTO bankapi_prior_names VALUES(?,?)',(ident,bank_name_keys(old,token)[0]))
        c.execute('UPDATE pass_orders SET bank_depositor=? WHERE id=? AND status=?',(name,ident,'bank_pending'))
        c.commit()
    return jsonify(ok=True,depositor=name)

@app.post('/api/student/test-cash-receipt')
def student_test_cash_receipt():
    # Explicitly requested receipt for an already settled, authorized 1-won test.
    # Never bulk backfill or retry a provider mutation that might have succeeded.
    if not cash_receipts_enabled(): return error('현금영수증 발급을 이용할 수 없습니다.',503)
    x=body(); ident=x.get('id')
    if not isinstance(ident,str) or not ident: return error('주문을 확인해 주세요.')
    try: selected=cash_receipts.choice(x,1)
    except ValueError as e: return error(str(e))
    if selected is None: return error('현금영수증 발급 유형과 번호를 입력해 주세요.')
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        if not bank_test_allowed(c,account['id']): return error('테스트 계정에서만 이용할 수 있습니다.',403)
        order=c.execute("""SELECT p.id FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
            WHERE p.id=? AND p.student_id=? AND p.amount=1 AND p.status='paid' AND p.payment_method='bank'
            AND p.bank_reference LIKE 'bankapi:%'""",(ident,account['id'])).fetchone()
        if not order: return error('결제 완료된 테스트 주문을 찾을 수 없습니다.',404)
        if cash_receipts.summary(c,ident): return error('이미 발급 요청한 주문입니다. 발급 상태를 확인해 주세요.',409)
        cash_receipts.remember(c,ident,selected)
        cash_receipts.queue(c,ident)
        c.commit()
    process_cash_receipt_queue()
    with db(DB) as c: return jsonify(ok=True,cash_receipt=cash_receipts.summary(c,ident))

@app.post('/api/admin/cash-receipt')
def admin_cash_receipt():
    if not auth(): return error('관리자 로그인 후 이용해 주세요.',403)
    if STAGING or REVIEW_MODE or review_request(): return error('정식 운영에서만 발급할 수 있습니다.',403)
    x=body(); ident=x.get('id'); action=x.get('action')
    if not isinstance(ident,str) or not ident or len(ident)>200 or action not in ('issue','record_external') or x.get('verified') is not True:
        return error('실제 결제 및 현금영수증 발급 정보를 확인해 주세요.')
    if action=='issue' and not cash_receipts_enabled():
        return error('페이싱크 발급 연동을 이용할 수 없습니다. 홈택스 발급 후 기록은 가능합니다.',503)
    try:
        with db(DB) as c:
            c.execute('BEGIN IMMEDIATE')
            order=c.execute("""SELECT p.* FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
                WHERE p.id=? AND p.amount>0 AND p.status='paid' AND p.payment_method='bank'""",(ident,)).fetchone()
            if not order: return error('실제 결제가 확인된 계좌이체 주문만 처리할 수 있습니다.',409)
            kind=x.get('cash_receipt_type')
            if kind not in ('personal','corporate','self'): return error('발급 유형을 선택해 주세요.')
            if action=='issue':
                if not order['bank_reference']: return error('입금 확인 기록이 필요합니다.',409)
                selected=('PERSONAL','',1) if kind=='self' else cash_receipts.choice(x,order['amount'])
                cash_receipts.manual_request(c,ident,selected)
            else:
                approval=x.get('approval')
                if not isinstance(approval,str): return error('실제 국세청 승인번호를 입력해 주세요.')
                cash_receipts.record_external(c,ident,'CORPORATE' if kind=='corporate' else 'PERSONAL',approval.strip(),kind=='self')
            c.commit()
        if action=='issue': process_cash_receipt_queue()
        with db(DB) as c: return jsonify(ok=True,cash_receipt=cash_receipts.summary(c,ident))
    except (ValueError,TypeError) as e: return error(str(e),409)

@app.get('/api/student/cash-receipt/<ident>')
def student_cash_receipt(ident):
    if not cash_receipts_enabled(): return error('현금영수증을 확인할 수 없습니다.',403)
    with db(DB) as c:
        account=student(c)
        if not account: return error('로그인해 주세요.',401)
        if not c.execute('SELECT 1 FROM pass_orders WHERE id=? AND student_id=?',(ident,account['id'])).fetchone(): return error('현금영수증을 찾을 수 없습니다.',404)
        try: url=cash_receipts.document(c,ident)
        except Exception: url=None
        if not url: return error('현금영수증 발급 상태를 확인해 주세요.',409)
        response=jsonify(url=url);response.headers['Cache-Control']='private, no-store';return response

def study_certificate_date(stamp):
    return datetime.fromtimestamp(stamp,KST).date().isoformat()

@app.get('/api/student/certificates')
def student_certificates():
    # Only the authenticated member's real production records can be certified.
    if not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope'):
        return error('정식 운영에서만 증빙서류를 발급할 수 있습니다.',403)
    with db(DB) as c:
        account=student(c)
        if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',401)
        current=now(); today=current.date()
        orders=[r for r in order_rows(c,account['id']) if r['status']=='paid' and r['amount']>1 and r['payment_live']==1 and r['paid_at'] and r['expires_at'] and r['paid_at']<=current.timestamp() and r['expires_at']>=r['paid_at']]
        def result(**data):
            response=jsonify(**data)
            response.headers['Cache-Control']='private, no-store'
            return response
        ident=request.args.get('order','')
        requested_start=request.args.get('start',''); requested_end=request.args.get('end','')
        period=bool(requested_start or requested_end)
        if not ident and not period:
            return result(today=today.isoformat(),orders=[dict(id=r['id'],duration=r['duration'],quantity=r['quantity'],start=study_certificate_date(r['paid_at']),end=study_certificate_date(r['expires_at'])) for r in orders])
        if period:
            try:
                start_date=date.fromisoformat(requested_start); end_date=date.fromisoformat(requested_end)
                if start_date>end_date: raise ValueError()
            except (ValueError,TypeError): return error('유효한 수강기간을 선택해 주세요.',400)
            start=start_date.isoformat(); end=end_date.isoformat()
            if not orders or start<min(study_certificate_date(r['paid_at']) for r in orders) or end>max(study_certificate_date(r['expires_at']) for r in orders):
                return error('등록된 수강기간 안에서 선택해 주세요.',400)
            selected_orders=[r for r in orders if study_certificate_date(r['paid_at'])<=end and study_certificate_date(r['expires_at'])>=start]
            if not selected_orders: return error('선택 기간에 등록된 수강권이 없습니다.',404)
            intervals=sorted((max(start,study_certificate_date(r['paid_at'])),min(end,study_certificate_date(r['expires_at']))) for r in selected_orders)
            covered=date.fromisoformat(start)-timedelta(days=1)
            for left,right in intervals:
                if date.fromisoformat(left)>covered+timedelta(days=1): return error('등록되지 않은 기간이 포함되어 있습니다.',400)
                covered=max(covered,date.fromisoformat(right))
            if covered<end_date: return error('등록되지 않은 기간이 포함되어 있습니다.',400)
            order=selected_orders[0]
            eligible_ids={r['id'] for r in selected_orders}
        else:
            order=next((r for r in orders if r['id']==ident),None)
            if not order: return error('발급 가능한 결제 완료 수강권을 선택해 주세요.',404)
            start=study_certificate_date(order['paid_at']); end=study_certificate_date(order['expires_at'])
            eligible_ids={ident}
        choice=request.args.get('attendance','0')
        if choice not in ('0','1'): return error('Invalid certificate option.',400)
        include_attendance=choice=='1'
        subject_options={'english':'','conversation':'일상 영어회화 (English Conversation)','business':'비즈니스 영어 (Business English)','exam':'공인 영어시험 대비 (English Proficiency Test Preparation)','other':''}
        subject=request.args.get('subject','english')
        if subject not in subject_options: return error('수강과목을 선택해 주세요.',400)
        detail=subject_options[subject]
        if subject=='other':
            detail=request.args.get('subject_detail','').strip()
            if not 1<=len(detail)<=60 or any(unicodedata.category(ch).startswith('C') for ch in detail):
                return error('영어 수업의 세부 과목을 60자 이내로 입력해 주세요.',400)
        common=dict(name=account['name'],issued=today.isoformat(),issuer=[item for item in public_business_details() if item['label']!='대표자명'],instructor='Karen',course='영어 (English)',subject_detail=detail,start=start,end=end,duration=order['duration'],quantity=order['quantity'],order=ident,include_attendance=include_attendance)
        if period:
            common.update(duration=None,quantity=None,order=None,registered_count=None,period=True)
        if not include_attendance and not period:
            return result(**common)
        lessons=[]
        for row in c.execute("SELECT date,start,end,duration,status,pass_order,pass_allocations FROM bookings WHERE student_id=? AND date BETWEEN ? AND ? AND status IN ('paid','no_show') ORDER BY date,start,id",(account['id'],start,end)):
            try:
                if datetime.fromisoformat(row['date']+'T'+row['end']).replace(tzinfo=KST)>current: continue
                allocations=json.loads(row['pass_allocations']) if row['pass_allocations'] else [[row['pass_order'],1]]
                if not isinstance(allocations,list): raise ValueError()
                share=sum(float(part[1]) for part in allocations if isinstance(part,list) and len(part)==2 and part[0] in eligible_ids)
                if share not in (0.5,1): continue
            except (ValueError,TypeError,OverflowError): continue
            lessons.append(dict(date=row['date'],start=row['start'],end=row['end'],duration=row['duration'],attended=row['status']=='paid',share=share))
        if period:
            common['registered_count']=len(lessons)
        if not include_attendance:
            return result(**common)
        attended=sum(1 for row in lessons if row['attended'])
        minutes=sum(row['duration'] for row in lessons if row['attended'])
        return result(**common,scheduled=len(lessons),attended=attended,absent=len(lessons)-attended,minutes=minutes,rate=round(attended*100/len(lessons),1) if lessons else None,split=any(row['share']<1 for row in lessons))


@app.post('/api/admin/lesson-note-draft')
def admin_lesson_note_draft():
    if not auth(): return error('관리자 로그인 후 이용해 주세요.',403)
    try:
        x=body(); action=x.get('action','get')
        if action not in ('get','save','version'): return error('Invalid draft action.',400)
        owner=studio_text(x,'owner',100); booking=studio_text(x,'booking',100)
        with db(DB) as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
            valid=c.execute("SELECT 1 FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')",(booking,owner)).fetchone()
            if not valid and not any(n.get('historical') is True and n.get('booking')==booking for n in studio_read(c,'note',owner)): return error('Lesson not found.',404)
            c.execute('DELETE FROM lesson_note_drafts WHERE updated<?',(time.time()-30*86400,))
            latest=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 1',(owner,booking)).fetchone()
            current=latest['id'] if latest else 0
            if action=='save':
                if type(x.get('expected')) is not int or x['expected']!=current: return error('다른 창의 초안이 변경되었습니다. 수정 기록을 확인해 주세요.',409)
                draft=x.get('draft')
                if not isinstance(draft,dict): return error('Invalid draft.',400)
                data={k:studio_text(draft,k,n,required=False) for k,n in [('title',160),('text',8000),('hw_previous',4000),('hw_today',4000)]}
                data['rich']=clean_rich(draft.get('rich'))
                payload=json.dumps(data,ensure_ascii=False)
                if not latest or payload!=latest['payload']:
                    current=c.execute('INSERT INTO lesson_note_drafts(owner,booking,payload,updated) VALUES(?,?,?,?)',(owner,booking,payload,time.time())).lastrowid
                    c.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=? AND id NOT IN (SELECT id FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 5)',(owner,booking,owner,booking))
                latest=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE id=?',(current,)).fetchone()
            elif action=='version':
                revision=x.get('version')
                if type(revision) is not int: return error('Invalid version.',400)
                row=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE id=? AND owner=? AND booking=?',(revision,owner,booking)).fetchone()
                if not row: return error('초안 기록이 없습니다.',404)
                c.commit()
                response=jsonify(version=row['id'],draft=json.loads(row['payload']),updated=row['updated'])
                response.headers['Cache-Control']='private, no-store'
                return response
            history=[dict(z) for z in c.execute('SELECT id,updated FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC',(owner,booking))]
            c.commit()
            response=jsonify(version=current,draft=json.loads(latest['payload']) if latest else None,history=history)
            response.headers['Cache-Control']='private, no-store'
            return response
    except (ValueError,TypeError): return error('초안 내용을 확인해 주세요.',400)

def calendar_subscription_signature(nonce):
    return hmac.new(SESSION_KEY.encode(),('student-calendar-v1:'+nonce).encode(),hashlib.sha256).hexdigest()

@app.post('/api/student/calendar-subscription')
def student_calendar_subscription():
    if not PUBLIC or STAGING or REVIEW_MODE or review_request() or session.get('review_scope') or not SESSION_KEY:
        return error('정식 회원 계정에서 이용할 수 있습니다.',403)
    action=body().get('action','get')
    if action not in ('get','revoke'): return error('Invalid request.',400)
    with db(DB) as c:
        account=student(c)
        if not account or account['guest_trial']: return error('회원 로그인 후 이용해 주세요.',401)
        if action=='revoke':
            c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(account['id'],))
            response=jsonify(path=None)
        else:
            c.execute('INSERT OR IGNORE INTO student_calendar_subscriptions(owner,nonce) VALUES(?,?)',(account['id'],secrets.token_urlsafe(32)))
            subscription=c.execute('SELECT nonce,last_fetched FROM student_calendar_subscriptions WHERE owner=?',(account['id'],)).fetchone()
            nonce=subscription['nonce']
            path='/calendar/subscription/'+nonce+'.'+calendar_subscription_signature(nonce)+'.ics'
            response=jsonify(path=path,url=BASE_URL+path,last_fetched=subscription['last_fetched'])
        response.headers['Cache-Control']='private, no-store'
        return response

@app.get('/calendar/subscription/<token>.ics')
def student_calendar_feed(token):
    if not PUBLIC or STAGING or REVIEW_MODE or not SESSION_KEY: abort(404)
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}\.[a-f0-9]{64}',token): abort(404)
    nonce,signature=token.split('.')
    if not hmac.compare_digest(signature,calendar_subscription_signature(nonce)): abort(404)
    with db(DB) as c:
        owner=c.execute("SELECT sc.owner FROM student_calendar_subscriptions sc JOIN students s ON s.id=sc.owner WHERE sc.nonce=? AND s.verified=1 AND substr(s.id,1,11)!='trialguest_'",(nonce,)).fetchone()
        if not owner: abort(404)
        rows=c.execute("""SELECT b.id,b.date,b.start,b.end,b.status,b.created, COALESCE(e.revision,0) AS revision, COALESCE(e.modified,b.created,0) AS modified
          FROM bookings b LEFT JOIN (SELECT booking_id,COUNT(*) AS revision,MAX(created) AS modified FROM booking_events WHERE student_id=? GROUP BY booking_id) e ON e.booking_id=b.id
          WHERE b.student_id=? AND b.status IN ('paid','demo','cancelled','no_show') AND b.date>=? ORDER BY b.date,b.start,b.id""",(owner['owner'],owner['owner'],(now().date()-timedelta(days=30)).isoformat())).fetchall()
        # HEAD checks are not evidence of a calendar actually fetching the feed.
        if request.method=='GET': c.execute('UPDATE student_calendar_subscriptions SET last_fetched=? WHERE nonce=?',(time.time(),nonce))
        def stamp(day,clock):
            return datetime.fromisoformat(day+'T'+clock).strftime('%Y%m%dT%H%M%S')
        lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Blissful English Studio//Student calendar//EN','CALSCALE:GREGORIAN','METHOD:PUBLISH','X-WR-CALNAME:Blissful English Studio','X-WR-TIMEZONE:Asia/Seoul','REFRESH-INTERVAL;VALUE=DURATION:PT1H','X-PUBLISHED-TTL:PT1H',
            'BEGIN:VTIMEZONE','TZID:Asia/Seoul','BEGIN:STANDARD','DTSTART:19700101T000000','TZOFFSETFROM:+0900','TZOFFSETTO:+0900','TZNAME:KST','END:STANDARD','END:VTIMEZONE']
        for row in rows:
            try:
                start=stamp(row['date'],row['start']); end=stamp(row['date'],row['end'])
                created=datetime.fromtimestamp(row['created'] or 0,timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                modified=datetime.fromtimestamp(max(row['modified'],row['created'] or 0),timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            except (ValueError,TypeError,OverflowError): continue
            uid=hashlib.sha256(('calendar:'+row['id']).encode()).hexdigest()+'@blissful-studio'
            status='CANCELLED' if row['status'] in ('cancelled','no_show') else 'CONFIRMED'
            lines.extend(['BEGIN:VEVENT','UID:'+uid,'DTSTAMP:'+modified,'CREATED:'+created,'LAST-MODIFIED:'+modified,'SEQUENCE:'+str(row['revision']),'DTSTART;TZID=Asia/Seoul:'+start,'DTEND;TZID=Asia/Seoul:'+end,'SUMMARY:Blissful English Studio - English lesson','STATUS:'+status,'END:VEVENT'])
        lines.append('END:VCALENDAR')
        response=Response('\r\n'.join(lines)+'\r\n',content_type='text/calendar; charset=utf-8')
        response.headers.update({'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow','Content-Disposition':'inline; filename="blissful-lessons.ics"'})
        return response

@app.post('/api/passes/purchase')
def purchase():
    # No simulated purchases, including staging and local server development.
    try:
        x=body(); method=x.get('method','toss'); bank=method=='bank'; card=method=='card'
        if method not in ('toss','bank','card'): return error('결제 방법을 선택해 주세요.')
        if bank and not bank_enabled(): return error('계좌이체 결제를 이용할 수 없습니다.',503)
        if bank and x.get('order_before_transfer') is not True: return error('페이지를 새로고침하고 주문을 먼저 접수해 주세요.',409)
        if card and not card_request_enabled(): return error('카드결제 주문 접수를 이용할 수 없습니다.',503)
        if not bank and not card and not checkout_enabled(): return error('온라인 결제를 아직 이용할 수 없습니다.',503)
        depositor=str(x.get('depositor','')).strip() if bank else ''
        if bank and not 1<=len(depositor)<=60: return error('입금자명을 입력해 주세요.')
        n=int(x.get('duration',0)); q=int(x.get('quantity',0))
        test_pass=x.get('bank_test_pass') is True
        if test_pass and (not bank or n not in (25,50,100) or q!=4): return error('테스트 수강권을 확인해 주세요.')
        if (n,q) not in BUNDLE_PRICES: return error('수강권을 선택해 주세요.')
        with db() as c:
            account=student(c)
            if not account: return error('로그인해 주세요.',401)
            if account['guest_trial'] and (n,q)!=(50,1): return error('비회원은 50분 체험 수강권만 구매할 수 있습니다.',403)
            if x.get('policy_version')!=POLICY_VERSION or x.get('accept') is not True or account['policy_version']!=POLICY_VERSION: return error('이용약관과 환불규정에 동의해 주세요.',403)
            ident=('bank_' if bank else 'card_' if card else 'bundle_')+secrets.token_hex(16); cust=None if bank or card else 'customer_'+secrets.token_hex(16); amount=1 if test_pass else BUNDLE_PRICES[n,q]; status='bank_pending' if bank else 'card_pending' if card else 'pending'
            c.execute('BEGIN IMMEDIATE')
            current=student(c)
            if not current or current['id']!=account['id']: return error('다시 로그인해 주세요.',401)
            if test_pass and (current['guest_trial'] or not bank_test_allowed(c,current['id'])): return error('관리자가 허용한 테스트 계정만 구매할 수 있습니다.',403)
            receipt_choice=cash_receipts.choice(x,amount) if bank and cash_receipts_enabled() else None
            if card:
                existing_card=c.execute("SELECT * FROM pass_orders WHERE student_id=? AND status='card_pending' AND payment_method='card' AND duration=? AND quantity=? AND amount=?",(current['id'],n,q,amount)).fetchone()
                if existing_card: return jsonify(id=existing_card['id'],amount=amount,status='card_pending',payment_method='card',created=existing_card['created'])
            if bank:
                existing_bank=c.execute("SELECT * FROM pass_orders WHERE student_id=? AND status='bank_pending'",(current['id'],)).fetchone()
                if existing_bank:
                    if existing_bank['bank_auto']==1 and existing_bank['amount']==amount and existing_bank['duration']==n and existing_bank['quantity']==q and bank_match_name(existing_bank['bank_depositor'])==bank_match_name(depositor):
                        if cash_receipts_enabled() and 'cash_receipt_type' in x:
                            c.execute("DELETE FROM bank_cash_receipts WHERE order_id=? AND status='waiting_payment'",(existing_bank['id'],))
                            cash_receipts.remember(c,existing_bank['id'],receipt_choice)
                            c.commit()
                        return jsonify(id=existing_bank['id'],amount=existing_bank['amount'],status='bank_pending',bankAccount=BANK_ACCOUNT,bank_auto=existing_bank['bank_auto'],bank_depositor=existing_bank['bank_depositor'],created=existing_bank['created'])
                    return error('입금 확인 대기 중인 주문이 있습니다. 기존 주문을 먼저 확인해 주세요.',409)
            if bank and bank_auto_enabled():
                # A completed, verified payment for this member does not block a
                # new order. Unresolved/cross-member collisions still fail closed.
                keys=bank_name_keys(depositor,os.environ.get('BANKAPI_RELAY_TOKEN','').strip())
                for prior in c.execute("SELECT p.*,a.paid_at,a.live AS paid_live FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.payment_method='bank' AND p.amount=? AND (p.status='bank_pending' OR p.created>=?)",(amount,time.time()-86400)):
                    current_match=bank_match_name(prior['bank_depositor'])==bank_match_name(depositor)
                    history={r[0] for r in c.execute('SELECT digest FROM bankapi_prior_names WHERE order_id=?',(prior['id'],))}
                    historical_match=bank_history_matches(history,keys)
                    if prior['student_id']==current['id'] and prior['status']=='bank_rejected' and not prior['bank_reference'] and prior['paid_at'] is None: continue
                    if current_match and bank_confirmed_predecessor(prior,current['id'],time.time()): continue
                    if current_match or historical_match:
                        return error('입금 확인이 겹칠 수 있는 다른 주문이 있습니다. 고객센터에 문의해 주세요.',409)
            if q==1:
                if not review_request():
                    if not current['guest_trial'] and not current['phone_verified']: return error('체험 수강권 구매 전 휴대폰 인증을 완료해 주세요.',403)
                    try: phone=trial_phone(current['phone'])
                    except ValueError: return error('휴대폰 인증을 완료해 주세요.',403)
                    owner=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
                    fresh_guest=bool(GUEST_TRIAL_NO_SMS_ENABLED and current['guest_trial'] and not current['phone_verified'] and current['guest_contact_email'])
                    if not fresh_guest and (not owner or owner['student_id']!=current['id']): return error('휴대폰 번호 연결을 확인해 주세요.',403)
                    if fresh_guest and owner and owner['student_id']!=current['id']: return error('체험 신청 가능 여부는 고객센터에 문의해 주세요.',409)
                    # Older members may have purchased before phone verification was introduced. Block duplicate purchases, not automatic record disclosure.
                    for legacy in c.execute("SELECT DISTINCT s.phone FROM students s JOIN pass_orders p ON p.student_id=s.id WHERE s.id<>? AND p.status IN ('pending','bank_pending','card_pending','paid','demo','processing','review','refund_pending','refunded') AND p.amount>1",(current['id'],)):
                        try: same=trial_phone(legacy['phone'])==phone
                        except ValueError: same=False
                        if same: return error('체험 신청 가능 여부는 고객센터에 문의해 주세요.',409)
                if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND quantity IN (4,8) AND amount>1 AND status IN ('paid','demo','processing','review','refund_pending','refunded')",(current['id'],)).fetchone(): return error('체험 수강권은 정규 수강권 구매 전 신규 수강생에게만 제공됩니다.',409)
                if c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND (pass_order IS NULL OR pass_order NOT IN (SELECT id FROM pass_orders WHERE student_id=? AND quantity=1 AND amount=24000))",(current['id'],current['id'])).fetchone(): return error('체험 수강권은 신규 수강생에게만 제공됩니다.',409)
                existing=c.execute("SELECT * FROM pass_orders WHERE student_id=? AND quantity=1 AND amount=24000 AND status IN ('pending','bank_pending','card_pending','processing','review','paid','demo','refund_pending','refunded')",(account['id'],)).fetchone()
                if existing:
                    c.rollback()
                    if not bank and not card and existing['status']=='pending': return jsonify(id=existing['id'],amount=existing['amount'],status='pending',customerKey=existing['customerKey'])
                    return error('이미 체험 수강권을 구매했거나 확인 중입니다. 정규 수강권을 선택해 주세요.',409)
            created=now().timestamp()
            display_number=new_order_display_number(c,current['english_first_name'],current['english_last_name'],created)
            c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,customerKey,paymentKey,created,display_number) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,account['id'],n,q,0,amount,status,cust,None,created,display_number))
            if bank:
                c.execute("UPDATE pass_orders SET payment_method='bank',bank_depositor=?,bank_auto=? WHERE id=?",(depositor,1,ident))
                cash_receipts.remember(c,ident,receipt_choice)
            if card: c.execute("UPDATE pass_orders SET payment_method='card' WHERE id=?",(ident,))
            c.execute('INSERT INTO purchase_consents VALUES(?,?,?)',(ident,POLICY_VERSION,time.time()));c.commit()
        return jsonify(id=ident,amount=amount,status=status,customerKey=cust,payment_method=method,created=created,**({'bankAccount':BANK_ACCOUNT,'bank_auto':1,'bank_depositor':depositor} if bank else {}))
    except (ValueError,TypeError) as e: return error(str(e))

def checked_lesson_mode(value):
    if value not in ('in_person','online'): raise ValueError('수업 방식을 선택해 주세요.')
    return value

def checked_meet_url(value):
    value=str(value or '').strip()
    if not re.fullmatch(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}',value):
        raise ValueError('Google Meet 회의 링크를 입력해 주세요. (https://meet.google.com/xxx-xxxx-xxx)')
    return value

@app.post('/api/admin/meeting-link')
def admin_meeting_link():
    if not auth(): return error('Admin login required.',403)
    try:
        x=body(); ident=x.get('id'); url=checked_meet_url(x.get('url')) if x.get('url') else ''
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            if not admin_changeable(r) or r['lesson_mode']!='online': return error('예정된 온라인 수업만 수정할 수 있습니다.',409)
            c.execute('UPDATE bookings SET meeting_url=?,meeting_updated=CASE WHEN meeting_url<>? THEN ? ELSE meeting_updated END WHERE id=?',(url,url,time.time(),ident))
            c.commit()
        return jsonify(ok=True,meeting_url=url)
    except (ValueError,TypeError) as e: return error(str(e))

@app.post('/api/book')
def book():
    try:
        x=body(); d=parse_date(x.get('date','')); n=int(x.get('duration',0)); s=x.get('start',''); t=mins(s); focus=str(x.get('focus','')).strip()
        mode=checked_lesson_mode(x.get('lesson_mode','in_person'))
        requested_location=x.get('lesson_location')
        count=x.get('repeat_count',1)
        if type(count) is not int or not 1<=count<=13: return error('예약 횟수를 확인해 주세요.')
        if n not in VALID_DURATIONS or len(focus)>80: return error('Invalid lesson.')
        dates=[d+timedelta(weeks=i) for i in range(count)]
        locations={day:lesson_location(day,mode,requested_location) for day in dates}
        if dates[-1]>now().date()+timedelta(days=90): return error('90일 이내의 날짜만 예약할 수 있습니다.')
        with db() as c:
            account=student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN IMMEDIATE')
            account=student(c)
            if not account: c.rollback();return error('Please sign in.',401)
            if account['guest_trial'] and (n!=50 or count!=1): c.rollback();return error('비회원은 50분 체험 수업 1회만 예약할 수 있습니다.',403)
            expire(c)
            for day in dates:
                if s not in slots(c,day,n):
                    c.rollback();return error(f'{day} {s} 예약이 불가능합니다. 예약은 진행되지 않았습니다.',409)
            status='paid' if review_request() or real_pass_mode() else 'demo'; ids=[]; ts=now().timestamp(); trial_count=0
            try:
                for day in dates:
                    alloc=debit_pass(c,account['id'],n,status,lesson_end(day,s,n))
                    if n==50 and all(c.execute('SELECT 1 FROM pass_orders WHERE id=? AND quantity=1 AND duration=50 AND amount=24000',(oid,)).fetchone() for oid,_ in alloc): trial_count+=1
                    ident='lesson_'+secrets.token_hex(16)
                    c.execute('INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,status,created,student_id,pass_order,pass_allocations,lesson_mode,lesson_location) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,str(day),s,hm(t+n),n,0,account['name'],account['guest_contact_email'] or account['email'],account['phone'],focus or (account['guest_focus'] or ''),status,ts,account['id'],alloc[0][0],json.dumps(alloc),mode,locations[day]))
                    ids.append(ident)
            except ValueError:
                c.rollback();return error('수강권이 부족하거나 수업일에 유효하지 않습니다. 예약은 진행되지 않았습니다.',409)
            c.commit()
        return jsonify(id=ids[0],ids=ids,count=len(ids),status=status,trial_count=trial_count)
    except (ValueError,TypeError) as e: return error(str(e))

@app.post('/api/student/change')
def change_booking():
    try:
        x=body(); action=x.get('action'); ident=x.get('id')
        if action not in ('cancel','reschedule'): return error('Invalid action.')
        with db() as c:
            account=student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN IMMEDIATE');expire(c)
            r=c.execute('SELECT * FROM bookings WHERE id=? AND student_id=?',(ident,account['id'])).fetchone()
            if not r or not (cancellable(r) if action=='cancel' else changeable(r)): c.rollback();return error('Cancellation is allowed before the lesson starts; rescheduling requires at least 48 hours notice.',409)
            returned=0
            if action=='cancel':
                returned=1 if changeable(r) else (0 if r['duration']==25 else 0.5)
                if returned: refund_pass(c,r,returned)
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
            else:
                d=parse_date(x.get('date',''));s=x.get('start','');n=r['duration'];t=mins(s)
                if s not in slots(c,d,n,ident): c.rollback();return error('That time is no longer available.',409)
                if not allocations_valid(c,r,d,s): return error('New lesson must end before the original pass expiry.',409)
                mode=checked_lesson_mode(x.get('lesson_mode',r['lesson_mode']))
                c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_mode=?,lesson_location=?,meeting_url=CASE WHEN lesson_mode=? AND date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),s,hm(t+n),mode,lesson_location(d,mode,x.get('lesson_location')),mode,str(d),s,ident))
            c.commit()
        return jsonify(ok=True,pass_returned=returned)
    except (ValueError,TypeError) as e: return error(str(e))

def admin_changeable(r):
    return bool(r and r['student_id'] and r['duration'] in VALID_DURATIONS and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=KST)>now())

@app.get('/api/admin/booking-slots')
def admin_booking_slots():
    if not auth(): return error('Admin login required.',403)
    try:
        d=parse_date(request.args.get('date',''))
        with db() as c:
            expire(c)
            r=c.execute('SELECT * FROM bookings WHERE id=?',(request.args.get('id',''),)).fetchone()
            if not admin_changeable(r): return error('Only confirmed, future lessons can be changed.',409)
            return jsonify(slots=[s for s in slots(c,d,r['duration'],r['id'],lead=0) if allocations_valid(c,r,d,s)])
    except (ValueError,TypeError) as e: return error(str(e))

@app.post('/api/admin/booking-change')
def admin_booking_change():
    if not auth(): return error('Admin login required.',403)
    try:
        x=body(); action=x.get('action'); ident=x.get('id')
        if action not in ('cancel','reschedule') or not isinstance(ident,str): return error('Invalid booking change.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE');expire(c)
            r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            if not admin_changeable(r): return error('Only confirmed, future lessons can be changed.',409)
            if action=='cancel':
                if r['pass_order']:
                    refund_pass(c,r,1)
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
            else:
                d=parse_date(x.get('date','')); start=x.get('start',''); n=r['duration']; t=mins(start)
                if start not in slots(c,d,n,ident,lead=0): return error('That time is no longer available.',409)
                if not allocations_valid(c,r,d,start): return error('New lesson must end before the original pass expiry.',409)
                c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_location=?,meeting_url=CASE WHEN date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),start,hm(t+n),lesson_location(d,r['lesson_mode'],None if restricted_location(d) else r['lesson_location'] if r['lesson_mode']=='in_person' else None),str(d),start,ident))
            c.commit()
        return jsonify(ok=True,pass_returned=action=='cancel' and bool(r['pass_order']))
    except (ValueError,TypeError) as e: return error(str(e))

@app.get('/payment/success')
def payment_success():
    ident=request.args.get('orderId','');key=request.args.get('paymentKey','');amount=request.args.get('amount','')
    if not checkout_enabled() or not re.fullmatch(r'bundle_[0-9a-f]{32}',ident) or not key or len(key)>300 or not amount.isdigit(): return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result=failed')
    with db() as c:
        c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone(); account=student(c)
        if not r or not account or r['student_id']!=account['id'] or r['amount']!=int(amount): c.rollback();return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result=failed')
        if r['status']=='paid': c.rollback();return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result=paid&ref='+ident)
        if r['status']!='pending': c.rollback();return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result=review&ref='+ident)
        c.execute("UPDATE pass_orders SET status='processing',paymentKey=? WHERE id=?",(key,ident));c.commit()
    try:
        payload=json.dumps({'paymentKey':key,'orderId':ident,'amount':int(amount)}).encode();token=base64.b64encode(((REVIEW_SECRET if review_request() else SECRET)+':').encode()).decode()
        req=Request('https://api.tosspayments.com/v1/payments/confirm',data=payload,headers={'Authorization':'Basic '+token,'Content-Type':'application/json','Idempotency-Key':ident},method='POST')
        with urlopen(req,timeout=15) as response: result=json.load(response)
        paid=result.get('status')=='DONE' and result.get('orderId')==ident and result.get('totalAmount')==int(amount) and result.get('paymentKey')==key
        status='paid' if paid else 'review'
    except Exception: status='review'
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        changed=c.execute("UPDATE pass_orders SET status=?,remaining=CASE WHEN ?='paid' THEN quantity ELSE 0 END,expires_at=CASE WHEN ?='paid' THEN ? ELSE expires_at END WHERE id=? AND status='processing'",(status,status,status,expiry_at(r['duration'], trial=(r['quantity']==1 and r['duration']==50 and r['amount']==24000), quantity=r['quantity']),ident))
        if changed.rowcount and status=='paid':
            live=not review_request() and not STAGING and not REVIEW_MODE and CLIENT.startswith('live_') and SECRET.startswith('live_')
            method=str(result.get('method') or 'Unknown')[:60]
            c.execute("INSERT OR IGNORE INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,?,?)",(ident,time.time(),method,int(live)))
            if not review_request(): queue_content_notification(c,'payment_notice',ident,owner=r['student_id'])
        c.commit()
    return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result='+status+'&ref='+ident)
@app.get('/payment/fail')
def payment_fail():
    # A failed redirect does not grant passes.
    return redirect(('/review' if review_request() else ('/studio' if REVIEW_MODE else '/'))+'?result=failed')
def admin_student_display_names(c):
    rows=list(c.execute('SELECT id,name,birth_date FROM students'))
    def normalized(name): return ' '.join(unicodedata.normalize('NFKC',name or '').split()).lower()
    counts=defaultdict(int)
    for r in rows: counts[normalized(r['name'])]+=1
    result={}
    for r in rows:
        name=r['name'] or 'Student'; dob=r['birth_date'] or ''
        result[r['id']]=name+(' ('+(dob if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',dob) else 'DOB not provided')+')' if counts[normalized(r['name'])]>1 else '')
    return result

@app.get('/api/admin/records')
def records():
    if not auth(): return error('Incorrect admin key.',401)
    with db() as c:
        expire(c);names=admin_student_display_names(c);return jsonify(records=[dict(r,student_display_name=names.get(r['student_id'],r['name'])) for r in c.execute('SELECT id,date,start,end,duration,amount,name,email,phone,focus,reason,status,pass_order,student_id,lesson_mode,lesson_location,meeting_url FROM bookings ORDER BY date,start')])
@app.get('/api/admin/accounting')
def admin_accounting():
    if not auth(): return error('Admin login required.',403)
    try:
        current=now(); start,end=accounting.period(request.args.get('month',current.strftime('%Y-%m')),request.args.get('basis','month'),current.date())
        with db(DB) as c:
            c.execute('BEGIN')
            report=accounting.snapshot(c,start,end,current)
            report['exceptions']=accounting.control_exceptions(c,current)
            report['monthly_closes']=accounting.monthly_closes(c,start[:7]) if request.args.get('basis','month')=='month' else []
            report['comparison']=accounting.monthly_comparison(c,request.args.get('month',current.strftime('%Y-%m')),current,report) if request.args.get('basis','month')=='month' else None
        response=jsonify(report)
        response.headers['Cache-Control']='private, no-store'
        return response
    except (ValueError,TypeError): return error('Invalid accounting period.',400)

@app.post('/api/admin/accounting/close-month')
def admin_accounting_close_month():
    if not auth(): return error('Admin login required.',403)
    try:
        x=body(); month=accounting.field(x,'month',7,True)
        with db(DB) as c:
            c.execute('BEGIN IMMEDIATE')
            version=accounting.save_month_close(c,month,now(),x.get('checks'))
            c.commit()
        return jsonify(ok=True,version=version)
    except (ValueError,TypeError) as exc: return error(str(exc),400)

@app.get('/api/admin/accounting/student')
def admin_student_accounting():
    if not auth(): return error('Admin login required.',403)
    owner=request.args.get('owner','')
    with db(DB) as c:
        if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
        c.execute('BEGIN')
        report=accounting.snapshot(c,'0001-01-01','9999-12-31',now())
        return jsonify(payments=[p for p in report['payments'] if p['student_id']==owner],
            excluded_payments=[p for p in report['excluded_payments'] if p['student_id']==owner],
            entries=[e for e in report['entries'] if e['student_id']==owner],
            categories=report['categories'])

@app.post('/api/admin/accounting/entry')
def admin_accounting_entry():
    if not auth(): return error('Admin login required.',403)
    try:
        x=body(); current=now(); action=x.get('action','add')
        with db(DB) as c:
            c.execute('BEGIN IMMEDIATE')
            if action=='void':
                ident=accounting.field(x,'id',100,True)
                if c.execute('UPDATE accounting_entries SET voided=?,void_reason=\'deleted\' WHERE id=? AND voided IS NULL',(current.timestamp(),ident)).rowcount!=1: return error('Entry not found.',404)
            elif action in ('restore_entry','restore_payment'):
                return error('Deleted transactions cannot be restored.',409)
            elif action=='exclude_order':
                ident=accounting.field(x,'id',100,True)
                if not accounting.archive_unpaid_order(c,ident,current): return error('Only unpaid rejected or cancelled orders can be archived once.',409)
            elif action in ('adjust_payment','exclude_payment'):
                ident=accounting.field(x,'id',150,True)
                report=accounting.snapshot(c,'0001-01-01','9999-12-31',current)
                p=next((p for p in report['payments'] if p['id']==ident),None)
                if not p: return error('Payment entry not found.',404)
                reason=accounting.field(x,'reason',500,False) or 'Teacher accounting adjustment'
                if action=='adjust_payment':
                    day=accounting.field(x,'day',10,True)
                    if date.fromisoformat(day).isoformat()!=day or day>current.date().isoformat(): raise ValueError('Choose a valid date up to today.')
                    amount=accounting.money(x.get('amount'),'amount',0)
                    method=accounting.field(x,'method',40,True)
                    if method not in accounting.METHODS: raise ValueError('Invalid payment method.')
                else:
                    day=p['day']; amount=abs(p['amount']); method=p['method']
                c.execute("INSERT INTO accounting_payment_adjustments(payment_id,action,day,amount,method,reason,created) VALUES(?,?,?,?,?,?,?)",(ident,{'adjust_payment':'edit','exclude_payment':'exclude'}[action],day,amount,method,reason,current.timestamp()))
            elif action in ('edit_refund','edit_entry'):
                ident=accounting.field(x,'id',100,True)
                prior=c.execute("SELECT * FROM accounting_entries WHERE id=? AND voided IS NULL",(ident,)).fetchone()
                if not prior or (action=='edit_refund' and prior['kind']!='refund'): return error('Entry not found.',404)
                data=accounting.entry(dict(x,kind=prior['kind'],student_id=x.get('student_id',prior['student_id'])),current.date())
                if data['student_id'] and not c.execute('SELECT 1 FROM students WHERE id=?',(data['student_id'],)).fetchone(): return error('Student not found.',404)
                if not data['receipt'] and prior['receipt']:
                    for k in ('receipt','receipt_name','receipt_type'): data[k]=prior[k]
                c.execute("UPDATE accounting_entries SET voided=?,void_reason='superseded' WHERE id=?",(current.timestamp(),ident))
                accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp(),prior['template_id'])
            elif action=='repeat':
                ident=accounting.field(x,'id',100,True)
                r=c.execute("SELECT * FROM accounting_entries WHERE id=? AND kind='expense' AND recurring=1 AND voided IS NULL",(ident,)).fetchone()
                if not r: return error('Recurring expense not found.',404)
                if r['day'][:7]>=current.strftime('%Y-%m'): return error('Repeat an earlier month only.',409)
                data=accounting.entry(dict(kind='expense',day=x.get('day'),category=r['category'],description=r['description'],amount=r['amount'],vat=r['vat'],method=r['method']),current.date())
                if data['day'][:7]!=current.strftime('%Y-%m'): return error('Choose a date this month.',400)
                accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp(),ident)
            elif action=='add':
                data=accounting.entry(x,current.date())
                if data['student_id'] and not c.execute('SELECT 1 FROM students WHERE id=?',(data['student_id'],)).fetchone(): return error('Student not found.',404)
                accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp())
            else: return error('Invalid action.',400)
            c.commit()
        return jsonify(ok=True)
    except sqlite3.IntegrityError: return error('This settlement reference or monthly repeat already exists.',409)
    except (ValueError,TypeError) as exc: return error(str(exc),400)

@app.get('/api/admin/accounting/receipt/<ident>')
def admin_accounting_receipt(ident):
    if not auth(): return error('Admin login required.',403)
    with db(DB) as c:
        r=c.execute('SELECT receipt,receipt_name,receipt_type FROM accounting_entries WHERE id=?',(ident,)).fetchone()
    if not r or not r['receipt']: return error('Receipt not found.',404)
    return Response(r['receipt'],mimetype=r['receipt_type'],headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r['receipt_name'],safe=''),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@app.get('/api/admin/passes')
def admin_passes():
    if not auth(): return error('Teacher login required.',401)
    with db() as c: 
        names=admin_student_display_names(c)
        return jsonify(orders=[dict(r,student_display_name=names.get(r['student_id'],r['name']),cash_receipt=cash_receipts.summary(c,r['id'])) for r in c.execute("SELECT p.id,p.display_number,p.student_id,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,p.payment_method,p.bank_depositor,p.bank_reference,p.bank_auto,p.bank_cancel_requested_at,(SELECT live FROM accounting_payments a WHERE a.order_id=p.id) AS payment_live,(SELECT paid_at FROM accounting_payments a WHERE a.order_id=p.id) AS paid_at,(SELECT method FROM accounting_payments a WHERE a.order_id=p.id) AS payment_detail,s.name,COALESCE(s.guest_contact_email,s.email) AS email,s.username,(SELECT amount FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_amount,(SELECT created FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_at,(SELECT prior_status FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='hold' ORDER BY f.id DESC LIMIT 1) AS refund_origin FROM pass_orders p JOIN students s ON p.student_id=s.id ORDER BY p.created DESC")])

def pass_has_active_booking(c,order):
    # Check split allocations as well as the first order; include in-progress lessons.
    for r in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo','pending','processing','review') AND (date || 'T' || end)>?",(order['student_id'],now().strftime('%Y-%m-%dT%H:%M'))):
        allocations=json.loads(r['pass_allocations']) if r['pass_allocations'] else [[r['pass_order'],1]]
        if any(oid==order['id'] for oid,_ in allocations): return True
    return False

# Authenticated bank relay. Preview never issues passes; reconciliation requires explicit opt-in.
@app.post('/api/internal/bankapi/preview')
def bankapi_preview():
    token=os.environ.get('BANKAPI_RELAY_TOKEN','').strip()
    if not BANK_ENABLED or not PUBLIC or STAGING or REVIEW_MODE or len(token)<32 or not hmac.compare_digest(request.headers.get('Authorization','').encode(),('Bearer '+token).encode()):
        return error('Not available.',403)
    if request.content_length is None or request.content_length>200000:
        return error('Invalid batch.',400)
    try:
        x=body()
        op=x.get('operation')
        if op=='ping':
            return jsonify(ok=True,mode='read_only',issued=0,automatic_enabled=bank_auto_enabled())
        if op not in ('preview','reconcile'): raise ValueError()
        if op=='reconcile' and not bank_auto_enabled(): return error('Automatic issuance disabled.',409)
        entries=x.get('deposits')
        if not isinstance(entries,list) or len(entries)>1000: raise ValueError()
        current=time.time()
        txs=[]
        for item in entries:
            if not isinstance(item,dict): raise ValueError()
            ref=item.get('reference'); name=item.get('name_digest'); amount=item.get('amount'); stamp=item.get('timestamp')
            ci=item.get('name_digest_ci')
            if ci is not None and (not isinstance(ci,str) or not re.fullmatch(r'[0-9a-f]{64}',ci)): raise ValueError()
            if not isinstance(ref,str) or not re.fullmatch(r'[0-9a-f]{64}',ref): raise ValueError()
            if not isinstance(name,str) or not re.fullmatch(r'[0-9a-f]{64}',name): raise ValueError()
            if type(amount) is not int or amount<=0 or type(stamp) is not int or stamp>current+5 or stamp<current-8*86400: raise ValueError()
            txs.append((ref,name,amount,stamp,'ci:'+ci if ci is not None else None))
        if len({t[0] for t in txs})!=len(txs): raise ValueError()
    except (ValueError,TypeError):
        return error('Invalid batch.',400)
    issued=0
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        # Include all bank orders in the time window, including manual/paid/rejected,
        # so a deposit plausibly belonging to another order is never reassigned.
        orders=c.execute("SELECT p.id,p.student_id,p.duration,p.quantity,p.amount,p.created,p.bank_depositor,p.bank_auto,p.status,p.bank_reference,a.paid_at,a.live AS paid_live FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.payment_method='bank' AND p.created>=?",(current-9*86400,)).fetchall()
        used={r[0].removeprefix('bankapi:') for r in c.execute("SELECT bank_reference FROM pass_orders WHERE bank_reference IS NOT NULL")}
        prior_names=defaultdict(set)
        for prior in c.execute('SELECT n.order_id,n.digest FROM bankapi_prior_names n JOIN pass_orders p ON p.id=n.order_id WHERE p.created>=?',(current-9*86400,)):
            prior_names[prior['order_id']].add(prior['digest'])
        by_order=defaultdict(list); by_tx=defaultdict(set)
        eligible=defaultdict(list); matching_keys=defaultdict(list); key_cache={}
        for row in orders:
            display=bank_display_name(row['bank_depositor'])
            if not display: continue
            relevant=[t for t in txs if t[0] not in used and t[2]==row['amount'] and row['created']<t[3]<=row['created']+86400]
            if not relevant: continue
            if display not in key_cache: key_cache[display]=bank_name_keys(display,token)
            keys=key_cache[display]
            canonical,legacy,_=keys
            for ref,nd,amount,stamp,ci in relevant:
                eligible[ref].append((row,keys))
                if nd in legacy or (ci is not None and hmac.compare_digest(ci,canonical)):
                    by_order[row['id']].append((ref,stamp)); by_tx[ref].add(row['id'])
                    matching_keys[ref].append((row['id'],keys))
                elif nd in prior_names[row['id']] or (ci is not None and ci in prior_names[row['id']]):
                    # Earlier names reserve ambiguity, but never authorize payment.
                    by_tx[ref].add(row['id'])
        # In the legacy relay mode a case variant can match a different order's
        # old digest or a long name not directly matched above. Reserve both.
        for ref,matches in matching_keys.items():
            for owner,keys in matches:
                for other,other_keys in eligible[ref]:
                    oid=other['id']
                    if oid!=owner and (keys[0]==other_keys[0] or bank_history_matches(prior_names[oid],keys)):
                        by_tx[ref].add(oid)
        candidates=0
        orders_by_id={row['id']:row for row in orders}
        for row in orders:
            refs=by_order[row['id']]
            if row['status']!='bank_pending' or len(refs)!=1: continue
            ref=refs[0][0]
            # Ignore a confirmed earlier order only for the same student's later
            # order, and only if it matched the old order's actual remitter.
            # Historical names and other students' orders still reserve ambiguity.
            competing=[oid for oid in by_tx[ref] if oid!=row['id'] and not (
                bank_confirmed_predecessor(orders_by_id[oid],row['student_id'],row['created'])
                and any(old_ref==ref for old_ref,_ in by_order[oid]))]
            if competing: continue
            candidates+=1
            if op!='reconcile' or row['bank_auto']!=1: continue
            ref,stamp=refs[0]
            if ref in used: continue
            changed=c.execute("UPDATE pass_orders SET status='paid',remaining=quantity,expires_at=?,bank_reference=? WHERE id=? AND status='bank_pending' AND bank_auto=1",(expiry_at(row['duration'],issued=current,trial=row['quantity']==1,quantity=row['quantity']),'bankapi:'+ref,row['id']))
            if changed.rowcount!=1: continue
            c.execute("INSERT INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,?,1)",(row['id'],stamp,'Bank transfer'))
            queue_content_notification(c,'payment_notice',row['id'],owner=row['student_id'])
            cash_receipts.queue(c,row['id'])
            used.add(ref); issued+=1
        mode='automatic' if op=='reconcile' else 'read_only'
        c.execute("INSERT INTO bankapi_sync_state(id,checked,mode,received,candidates,issued) VALUES(1,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET checked=excluded.checked,mode=excluded.mode,received=excluded.received,candidates=excluded.candidates,issued=excluded.issued",(current,mode,len(txs),candidates,issued))
        c.commit()
    if op=='reconcile': process_cash_receipt_queue()
    return jsonify(ok=True,mode=mode,received=len(txs),candidate_orders=candidates,issued=issued)


@app.get('/api/admin/bank-test-members')
def admin_bank_test_members():
    if not auth(): return error('관리자 로그인 후 이용해 주세요.',403)
    with db(DB) as c:
        return jsonify(members=[dict(r) for r in c.execute("SELECT s.id,s.name,s.email,COALESCE(t.enabled,0) AS enabled FROM students s LEFT JOIN bankapi_test_members t ON t.owner=s.id WHERE s.verified=1 AND s.id NOT LIKE 'trialguest_%' ORDER BY s.name,s.id")])

@app.post('/api/admin/bank-test-members')
def admin_bank_test_member_set():
    if not auth() or not PUBLIC or STAGING or REVIEW_MODE: return error('관리자 로그인 후 이용해 주세요.',403)
    x=body(); owner=x.get('owner'); enabled=x.get('enabled')
    if type(enabled) is not bool or not isinstance(owner,str): return error('테스트 계정을 선택해 주세요.')
    with db(DB) as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM students WHERE id=? AND verified=1 AND id NOT LIKE 'trialguest_%'",(owner,)).fetchone(): return error('회원 계정을 찾을 수 없습니다.',404)
        c.execute('INSERT INTO bankapi_test_members VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET enabled=excluded.enabled',(owner,int(enabled)))
        c.commit()
    return jsonify(ok=True)

@app.post('/api/admin/bank-transfer')
def admin_bank_transfer():
    if not auth() or not PUBLIC or STAGING or REVIEW_MODE: return error('관리자 로그인 후 이용해 주세요.',403)
    x=body(); ident=x.get('id')
    if x.get('action')!='reject' or x.get('verified') is not True:
        return error('입금 확인 및 수강권 지급은 자동으로 처리됩니다.',400)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute("SELECT status FROM pass_orders WHERE id=? AND payment_method='bank'",(ident,)).fetchone()
        if not r or r['status']!='bank_pending': return error('이미 처리되었거나 없는 주문입니다.',409)
        c.execute("UPDATE pass_orders SET status='bank_rejected',remaining=0 WHERE id=?",(ident,))
        cash_receipts.reject(c,ident)
        c.commit()
    return jsonify(ok=True,status='bank_rejected')

@app.post('/api/admin/pass-expiry')
def admin_pass_expiry():
    if not auth(): return error('Teacher login required.',403)
    try:
        x=body(); ident=x.get('id'); value=x.get('expires_on'); reason='Teacher manual expiry update'
        if not isinstance(ident,str) or not ident or len(ident)>200 or not isinstance(value,str) or len(value)!=10:
            return error('만료일과 수강권 정보를 확인해 주세요.')
        day=date.fromisoformat(value)
        if day.isoformat()!=value: return error('만료일 형식을 확인해 주세요.')
        new_expiry=datetime(day.year,day.month,day.day,23,59,59,tzinfo=KST).timestamp()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            order=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
            if not order: return error('수강권을 찾을 수 없습니다.',404)
            if order['status'] not in ('paid','demo') or order['amount']==1:
                return error('결제가 완료된 일반 수강권만 변경할 수 있습니다.',409)
            paid=c.execute('SELECT paid_at FROM accounting_payments WHERE order_id=?',(ident,)).fetchone()
            if new_expiry<(paid['paid_at'] if paid and paid['paid_at'] is not None else order['created']):
                return error('결제일 또는 지급일 이전으로 변경할 수 없습니다.',409)
            for booking in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo','pending','processing','review') AND (date || 'T' || end)>?",(order['student_id'],now().strftime('%Y-%m-%dT%H:%M'))):
                allocations=json.loads(booking['pass_allocations']) if booking['pass_allocations'] else [[booking['pass_order'],1]]
                if any(oid==ident for oid,_ in allocations) and lesson_end(booking['date'],booking['start'],booking['duration'])>new_expiry:
                    return error('이 수강권에 연결된 예정·진행 중 수업보다 이전으로 변경할 수 없습니다.',409)
            if order['expires_at']!=new_expiry:
                c.execute('UPDATE pass_orders SET expires_at=? WHERE id=?',(new_expiry,ident))
                c.execute('INSERT INTO pass_expiry_events(order_id,old_expiry,new_expiry,reason,created) VALUES(?,?,?,?,?)',(ident,order['expires_at'],new_expiry,reason,time.time()))
            c.commit()
        return jsonify(ok=True,expires_at=new_expiry)
    except (ValueError,TypeError,OverflowError,OSError): return error('만료일 또는 수강권 정보를 확인해 주세요.')

@app.post('/api/admin/pass-refund')
def admin_pass_refund():
    if not auth(): return error('Teacher login required.',403)
    try:
        x=body(); ident=x.get('id'); action=x.get('action'); reason=str(x.get('reason','')).strip()
        if action not in ('hold','complete','release','revoke') or not isinstance(ident,str) or len(reason)>200: return error('처리 정보를 확인해 주세요.')
        reason=reason or 'Teacher '+action
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
            if not r: return error('수강권을 찾을 수 없습니다.',404)
            amount=0; reference=''; prior=r['status']; remaining=r['remaining']
            if action in ('hold','revoke'):
                if prior not in ('paid','demo'): return error('이미 처리되었거나 결제 상태가 확정되지 않은 수강권입니다.',409)
                if pass_has_active_booking(c,r): return error('이 수강권에 연결된 예정·진행 중 예약을 먼저 정리해 주세요.',409)
                if action=='hold':
                    if r['amount']<=0: return error('결제금액이 기록되지 않은 수강권은 회수 기능을 사용해 주세요. 실제 수납 금액의 환불은 별도로 처리해 주세요.',409)
                    if prior=='paid' and not r['paymentKey'] and not (r['payment_method']=='bank' and r['bank_reference']): return error('원 결제 정보를 먼저 확인해 주세요.',409)
                    status='refund_pending'
                else:
                    if r['amount']!=0 or remaining<=0: return error('결제금액이 기록되지 않은 미사용 수강권만 이 기능으로 회수할 수 있습니다.',409)
                    status='revoked'
            else:
                if prior!='refund_pending': return error('환불 처리 중인 주문만 처리할 수 있습니다.',409)
                h=c.execute("SELECT * FROM pass_refund_events WHERE order_id=? AND action='hold' ORDER BY id DESC LIMIT 1",(ident,)).fetchone()
                if not h: return error('환불 보류 기록을 확인해 주세요.',409)
                if action=='complete':
                    amount=x.get('amount'); reference=str(x.get('reference','')).strip()
                    if type(amount) is not int or not 0<amount<=r['amount'] or not 1<=len(reference)<=200 or x.get('verified') is not True: return error('확인된 실제 환불 금액과 환불 거래 참조번호를 입력해 주세요.')
                    status='refunded'
                else:
                    if x.get('verified') is not True: return error('실제 환불이 진행되지 않았음을 먼저 확인해 주세요.')
                    status=h['prior_status']
            c.execute('UPDATE pass_orders SET status=?,remaining=? WHERE id=?',(status,0 if action in ('complete','revoke') else remaining,ident))
            c.execute('INSERT INTO pass_refund_events(order_id,action,amount,remaining,reason,reference,created,prior_status) VALUES(?,?,?,?,?,?,?,?)',(ident,action,amount,remaining,reason,reference,time.time(),prior))
            if action=='complete' and h['prior_status']=='paid':
                queue_content_notification(c,'refund_notice',ident,owner=r['student_id'])
                if r['payment_method']=='bank': cash_receipts.refund(c,ident,amount)
            c.commit()
        if action=='complete': process_cash_receipt_queue()
        return jsonify(ok=True,status=status)
    except (ValueError,TypeError) as e: return error(str(e))

@app.post('/api/admin/block')
def block():
    if not auth(): return error('Incorrect admin key.',401)
    try:
        x=body();d=parse_date(x.get('date',''));a=x.get('start','');b=x.get('end','');reason=str(x.get('reason',''))[:100]
        if mins(a)>=mins(b): raise ValueError('End time must follow start time.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE');expire(c)
            if overlaps(c,str(d),a,b): c.rollback();return error('This overlaps an existing booking or block.',409)
            c.execute('INSERT INTO bookings(id,date,start,end,reason,status,created) VALUES(?,?,?,?,?,?,?)',(secrets.token_hex(16),str(d),a,b,reason,'blocked',now().timestamp()));c.commit()
        return jsonify(ok=True)
    except (ValueError,TypeError) as e: return error(str(e))
@app.post('/api/admin/remove')
def remove():
    if not auth(): return error('Incorrect admin key.',401)
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE'); ident=str(body().get('id','')); existing=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            if existing and existing['student_id'] and existing['status'] in ('paid','demo') and not admin_changeable(existing): return error('종료된 예약은 삭제하거나 취소할 수 없습니다.',409)
            if existing and existing['pass_order'] and existing['status'] in ('paid','demo'):
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
                refund_pass(c,existing,1);c.commit();return jsonify(ok=True)
            if existing and existing['student_id'] and existing['status']=='demo':
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,));c.commit();return jsonify(ok=True)
            r=c.execute("DELETE FROM bookings WHERE id=? AND status IN ('blocked','demo','pending','failed')",(ident,));c.commit()
            if not r.rowcount: return error('Paid or uncertain transactions must be reconciled in the payment provider console.',409)
        return jsonify(ok=True)
    except ValueError as e: return error(str(e))
# Extended studio workspace. All writes are checked against the authenticated account.
def init_workspace(database):
  with db(database) as c:
    c.execute('CREATE TABLE IF NOT EXISTS studio_items(id TEXT PRIMARY KEY, kind TEXT NOT NULL, owner TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS studio_items_owner ON studio_items(kind,owner)')
    c.execute('CREATE INDEX IF NOT EXISTS studio_items_owner_created ON studio_items(owner,created DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS account_invite_attempts(recipient_hash TEXT NOT NULL,created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS account_invite_attempts_created ON account_invite_attempts(created)')
    c.execute('CREATE TABLE IF NOT EXISTS post_thanks(post_key TEXT NOT NULL,student_id TEXT NOT NULL,PRIMARY KEY(post_key,student_id))')
    c.execute('CREATE INDEX IF NOT EXISTS post_thanks_student ON post_thanks(student_id)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS post_thanks_student_deleted AFTER DELETE ON students BEGIN DELETE FROM post_thanks WHERE student_id=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS post_thanks_board_deleted AFTER DELETE ON board_posts BEGIN DELETE FROM post_thanks WHERE post_key=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS post_thanks_daily_deleted AFTER DELETE ON studio_items WHEN OLD.kind='daily_marketing' AND OLD.owner='public_marketing' BEGIN DELETE FROM post_thanks WHERE post_key='daily:'||OLD.id; END""")
    c.execute('CREATE TABLE IF NOT EXISTS student_shared_recordings(item_id TEXT PRIMARY KEY, reference TEXT NOT NULL, audio BLOB NOT NULL, duration REAL NOT NULL, created REAL NOT NULL)')
    c.execute('''CREATE TRIGGER IF NOT EXISTS shared_recording_item_deleted AFTER DELETE ON studio_items BEGIN DELETE FROM student_shared_recordings WHERE item_id=OLD.id; END''')
    c.execute('CREATE TABLE IF NOT EXISTS pass_adjustments(id TEXT PRIMARY KEY, student_id TEXT NOT NULL, duration INTEGER NOT NULL, delta INTEGER NOT NULL, reason TEXT NOT NULL, created REAL NOT NULL)')

def install_teacher_notice_triggers(database):
    with db(database) as c:
        c.executescript("""
        CREATE TRIGGER IF NOT EXISTS teacher_notice_signup AFTER INSERT ON students WHEN NEW.verified=1 AND NEW.id NOT LIKE 'trialguest_%' AND NEW.id<>'toss_review_student_v1' BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('signup:'||NEW.id,'signup',NEW.id,'',NEW.created);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_booking_insert AFTER INSERT ON bookings WHEN NEW.status IN ('paid','demo') AND NEW.student_id IS NOT NULL BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('booking:'||NEW.id,'booking',NEW.student_id,NEW.date||' '||NEW.start||'–'||NEW.end,(julianday('now')-2440587.5)*86400);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_booking_update AFTER UPDATE OF status ON bookings WHEN NEW.status IN ('paid','demo') AND OLD.status NOT IN ('paid','demo','no_show') AND NEW.student_id IS NOT NULL BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('booking:'||NEW.id,'booking',NEW.student_id,NEW.date||' '||NEW.start||'–'||NEW.end,(julianday('now')-2440587.5)*86400);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_cancel AFTER UPDATE OF status ON bookings WHEN NEW.status='cancelled' AND OLD.status IN ('paid','demo') AND NEW.student_id IS NOT NULL BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('cancellation:'||NEW.id,'cancellation',NEW.student_id,NEW.date||' '||NEW.start,(julianday('now')-2440587.5)*86400);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_purchase_insert AFTER INSERT ON pass_orders WHEN NEW.status='paid' AND NEW.amount>0 BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('purchase:'||NEW.id,'purchase',NEW.student_id,NEW.duration||' min × '||NEW.quantity,(julianday('now')-2440587.5)*86400);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_purchase_update AFTER UPDATE OF status ON pass_orders WHEN NEW.status='paid' AND OLD.status NOT IN ('paid','refund_pending','refunded','revoked') AND NEW.amount>0 BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES('purchase:'||NEW.id,'purchase',NEW.student_id,NEW.duration||' min × '||NEW.quantity,(julianday('now')-2440587.5)*86400);
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_refund AFTER INSERT ON pass_refund_events WHEN NEW.action='complete' BEGIN
          INSERT OR IGNORE INTO teacher_notice_events SELECT 'refund:'||NEW.id,'refund',student_id,'₩'||NEW.amount,NEW.created FROM pass_orders WHERE id=NEW.order_id;
        END;
        CREATE TRIGGER IF NOT EXISTS teacher_notice_content AFTER INSERT ON studio_items WHEN NEW.kind IN ('review','customer_enquiry') BEGIN
          INSERT OR IGNORE INTO teacher_notice_events VALUES(NEW.kind||':'||NEW.id,CASE WHEN NEW.kind='review' THEN 'review' ELSE 'contact' END,NEW.owner,'',NEW.created);
        END;
        """)

init_workspace(DB)
install_teacher_notice_triggers(DB)
if REVIEW_ENABLED:
    init_workspace(REVIEW_DB)
    with db(REVIEW_DB) as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute('SELECT password_hash FROM students WHERE id=?',(REVIEW_ID,)).fetchone()
        if existing is None:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at) VALUES(?,?,?,?,?,?,?,?,?)',(REVIEW_ID,'심사용 학생',REVIEW_EMAIL,'',password_hash(REVIEW_PASSWORD),time.time(),1,POLICY_VERSION,time.time()))
        elif not password_matches(REVIEW_PASSWORD,existing['password_hash']):
            c.execute('UPDATE students SET password_hash=?,session_version=session_version+1 WHERE id=?',(password_hash(REVIEW_PASSWORD),REVIEW_ID))
        c.commit()

def studio_read(c,kind=None,owner=None,*,exclude_kinds=()):
    clauses=[]; params=[]
    if kind is not None: clauses.append('kind=?'); params.append(kind)
    if owner is not None: clauses.append('owner=?'); params.append(owner)
    if exclude_kinds:
        clauses.append('kind NOT IN ('+','.join('?' for _ in exclude_kinds)+')')
        params.extend(exclude_kinds)
    query='SELECT * FROM studio_items'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY created DESC'
    return [dict(json.loads(r['payload']),id=r['id'],kind=r['kind'],owner=r['owner'],created=r['created']) for r in c.execute(query,params)]

def note_display_metadata(c,n):
    b=c.execute('SELECT b.date,s.name FROM bookings b JOIN students s ON s.id=b.student_id WHERE b.id=? AND b.student_id=?',(n.get('booking'),n.get('owner'))).fetchone()
    if b: n.update(student_name=b['name'],lesson_date=b['date'])
    elif n.get('historical') is True:
        owner=c.execute('SELECT name FROM students WHERE id=?',(n.get('owner'),)).fetchone()
        if owner: n.update(student_name=owner['name'])
    return n

def studio_save(c,kind,owner,payload,ident=None):
    ident=ident or secrets.token_hex(16)
    result=c.execute('INSERT INTO studio_items VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload WHERE studio_items.owner=excluded.owner AND studio_items.kind=excluded.kind',(ident,kind,owner,json.dumps(payload,ensure_ascii=False),time.time()))
    if result.rowcount!=1: raise ValueError('Item not found.')
    return ident

def studio_text(x,k,n=4000,required=True):
    v=x.get(k,'')
    if not isinstance(v,str) or len(v)>n or (required and not v.strip()): raise ValueError('Invalid '+k+'.')
    return v.strip()

def studio_attachment(x):
    a=x.get('attachment')
    if not a: return None
    if not isinstance(a,dict): raise ValueError('Invalid attachment.')
    name=studio_text(a,'name',120); data=a.get('data',''); ext=name.rsplit('.',1)[-1].lower()
    if ext not in ('pdf','png','jpg','jpeg','txt','docx','xlsx','pptx') or not isinstance(data,str) or len(data)>2800000: raise ValueError('Choose a supported file up to 2 MB.')
    raw=base64.b64decode(data,validate=True)
    if len(raw)>2*1024*1024: raise ValueError('File exceeds 2 MB.')
    return {'name':name,'data':data}


@app.get('/api/admin/manual-slots')
def admin_manual_slots():
    if not auth(): return error('Teacher access required.',403)
    try:
        d=parse_date(request.args.get('date','')); n=int(request.args.get('duration','0')); owner=request.args.get('owner','')
        if n not in PRICES: raise ValueError('Invalid duration.')
        with db() as c:
            expire(c)
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Choose a student.',404)
            status='paid' if real_pass_mode() else 'demo'
            invited=bool(c.execute('SELECT 1 FROM student_invitations WHERE student_id=? AND activated_at IS NULL',(owner,)).fetchone())
            return jsonify(slots=[s for s in slots(c,d,n,lead=0) if invited or sum(r['remaining'] for r in usable_orders(c,owner,n,status,lesson_end(d,s,n)))>=1])
    except (ValueError,TypeError) as e: return error(str(e))

def studio_grant(c,owner,n,q,reason):
    ident='grant_'+secrets.token_hex(16)
    c.execute('INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,customerKey,paymentKey,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,owner,n,q,q,0,'paid' if real_pass_mode() else 'demo',None,None,time.time()))
    c.execute('UPDATE pass_orders SET expires_at=? WHERE id=?',(expiry_at(n),ident))
    c.execute('INSERT INTO pass_adjustments VALUES(?,?,?,?,?,?)',(secrets.token_hex(16),owner,n,q,reason,time.time()))

def studio_completed(c,owner,booking=None,regular=False):
    for r in c.execute("SELECT b.*,p.amount AS order_amount,p.quantity AS order_quantity FROM bookings b LEFT JOIN pass_orders p ON b.pass_order=p.id WHERE b.student_id=? AND b.status IN ('paid','demo')",(owner,)):
        if booking and r['id']!=booking: continue
        if regular and not (r['order_amount'] and r['order_quantity'] in (4,8)): continue
        if datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=KST)<=now(): return True
    return False

# Public marketing content is isolated from member-only board posts and private notes.
DAILY_SOURCES = ('Instagram','YouTube','TikTok','직접 작성')
DAILY_CATEGORIES = ('Daily Quotes', 'Daily English', 'Business English', 'Movie English', 'Book Recommendations (책과 함께 커피한잔)', 'Studio news')
def daily_url(source, value):
    if source=='직접 작성': return ''
    from urllib.parse import parse_qs
    try:
        u=urlsplit(value); host=(u.hostname or '').lower(); parts=[p for p in u.path.split('/') if p]
        if u.scheme!='https' or u.username or u.password or u.port: raise ValueError()
        if source=='YouTube':
            kind=parts[0] if parts else ''; ident=''
            if host=='youtu.be': ident=kind
            elif host in ('youtube.com','www.youtube.com','m.youtube.com'):
                if kind=='watch': ident=parse_qs(u.query).get('v',[''])[0]
                elif kind in ('shorts','embed','live') and len(parts)>1: ident=parts[1]
            if re.fullmatch(r'[A-Za-z0-9_-]{11}',ident): return 'https://www.youtube.com/'+('shorts/'+ident if kind=='shorts' else 'watch?v='+ident)
        elif source=='Instagram' and host in ('instagram.com','www.instagram.com') and len(parts)>=2 and parts[0] in ('p','reel','reels','tv') and re.fullmatch(r'[A-Za-z0-9_-]{3,80}',parts[1]):
            return 'https://www.instagram.com/'+('reel' if parts[0]=='reels' else parts[0])+'/'+parts[1]+'/'
        elif source=='TikTok' and host in ('tiktok.com','www.tiktok.com','m.tiktok.com') and len(parts)>=3 and re.fullmatch(r'@[A-Za-z0-9._]+',parts[0]) and parts[1]=='video' and re.fullmatch(r'[0-9]{5,30}',parts[2]):
            return 'https://www.tiktok.com/'+'/'.join(parts[:3])
    except (ValueError,TypeError): pass
    raise ValueError('지원하는 SNS의 전체 HTTPS 게시물 URL을 입력해 주세요.')

def daily_public_fields(r):
    return {**{k:r.get(k) for k in ('id','source','category','url','title','expression','content','published','cta','created','rich','attachment')},'shareable':r.get('shareable',True),'promotion':r.get('promotion',False),'cards':r.get('cards',[]),'studio_video':bool(r.get('studio_video'))}

@app.get('/api/daily-beatitudes')
def daily_public():
    with db() as c:
        account=student(c)
        saved={r.get('post_id') for r in studio_read(c,'scrap',account['id'])} if account and not account['guest_trial'] else set()
        return jsonify(posts=[dict(daily_public_fields(r),comments=daily_comments(c,r['id'],account),scrapped=('daily:'+r['id']) in saved,**post_thanks_fields(c,'daily:'+r['id'],account)) for r in studio_read(c,'daily_marketing','public_marketing') if r.get('published') is True])

@app.get('/api/admin/daily-beatitudes')
def daily_admin():
    if not auth(): return error('Teacher access required.',403)
    with db() as c: return jsonify(posts=[dict(daily_public_fields(r),comments=daily_comments(c,r['id'],None),**post_thanks_fields(c,'daily:'+r['id'])) for r in studio_read(c,'daily_marketing','public_marketing')])

@app.post('/api/admin/daily-beatitudes/save')
def daily_save():
    if not auth(): return error('Teacher access required.',403)
    request.max_content_length=34*1024*1024
    try:
        x=body(); video=regular_video_input(x); source=x.get('source'); category=x.get('category'); ident=studio_text(x,'id',100,False)
        if source not in DAILY_SOURCES or category not in DAILY_CATEGORIES or type(x.get('published')) is not bool or type(x.get('cta')) is not bool: raise ValueError('Invalid post.')
        payload=dict(source=source,category=category,url=daily_url(source,studio_text(x,'url',1000,False)),title=studio_text(x,'title',120),expression=studio_text(x,'expression',250,False),content=studio_text(x,'content',6000),published=x['published'],cta=x['cta'],rich=clean_rich(x.get('rich')),attachment=studio_attachment(x),shareable=x.get('shareable',True))
        if type(payload['shareable']) is not bool or type(x.get('promotion',False)) is not bool: raise ValueError('Invalid sharing setting.')
        payload['promotion']=x.get('promotion',False)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if ident and not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone(): return error('Post not found.',404)
            old=next((r for r in studio_read(c,'daily_marketing','public_marketing') if r['id']==ident),None) if ident else None
            if old and not payload['attachment']: payload['attachment']=old.get('attachment')
            if old and old.get('cards'): payload['cards']=old['cards']
            if video is not None: payload['studio_video']=bool(video)
            elif old and old.get('studio_video'): payload['studio_video']=True
            was_published=bool(old and (old.get('notification_published') or old.get('published')))
            payload['notification_published']=was_published or payload['published']
            ident=studio_save(c,'daily_marketing','public_marketing',payload,ident or None)
            if video is not None: regular_store_video(c,'daily',ident,video)
            if payload['published'] and not was_published:
                queue_content_notification(c,'beatitudes_notice',ident)
                if payload['promotion']: queue_content_notification(c,'promotion_notice',ident)
            c.commit()
        return jsonify(ok=True,id=ident)
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

@app.post('/api/admin/daily-beatitudes/delete')
def daily_delete():
    if not auth(): return error('Teacher access required.',403)
    try: ident=studio_text(body(),'id',100)
    except (ValueError,TypeError) as e: return error(str(e))
    with db() as c:
        r=c.execute("DELETE FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,))
        if not r.rowcount: return error('Post not found.',404)
        c.execute('DELETE FROM board_comments WHERE post_id=?',('daily:'+ident,));studio_video_table(c);c.execute('DELETE FROM studio_post_videos WHERE post_id=?',(ident,));c.commit()
    return jsonify(ok=True)

# One review per ended confirmed booking. Reward units are based only on purchased regular passes.
# All submissions and payout records are serialized by BEGIN IMMEDIATE.
def review_completed_booking(c, owner, ident):
    r=c.execute("SELECT * FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo')",(ident,owner)).fetchone()
    return r if r and r['date']+'T'+r['end']<=now().strftime('%Y-%m-%dT%H:%M') else None

def available_review_bookings(c, owner, current, recent_only=False):
    # A real member sees their own ended, not-yet-reviewed confirmed bookings.
    # External reminders are limited to the 24 hours following completion.
    reviewed={r.get('booking') for r in studio_read(c,'review',owner)}
    cutoff=(current-timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
    until=current.strftime('%Y-%m-%dT%H:%M')
    query="SELECT id,date,start,end,duration,status FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND date||'T'||end<=?"
    params=[owner,until]
    if recent_only:
        query+=" AND status='paid' AND date||'T'||end>=?"
        params.append(cutoff)
    for b in c.execute(query+' ORDER BY date DESC,end DESC,id DESC',params):
        if b['id'] in reviewed: continue
        try: ended=datetime.fromisoformat(b['date']+'T'+b['end']).replace(tzinfo=KST)
        except (TypeError,ValueError): continue
        yield b,ended.timestamp()

def review_notice_key(owner,booking):
    return 'content:review_available_notice:'+booking+':'+owner

def review_reward_units(c,b):
    if DEMO or STAGING or REVIEW_MODE or CLIENT.startswith('test_') or not b or b['status']!='paid' or b['duration'] not in (25,50,100) or not b['pass_order']: return 0
    try:
        alloc=json.loads(b['pass_allocations']) if b['pass_allocations'] else [[b['pass_order'],1]]
        if not alloc or abs(sum(float(q) for _,q in alloc)-1)>1e-8 or any(float(q)<=0 for _,q in alloc): return 0
        for oid,_ in alloc:
            o=c.execute('SELECT * FROM pass_orders WHERE id=? AND student_id=?',(oid,b['student_id'])).fetchone()
            if not o or o['duration']!=b['duration'] or o['quantity'] not in (4,8) or o['amount']<=0 or not o['paymentKey'] or o['status'] not in ('paid','refund_pending','refunded'): return 0
    except (ValueError,TypeError,KeyError,IndexError): return 0
    return 1 if b['duration']==25 else 2

GIFT_DRINKS={'hotcoffee':'따뜻한 아메리카노','icedcoffee':'아이스 아메리카노','hottea':'따뜻한 티','icedtea':'아이스티'}
GIFT_SELECTION_SECONDS=7*24*3600

def gift_status(g):
    state=g.get('status','sent') # previous records represented already-sent gifts
    if state=='approved' and time.time()>=g.get('selection_expires',0): return 'expired'
    return state

def gift_public(g):
    state=gift_status(g)
    return dict(id=g['id'],status=state,review_ids=g.get('review_ids',[]),created=g['created'],approved_at=g.get('approved_at'),selection_expires=g.get('selection_expires'),drink=GIFT_DRINKS.get(g.get('drink'),'기존 지급 내역 · 음료 미기록' if state in ('sent','received') else ''),selected_at=g.get('selected_at'),sent_at=g.get('sent_at',g['created'] if state in ('sent','received') else None),received_at=g.get('received_at'),reference=g.get('reference',''),use_expires=g.get('use_expires'))

def gift_update(c,g,**changes):
    payload={k:v for k,v in g.items() if k not in ('id','owner','kind','created')}
    payload.update(changes)
    studio_save(c,'review_gift',g['owner'],payload,g['id'])

def gift_event(c,kind,owner,ident):
    c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',('content:'+kind+':'+ident+':'+owner,kind,owner,ident,time.time()))

def review_gift_state(c,owner):
    reviews=studio_read(c,'review',owner); gifts=studio_read(c,'review_gift',owner)
    used={ident for gift in gifts for ident in gift.get('review_ids',[])}
    eligible=[]
    for r in reviews:
        b=review_completed_booking(c,owner,r.get('booking')) if r.get('booking') else None
        units=review_reward_units(c,b) if r.get('reward_units') else 0
        if r.get('state')=='approved' and r['id'] not in used and units==r.get('reward_units') and units in (1,2): eligible.append(r)
    eligible.sort(key=lambda r:(r['created'],r['id']))
    halves=[r['id'] for r in eligible if r['reward_units']==1]
    groups=[[r['id']] for r in eligible if r['reward_units']==2]+[halves[i:i+2] for i in range(0,len(halves)-1,2)]
    return groups, len(halves)%2, gifts, used

@app.get('/api/studio/reviews')
def public_reviews():
    with db() as c:
        paid={ident for g in studio_read(c,'review_gift') if gift_status(g) in ('sent','received') for ident in g.get('review_ids',[])}
        items=[]
        for r in studio_read(c,'review'):
            if r.get('state')!='approved': continue
            if r.get('booking') and not review_completed_booking(c,r['owner'],r['booking']): continue
            anonymous=bool(r['owner'].startswith('guest_'))
            items.append({'rating':r['rating'],'text':r['text'],'name':'Anonymous visitor · unverified' if anonymous else 'Verified student','anonymous':anonymous,'gift_notice': '컴포즈커피 기프티콘을 제공받은 후기입니다.' if r['id'] in paid else '컴포즈커피 기프티콘 제공 이벤트에 참여한 후기입니다.' if r.get('reward_units') else ''})
        return jsonify(items=items)

@app.post('/api/studio/reviews')
def anonymous_review():
    return error('수업을 완료한 학생 계정으로 로그인한 후 후기를 작성해 주세요.',403)

@app.route('/api/studio/lesson-reviews',methods=['GET','POST'])
def lesson_reviews():
    if review_request(): return error('Unavailable in review mode.',403)
    try:
        with db() as c:
            a=student(c)
            if not a or auth(): return error('수강생 로그인 후 이용해 주세요.',401)
            owner=a['id']
            if request.method=='POST':
                if throttled('lesson_review'): return error('잠시 후 다시 시도해 주세요.',429)
                x=body(); ident=studio_text(x,'booking',100); rating=x.get('rating'); text=studio_text(x,'text',1500)
                if type(rating) is not int or not 1<=rating<=5: return error('별점을 선택해 주세요.')
                c.execute('BEGIN IMMEDIATE')
                b=review_completed_booking(c,owner,ident)
                if not b: return error('완료된 본인 수업만 후기 작성이 가능합니다.',409)
                if any(r.get('booking')==ident for r in studio_read(c,'review',owner)): return error('이미 후기를 작성한 수업입니다.',409)
                studio_save(c,'review',owner,{'booking':ident,'rating':rating,'text':text,'state':'pending','anonymous':False,'reward_units':review_reward_units(c,b)})
                c.commit(); return jsonify(ok=True),201
            mine=studio_read(c,'review',owner); done={r.get('booking') for r in mine}; options=[]
            for b in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo') ORDER BY date DESC,start DESC",(owner,)):
                if b['id'] not in done and review_completed_booking(c,owner,b['id']): options.append(dict(id=b['id'],date=b['date'],start=b['start'],duration=b['duration'],reward_units=review_reward_units(c,b)))
            groups,half,gifts,used=review_gift_state(c,owner)
            gift_by_review={rid:g for g in gifts for rid in g.get('review_ids',[])}
            history=[dict(id=r['id'],booking=r.get('booking'),rating=r['rating'],text=r['text'],state=r['state'],created=r['created'],gifted=r['id'] in gift_by_review and gift_status(gift_by_review[r['id']]) in ('sent','received'),gift_status=gift_status(gift_by_review[r['id']]) if r['id'] in gift_by_review else None,reward_units=r.get('reward_units',0),valid=bool(review_completed_booking(c,owner,r['booking'])) if r.get('booking') else True) for r in mine]
            return jsonify(options=options,reviews=history,pending=len(groups)+sum(gift_status(g) in ('approved','selected') for g in gifts),half=half,paid=sum(gift_status(g) in ('sent','received') for g in gifts))
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

@app.route('/api/admin/review-gifts',methods=['GET','POST'])
def review_gifts():
    if not auth(): return error('Teacher access required.',403)
    try:
        with db() as c:
            if request.method=='POST':
                x=body(); owner=studio_text(x,'owner',100); action=x.get('action')
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
                groups,_,gifts,_=review_gift_state(c,owner)
                if action=='approve':
                    ids=x.get('review_ids')
                    if not isinstance(ids,list) or len(ids) not in (1,2) or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids): return error('Invalid reward.')
                    if not any(set(g)==set(ids) for g in groups): return error('이미 승인되었거나 지급 조건이 변경되었습니다.',409)
                    stamp=time.time()
                    ident=studio_save(c,'review_gift',owner,{'review_ids':ids,'status':'approved','approved_at':stamp,'selection_expires':stamp+GIFT_SELECTION_SECONDS})
                    gift_event(c,'review_gift_select_notice',owner,ident)
                elif action in ('send','receive'):
                    g=next((g for g in gifts if g['id']==x.get('gift_id')),None)
                    if not g: return error('Gift not found.',404)
                    if action=='send':
                        if gift_status(g)!='selected': return error('음료 선택 완료 건만 발송 처리할 수 있습니다.',409)
                        if x.get('confirmed') is not True: return error('실제 발송을 확인해 주세요.')
                        reference=studio_text(x,'reference',200,False)
                        expiry=studio_text(x,'use_expires',10,False)
                        if expiry and (date.fromisoformat(expiry).isoformat()!=expiry or expiry<now().date().isoformat()): return error('사용 만료일을 확인해 주세요.')
                        gift_update(c,g,status='sent',sent_at=time.time(),reference=reference,use_expires=expiry)
                        gift_event(c,'review_gift_notice',owner,g['id'])
                    else:
                        if gift_status(g)!='sent' or x.get('confirmed') is not True: return error('실제 수신 확인 후 처리해 주세요.',409)
                        gift_update(c,g,status='received',received_at=time.time())
                else: return error('Invalid action.')
                c.commit(); return jsonify(ok=True)
            rows=[]
            requested=request.args.get('student_id'); names=admin_student_display_names(c)
            for s in c.execute('SELECT id,name,phone FROM students WHERE (? IS NULL OR id=?) ORDER BY name',(requested,requested)):
                groups,half,gifts,_=review_gift_state(c,s['id'])
                reviews=studio_read(c,'review',s['id'])
                mapped={rid:g for g in gifts for rid in g.get('review_ids',[])}
                if requested or groups or half or gifts:
                    rows.append(dict(owner=s['id'],name=s['name'],student_display_name=names.get(s['id'],s['name']),phone=s['phone'],groups=groups,half=half,gifts=[gift_public(g) for g in gifts],reviews=[dict(id=r['id'],created=r['created'],rating=r['rating'],text=r['text'],state=r['state'],gift_id=mapped[r['id']]['id'] if r['id'] in mapped else None) for r in reviews]))
            return jsonify(students=rows)
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

@app.post('/api/studio/gift-selection')
def gift_selection():
    if review_request() or auth(): return error('Member sign-in required.',403)
    try:
        x=body(); ident=studio_text(x,'gift_id',100); event=studio_text(x,'notification_id',300); drink=x.get('drink')
        if not isinstance(drink,str) or drink not in GIFT_DRINKS: return error('음료를 선택해 주세요.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE'); a=student(c)
            if not a or a['guest_trial']: return error('회원 로그인 후 이용해 주세요.',403)
            owner=a['id']; expected='content:review_gift_select_notice:'+ident+':'+owner
            if event!=expected or not c.execute('SELECT 1 FROM content_notification_events WHERE event_key=? AND student_id=? AND kind=? AND object_id=?',(event,owner,'review_gift_select_notice',ident)).fetchone(): return error('해당 알림을 확인해 주세요.',404)
            g=next((g for g in studio_read(c,'review_gift',owner) if g['id']==ident),None)
            if not g or gift_status(g)!='approved': return error('선택 기간이 만료되었거나 이미 선택했습니다.',409)
            gift_update(c,g,status='selected',drink=drink,selected_at=time.time())
            c.execute('INSERT OR IGNORE INTO site_notification_reads VALUES(?,?)',(owner,event))
            c.commit(); return jsonify(ok=True)
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

def referral_code(c, owner):
    # Stable per-account alias, with a uniqueness constraint for concurrent requests.
    while True:
        row=c.execute('SELECT code FROM referral_codes WHERE student_id=?',(owner,)).fetchone()
        if row: return row['code']
        code=''.join(secrets.choice('23456789ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(8))
        c.execute('INSERT OR IGNORE INTO referral_codes(student_id,code) VALUES(?,?)',(owner,code))

# Private lesson-note conversations. The note owner is always derived server-side.
def question_threads(c):
    notes={r['id']:r for r in studio_read(c,'note')}
    users=admin_student_display_names(c)
    groups={}
    for m in studio_read(c,'note_question'):
        n=notes.get(m.get('note_id'))
        if not n or n['owner']!=m['owner'] or n['owner'] not in users: continue
        g=groups.setdefault(n['id'],{'note_id':n['id'],'title':n.get('title') or 'Lesson notes','student_name':users[n['owner']],'latest':m['created'],'preview':m['text'][:160],'unread':0})
        if m.get('sender')=='student' and not m.get('teacher_read'): g['unread']+=1
    return sorted(groups.values(),key=lambda g:g['latest'],reverse=True)

TEACHER_PUSH_OWNER='__teacher_questions__'

def teacher_question_email():
    value=os.environ.get('TEACHER_QUESTION_EMAIL','').strip()
    return value if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value) else ''

def teacher_notice_prefs(c):
    return {r['kind']+'_'+ch:bool(r[ch]) for r in c.execute('SELECT * FROM teacher_notice_preferences') for ch in TEACHER_CHANNELS}

@app.route('/api/admin/question-notifications',methods=['GET','POST'])
def teacher_question_notifications():
    if not auth(): return error('Teacher sign-in required.',403)
    with db() as c:
        if request.method=='POST':
            x=body(); values=x.get('preferences')
            if values is None and all(type(x.get(k)) is bool for k in ('email','push')):
                values=dict(teacher_notice_prefs(c),question_email=x['email'],question_push=x['push'])
            if not isinstance(values,dict) or any(type(values.get(k)) is not bool for k in TEACHER_PREF_KEYS): return error('Invalid preferences.')
            c.execute('BEGIN IMMEDIATE')
            for kind in TEACHER_NOTICE_LABELS:
                c.execute('UPDATE teacher_notice_preferences SET email=?,push=?,web=? WHERE kind=?',(*(int(values[kind+'_'+ch]) for ch in TEACHER_CHANNELS),kind))
            c.execute('UPDATE teacher_question_preferences SET email=?,push=? WHERE id=1',(int(values['question_email']),int(values['question_push'])))
            c.commit()
        prefs=teacher_notice_prefs(c)
        return jsonify(preferences=prefs,email=prefs['question_email'],push=prefs['question_push'],emailConfigured=bool(teacher_question_email()),emailReady=bool(teacher_question_email() and notification_ready()),pushReady=push_ready(),devices=c.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=?',(TEACHER_PUSH_OWNER,)).fetchone()[0])

@app.post('/api/admin/question-push')
def teacher_question_push():
    if not auth(): return error('Teacher sign-in required.',403)
    x=body(); endpoint=x.get('endpoint')
    with db() as c:
        if x.get('disconnect') is True:
            if not isinstance(endpoint,str): return error('Invalid endpoint.')
            c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',(TEACHER_PUSH_OWNER,endpoint));return jsonify(ok=True)
        keys=x.get('keys')
        if not push_ready(): return error('휴대폰 알림 발송이 아직 설정되지 않았습니다.',503)
        if not push_endpoint_valid(endpoint) or not isinstance(keys,dict) or not b64_size(keys.get('p256dh'),65) or not b64_size(keys.get('auth'),16): return error('Invalid push subscription.')
        if throttled('teacher-question-push'): return error('Try again later.',429)
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=? AND endpoint<>?',(TEACHER_PUSH_OWNER,endpoint)).fetchone()[0]>=10: return error('기기 연결 한도에 도달했습니다.',409)
        c.execute('INSERT OR REPLACE INTO push_subscriptions VALUES(?,?,?,?,?)',(endpoint,TEACHER_PUSH_OWNER,keys['p256dh'],keys['auth'],time.time()));c.commit()
        return jsonify(ok=True)

@app.route('/api/studio/direct-messages', methods=['GET','POST'])
def direct_messages():
    if review_request(): return error('Unavailable in review mode.',403)
    try:
        with db() as c:
            teacher=auth(); a=student(c)
            if not teacher and (not a or a['guest_trial']): return error('Member sign-in required.',403)
            if request.method=='POST': c.execute('BEGIN IMMEDIATE')
            x=body() if request.method=='POST' else request.args
            owner=studio_text(x,'owner',100,False) if teacher else a['id']
            if teacher and not owner and request.method=='GET':
                names=admin_student_display_names(c)
                return jsonify(students=[dict(id=r['id'],name=names.get(r['id'],r['name']),username=r['username'] or '',unread=sum(1 for m in studio_read(c,'direct_message',r['id']) if m.get('sender')=='student' and not m.get('teacher_read'))) for r in c.execute("SELECT id,name,username FROM students WHERE verified=1 AND id NOT LIKE 'trial%' ORDER BY name")])
            target=c.execute("SELECT id FROM students WHERE id=? AND verified=1 AND id NOT LIKE 'trial%'",(owner,)).fetchone()
            if not target: return error('Student not found.',404)
            messages=studio_read(c,'direct_message',owner)
            if request.method=='POST':
                if x.get('action')=='send':
                    text=studio_text(x,'text',3000)
                    if len(messages)>=2000: return error('Conversation limit reached.',409)
                    if throttled('direct_message'): return error('Please try again later.',429)
                    message_id=studio_save(c,'direct_message',owner,dict(text=text,sender='teacher' if teacher else 'student',teacher_read=teacher,student_read=not teacher))
                    if teacher:
                        queue_content_notification(c,'direct_message_notice',message_id,owner=owner)
                    else:
                        c.execute('INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)',('direct_message:'+message_id,'direct_message',owner,'',time.time()))
                elif x.get('action')=='read':
                    field='teacher_read' if teacher else 'student_read'
                    ids=x.get('ids',[])
                    if not isinstance(ids,list) or len(ids)>2000 or not all(isinstance(i,str) for i in ids): return error('Invalid message IDs.')
                    for m in messages:
                        if m['id'] in ids and m.get('sender')==('student' if teacher else 'teacher') and not m.get(field):
                            payload={k:v for k,v in m.items() if k not in ('id','kind','owner','created')}
                            payload[field]=True
                            studio_save(c,'direct_message',owner,payload,m['id'])
                else: return error('Invalid action.')
                c.commit()
                return jsonify(ok=True)
            return jsonify(messages=sorted(messages,key=lambda m:(m['created'],m['id'])))
    except (ValueError,TypeError,KeyError) as e: return error(str(e))


@app.get('/api/studio/note-inbox')
def note_inbox():
    if not auth(): return error('Teacher sign-in required.',403)
    with db() as c:
        threads=question_threads(c)
        return jsonify(threads=threads,unread=sum(g['unread'] for g in threads))

@app.route('/api/studio/note-conversation',methods=['GET','POST'])
def note_conversation():
    if review_request(): return error('Unavailable in review mode.',403)
    try:
        x=body() if request.method=='POST' else {'note_id':request.args.get('note_id','')}
        ident=studio_text(x,'note_id',100)
        with db() as c:
            teacher=auth(); a=student(c)
            if not teacher and (not a or a['guest_trial']): return error('Member sign-in required.',403)
            if request.method=='POST': c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT * FROM studio_items WHERE id=? AND kind='note'",(ident,)).fetchone()
            if not row or (not teacher and row['owner']!=a['id']): return error('Lesson note not found.',404)
            owner=row['owner']; target=c.execute('SELECT name FROM students WHERE id=?',(owner,)).fetchone()
            if not target: return error('Lesson note not found.',404)
            n=note_display_metadata(c,dict(json.loads(row['payload']),id=ident,owner=owner))
            messages=[m for m in studio_read(c,'note_question',owner) if m.get('note_id')==ident]
            if request.method=='POST':
                action=x.get('action')
                if action=='read':
                    ids=x.get('ids',[])
                    if not isinstance(ids,list) or len(ids)>1000 or not all(isinstance(i,str) for i in ids): raise ValueError('Invalid message IDs.')
                    for m in messages:
                        field='teacher_read' if teacher else 'student_read'
                        if m['id'] in ids and m.get('sender')==('student' if teacher else 'teacher') and not m.get(field):
                            payload={k:v for k,v in m.items() if k not in ('id','kind','owner','created')}; payload[field]=True
                            studio_save(c,'note_question',owner,payload,m['id'])
                elif action=='send':
                    text=studio_text(x,'text',3000)
                    if teacher and not messages: return error('There is no student question yet.',409)
                    if len(messages)>=500: return error('이 수업 일지의 메시지 한도에 도달했습니다.',409)
                    if throttled('lesson_question'): return error('Please try again in a few minutes.',429)
                    prefs=c.execute('SELECT email,push FROM teacher_question_preferences WHERE id=1').fetchone()
                    message_id=studio_save(c,'note_question',owner,{'note_id':ident,'text':text,'sender':'teacher' if teacher else 'student','teacher_read':bool(teacher),'student_read':not teacher,'notify_email':bool(not teacher and prefs['email']),'notify_push':bool(not teacher and prefs['push'])})
                    if teacher: queue_content_notification(c,'lesson_reply_notice',message_id,owner=owner)
                else: raise ValueError('Invalid action.')
                c.commit()
                return jsonify(ok=True)
            messages.sort(key=lambda m:(m['created'],m['id']))
            return jsonify(note=n,student_name=admin_student_display_names(c).get(owner,target['name']) if teacher else target['name'],messages=[{**{k:m[k] for k in ('id','text','sender','created','teacher_read')},'student_read':bool(m.get('student_read'))} for m in messages])
    except (ValueError,TypeError,KeyError) as e: return error(str(e))


# Authenticated, on-site notification center. External delivery choices are unchanged.
def site_notice_rows(c, teacher, owner):
    rows=[]
    notes={r['id']:r for r in studio_read(c,'note',None if teacher else owner)}
    names=admin_student_display_names(c) if teacher else {}
    for m in studio_read(c,'note_question',None if teacher else owner):
        n=notes.get(m.get('note_id'))
        if not n or n['owner']!=m['owner'] or m.get('sender')!=('student' if teacher else 'teacher'): continue
        if teacher and m['owner'] not in names: continue
        rows.append(dict(id='qa:'+m['id'],title='새로운 수업 일지 질문' if teacher else 'Karen의 답변이 도착했어요',detail=((names[m['owner']]+' · ') if teacher else '')+(n.get('title') or 'Lesson notes'),created=m['created'],read=bool(m.get('teacher_read' if teacher else 'student_read')),target='note',note_id=n['id']))
    if not teacher:
        reads={r[0] for r in c.execute('SELECT event_key FROM site_notification_reads WHERE owner=?',(owner,))}
        for doc in reader_library_expiring(c,owner,time.time()):
            key='reader_expiry:'+doc['id']
            rows.append(dict(id=key,title='Reader 문서 보관 기간 만료 예정',detail=doc['name']+' · '+datetime.fromtimestamp(doc['expires'],KST).date().isoformat()+' 만료 · 필요한 경우 미리 다운로드해 주세요.',created=doc['expires']-READER_WARNING_SECONDS,read=key in reads,target='reader',note_id=''))
        # In-site reminders are available even if external email/push is disabled.
        # Reviewed, cancelled and no-show lessons disappear from the actionable inbox.
        for b,ended in available_review_bookings(c,owner,now()):
            key=review_notice_key(owner,b['id'])
            rows.append(dict(id=key,title='수업 후기를 작성할 수 있어요',detail=f"{b['date']} {b['start']} · {b['duration']}분 수업의 솔직한 후기를 남겨주세요.",created=ended,read=key in reads,target='reviews',note_id=''))
        for r in c.execute("SELECT * FROM content_notification_events WHERE student_id=? ORDER BY (kind='review_gift_select_notice' AND created>?) DESC,created DESC LIMIT 250",(owner,time.time()-GIFT_SELECTION_SECONDS)):
            kind=r['kind']; obj=r['object_id']
            if kind in ('lesson_reply_notice','review_available_notice','material_notice','contact_reply_notice','direct_message_notice') or kind not in CONTENT_NOTIFICATION_TEXT or not content_notification_allowed(c,r): continue
            title,detail=garden_notice_text(obj) if kind=='garden_growth_notice' else CONTENT_NOTIFICATION_TEXT[kind]
            target={'lesson_note_notice':'note','student_board_notice':'board','beatitudes_notice':'daily','promotion_notice':'daily','payment_notice':'profile','refund_notice':'profile','review_gift_notice':'reviews','review_gift_select_notice':'gift_selection','garden_growth_notice':'garden'}.get(kind,'board')
            if kind=='comment_reply_notice':
                comment=c.execute('SELECT post_id FROM board_comments WHERE id=?',(obj,)).fetchone()
                if comment and comment['post_id'].startswith('daily:'): target='daily'
            row=dict(id=r['event_key'],title=title,detail=detail,created=r['created'],read=r['event_key'] in reads,target=target,note_id=obj if target=='note' else '')
            if kind=='comment_reply_notice' and comment: row['post_id']=comment['post_id'][6:] if target=='daily' else comment['post_id']
            if kind=='review_gift_select_notice':
                g=next(g for g in studio_read(c,'review_gift',owner) if g['id']==obj)
                row.update(gift_id=obj,selection_expires=g['selection_expires'])
            elif kind=='review_gift_notice':
                g=next(g for g in studio_read(c,'review_gift',owner) if g['id']==obj)
                row['detail']=GIFT_DRINKS.get(g.get('drink'),'컴포즈커피 기프티콘')+' 발송 완료'+(' · 사용기한 '+g['use_expires'] if g.get('use_expires') else '')
            rows.append(row)
        for b in c.execute("SELECT id,date,start,meeting_url,meeting_updated FROM bookings WHERE student_id=? AND lesson_mode='online' AND meeting_url<>'' AND status IN ('paid','demo') AND (date || 'T' || end)>?",(owner,now().strftime('%Y-%m-%dT%H:%M'))):
            key='meet:'+b['id']+':'+hashlib.sha256((b['date']+b['start']+b['meeting_url']+str(b['meeting_updated'])).encode()).hexdigest()[:16]
            rows.append(dict(id=key,title='온라인 수업 링크',detail=b['date']+' '+b['start']+' · Google Meet',created=b['meeting_updated'],read=key in reads,target='booking',note_id=''))
        for r in c.execute('SELECT * FROM site_reminders WHERE owner=? ORDER BY created DESC LIMIT 100',(owner,)):
            key=r['event_key']; target='profile' if key.startswith(('reward:','expiry:','low:','renewal:')) else 'booking'
            rows.append(dict(id=key,title=r['title'],detail=r['detail'].replace(' (한국 시간)','').replace(' (한국시간)','').replace(' (KST)',''),created=r['created'],read=key in reads,target=target,note_id=''))
    reads={r[0] for r in c.execute('SELECT event_key FROM site_notification_reads WHERE owner=?',(owner,))}
    if teacher:
        for r in studio_read(c,'review'):
            if r.get('state')!='pending': continue
            key='review_pending:'+r['id']
            rows.append(dict(id=key,title='새 수강 후기 · 확인 필요',detail=names.get(r['owner'],'수강생')+' · '+'★'*int(r.get('rating',0)),created=r['created'],read=key in reads,target='reviews',note_id=''))
        for r in studio_read(c,'customer_enquiry')[:100]:
            key='contact:'+r['id']; rows.append(dict(id=key,title='고객센터 문의',detail=r['title'],created=r['created'],read=key in reads,target='contact',note_id=''))
    else:
        for r in studio_read(c,'lesson_material',owner)[:100]:
            key='material:'+r['id']; rows.append(dict(id=key,title='새로운 수업 자료',detail=r['title'],created=r['created'],read=key in reads,target='materials',note_id=r['id']))
        for r in studio_read(c,'customer_enquiry',owner)[:100]:
            for reply in r.get('replies',[]):
                key='contact_reply:'+reply['id']; rows.append(dict(id=key,title='고객센터 답변',detail=r['title'],created=reply['created'],read=key in reads,target='contact',note_id=''))
    for m in studio_read(c,'direct_message',None if teacher else owner)[:300]:
        if m.get('sender')!=('student' if teacher else 'teacher') or (teacher and m['owner'] not in names): continue
        key='dm:'+m['id']
        rows.append(dict(id=key,title='New private message' if teacher else '새 개인 메시지',detail=names.get(m['owner'],'Student') if teacher else 'Messages에서 확인해 주세요.',created=m['created'],read=key in reads or bool(m.get('teacher_read' if teacher else 'student_read')),target='direct_message',note_id=m['owner'] if teacher else ''))
    if teacher:
        prefs=teacher_notice_prefs(c)
        for event in c.execute("SELECT * FROM teacher_notice_events WHERE kind IN ('signup','booking','purchase','refund','cancellation','system_error') ORDER BY created DESC LIMIT 300"):
            if event['kind'] not in ('cancellation','system_error') and event['owner'] not in names: continue
            key='teacher:'+event['id']; detail=' · '.join(v for v in (('System' if event['kind']=='system_error' else names.get(event['owner'],'Former student')),event['detail']) if v)
            if event['id'].startswith('purchase:bank-request:'): continue
            rows.append(dict(id=key,title='AI 서비스 비용 알림' if event['id'].startswith('system_error:ai-budget:') else TEACHER_NOTICE_LABELS[event['kind']],detail=detail,created=event['created'],read=key in reads,target='teacher_health' if event['kind']=='system_error' else 'teacher_calendar' if event['kind'] in ('booking','cancellation') else 'teacher_students',note_id=''))
        def visible(r):
            key=r['id']; kind='direct_message' if key.startswith('dm:') else 'question' if key.startswith('qa:') else 'review' if key.startswith('review_pending:') else 'contact' if key.startswith('contact:') else key.split(':',2)[1] if key.startswith('teacher:') else ''
            return prefs.get(kind+'_web',True)
    else:
        prefs=c.execute('SELECT * FROM students WHERE id=?',(owner,)).fetchone()
        def visible(r):
            key=r['id']; kind=None
            if key.startswith('content:'): kind=key.split(':',2)[1]
            elif key.startswith('qa:'): kind='lesson_reply_notice'
            elif key.startswith('dm:'): kind='direct_message_notice'
            elif key.startswith('material:'): kind='material_notice'
            elif key.startswith('contact_reply:'): kind='contact_reply_notice'
            elif key.startswith(('reviewavailable:','review_available:','review-available:')) or r['target']=='reviews' and r['title']=='수업 후기를 작성할 수 있어요': kind='review_available_notice'
            elif key.startswith('reminder:'): kind='booking_reminder'
            elif key.startswith(('low:','expiry:','renewal:')): kind='renewal_reminder'
            elif key.startswith('adminchange:'): kind='admin_change_reminder'
            elif key.startswith('slotwatch:'): kind='slot_notice'
            # Gift choice is an actionable service record; keep it accessible even when optional alerts are off.
            if r['target']=='gift_selection': return True
            return not kind or kind not in NOTIFICATION_KINDS or bool(prefs and prefs[kind+'_web'])
    return sorted((r for r in rows if visible(r)),key=lambda r:(r['target']=='gift_selection',r['created'],r['id']),reverse=True)[:100]

@app.route('/api/studio/notification-center',methods=['GET','POST'])
def site_notification_center():
    if review_request(): return error('Unavailable in review mode.',403)
    with db() as c:
        teacher=auth(); a=student(c)
        if not teacher and (not a or a['guest_trial']): return error('Member sign-in required.',403)
        owner='__teacher__' if teacher else a['id']
        if request.method=='POST': c.execute('BEGIN IMMEDIATE')
        if not teacher and request.method=='GET':
            # Refresh due website reminders on demand, even if email/push dispatch is not configured.
            for key,email,subject,content in notification_events(c,now(),owner):
                if email==a['email'] and not key.startswith('content:'):
                    c.execute('INSERT OR IGNORE INTO site_reminders VALUES(?,?,?,?,?)',(key,owner,subject,content,time.time()))
        rows=site_notice_rows(c,teacher,owner)
        if request.method=='POST':
            x=body(); ids=x.get('ids'); read=x.get('read',True)
            if not isinstance(ids,list) or len(ids)>100 or not all(isinstance(i,str) for i in ids): return error('Invalid notification IDs.')
            if type(read) is not bool: return error('Invalid read status.')
            if not read and not teacher: return error('Teacher access required.',403)
            wanted=set(ids)
            for r in rows:
                if r['id'] not in wanted or r['read']==read: continue
                key=r['id']
                if key.startswith('qa:') or (not read and key.startswith('dm:')):
                    kind='note_question' if key.startswith('qa:') else 'direct_message'
                    row=c.execute("SELECT * FROM studio_items WHERE id=? AND kind=?",(key[3:],kind)).fetchone()
                    if row:
                        payload=json.loads(row['payload']); payload['teacher_read' if teacher else 'student_read']=read
                        c.execute("UPDATE studio_items SET payload=? WHERE id=? AND kind=? AND owner=?",(json.dumps(payload,ensure_ascii=False),row['id'],kind,row['owner']))
                if not read:
                    c.execute('DELETE FROM site_notification_reads WHERE owner=? AND event_key=?',(owner,key))
                elif not key.startswith('qa:'):
                    c.execute('INSERT OR IGNORE INTO site_notification_reads VALUES(?,?)',(owner,key))
            c.commit()
            rows=site_notice_rows(c,teacher,owner)
        return jsonify(items=rows,unread=sum(not r['read'] for r in rows))

def save_historical_note(c,owner,name,x):
    # No bookings, payment records, pass transactions or attendance counts are created.
    if not isinstance(x.get('lesson_date'),str): raise ValueError('Choose a lesson date.')
    d=date.fromisoformat(x['lesson_date'])
    if d.isoformat()!=x['lesson_date'] or d.year<1900: raise ValueError('Choose a valid lesson date.')
    start=studio_text(x,'lesson_start',5,required=False)
    if start:
        mins(start)
    ident=studio_text(x,'booking',100,required=False)
    old=None
    if ident:
        old=next((r for r in studio_read(c,'note',owner) if r.get('historical') is True and r.get('booking')==ident),None)
        if not old: raise ValueError('Historical lesson not found.')
    else:
        ident='historical_'+secrets.token_hex(16)
    text=studio_text(x,'text',8000,required=False)
    prev=studio_text(x,'hw_previous',4000,required=False)
    assigned=studio_text(x,'hw_today',4000,required=False)
    if not (text or prev or assigned or x.get('attachment')): raise ValueError('Enter lesson content or homework.')
    title=studio_text(x,'title',160,required=False) or default_lesson_note_title(name,d.isoformat())
    payload={'booking':ident,'historical':True,'student_name':name,'lesson_date':d.isoformat(),'lesson_start':start,'title':title,'text':text,'rich':clean_rich(x.get('rich')),'attachment':studio_attachment(x) or (old or {}).get('attachment'),'hw_previous':prev,'hw_today':assigned}
    ident_note=studio_save(c,'note',owner,payload,old['id'] if old else None)
    if 'teacher_private' in x:
        private=studio_text(x,'teacher_private',8000,required=False)
        prior=next((r for r in studio_read(c,'teacher_lesson_note',owner) if r.get('booking')==ident),None)
        if private: studio_save(c,'teacher_lesson_note',owner,{'booking':ident,'text':private,'updated':time.time()},prior['id'] if prior else None)
        elif prior: c.execute("DELETE FROM studio_items WHERE id=? AND kind='teacher_lesson_note' AND owner=?",(prior['id'],owner))
    # Imported history is visible in My Notes, without sending a new-lesson alert.
    return ident_note

@app.get('/api/studio/workspace')
def studio_workspace():
    with db() as c:
        a=student(c); teacher=auth()
        if not a and not teacher: return error('Sign in first.',401)
        excluded=('message','wait','daily_marketing','note_question','review_gift','lesson_material','customer_enquiry','direct_message','pdf_study')
        excluded+=('mistake','teacher_enrollment_history')
        excluded+=('vocab','scrap','lesson_annotation') if teacher else ('teacher_lesson_note','learning_goal','teacher_profile_note','teacher_level_history')
        items=studio_read(c,owner=None if teacher else a['id'],exclude_kinds=excluded)
        expire(c)
        items=[note_display_metadata(c,r) if r['kind']=='note' else r for r in items]
        for r in items:
            if r['kind']=='scrap' and str(r.get('post_id','')).startswith('daily:'):
                row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(r['post_id'][6:],)).fetchone()
                if row:
                    source=json.loads(row['payload'])
                    if source.get('published') is True:
                        for key in ('source','url','studio_video'):
                            if key not in r: r[key]=source.get(key)
                    else: r['studio_video']=False
                else: r['studio_video']=False
        return jsonify(items=items,students=[dict(r) for r in c.execute('SELECT id,name,CASE WHEN email LIKE \'%@invite.blissful.invalid\' THEN COALESCE((SELECT NULLIF(i.email,students.email) FROM student_invitations i WHERE i.student_id=students.id AND i.activated_at IS NULL),\'\') ELSE COALESCE(guest_contact_email,email) END AS email,phone,created,birth_date,username,english_first_name,english_last_name,english_middle_initial,guest_focus,COALESCE(english_display_name(english_first_name,english_last_name,english_middle_initial),username,board_public_id(id)) AS public_id,avatar,(SELECT created FROM student_invitations i WHERE i.student_id=students.id) AS invited_at,(SELECT sent_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_sent_at,(SELECT delivery_state FROM student_invitations i WHERE i.student_id=students.id) AS invitation_delivery,(SELECT activated_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_activated_at,EXISTS(SELECT 1 FROM student_invitations i WHERE i.student_id=students.id AND i.activated_at IS NULL) AS invited_pending,enrollment_status FROM students ORDER BY name')] if teacher else [],adjustments=[dict(r) for r in c.execute('SELECT * FROM pass_adjustments ORDER BY created DESC')] if teacher else [],code=referral_code(c,a['id']) if a else None)

def merge_private_student_records(c, source, target):
    """Move teacher-created records into a verified member, in the caller's transaction."""
    old, new = source['id'], target['id']
    if old == new:
        raise ValueError('같은 프로필은 병합할 수 없습니다.')
    if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND status IN ('pending','bank_pending','card_pending','processing','review','refund_pending')",(old,)).fetchone() or c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('pending','processing','review')",(old,)).fetchone():
        raise ValueError('처리 중인 결제 또는 예약을 먼저 정리해 주세요.')
    if c.execute("SELECT 1 FROM lesson_note_drafts a JOIN lesson_note_drafts b ON a.booking=b.booking WHERE a.owner=? AND b.owner=?",(old,new)).fetchone():
        raise ValueError('양쪽에 같은 수업일지 초안이 있습니다. 먼저 초안을 저장해 주세요.')
    # Keep both accounts' records, original IDs, dates, pass balances and visibility kinds.
    # Never replace the member's credentials or silently discard a conflicting record.
    tables = {
        'pass_orders':'student_id', 'pass_adjustments':'student_id', 'manual_payment_receipts':'student_id', 'accounting_entries':'student_id',
        'booking_events':'student_id', 'studio_items':'owner',
        'lesson_note_drafts':'owner', 'teacher_notice_events':'owner',
        'content_notification_events':'student_id', 'site_reminders':'owner',
        'site_notification_reads':'owner', 'learning_garden':'owner',
        'learning_garden_cycles':'owner', 'referral_codes':'student_id',
        'board_posts':'author_id', 'board_comments':'student_id',
        'board_comment_likes':'student_id', 'board_scrap_events':'student_id',
        'post_thanks':'student_id',
    }
    existing={r['name'] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table,column in tables.items():
        if table in existing:
            c.execute(f'UPDATE "{table}" SET "{column}"=? WHERE "{column}"=?',(new,old))
    c.execute('UPDATE bookings SET student_id=?,name=?,email=?,phone=? WHERE student_id=?',(new,target['name'],target['email'],target['phone'],old))
    for item in studio_read(c,'referral'):
        if item.get('referrer')==old:
            if item['owner']==new:
                raise ValueError('추천 기록이 충돌합니다. 병합할 수 없습니다.')
            payload={k:v for k,v in item.items() if k not in ('id','kind','owner','created')}
            payload['referrer']=new
            studio_save(c,'referral',item['owner'],payload,item['id'])
    if len(studio_read(c,'referral',new))>1:
        raise ValueError('양쪽에 추천 기록이 있습니다. 병합할 수 없습니다.')
    if not target['birth_date'] and source['birth_date']:
        c.execute('UPDATE students SET birth_date=? WHERE id=?',(source['birth_date'],new))
    # A private placeholder never has an authenticated session. Revoke any obsolete tokens.
    for table,column in (('account_tokens','student_id'),('student_remember_sessions','student_id'),('student_invitations','student_id')):
        c.execute(f'DELETE FROM "{table}" WHERE "{column}"=?',(old,))
    # If future features add another owner table, fail closed rather than deleting its records.
    owner_columns={'owner','student_id','author_id','post_owner','author','referrer'}
    for table in existing-{'students'}:
        quoted='"'+table.replace('"','""')+'"'
        for column in {r['name'] for r in c.execute('PRAGMA table_info('+quoted+')')} & owner_columns:
            if c.execute('SELECT 1 FROM '+quoted+' WHERE "'+column+'"=? LIMIT 1',(old,)).fetchone():
                raise ValueError('별도 연결이 필요한 기록이 있어 병합하지 않았습니다.')
    c.execute('DELETE FROM students WHERE id=?',(old,))
    app.logger.info('Teacher merged private student profile %s into %s',old,new)


@app.post('/api/admin/private-student')
def admin_private_student():
    """Teacher-only placeholder; verified signup claims the same student ID."""
    if not auth(): return error('Teacher access required.',403)
    if review_request() or STAGING or REVIEW_MODE: return error('Private profiles require the live teacher workspace.',403)
    action='create'
    try:
        x=body(); action=x.get('action','create')
        email=studio_text(x,'email',200,required=False).lower()
        if email and (not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or email.endswith('.invalid')):
            return error('올바른 이메일 주소를 입력해 주세요.')
        if email and x.get('confirmed') is not True:
            return error('학생 본인의 이메일인지 확인해 주세요.')
        if action not in ('create','link','merge'): return error('Invalid action.')
        if action=='merge' and (not email or x.get('confirmed') is not True): return error('병합할 회원 이메일을 확인해 주세요.')
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if action=='create':
                name=studio_text(x,'name',100)
                phone=studio_text(x,'phone',40,required=False)
                if phone: phone=trial_phone(phone)
                ident=secrets.token_hex(16)
            else:
                ident=studio_text(x,'student_id',100)
                row=c.execute("SELECT i.student_id FROM student_invitations i JOIN students s ON s.id=i.student_id WHERE i.student_id=? AND i.activated_at IS NULL AND i.delivery_state='private' AND s.verified=0 AND s.email LIKE '%@invite.blissful.invalid'",(ident,)).fetchone()
                if not row: return error('가입 전 선생님 전용 프로필만 연결할 수 있습니다.',409)
            placeholder=ident+'@invite.blissful.invalid'
            if email:
                member=c.execute('SELECT * FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone()
                if member:
                    if action=='create' or not member['verified'] or member['id'].startswith('trialguest_') or member['id']=='toss_review_student_v1':
                        return error('인증된 기존 회원 계정만 연결할 수 있습니다.',409)
                    if action=='link':
                        return jsonify(ok=True,merge_required=True,target={'id':member['id'],'name':member['name'],'email':member['email'],'phone':member['phone'] or ''})
                    if x.get('target_id')!=member['id'] or x.get('merge_confirmed') is not True:
                        return error('병합할 회원을 다시 확인해 주세요.',409)
                    source=c.execute('SELECT * FROM students WHERE id=?',(ident,)).fetchone()
                    merge_private_student_records(c,source,member)
                    c.commit()
                    return jsonify(ok=True,merged=True,student_id=member['id'])
                if action=='merge': return error('기존 회원 정보가 변경되었습니다. 다시 확인해 주세요.',409)
                if c.execute('SELECT 1 FROM student_invitations WHERE email=? COLLATE NOCASE AND student_id<>?',(email,ident)).fetchone():
                    return error('다른 학생 프로필에 연결된 이메일입니다.',409)
            if action=='create':
                t=time.time()
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,0)',(ident,name,placeholder,phone,password_hash(secrets.token_urlsafe(48)),t))
                c.execute("INSERT INTO student_invitations(student_id,email,created,delivery_state) VALUES(?,?,?,'private')",(ident,email or placeholder,t))
            else:
                c.execute('UPDATE student_invitations SET email=? WHERE student_id=?',(email or placeholder,ident))
            c.commit()
        return jsonify(ok=True,student_id=ident)
    except ValueError as exc:
        return error(str(exc) if action=='merge' else '학생 이름, 이메일 또는 휴대폰 번호를 확인해 주세요.',409 if action=='merge' else 400)
    except TypeError: return error('학생 이름, 이메일 또는 휴대폰 번호를 확인해 주세요.')
    except sqlite3.IntegrityError: return error('중복되거나 충돌하는 기록이 있어 연결하지 않았습니다. 기존 기록은 유지됩니다.',409)

@app.post('/api/admin/account-invitation')
def admin_account_invitation():
    if not auth() or session.get('student_id'): return error('Teacher access required.',403)
    if review_request() or STAGING or REVIEW_MODE or not MAIL_READY: return error('Invitation email requires a public website and configured email delivery.',503)
    if throttled('account-invite'): return error('Too many invitations. Please try again later.',429)
    try:
        x=body(); email=studio_text(x,'email',200).lower()
        if x.get('confirmed') is not True or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or email.endswith('.invalid'):
            return error('Confirm a valid recipient email.')
        name=studio_text(x,'name',100,False)
        if any(ch in name for ch in ('\r','\n')): return error('Enter a valid name.')
        origin=urlsplit(BASE_URL)
        if origin.scheme!='https' or not origin.netloc or origin.username or origin.password or origin.path or origin.query or origin.fragment: return error('Configure the public website URL.',503)
        link=origin.scheme+'://'+origin.netloc+'/?page=signup'
        recipient_hash=hmac.new(SESSION_KEY.encode(),email.encode(),hashlib.sha256).hexdigest()
        t=time.time()
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM students WHERE email=?',(email,)).fetchone(): return error('This email already has an account.',409)
            c.execute('DELETE FROM account_invite_attempts WHERE created<?',(t-86400,))
            if c.execute('SELECT 1 FROM account_invite_attempts WHERE recipient_hash=? AND created>?',(recipient_hash,t-3600)).fetchone(): return error('An invitation was recently attempted. Try again in one hour.',429)
            if c.execute('SELECT COUNT(*) FROM account_invite_attempts').fetchone()[0]>=30: return error('Daily invitation limit reached.',429)
            invite=c.execute("SELECT student_id,activated_at FROM student_invitations WHERE email=?",(email,)).fetchone()
            if invite and invite['activated_at'] is not None: return error('This email already has an account.',409)
            if invite:
                ident=invite['student_id']
                c.execute("UPDATE student_invitations SET delivery_state='sending' WHERE student_id=?",(ident,))
            else:
                ident=secrets.token_hex(16)
                # The real invitation email is stored only in the teacher-only invitation table.
                # No password is issued; the placeholder cannot authenticate.
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,0)',(ident,name or 'Invited student',ident+'@invite.blissful.invalid','',password_hash(secrets.token_urlsafe(48)),t))
                c.execute("INSERT INTO student_invitations(student_id,email,created,delivery_state) VALUES(?,?,?,'sending')",(ident,email,t))
            c.execute('INSERT INTO account_invite_attempts VALUES(?,?)',(recipient_hash,t));c.commit()
        msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 회원가입 초대'
        greeting=(name+'님, 안녕하세요!') if name else '안녕하세요!'
        msg.set_content(greeting+'\n\n블리스풀 영어 스튜디오에 초대합니다.\n아래 링크에서 직접 이메일 인증을 완료하고 회원가입해 주세요.\n\n'+link+'\n\n가입을 원하지 않으시면 이 메일을 무시하셔도 됩니다.\n감사합니다.\nBlissful English Studio')
        delivered=deliver_email(msg)
        with db() as c:
            c.execute("UPDATE student_invitations SET delivery_state=?,sent_at=CASE WHEN ? THEN ? ELSE sent_at END WHERE student_id=?",('sent' if delivered else 'unconfirmed',int(bool(delivered)),time.time(),ident))
        if not delivered: return error('Email delivery could not be confirmed. Check the mail service before retrying.',502)
        return jsonify(ok=True,student_id=ident)
    except (ValueError,TypeError): return error('Check the recipient name and email.')

@app.post('/api/admin/student-enrollment-status')
def admin_student_enrollment_status():
    """Reversible teacher-side enrollment classification, not account deletion."""
    if not auth(): return error('Teacher access required.',403)
    x=body()
    ident=x.get('student_id'); status=x.get('enrollment_status')
    if not isinstance(ident,str) or not ident or not isinstance(status,str) or status not in ('active','inactive','withdrawn'):
        return error('Invalid student or enrollment status.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT enrollment_status FROM students WHERE id=?',(ident,)).fetchone()
        if not row: return error('Student not found.',404)
        old=row['enrollment_status'] or 'active'
        if 'expected_status' in x and x['expected_status']!=old: return error('Student status changed. Refresh first.',409)
        if old!=status:
            c.execute('UPDATE students SET enrollment_status=? WHERE id=?',(status,ident))
            studio_save(c,'teacher_enrollment_history',ident,dict(previous=old,current=status))
        c.commit()
    return jsonify(ok=True,enrollment_status=status,previous_status=old)

@app.get('/api/admin/activity-log')
def admin_activity_log():
    if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
    with db() as c:
        names=admin_student_display_names(c)
        rows=[dict(created=r['created'],student=names.get(r['student_id'],'Former student'),action='Booking · '+r['action'],detail=(r['new_date'] or r['old_date'] or '')+' '+(r['new_start'] or r['old_start'] or '')) for r in c.execute("SELECT * FROM booking_events WHERE actor='admin' ORDER BY created DESC LIMIT 100")]
        rows += [dict(created=r['created'],student=names.get(r['owner'],'Former student'),action='Enrollment status',detail=r['previous']+' → '+r['current']) for r in studio_read(c,'teacher_enrollment_history')[:100]]
        rows += [dict(created=r['updated'],student=names.get(r['owner'],'Former student'),action='Lesson note draft',detail='Saved revision') for r in c.execute("SELECT owner,updated FROM lesson_note_drafts ORDER BY updated DESC LIMIT 100")]
        response=jsonify(items=sorted(rows,key=lambda r:r['created'],reverse=True)[:100]);response.headers['Cache-Control']='private, no-store';return response

@app.post('/api/admin/student-birth-date')
def admin_student_birth_date():
    if not auth(): return error('Teacher access required.',403)
    try:
        x=body(); ident=x.get('student_id'); value=x.get('birth_date')
        if not isinstance(ident,str) or not isinstance(value,str): raise ValueError('Invalid student or date.')
        if value:
            d=date.fromisoformat(value)
            if d.isoformat()!=value or d>now().date() or d.year<1900: raise ValueError('Enter a valid birth date.')
        with db() as c:
            r=c.execute('UPDATE students SET birth_date=? WHERE id=?',(value or None,ident))
            if not r.rowcount: return error('Student not found.',404)
        return jsonify(ok=True)
    except (ValueError,TypeError): return error('Enter a valid birth date.')

@app.post('/api/studio/action')
def studio_action():
    try:
        x=body(); act=x.get('action')
        with db() as c:
            teacher=auth(); a=student(c)
            if not teacher and not a: return error('Sign in first.',401)
            owner=x.get('owner') if teacher else a['id']
            c.execute('BEGIN IMMEDIATE');expire(c)
            target=c.execute('SELECT id,name,email,phone FROM students WHERE id=?',(owner,)).fetchone()
            if not target and not (teacher and act=='moderate' and isinstance(owner,str) and owner.startswith('guest_')): raise ValueError('Choose a student.')
            if act in ('wait','withdraw'): return error('Waiting list is no longer available.',403)
            if act=='message': return error('Messaging is disabled.',403)
            elif act=='scrap_add' and not teacher:
                if a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
                post=studio_text(x,'post_id',100)
                source=c.execute('SELECT * FROM board_posts WHERE id=?',(post,)).fetchone()
                if not source or source['visibility'] not in ('public','members') or session.get('review_scope'): return error('Post not found.',404)
                if any(r['post_id']==post for r in studio_read(c,'scrap',owner)):
                    c.commit(); return jsonify(ok=True,already_saved=True)
                if c.execute("SELECT COUNT(*) FROM studio_items WHERE kind='scrap' AND owner=?",(owner,)).fetchone()[0]>=300: return error('최대 300개까지 스크랩할 수 있습니다.')
                studio_save(c,'scrap',owner,{'post_id':post,'title':source['title'],'text':source['content'],'category':source['category'],'post_created':source['created'],'rich':source['rich'],'attachment':json.loads(source['attachment']) if source['attachment'] else None,'studio_authored':not bool(source['author_id'])})
            elif act=='daily_scrap_add' and not teacher:
                if a['guest_trial'] or review_request() or session.get('review_scope'): return error('Member sign-in required.',403)
                post=studio_text(x,'post_id',100)
                row=c.execute("SELECT payload,created FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(post,)).fetchone()
                if not row: return error('Post not found.',404)
                source=json.loads(row['payload'])
                if source.get('published') is not True: return error('Post not found.',404)
                key='daily:'+post
                if any(r.get('post_id')==key for r in studio_read(c,'scrap',owner)):
                    c.commit(); return jsonify(ok=True,already_saved=True)
                if c.execute("SELECT COUNT(*) FROM studio_items WHERE kind='scrap' AND owner=?",(owner,)).fetchone()[0]>=300: return error('최대 300개까지 스크랩할 수 있습니다.')
                studio_save(c,'scrap',owner,{'post_id':key,'source_type':'daily','title':source['title'],'text':source['content'],'expression':source.get('expression',''),'category':source['category'],'post_created':row['created'],'rich':source.get('rich'),'attachment':source.get('attachment'),'cards':source.get('cards',[]),'source':source.get('source'),'url':source.get('url'),'studio_video':bool(source.get('studio_video'))})
            elif act=='scrap_delete' and not teacher:
                if a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
                ident=studio_text(x,'id',100)
                c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='scrap'",(ident,owner))
            elif act=='student_lesson_note_edit' and not teacher:
                if a['guest_trial'] or review_request() or session.get('review_scope'): return error('Member sign-in required.',403)
                note_id=studio_text(x,'note_id',100)
                if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(note_id,owner)).fetchone(): return error('Lesson note not found.',404)
                text=studio_text(x,'text',8000,required=False)
                previous=studio_text(x,'hw_previous',4000,required=False)
                assigned=studio_text(x,'hw_today',4000,required=False)
                if not (text or previous or assigned): return error('편집할 수업 내용 또는 숙제를 입력해 주세요.')
                old=next((r for r in studio_read(c,'student_lesson_note_edit',owner) if r.get('note_id')==note_id),None)
                studio_save(c,'student_lesson_note_edit',owner,{'note_id':note_id,'text':text,'hw_previous':previous,'hw_today':assigned,'updated':time.time()},old['id'] if old else None)
            elif act=='lesson_annotation' and not teacher:
                if a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
                note_id=studio_text(x,'note_id',100)
                if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind IN ('note','lesson_material') AND owner=?",(note_id,owner)).fetchone(): return error('Lesson note or material not found.',404)
                revision=studio_text(x,'revision',64)
                marks=x.get('marks')
                if not isinstance(marks,list) or len(marks)>200: raise ValueError('Invalid annotations.')
                clean=[]
                for m in marks:
                    if not isinstance(m,dict) or type(m.get('start')) is not int or type(m.get('end')) is not int or not 0<=m['start']<m['end']<=100000 or m.get('type') not in ('highlight','underline'): raise ValueError('Invalid annotation.')
                    clean.append({'start':m['start'],'end':m['end'],'type':m['type']})
                old=next((r for r in studio_read(c,'lesson_annotation',owner) if r.get('note_id')==note_id),None)
                if clean: studio_save(c,'lesson_annotation',owner,{'note_id':note_id,'revision':revision,'marks':clean},old['id'] if old else None)
                elif old: c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='lesson_annotation'",(old['id'],owner))
            elif act=='vocab_add' and not teacher:
                payload={'expression':studio_text(x,'expression',200),'meaning':studio_text(x,'meaning',1000,required=False)}
                existing=studio_read(c,'vocab',owner)
                if any(' '.join(r.get('expression','').casefold().split())==' '.join(payload['expression'].casefold().split()) and (r.get('meaning','')==payload['meaning'] or not payload['meaning']) for r in existing):
                    c.commit();return jsonify(ok=True,already_saved=True)
                if len(existing)>=300: raise ValueError('최대 300개까지 저장할 수 있습니다.')
                if x.get('material_id'):
                    if a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
                    mid=studio_text(x,'material_id',100)
                    if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='lesson_material' AND owner=?",(mid,owner)).fetchone(): return error('Material not found.',404)
                    payload['material_id']=mid
                studio_save(c,'vocab',owner,payload)
            elif act=='vocab_update' and not teacher:
                ident=studio_text(x,'id',100)
                row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='vocab' AND owner=?",(ident,owner)).fetchone()
                if not row: return error('Expression not found.',404)
                payload=json.loads(row['payload'])
                payload['meaning']=studio_text(x,'meaning',1000,required=False)
                studio_save(c,'vocab',owner,payload,ident)
            elif act=='vocab_delete' and not teacher:
                ident=studio_text(x,'id',100)
                c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='vocab'",(ident,owner))
            elif act=='historical_note' and teacher:
                save_historical_note(c,owner,target['name'],x)
                if x.get('booking'): c.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?',(owner,x['booking']))
            elif act=='teacher_lesson_note' and teacher:
                ident=studio_text(x,'booking',100)
                b=c.execute("SELECT id FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')",(ident,owner)).fetchone()
                if not b and not any(r.get('historical') is True and r.get('booking')==ident for r in studio_read(c,'note',owner)): raise ValueError('Choose a valid lesson.')
                old=next((r for r in studio_read(c,'teacher_lesson_note',owner) if r.get('booking')==ident),None)
                text=studio_text(x,'text',8000,required=False)
                if text: studio_save(c,'teacher_lesson_note',owner,{'booking':ident,'text':text,'updated':time.time()},old['id'] if old else None)
                elif old: c.execute("DELETE FROM studio_items WHERE id=? AND kind='teacher_lesson_note' AND owner=?",(old['id'],owner))
            elif act=='student_level_set' and teacher:
                level=studio_text(x,'level',20)
                if level not in ('unassessed','A0','A1','A2','B1','B2','C1','C2'): raise ValueError('Invalid level.')
                note=studio_text(x,'text',4000,required=False)
                previous=next(iter(studio_read(c,'teacher_level_history',owner)),None)
                old=(previous or {}).get('level','unassessed')
                if old==level and not note: raise ValueError('Choose a different level or enter an assessment note.')
                before=garden_level_progress(c,owner) if not review_request() else None
                studio_save(c,'teacher_level_history',owner,{'level':level,'previous_level':old,'text':note})
                if before is not None: queue_garden_growth(c,owner,before,garden_level_progress(c,owner))
            elif act=='profile_note_add' and teacher:
                text=studio_text(x,'text',8000)
                studio_save(c,'teacher_profile_note',owner,{'text':text})
            elif act=='profile_note_delete' and teacher:
                ident=studio_text(x,'id',100)
                c.execute("DELETE FROM studio_items WHERE id=? AND kind='teacher_profile_note' AND owner=?",(ident,owner))
            elif act=='learning_goal_add' and teacher:
                text=studio_text(x,'text',4000)
                studio_save(c,'learning_goal',owner,{'text':text})
            elif act=='learning_goal_edit' and teacher:
                ident=studio_text(x,'id',100)
                text=studio_text(x,'text',4000)
                prior=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='learning_goal' AND owner=?",(ident,owner)).fetchone()
                if not prior: raise ValueError('Learning goal not found.')
                payload=json.loads(prior['payload'])
                payload.update(text=text,updated=time.time())
                c.execute("UPDATE studio_items SET payload=? WHERE id=? AND kind='learning_goal' AND owner=?",(json.dumps(payload,ensure_ascii=False),ident,owner))
            elif act=='learning_goal_delete' and teacher:
                ident=studio_text(x,'id',100)
                c.execute("DELETE FROM studio_items WHERE id=? AND kind='learning_goal' AND owner=?",(ident,owner))
            elif act=='note' and teacher:
                ident=studio_text(x,'booking',100); b=c.execute("SELECT * FROM bookings WHERE id=? AND student_id=?",(ident,owner)).fetchone()
                old=next((r for r in studio_read(c,'note',owner) if r['booking']==ident),None)
                if not b or (b['status'] not in ('paid','demo') and not old): raise ValueError('Choose a valid lesson.')
                note_id=studio_save(c,'note',owner,{'booking':ident,'title':studio_text(x,'title',160,required=False) or (old or {}).get('title') or default_lesson_note_title(target['name'], b['date']),'text':studio_text(x,'text',8000,required=False),'rich':clean_rich(x.get('rich')),'attachment':studio_attachment(x) or (old or {}).get('attachment'),'student_name':target['name'],'lesson_date':b['date'],'hw_previous':studio_text(x,'hw_previous',4000,required=False) if 'hw_previous' in x else (old or {}).get('hw_previous',''),'hw_today':studio_text(x,'hw_today',4000,required=False) if 'hw_today' in x else (old or {}).get('hw_today','')},old['id'] if old else None)
                c.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?',(owner,ident))
                if not old: queue_content_notification(c,'lesson_note_notice',note_id,owner)
            elif act=='manual' and teacher:
                d=parse_date(x.get('date','')); n=int(x.get('duration',0)); s=x.get('start',''); t=mins(s)
                if n not in PRICES or t not in range(hours(d)[0],hours(d)[1]-n+1,30) or datetime.fromisoformat(str(d)+'T'+s).replace(tzinfo=KST)<=now(): raise ValueError('Choose a valid future slot.')
                if s not in slots(c,d,n,lead=0): raise ValueError('Time unavailable.')
                status='paid' if real_pass_mode() else 'demo'; invited=bool(c.execute('SELECT 1 FROM student_invitations WHERE student_id=? AND activated_at IS NULL',(owner,)).fetchone()); alloc=[] if invited else debit_pass(c,owner,n,status,lesson_end(d,s,n))
                c.execute('INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,status,created,student_id,pass_order,pass_allocations,lesson_mode,lesson_location) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',('lesson_'+secrets.token_hex(16),str(d),s,hm(t+n),n,0,target['name'],target['email'],target['phone'],'Teacher booking',status,time.time(),owner,alloc[0][0] if alloc else None,json.dumps(alloc),checked_lesson_mode(x.get('lesson_mode','in_person')),lesson_location(d,x.get('lesson_mode','in_person'),x.get('lesson_location'))))
            elif act=='adjust' and teacher:
                n=int(x.get('duration',0)); q=int(x.get('delta',0)); reason=studio_text(x,'reason',200,required=False) or 'Teacher pass adjustment'
                if n not in PRICES or q==0 or abs(q)>100: raise ValueError('Invalid adjustment.')
                if q>0: studio_grant(c,owner,n,q,reason)
                else:
                    orders=usable_orders(c,owner,n,'paid' if real_pass_mode() else 'demo')
                    if sum(r['remaining'] for r in orders)<-q: raise ValueError('Not enough unused passes.')
                    left=-q
                    for r in orders:
                        take=min(left,r['remaining']);c.execute('UPDATE pass_orders SET remaining=remaining-? WHERE id=?',(take,r['id']));left-=take
                        if not left: break
                    c.execute('INSERT INTO pass_adjustments VALUES(?,?,?,?,?,?)',(secrets.token_hex(16),owner,n,q,reason,time.time()))
            elif act=='referral' and not teacher:
                if throttled('referral'): return error('Too many attempts. Try again later.',429)
                code=studio_text(x,'code',100)
                ref=c.execute('SELECT id FROM students WHERE id=?',(code,)).fetchone()
                if not ref:
                    ref=c.execute('SELECT s.id FROM referral_codes r JOIN students s ON s.id=r.student_id WHERE r.code=?',(code.upper(),)).fetchone()
                if not ref or ref['id']==owner or studio_read(c,'referral',owner): raise ValueError('Invalid code or referral already submitted.')
                studio_save(c,'referral',owner,{'referrer':ref['id'],'state':'pending'})
            elif act=='reward' and teacher:
                r=next((r for r in studio_read(c,'referral',owner) if r['id']==x.get('id') and r['state']=='pending'),None)
                if not r or not studio_completed(c,owner,regular=True): raise ValueError('The referred student must finish a lesson from a regular purchased bundle.')
                studio_grant(c,r['referrer'],50,1,'Referral reward');studio_save(c,'referral',owner,{'referrer':r['referrer'],'state':'approved'},r['id'])
            elif act=='review' and not teacher:
                return error('수업별 후기 작성 화면에서 등록해 주세요.',403)
            elif act=='moderate' and teacher:
                r=next((r for r in studio_read(c,'review',owner) if r['id']==x.get('id')),None)
                if not r or x.get('state') not in ('approved','rejected'): raise ValueError('Invalid review.')
                if x['state']=='approved' and r.get('booking') and not review_completed_booking(c,owner,r['booking']): raise ValueError('취소 또는 결석 수업 후기는 공개할 수 없습니다.')
                payload={k:v for k,v in r.items() if k not in ('id','owner','kind','created')}; payload['state']=x['state']
                studio_save(c,'review',owner,payload,r['id'])
            else: return error('Not permitted.',403)
            c.commit()
        return jsonify(ok=True)
    except (ValueError,TypeError,KeyError) as e: return error(str(e))


# Isolated public reviewer entry. Reuse the real student HTML and a narrow API allowlist.
@app.get('/review')
def reviewer_studio():
    if not REVIEW_ENABLED: return error('Not found.',404)
    page=studio_page_with_business()
    old="fetch('/api/'+path"
    if old not in page: return error('Review frontend is incompatible. Contact the studio.',503)
    page=page.replace(old,"fetch('/review/api/'+path")
    page=page.replace("location.origin+'/payment/success'","location.origin+'/review/payment/success'").replace("location.origin+'/payment/fail'","location.origin+'/review/payment/fail'")
    page=page.replace('</head>','<style>#forgotPassword,#aboutStart,#profileNav,#editProfile,.comment-form,.comment-delete{display:none!important}</style></head>',1)
    page=page.replace('<body>','<body><div style="text-align:center;padding:8px;background:#fff0df;color:#624526;font:14px Georgia,&quot;Times New Roman&quot;,&quot;Liberation Serif&quot;,&quot;Noto Serif&quot;,&quot;Gowun Dodum&quot;,&quot;Noto Sans KR&quot;,serif">심사 전용 테스트 사이트 · 실제 결제 및 실제 수업 예약이 아닙니다.</div>',1)
    response=Response(add_studio_bootstrap(page),mimetype='text/html')
    response.vary.add('Cookie')
    return response

def reviewer_policies():
    return jsonify(version=POLICY_VERSION,approved=False,contact=BUSINESS['BUSINESS_EMAIL'],**{n:policy_text(n) for n in POLICY_TITLES})

@app.route('/review/api/<path:operation>',methods=['GET','POST'])
def reviewer_api(operation):
    if not REVIEW_ENABLED: return error('Not found.',404)
    # Guest reads are restricted to the isolated catalog/calendar. Login is only to the seeded account.
    if request.method=='GET':
        guest={'config':config,'student/me':student_me,'slots':get_slots,'policies':reviewer_policies,'studio/reviews':public_reviews}
        if operation in guest: return guest[operation]()
        allowed={'student/passes':student_passes,'student/history':student_history,'studio/workspace':studio_workspace,'board':board_list}
    else:
        if operation=='student/login':
            if str(body().get('email','')).strip().lower()!=REVIEW_EMAIL:
                if throttled('review_login'): return error('Too many attempts. Try again later.',429)
                return error('Use the review account supplied by the studio.',401)
            return student_login()
        allowed={'student/logout':student_logout,'student/accept-policies':accept_policies,'passes/purchase':purchase,'book':book,'student/change':change_booking}
    if operation not in allowed: return error('This feature is unavailable in the review environment.',403)
    with db() as c:
        a=student(c)
        if not a or a['id']!=REVIEW_ID: return error('Please sign in with the review account.',401)
    return allowed[operation]()

@app.get('/review/payment/success')
def reviewer_payment_success():
    if not REVIEW_ENABLED: return error('Not found.',404)
    return payment_success()

@app.get('/review/payment/fail')
def reviewer_payment_fail():
    if not REVIEW_ENABLED: return error('Not found.',404)
    return payment_fail()


# Optional production-only transactional email dispatcher. Call from a scheduler
# every 10–15 minutes; use the web service so it sees the persistent database.
# Do not enable until the privacy notice and real sender configuration are ready.
NOTIFICATION_KEY=os.environ.get('NOTIFICATION_KEY','')
NOTIFICATIONS_ENABLED=os.environ.get('STUDIO_NOTIFICATIONS_ENABLED')=='1'
VAPID_PUBLIC=os.environ.get('VAPID_PUBLIC_KEY','').strip()
VAPID_PRIVATE=os.environ.get('VAPID_PRIVATE_KEY','').strip()
VAPID_CONTACT=os.environ.get('VAPID_CONTACT','').strip()
try:
    from pywebpush import webpush, WebPushException
    import requests
except ImportError:
    webpush=None

def push_ready():
    return bool(notification_ready() and webpush and b64_size(VAPID_PUBLIC,65) and VAPID_PRIVATE and VAPID_CONTACT.startswith('mailto:'))

def send_push(c,sub,subject,content,url='/'):
    if not push_ready() or not push_endpoint_valid(sub['endpoint']): return False
    class NoRedirect(requests.Session):
        def request(self,*args,**kwargs):
            kwargs['allow_redirects']=False
            return super().request(*args,**kwargs)
    try:
        with NoRedirect() as transport:
            response=webpush(subscription_info={'endpoint':sub['endpoint'],'keys':{'p256dh':sub['p256dh'],'auth':sub['auth_key']}},data=json.dumps({'title':subject,'body':content,'url':url},ensure_ascii=False),vapid_private_key=VAPID_PRIVATE,vapid_claims={'sub':VAPID_CONTACT},ttl=3600,timeout=8,requests_session=transport)
            return 200<=response.status_code<300
    except WebPushException as e:
        if e.response is not None and e.response.status_code in (404,410): c.execute('DELETE FROM push_subscriptions WHERE endpoint=?',(sub['endpoint'],))
        return False
    except Exception: return False

def notification_ready():
    return bool(NOTIFICATIONS_ENABLED and PUBLIC and not STAGING and not REVIEW_MODE and MAIL_READY and len(NOTIFICATION_KEY)>=32 and (BANK_ENABLED or (CLIENT.startswith('live_') and SECRET.startswith('live_'))))

# Capture recipients at creation; check opt-in and object access again at dispatch.
CONTENT_NOTIFICATION_TEXT={
    'student_board_notice':('학생 게시판에 새 글이 등록되었어요','학생 게시판에서 확인해 주세요.'),
    'beatitudes_notice':('The Beatitudes에 새 글이 등록되었어요','The Beatitudes에서 확인해 주세요.'),
    'lesson_note_notice':('새로운 수업 일지가 등록되었어요','수업 일지에서 확인해 주세요.'),
    'lesson_reply_notice':('선생님이 수업 일지 질문에 답변했어요','수업 일지에서 질문과 답변을 확인해 주세요.'),
    'comment_reply_notice':('내 댓글에 답글이 달렸어요','게시판에서 답글을 확인해 주세요.'),
    'promotion_notice':('Blissful Studio 할인 및 이벤트 소식','The Beatitudes에서 새로운 소식을 확인해 주세요.'),
    'payment_notice':('입금 확인 및 수강권 지급이 완료되었어요','구매내역에서 확인하고 수업을 예약해 주세요.'),
    'refund_notice':('수강권 환불 처리가 완료됐어요','내 정보의 구매내역에서 확인해 주세요.'),
    'review_available_notice':('수업 후기를 작성할 수 있어요','수강후기에서 완료한 수업의 후기를 남겨주세요.'),
    'review_gift_select_notice':('Coffee on us. · 음료 선택 가능','홈페이지 오른쪽 상단 알림함에서 승인일로부터 7일 이내에 음료를 선택해 주세요.'),
    'review_gift_notice':('컴포즈커피 기프티콘 발송이 완료됐어요','수강후기에서 지급 내역을 확인해 주세요.'),
    'garden_growth_notice':('식물이 자랐어요!','나의 학습 정원에서 확인해 보세요.'), 'material_notice':('새 수업 자료','받은 수업 자료에서 확인해 주세요.'), 'contact_reply_notice':('고객센터 답변','고객센터에서 확인해 주세요.'),'direct_message_notice':('선생님에게 새 개인 메시지가 도착했어요','로그인 후 개인 메시지에서 확인해 주세요.')}

def queue_content_notification(c,kind,object_id,owner=None,exclude=None):
    if kind not in NEW_NOTIFICATION_KINDS: raise ValueError('Invalid notification kind.')
    stamp=time.time()
    for r in c.execute(f"SELECT id,email FROM students WHERE verified=1 AND {kind}=1 AND (? IS NULL OR id=?)",(owner,owner)):
        ident=r['id']
        if ident==exclude or ident==REVIEW_ID or ident.startswith('trialguest_') or not r['email'] or r['email'].endswith('.invalid'): continue
        event_key='content:'+kind+':'+object_id+':'+ident
        c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',(event_key,kind,ident,object_id,stamp))

def content_notification_allowed(c,r):
    kind,obj,owner=r['kind'],r['object_id'],r['student_id']
    if kind=='direct_message_notice':
        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='direct_message' AND owner=?",(obj,owner)).fetchone()
        return bool(row and json.loads(row['payload']).get('sender')=='teacher')
    if kind=='material_notice': return bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='lesson_material' AND owner=?",(obj,owner)).fetchone())
    if kind=='contact_reply_notice': return any(reply.get('id')==obj for item in studio_read(c,'customer_enquiry',owner) for reply in item.get('replies',[]))
    if kind=='garden_growth_notice': return bool(re.fullmatch(r'(?:0|[1-9][0-9]*)-(?:5|15|35|43|51|60|70|80|90|100)',obj) and c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone())
    if kind=='review_available_notice': return any(b['id']==obj for b,_ in available_review_bookings(c,owner,now(),True))
    if kind in ('review_gift_notice','review_gift_select_notice'):
        g=next((g for g in studio_read(c,'review_gift',owner) if g['id']==obj),None)
        return bool(g and gift_status(g) in (('approved',) if kind=='review_gift_select_notice' else ('sent','received')))
    if kind=='student_board_notice': return board_post_access(c,obj)
    if kind=='beatitudes_notice': return daily_comment_access(c,obj,False)
    if kind=='lesson_note_notice': return bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(obj,owner)).fetchone())
    if kind=='comment_reply_notice':
        row=c.execute('SELECT reply.post_id,parent.student_id FROM board_comments reply JOIN board_comments parent ON reply.parent_id=parent.id AND reply.post_id=parent.post_id WHERE reply.id=?',(obj,)).fetchone()
        return bool(row and row['student_id']==owner and (daily_comment_access(c,row['post_id'][6:]) if row['post_id'].startswith('daily:') else board_post_access(c,row['post_id'])))
    if kind=='promotion_notice': return daily_comment_access(c,obj,False)
    if kind in ('payment_notice','refund_notice'):
        order=c.execute('SELECT status,amount FROM pass_orders WHERE id=? AND student_id=?',(obj,owner)).fetchone()
        return bool(order and order['amount']>0 and (order['status']=='paid' if kind=='payment_notice' else order['status']=='refunded'))
    if kind=='lesson_reply_notice':
        message=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='note_question' AND owner=?",(obj,owner)).fetchone()
        if not message: return False
        payload=json.loads(message['payload'])
        return payload.get('sender')=='teacher' and bool(c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(payload.get('note_id'),owner)).fetchone())
    return False

def notification_events(c, current, only_owner=None):
    stamp=current.timestamp(); candidates=[]
    # Only confirmed, real bookings owned by a verified member with a real email.
    users={r['id']:dict(r) for r in c.execute("SELECT id,email,watch_date,watch_start,watch_duration,watch_token,booking_reminder,renewal_reminder,admin_change_reminder,student_board_notice,beatitudes_notice,lesson_note_notice,lesson_reply_notice,slot_notice,comment_reply_notice,promotion_notice,payment_notice,refund_notice,review_available_notice,review_gift_notice,review_gift_select_notice,garden_growth_notice,material_notice,contact_reply_notice,direct_message_notice FROM students WHERE verified=1 AND email IS NOT NULL AND email<>'' AND (? IS NULL OR id=?)",(only_owner,only_owner)) if not r['id'].startswith('trialguest_') and r['id']!=REVIEW_ID and not r['email'].endswith('.invalid')}
    def add(key,owner,subject,content,preference=None):
        if owner in users and (not preference or users[owner][preference]): candidates.append((key,users[owner]['email'],subject,content))
    for r in c.execute("SELECT id,student_id,date,start,end,duration,created FROM bookings WHERE status='paid' AND date>=? AND date<=?",(str(current.date()),str(current.date()+timedelta(days=90)))):
        starts=datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=KST); left=(starts-current).total_seconds()
        if left<=0: continue
        detail=f"{r['date']} {r['start']}–{r['end']}, {r['duration']}분"
        if stamp-86400<=r['created']<=stamp and not c.execute("SELECT 1 FROM booking_events WHERE booking_id=? AND action='rescheduled'",(r['id'],)).fetchone(): add('booking:'+r['id'],r['student_id'],'예약이 완료됐어요!',detail+'\n예약 내역은 홈페이지에서 확인해 주세요.')
        if 0<left<=86400: add('reminder:'+r['id']+':'+r['date']+':'+r['start'],r['student_id'],'수업이 곧 시작돼요!',detail+'\n예약하신 수업이 24시간 이내에 진행됩니다.','booking_reminder')
    # A saved exact slot is watched once per selection; it is never booked automatically.
    expire(c)
    for owner,u in users.items():
        if not u['slot_notice'] or not u['watch_token']: continue
        try:
            d=parse_date(u['watch_date']); n=int(u['watch_duration']); start=u['watch_start']
            if n in VALID_DURATIONS and start in slots(c,d,n):
                add('slotwatch:'+owner+':'+u['watch_token'],owner,'원하는 수업 시간에 예약할 수 있어요!',f'{d} {start} · {n}분. 선착순으로 예약 가능하며 자동 예약되지는 않습니다.','slot_notice')
        except (ValueError,TypeError): continue
    active=defaultdict(list)
    for r in c.execute("SELECT id,student_id,duration,remaining,expires_at,created FROM pass_orders WHERE status='paid' AND remaining>0 AND (expires_at IS NULL OR expires_at>?)",(stamp,)):
        active[r['student_id']].append(r)
        if r['expires_at'] is not None and 0<r['expires_at']-stamp<=7*86400:
            expiry=datetime.fromtimestamp(r['expires_at'],KST).strftime('%Y-%m-%d %H:%M')
            add('expiry:'+r['id']+':'+str(r['expires_at']),r['student_id'],'수강권 만료일을 확인해 주세요',f"{r['duration']}분 수강권 {r['remaining']:g}회 · 유효기간 {expiry}",'renewal_reminder')
    for owner,orders in active.items():
        total=sum(float(r['remaining']) for r in orders)
        if 0<total<=1:
            # Send once for the currently active set of orders, not every run.
            key=hashlib.sha256('|'.join(sorted(r['id'] for r in orders)).encode()).hexdigest()
            add('low:'+owner+':'+key,owner,'영어로 더 많은 이야기를 나눠요!',f'잔여 수강권이 {total:g}회입니다. My profile 또는 Purchase Pass에서 확인해 주세요.','renewal_reminder')
    # One optional renewal reminder for the most recent completed lesson when
    # there are no usable paid credits and no future confirmed bookings.
    future=set(); latest={}
    for r in c.execute("SELECT id,student_id,date,start,end FROM bookings WHERE status='paid' AND date>=? ORDER BY date DESC,end DESC,id DESC",(str(current.date()-timedelta(days=7)),)):
        owner=r['student_id']
        if owner not in users or not users[owner]['renewal_reminder']: continue
        ends=datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=KST)
        if ends>current: future.add(owner)
        elif (current-ends).total_seconds()<=7*86400 and owner not in latest: latest[owner]=r['id']
    for owner,last in latest.items():
        if owner not in future and not active.get(owner):
            add('renewal:'+owner+':'+last,owner,'다시 영어로 이야기해요!','마지막 예약 수업이 끝났고 남은 수강권과 다음 예약이 없습니다. 원하시면 홈페이지에서 새 수강권을 확인해 주세요.','renewal_reminder')
    for r in c.execute("SELECT e.* FROM booking_events e WHERE e.actor='admin' AND e.action IN ('cancelled','rescheduled') AND e.created>=? AND NOT EXISTS (SELECT 1 FROM booking_events newer WHERE newer.booking_id=e.booking_id AND newer.id>e.id)",(stamp-86400,)):
        title='강사가 예약을 취소했습니다' if r['action']=='cancelled' else '강사가 예약을 변경했습니다'
        detail=f"기존: {r['old_date']} {r['old_start']}"+(f" → 변경: {r['new_date']} {r['new_start']}" if r['action']=='rescheduled' else '')
        add('adminchange:'+str(r['id']),r['student_id'],title,detail,'admin_change_reminder')
    # Positive adjustments from studio_grant are recorded with the reward reason.
    for r in c.execute("SELECT id,student_id FROM pass_adjustments WHERE reason='Referral reward' AND delta>0 AND created>=?",(stamp-86400,)):
        add('reward:'+r['id'],r['student_id'],'친구 추천 보상이 지급됐어요','추천해 주셔서 감사합니다. 수강권 내역에서 보상을 확인해 주세요.')
    # A stable per-booking event key shares the existing per-channel delivery log.
    # Do not notify for old lessons, already-reviewed lessons or cancelled/no-show bookings.
    for owner,u in users.items():
        if not u['review_available_notice']: continue
        for b,_ in available_review_bookings(c,owner,current,True):
            subject,content=CONTENT_NOTIFICATION_TEXT['review_available_notice']
            add(review_notice_key(owner,b['id']),owner,subject,content,'review_available_notice')
    for r in c.execute('SELECT * FROM content_notification_events WHERE created>=? AND created<=? ORDER BY created,event_key',(stamp-86400,stamp)):
        if r['kind'] in CONTENT_NOTIFICATION_TEXT and r['student_id'] in users and users[r['student_id']][r['kind']] and content_notification_allowed(c,r):
            subject,content=garden_notice_text(r['object_id']) if r['kind']=='garden_growth_notice' else CONTENT_NOTIFICATION_TEXT[r['kind']]
            add(r['event_key'],r['student_id'],subject,content,r['kind'])
    return candidates

@app.post('/api/notifications/dispatch')
def dispatch_notifications():
    # Explicit live-only opt-in; no demo, staging, review or test-key email traffic.
    if not notification_ready(): return error('Not found.',404)
    supplied=request.headers.get('Authorization','')
    if not hmac.compare_digest(supplied.encode(),('Bearer '+NOTIFICATION_KEY).encode()): return error('Not permitted.',403)
    if throttled('notification_dispatch'): return error('Too many requests.',429)
    process_cash_receipt_queue()
    current=now(); sent=0; failed=0; claimed=0
    refresh_operational_alerts(current)
    with db(DB) as c:
        c.execute('CREATE TABLE IF NOT EXISTS notification_log(event_key TEXT PRIMARY KEY,claimed REAL NOT NULL,state TEXT NOT NULL)')
        # Teacher notifications: independent opt-in channels, generic private-content-safe text.
        teacher_email=teacher_question_email()
        prefs=c.execute('SELECT email,push FROM teacher_question_preferences WHERE id=1').fetchone()
        for m in reversed(studio_read(c,'note_question')):
            if claimed>=3: break
            if m.get('sender')!='student' or m.get('teacher_read') or not 0<=current.timestamp()-m['created']<=86400: continue
            if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",(m.get('note_id'),m['owner'])).fetchone(): continue
            key='teacher-question:'+m['id']; channels=[]
            if prefs['email'] and m.get('notify_email') and teacher_email: channels.append((key+':email',None))
            if prefs['push'] and m.get('notify_push') and push_ready():
                for sub in c.execute('SELECT * FROM push_subscriptions WHERE student_id=?',(TEACHER_PUSH_OWNER,)):
                    channels.append((key+':push:'+hashlib.sha256(sub['endpoint'].encode()).hexdigest(),dict(sub)))
            for event_key,sub in channels:
                if claimed>=3: break
                if c.execute("INSERT OR IGNORE INTO notification_log VALUES(?,?,'claimed')",(event_key,current.timestamp())).rowcount!=1: continue
                claimed+=1
                try:
                    title='새로운 수업 일지 질문'
                    if sub: ok=send_push(c,sub,title,'관리자 로그인 후 개인 메시지에서 확인해 주세요.','/?page=admin&messages=1')
                    else:
                        msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=teacher_email;msg['Subject']='Blissful English Studio · '+title;msg.set_content('학생이 수업 일지에 질문을 남겼습니다. 관리자 로그인 후 개인 메시지에서 확인해 주세요.\n\n'+BASE_URL+'/?page=admin&messages=1');ok=deliver_email(msg)
                except Exception: ok=False
                c.execute('UPDATE notification_log SET state=? WHERE event_key=?',('sent' if ok else 'failed_or_uncertain',event_key))
                sent+=int(ok);failed+=int(not ok)
        teacher_prefs=teacher_notice_prefs(c)
        for event in c.execute('SELECT * FROM teacher_notice_events WHERE created>=? ORDER BY created,id',(current.timestamp()-86400,)).fetchall():
            if claimed>=6: break
            if event['id'].startswith('purchase:bank-request:'): continue
            kind=event['kind']; channels=[]; key='teacher-event:'+event['id']
            if teacher_prefs.get(kind+'_email') and teacher_email: channels.append((key+':email',None))
            if teacher_prefs.get(kind+'_push') and push_ready():
                channels.extend((key+':push:'+hashlib.sha256(sub['endpoint'].encode()).hexdigest(),dict(sub)) for sub in c.execute('SELECT * FROM push_subscriptions WHERE student_id=?',(TEACHER_PUSH_OWNER,)))
            for event_key,sub in channels:
                if claimed>=6: break
                if c.execute("INSERT OR IGNORE INTO notification_log VALUES(?,?,'claimed')",(event_key,current.timestamp())).rowcount!=1: continue
                claimed+=1; title='AI service budget warning' if event['id'].startswith('system_error:ai-budget:') else TEACHER_NOTICE_LABELS[kind]; content='Sign in to Blissful English Studio to review the update.'
                try:
                    if sub: ok=send_push(c,sub,title,content,'/?page=admin')
                    else:
                        msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=teacher_email;msg['Subject']='Blissful English Studio · '+title;msg.set_content(content+'\n\n'+BASE_URL+'/?page=admin');ok=deliver_email(msg)
                except Exception: ok=False
                c.execute('UPDATE notification_log SET state=? WHERE event_key=?',('sent' if ok else 'failed_or_uncertain',event_key));sent+=int(ok);failed+=int(not ok)
        candidates=notification_events(c,current)
        # Preserve scheduled/transactional notices for the signed-in website inbox, once per event.
        for key,email,subject,content in candidates:
            if key.startswith('content:'): continue
            account=c.execute('SELECT id FROM students WHERE email=? AND verified=1',(email,)).fetchone()
            if account: c.execute('INSERT OR IGNORE INTO site_reminders VALUES(?,?,?,?,?)',(key,account['id'],subject,content,current.timestamp()))
        for key,email,subject,content in candidates:
            if claimed>=10: break
            preference=('booking_hour_reminder' if key.startswith('hourreminder:') else 'slot_notice' if key.startswith('slotwatch:') else 'booking_reminder' if key.startswith('reminder:') else 'renewal_reminder' if key.startswith(('low:','expiry:','renewal:')) else 'admin_change_reminder' if key.startswith('adminchange:') else None)
            if key.startswith('content:'): preference=key.split(':',3)[1]
            if preference and preference not in NOTIFICATION_KINDS: continue
            if preference in ('review_available_notice','review_gift_notice','review_gift_select_notice'):
                _,_,object_id,owner_id=key.split(':',3)
                if not content_notification_allowed(c,{'kind':preference,'object_id':object_id,'student_id':owner_id}): continue
            account=c.execute('SELECT * FROM students WHERE email=? AND verified=1',(email,)).fetchone()
            if not account or (preference and not account[preference]): continue
            channels=[]
            # Existing transactional confirmations/rewards remain email only, independent of optional reminders.
            direct_contact_email=False
            if preference=='contact_reply_notice':
                _,_,reply_id,owner_id=key.split(':',3)
                direct_contact_email=any(reply.get('id')==reply_id and 'email_state' in reply for item in studio_read(c,'customer_enquiry',owner_id) for reply in item.get('replies',[]))
            if not direct_contact_email and (not preference or account[preference+'_email']): channels.append((key,None))
            if preference and account[preference+'_push'] and push_ready():
                for sub in c.execute('SELECT * FROM push_subscriptions WHERE student_id=?',(account['id'],)):
                    channels.append((key+':push:'+hashlib.sha256(sub['endpoint'].encode()).hexdigest(),dict(sub)))
            for event_key,sub in channels:
                if claimed>=10: break
                if c.execute("INSERT OR IGNORE INTO notification_log VALUES(?,?,'claimed')",(event_key,current.timestamp())).rowcount!=1: continue
                claimed+=1
                try:
                    if sub:
                        # Generic lock-screen text avoids exposing private booking details.
                        ok=send_push(c,sub,subject,'Blissful English Studio에서 자세한 내용을 확인해 주세요.')
                    else:
                        msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=email;msg['Subject']='Blissful English Studio · '+subject;msg.set_content(content+'\n\n'+BASE_URL+'\nBlissful English Studio')
                        ok=deliver_email(msg)
                except Exception: ok=False
                c.execute('UPDATE notification_log SET state=? WHERE event_key=?',('sent' if ok else 'failed_or_uncertain',event_key))
                sent+=int(ok);failed+=int(not ok)
    return jsonify(sent=sent,failed_or_uncertain=failed,claimed=claimed)


# Public, server-rendered search pages. Do not expose staging APIs or reviewer data.
SEO_ENDPOINTS = frozenset(('seo_sitemap','seo_robots','seo_rss','seo_archive','seo_article','seo_about'))
SEO_SITE_NAME = '블리스풀 영어 스튜디오 Blissful English Studio'
SEO_SITE_ALTERNATE_NAMES = ['Blissful English Studio', '블리스풀 영어 스튜디오', '블리스풀 스튜디오']
SEO_TITLE = '영어로 소통하는 즐거움 블리스풀 스튜디오'
SEO_DESCRIPTION = '영등포구청역·방배역 대면 및 화상 영어회화 수업. 억지로 공부하는 영어가 아닌, 즐거운 일상의 대화로 만나는 영어. 편안한 분위기 속에서 자신의 생각과 마음을 자유롭게 표현해 보세요. 맞춤형 1:1 영어회화, 비즈니스 영어, 오픽, 토익스피킹, 영어 원서 읽기.'
SEO_SECTIONS = {'beatitudes':'The Beatitudes','student-board':'Student Board'}
SEO_FOOTER = ''

def seo_origin():
    # Never build canonical URLs from a caller-controlled Host header.
    for value in (BASE_URL,os.environ.get('RENDER_EXTERNAL_URL',''), 'https://blissful-english.onrender.com'):
        try:
            u=urlsplit(value.rstrip('/'))
            if u.scheme=='https' and u.hostname and not (u.username or u.password or u.path or u.query or u.fragment):
                return value.rstrip('/')
        except ValueError: pass
    return 'https://blissful-english.onrender.com'

def seo_enabled():
    # Ordinary private staging stays private. The existing review landing is already public.
    return PUBLIC or REVIEW_MODE or not STAGING



def seo_json(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')


def seo_business_schema():
    origin=seo_origin(); name='Blissful English Studio'
    org={'@type':'LocalBusiness' if BUSINESS.get('BUSINESS_ADDRESS') else 'Organization', '@id':origin+'/#studio',
         'name':name,'alternateName':BUSINESS.get('BUSINESS_NAME') or '블리스풀 스튜디오',
         'url':origin+'/', 'description':SEO_DESCRIPTION, 'image':origin+'/static/top-banner.webp'}
    for key,prop in [('BUSINESS_PHONE','telephone'),('BUSINESS_EMAIL','email')]:
        if BUSINESS.get(key): org[prop]=BUSINESS[key]
    if BUSINESS.get('BUSINESS_ADDRESS'):
        org['address']={'@type':'PostalAddress','streetAddress':BUSINESS['BUSINESS_ADDRESS'],'addressCountry':'KR'}
        org['openingHoursSpecification']=[{'@type':'OpeningHoursSpecification','dayOfWeek':days,'opens':opens,'closes':closes} for days,opens,closes in [
            (['Monday','Tuesday','Thursday'],'12:00','22:00'),(['Wednesday','Friday'],'14:00','22:00'),(['Saturday','Sunday'],'11:00','22:00')]]
    return org


def seo_apply_head(page,title,description,path,kind='page',post=None):
    origin=seo_origin(); url=origin+path; e=escape
    page, separator, rest=page.partition('</head>')
    if not separator: raise ValueError('HTML head missing')
    title=' '.join(str(title).split()) or SEO_TITLE
    description=' '.join(str(description).split())[:170] or SEO_DESCRIPTION
    page=re.sub(r'<title\b[^>]*>.*?</title>',lambda _: '<title>'+e(title)+'</title>',page,count=1,flags=re.S|re.I)
    # Only replace tags managed by SEO, not verification, fonts, PWA, scripts, or CSS.
    page=re.sub(r'<meta\b(?=[^>]*\b(?:name|property)\s*=\s*["\'](?:description|robots|og:[^"\']+|twitter:[^"\']+|google-site-verification)["\'])[^>]*>',
        lambda m:m.group(0) if re.search(r'google-site-verification',m.group(0),re.I) and not os.environ.get('GOOGLE_SITE_VERIFICATION','').strip() else '',page,flags=re.I)
    page=re.sub(r'<link\b(?=[^>]*\brel\s*=\s*["\']canonical["\'])[^>]*>','',page,flags=re.I)
    def meta(key,value,property=False): return '<meta '+('property' if property else 'name')+'="'+e(key,quote=True)+'" content="'+e(str(value),quote=True)+'">'
    tags=[meta('description',description),'<link rel="canonical" href="'+e(url,quote=True)+'">',
          meta('robots','index, follow, max-image-preview:large' if seo_enabled() else 'noindex, nofollow'),
          meta('og:type','article' if post else 'website',True),meta('og:site_name',SEO_SITE_NAME,True),
          meta('og:locale','ko_KR',True),meta('og:title',title,True),meta('og:description',description,True),meta('og:url',url,True),
          meta('twitter:card','summary'),meta('twitter:title',title),meta('twitter:description',description)]
    # The banner is representative of the studio, not each independent article.
    if kind in ('home','about','article'):
        tags.extend([meta('og:image',origin+'/static/top-banner.webp',True),meta('og:image:alt','Blissful English Studio 영어회화 스튜디오 배너',True),meta('twitter:image',origin+'/static/top-banner.webp')])
    if kind=='home':
        token=os.environ.get('GOOGLE_SITE_VERIFICATION','').strip()
        if token and re.fullmatch(r'[A-Za-z0-9_+=/-]{10,256}',token): tags.append(meta('google-site-verification',token))
    graph=[]
    if seo_enabled():
        if kind in ('home','about'):
            graph.append(seo_business_schema())
            graph.append({'@type':'WebSite','@id':origin+'/#website','name':SEO_SITE_NAME,'alternateName':SEO_SITE_ALTERNATE_NAMES,'url':origin+'/','inLanguage':'ko','publisher':{'@id':origin+'/#studio'}})
        entity={'@type':'AboutPage' if kind=='about' else 'CollectionPage' if kind=='archive' else 'WebPage','@id':url+'#page','url':url,'name':title,'description':description,'inLanguage':'ko'}
        graph.append(entity)
        if kind=='about':
            entity['about']=[{'@id':origin+'/#studio'},{'@id':origin+'/public/about#karen'}]
            graph.append({'@type':'Person','@id':origin+'/public/about#karen','name':'Karen','url':origin+'/public/about','jobTitle':'영어회화 강사','alumniOf':[{'@type':'CollegeOrUniversity','name':'University of Toronto','alternateName':'토론토대학'},{'@type':'CollegeOrUniversity','name':'University of London','alternateName':'런던대학'}],'hasCredential':{'@type':'EducationalOccupationalCredential','name':'TESOL Certificate'},'knowsAbout':['English Conversation','Business English','OPIc','TOEIC Speaking']})
        if post:
            article={'@type':'Article','@id':url+'#article','mainEntityOfPage':{'@id':url+'#page'},'headline':post['title'],'description':description,'inLanguage':'ko','datePublished':datetime.fromtimestamp(post['created'],KST).isoformat(),'publisher':{'@type':'Organization','name':'Blissful English Studio','url':origin+'/'}}
            if post.get('updated'): article['dateModified']=datetime.fromtimestamp(post['updated'],KST).isoformat()
            if post.get('category'): article['articleSection']=post['category']
            graph.append(article)
        if path!='/':
            crumbs=[('홈',origin+'/')]
            if post:
                section=post['section']; crumbs.append((SEO_SECTIONS[section],origin+'/public/'+section))
            crumbs.append((post['title'] if post else ('About Blissful Studio' if kind=='about' else title.split(' | ')[0]),url))
            graph.append({'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i,'name':n,'item':u} for i,(n,u) in enumerate(crumbs,1)]})
        tags.append('<script type="application/ld+json">'+seo_json({'@context':'https://schema.org','@graph':graph})+'</script>')
    return page+'\n'+'\n'.join(tags)+'\n</head>'+rest


def seo_posts(section=None, ident=None):
    # Explicit main DB, never the isolated Toss reviewer DB. Public flags are authoritative.
    result=[]
    with db(DB) as c:
        if section in (None,'student-board'):
            sql="SELECT id,title,content,category,created,updated FROM board_posts WHERE visibility='public'"
            args=()
            if ident is not None: sql+=' AND id=?'; args=(ident,)
            for r in c.execute(sql,args):
                result.append(dict(r,section='student-board'))
        if section in (None,'beatitudes'):
            sql="SELECT id,payload,created FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'"
            args=()
            if ident is not None: sql+=' AND id=?'; args=(ident,)
            for r in c.execute(sql,args):
                try: p=json.loads(r['payload'])
                except (ValueError,TypeError): continue
                if not isinstance(p,dict) or p.get('published') is not True: continue
                result.append(dict(id=r['id'],section='beatitudes',created=r['created'],title=str(p.get('title') or ''),content=str(p.get('content') or ''),category=str(p.get('category') or ''),expression=str(p.get('expression') or ''),url=str(p.get('url') or ''),source=str(p.get('source') or '')))
    return sorted(result,key=lambda p:p['created'],reverse=True)

def seo_path(p): return '/public/'+p['section']+'/'+quote(p['id'],safe='')
def seo_summary(p): return ' '.join((p.get('expression','')+' '+p['content']).split())[:155]
def seo_date(value): return datetime.fromtimestamp(value,KST).date().isoformat()

def seo_shared_rows(section, ident=None):
    rows=[]
    with db(DB) as c:
        if section=='student-board':
            sql="SELECT id,title,content,category,pinned,created,updated,visibility,shareable,rich,CASE WHEN author_id IS NULL OR author_id='' THEN 1 ELSE 0 END AS studio_authored FROM board_posts WHERE visibility='public'"
            if ident is not None: sql+=' AND id=?'
            studio_video_table(c)
            video_ids={r['post_id'][6:] for r in c.execute("SELECT post_id FROM studio_post_videos WHERE post_id LIKE 'board:%'")}
            for r in c.execute(sql, (ident,) if ident is not None else ()):
                rows.append(dict(r,comments=[],scrapped=False,attachment=None,studio_video=r['id'] in video_ids))
        elif section=='beatitudes':
            sql="SELECT id,payload,created FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'"
            if ident is not None: sql+=' AND id=?'
            for r in c.execute(sql,(ident,) if ident is not None else ()):
                try: p=json.loads(r['payload'])
                except (ValueError,TypeError): continue
                if not isinstance(p,dict) or p.get('published') is not True: continue
                rows.append(dict(id=r['id'],created=r['created'],published=True,comments=[],attachment=None,
                    shareable=p.get('shareable',True),promotion=p.get('promotion',False),cta=p.get('cta',False),cards=p.get('cards',[]),studio_video=bool(p.get('studio_video')),
                    **{k:str(p.get(k) or '') for k in ('title','content','category','expression','url','source','rich')}))
    return sorted(rows,key=lambda r:(bool(r.get('pinned')),r['created']),reverse=True)

def seo_shared_html(title,description,path,section,ident=None):
    # Reuse the exact regular site template, including styles, navigation and About tabs.
    # No private API is made public, even while the payment-review site is active.
    page=studio_page_with_business()
    rows=seo_shared_rows(section,ident)
    if ident is not None and not rows: abort(404)
    view={'beatitudes':'dailyBeatitudes','student-board':'board','about':'about'}[section]
    e=escape
    post=dict(rows[0],section=section) if ident is not None else None
    page=seo_apply_head(page,title,description,path,kind='about' if section=='about' else 'article' if post else 'archive',post=post)
    # Server-rendered visible content and crawlable links remain available without JavaScript.
    page=select_initial_studio_view(page,view)
    if section!='about':
        cards=[]
        for r in rows:
            link=e('/public/'+section+'/'+quote(r['id'],safe=''),quote=True)
            cls='daily-post' if section=='beatitudes' else 'board-post'+(' pinned' if r.get('pinned') else '')
            bodycls='daily-text' if section=='beatitudes' else 'board-content'
            text=r['content'] if ident is not None else r['content'][:160]
            cards.append('<article class="'+cls+'"><span class="pill">'+e(r['category'])+'</span><h3><a href="'+link+'">'+e(r['title'])+'</a></h3>'+('<p>'+e(r.get('expression',''))+'</p>' if r.get('expression') else '')+'<div class="'+bodycls+'">'+e(text)+'</div></article>')
        marker='<div class="daily-grid" id="dailyPosts"></div>' if section=='beatitudes' else '<div aria-live="polite" id="boardPosts"></div>'
        page=page.replace(marker,marker[:-6]+(''.join(cards) or '<p>아직 공개 게시글이 없습니다.</p>')+'</div>',1)
    # Data is serialized as inert JSON, escaped against script termination.
    payload=dict(view=view,section=section,post=ident,rows=rows,business=public_business_details(),review=REVIEW_MODE,
        loginBase='/studio' if REVIEW_MODE else '/',trialEnabled=bool((GUEST_TRIAL_NO_SMS_ENABLED or GUEST_TRIAL_ENABLED) and PUBLIC and not STAGING and not REVIEW_MODE),contact=CONTACT)
    data=json.dumps(payload,ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    page=page.replace('</head>','<script type="application/json" id="publicPageData">'+data+'</script></head>',1)
    response=Response(page if REVIEW_MODE else add_studio_bootstrap(page),mimetype='text/html')
    response.vary.add('Cookie')
    return response


@app.get('/public/about')
def seo_about():
    if not seo_enabled(): abort(404)
    return seo_shared_html('Karen 강사 소개·개인 영어회화 수업 | 블리스풀 스튜디오', '영등포구청역·방배역 대면 및 화상 영어회화 수업. 토론토대학(University of Toronto)·런던대학(University of London) 졸업, TESOL 자격의 Karen. 일상 회화·비즈니스 영어·오픽·토익스피킹 수업 안내.', '/public/about','about')

@app.get('/public/<section>')
def seo_archive(section):
    if not seo_enabled() or section not in SEO_SECTIONS: abort(404)
    name=SEO_SECTIONS[section]
    descriptions={'beatitudes':'일상 영어회화 표현, 비즈니스 영어, 영화 영어, 영어 원서 추천 등 블리스풀 스튜디오의 공개 영어 학습 콘텐츠.','student-board':'블리스풀 스튜디오의 공개 수업 공지, 학습자료, 영어 공부 팁 및 스튜디오 소식.'}
    return seo_shared_html(name+' | Blissful English Studio',descriptions[section],'/public/'+section,section)

@app.get('/public/<section>/<ident>')
def seo_article(section,ident):
    if not seo_enabled() or section not in SEO_SECTIONS: abort(404)
    posts=seo_posts(section,ident)
    if not posts: abort(404)
    p=posts[0]
    return seo_shared_html(p['title']+' | '+SEO_SECTIONS[section]+' | Blissful English Studio',seo_summary(p),seo_path(p),section,ident)

@app.get('/sitemap.xml')
def seo_sitemap():
    if not seo_enabled(): abort(404)
    root=ET.Element('urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    def add(path,updated=None):
        item=ET.SubElement(root,'url'); ET.SubElement(item,'loc').text=seo_origin()+path
        if updated is not None: ET.SubElement(item,'lastmod').text=seo_date(updated)
    add('/')
    add('/public/about')
    for section in SEO_SECTIONS: add('/public/'+section)
    for p in seo_posts(): add(seo_path(p),p.get('updated') or p.get('created'))
    return Response(ET.tostring(root,encoding='utf-8',xml_declaration=True),mimetype='application/xml')

@app.get('/robots.txt')
def seo_robots():
    if not seo_enabled(): return Response('User-agent: *\nDisallow: /\n',mimetype='text/plain')
    return Response('User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /review\nDisallow: /studio\nDisallow: /payment/\nDisallow: /static/index.html\nSitemap: '+seo_origin()+'/sitemap.xml\n',mimetype='text/plain')

@app.get('/rss.xml')
def seo_rss():
    if not seo_enabled(): abort(404)
    root=ET.Element('rss',version='2.0'); channel=ET.SubElement(root,'channel')
    for k,v in [('title','Blissful English Studio · 공개 게시글'),('link',seo_origin()+'/'),('description',SEO_DESCRIPTION),('language','ko')]: ET.SubElement(channel,k).text=v
    for p in seo_posts()[:50]:
        item=ET.SubElement(channel,'item'); url=seo_origin()+seo_path(p)
        for k,v in [('title',p['title']),('link',url),('guid',url),('description',seo_summary(p)),('pubDate',formatdate(p['created'],usegmt=True))]: ET.SubElement(item,k).text=v
    return Response(ET.tostring(root,encoding='utf-8',xml_declaration=True),mimetype='application/rss+xml')

# Private lesson inbox, customer enquiries and optional speech assessment.
import wave
SPEECH_KEY=os.environ.get('AZURE_SPEECH_KEY','').strip()
SPEECH_REGION=os.environ.get('AZURE_SPEECH_REGION','').strip().lower()
SPEECH_READY=bool(SPEECH_KEY and re.fullmatch(r'[a-z0-9-]{2,40}',SPEECH_REGION))

# Private PDF study viewer. PDFium is serialized within each worker; no external file upload.

@app.route('/api/studio/materials/<material_id>/pdf-study',methods=['GET','POST'])
def material_pdf_study(material_id):
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    with db() as c:
        member=student(c)
        if not member or member['guest_trial'] or auth(): return error('Member sign-in required.',403)
        owner=member['id']
        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='lesson_material' AND owner=?",(material_id,owner)).fetchone()
        if not row: return error('Material not found.',404)
        attachment=json.loads(row['payload']).get('attachment') or {}
        if not str(attachment.get('name','')).lower().endswith('.pdf'): return error('PDF not found.',404)
        try:
            raw=base64.b64decode(attachment['data'],validate=True)
            if len(raw)>2*1024*1024: raise ValueError()
            revision=hashlib.sha256(raw).hexdigest()
            page=int(request.args.get('page','1'))
            if not 1<=page<=500: raise ValueError()
        except (ValueError,TypeError,KeyError): return error('Invalid PDF or page.',400)
        saved_id=hashlib.sha256(('pdf-study:'+owner+':'+material_id+':'+revision+':'+str(page)).encode()).hexdigest()
        prior=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='pdf_study' AND owner=?",(saved_id,owner)).fetchone()
        saved=json.loads(prior['payload']) if prior else {'marks':[],'notes':[]}
        if request.method=='POST':
            try:
                x=body()
                if x.get('revision')!=revision: return error('PDF changed. Reload the material.',409)
                marks=x.get('marks'); notes=x.get('notes')
                if not isinstance(marks,list) or len(marks)>5000 or any(type(i) is not int or not 0<=i<12000 for i in marks): raise ValueError()
                if not isinstance(notes,list) or len(notes)>50: raise ValueError()
                clean=[]
                for n in notes:
                    if not isinstance(n,dict): raise ValueError()
                    px,py=n.get('x'),n.get('y')
                    if type(px) not in (int,float) or type(py) not in (int,float) or not 0<=px<=1 or not 0<=py<=1: raise ValueError()
                    t=studio_text(n,'text',1000)
                    kind=n.get('kind','note')
                    if kind not in ('note','type'): raise ValueError()
                    clean.append({'x':px,'y':py,'text':t,'kind':kind})
                studio_save(c,'pdf_study',owner,{'material_id':material_id,'page':page,'revision':revision,'marks':sorted(set(marks)),'notes':clean},saved_id)
                return jsonify(ok=True)
            except (ValueError,TypeError,KeyError): return error('Invalid PDF annotations.',400)
    if not PDF_RENDER_LOCK.acquire(timeout=2): return error('PDF viewer busy. Retry shortly.',503)
    try:
        import pypdfium2 as pdfium
        with closing(pdfium.PdfDocument(raw)) as doc:
            count=min(len(doc),500)
            if page>count: return error('Page not found.',404)
            with closing(doc[page-1]) as p:
                w,h=p.get_size()
                if not 0<w<=20000 or not 0<h<=20000: raise ValueError()
                scale=min(2.6,1800/max(w,h))
                with closing(p.render(scale=scale)) as bm:
                    image=bm.to_pil().convert('RGB')
                    width,height=image.size
                    conv=bm.get_posconv(p) if hasattr(bm,'get_posconv') else None
                    def bitmap_point(x,y):
                        if conv is not None: return conv.to_bitmap(x,y)
                        import ctypes
                        bx,by=ctypes.c_int(),ctypes.c_int()
                        if not pdfium.raw.FPDF_PageToDevice(p.raw,0,0,width,height,0,x,y,ctypes.byref(bx),ctypes.byref(by)): raise ValueError('Coordinate conversion failed')
                        return bx.value,by.value
                    words=[]; letters=[]; boxes=[]
                    def flush():
                        if letters and boxes:
                            l=min(b[0] for b in boxes); t=min(b[1] for b in boxes); r=max(b[2] for b in boxes); bot=max(b[3] for b in boxes)
                            if r>l and bot>t: words.append({'text':''.join(letters),'x':l/width,'y':t/height,'w':(r-l)/width,'h':(bot-t)/height})
                        letters.clear(); boxes.clear()
                    with closing(p.get_textpage()) as tp:
                        for i in range(min(tp.count_chars(),50000)):
                            try: ch=tp.get_text_range(i,1)
                            except Exception: flush(); continue
                            if not ch or ch.isspace(): flush(); continue
                            try:
                                l,b,r,t=tp.get_charbox(i)
                                corners=[bitmap_point(x,y) for x in (l,r) for y in (b,t)]
                                box=(max(0,min(x for x,y in corners)),max(0,min(y for x,y in corners)),min(width,max(x for x,y in corners)),min(height,max(y for x,y in corners)))
                            except Exception: flush(); continue
                            if boxes and (abs(box[1]-boxes[-1][1])>max(8,(box[3]-box[1])*0.9) or box[0]-boxes[-1][2]>max(5,(box[3]-box[1])*0.8)): flush()
                            letters.append(ch); boxes.append(box)
                        flush()
                    # OCR is local; missing dependencies must not disable notes or page navigation.
                    source='embedded'
                    if not words:
                        from pdf_local_ocr import recognize_words
                        words,source=recognize_words(image)
                    buf=BytesIO();image.save(buf,format='JPEG',quality=88)
                    return jsonify(page=page,count=count,revision=revision,width=width,height=height,image=base64.b64encode(buf.getvalue()).decode('ascii'),words=words[:12000],source=source,marks=saved.get('marks',[]),notes=saved.get('notes',[]))
    except Exception:
        app.logger.warning('Private PDF rendering failed (%s)',type(__import__('sys').exc_info()[1]).__name__)
        return error('PDF study preview unavailable. Open or download the original.',422)
    finally: PDF_RENDER_LOCK.release()

@app.get('/api/studio/materials/<material_id>/docx-preview')
def material_docx_preview(material_id):
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    with db() as c:
        teacher=auth(); a=student(c)
        if not teacher and (not a or a['guest_trial']): return error('Sign in first.',403)
        row=c.execute("SELECT owner,payload FROM studio_items WHERE id=? AND kind='lesson_material'",(material_id,)).fetchone()
        if not row or (not teacher and row['owner']!=a['id']): return error('Material not found.',404)
        attachment=json.loads(row['payload']).get('attachment') or {}
        if not str(attachment.get('name','')).lower().endswith('.docx'): return error('Word document not found.',404)
        try:
            from zipfile import ZipFile
            raw=base64.b64decode(attachment['data'],validate=True)
            if len(raw)>2*1024*1024: raise ValueError('Too large')
            with ZipFile(BytesIO(raw)) as z:
                info=z.getinfo('word/document.xml')
                if info.file_size>5*1024*1024: raise ValueError('Too large')
                with z.open(info) as f: xml=f.read(5*1024*1024+1)
            if len(xml)>5*1024*1024 or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper(): raise ValueError('Unsupported XML')
            root=ET.fromstring(xml); ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            w='{'+ns['w']+'}'
            blocks=[]; length=0
            def paragraph(p):
                nonlocal length
                parts=[]
                for n in p.iter():
                    if n.tag==w+'t': parts.append(n.text or '')
                    elif n.tag==w+'tab': parts.append('\t')
                    elif n.tag in (w+'br',w+'cr'): parts.append('\n')
                text=''.join(parts); length+=len(text)
                if length>95000: raise ValueError('Document too long')
                style=p.find('w:pPr/w:pStyle',ns)
                return {'text':text,'style':style.get(w+'val','') if style is not None else ''}
            body_node=root.find('w:body',ns)
            if body_node is None: raise ValueError('Missing body')
            for node in body_node:
                if node.tag==w+'p': blocks.append(dict(paragraph(node),kind='paragraph'))
                elif node.tag==w+'tbl':
                    rows=[]
                    for tr in node.findall('w:tr',ns):
                        rows.append(['\n'.join(paragraph(p)['text'] for p in tc.findall('.//w:p',ns)) for tc in tr.findall('w:tc',ns)])
                    blocks.append(dict(kind='table',rows=rows))
                if len(blocks)>3000: raise ValueError('Too many blocks')
            response=jsonify(blocks=blocks);response.headers['Cache-Control']='private, no-store';return response
        except (ValueError,KeyError,ET.ParseError,RuntimeError,OSError):
            return error('Word 문서를 미리 볼 수 없습니다. 원본을 다운로드해 주세요.',422)
        except Exception:
            return error('Word 문서를 미리 볼 수 없습니다. 원본을 다운로드해 주세요.',422)

@app.route('/api/studio/materials',methods=['GET','POST'])
def learning_materials():
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    with db() as c:
        teacher=auth(); a=student(c)
        if not teacher and (not a or a['guest_trial']): return error('Sign in first.',403)
        try:
            x=body() if request.method=='POST' else request.args
            owner=x.get('owner') if teacher else a['id']
            if not isinstance(owner,str) or not c.execute("SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'",(owner,)).fetchone(): return error('Student not found.',404)
            if request.method=='POST':
                if not teacher: return error('Teacher access required.',403)
                title=studio_text(x,'title',160,required=False); text=studio_text(x,'text',12000,required=False)
                rich=clean_rich(x.get('rich'))
                attachment=studio_attachment(x)
                c.execute('BEGIN IMMEDIATE')
                ident=studio_text(x,'id',100,required=False)
                old_row=c.execute("SELECT payload FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",(owner,ident)).fetchone() if ident else None
                old=json.loads(old_row['payload']) if old_row else None
                if ident and not old: return error('Material not found.',404)
                if attachment is None and not x.get('remove_attachment'): attachment=(old or {}).get('attachment')
                if not (text or attachment or (rich and '<img ' in rich)): raise ValueError('Enter lesson content or an attachment.')
                if not title: title=((old or {}).get('title') or (attachment or {}).get('name') or next((line.strip() for line in text.splitlines() if line.strip()),'Lesson material'))[:160]
                lesson_id=studio_text(x,'lesson_id',100,required=False) if 'lesson_id' in x else (old or {}).get('lesson_id','')
                lesson_date=''; lesson_start=''
                if lesson_id:
                    b=c.execute("SELECT date,start FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')",(lesson_id,owner)).fetchone()
                    historical=next((r for r in studio_read(c,'note',owner) if r.get('historical') is True and r.get('booking')==lesson_id),None) if not b else None
                    if b: lesson_date,lesson_start=b['date'],b['start']
                    elif historical: lesson_date,lesson_start=historical.get('lesson_date',''),historical.get('lesson_start','')
                    elif old and old.get('lesson_id')==lesson_id: lesson_date,lesson_start=old.get('lesson_date',''),old.get('lesson_start','')
                    else: return error('Choose a lesson belonging to this student.',400)
                payload={'title':title,'text':text,'rich':rich,'attachment':attachment,'updated':time.time(),'lesson_id':lesson_id,'lesson_date':lesson_date,'lesson_start':lesson_start}
                ident=studio_save(c,'lesson_material',owner,payload,ident or None)
                if not old: queue_content_notification(c,'material_notice',ident,owner=owner)
                c.commit(); return jsonify(ok=True,id=ident)
            # Metadata only in list responses. The selected item retains its complete original data.
            ident=request.args.get('id','')
            if ident:
                row=c.execute("SELECT * FROM studio_items WHERE kind='lesson_material' AND owner=? AND id=?",(owner,ident)).fetchone()
                if not row: return error('Material not found.',404)
                item=dict(json.loads(row['payload']),id=row['id'],kind=row['kind'],owner=row['owner'],created=row['created'])
                notes=[r for r in studio_read(c,'vocab',owner) if r.get('material_id')==ident]
                annotations=[] if teacher else [r for r in studio_read(c,'lesson_annotation',owner) if r.get('note_id')==ident]
                return jsonify(item=item,student_notes=notes,annotations=annotations)
            query=request.args.get('q','').strip()[:200]
            target=request.args.get('target','')[:100]
            page=max(1,min(100000,int(request.args.get('page','1'))))
            where="kind='lesson_material' AND owner=?"
            params=[owner]
            for word in query.split()[:10]:
                where+=" AND instr(lower(coalesce(json_extract(payload,'$.title'),'')||' '||coalesce(json_extract(payload,'$.text'),'')||' '||coalesce(json_extract(payload,'$.lesson_date'),'')||' '||coalesce(json_extract(payload,'$.lesson_start'),'')||' '||coalesce(json_extract(payload,'$.attachment.name'),'')),lower(?))>0"
                params.append(word)
            total=c.execute('SELECT count(*) FROM studio_items WHERE '+where,params).fetchone()[0]
            pages=max(1,(total+9)//10)
            if target:
                selected=c.execute('SELECT created,id FROM studio_items WHERE '+where+' AND id=?',params+[target]).fetchone()
                if selected:
                    before=c.execute('SELECT count(*) FROM studio_items WHERE '+where+' AND (created>? OR (created=? AND id>?))',params+[selected['created'],selected['created'],selected['id']]).fetchone()[0]
                    page=before//10+1
            page=min(page,pages)
            rows=c.execute("SELECT id,owner,kind,created,json_extract(payload,'$.title') AS title,json_extract(payload,'$.lesson_date') AS lesson_date,json_extract(payload,'$.lesson_start') AS lesson_start,json_extract(payload,'$.attachment.name') AS filename FROM studio_items WHERE "+where+" ORDER BY created DESC,id DESC LIMIT 10 OFFSET ?",params+[10*(page-1)])
            items=[]
            for row in rows:
                item=dict(row); filename=item.pop('filename'); item['attachment']={'name':filename} if filename else None; items.append(item)
            lessons=[]
            if teacher:
                lessons=[dict(r) for r in c.execute("SELECT id,date,start,end,duration,status FROM bookings WHERE student_id=? AND status IN ('paid','demo','no_show','cancelled') ORDER BY date DESC,start DESC",(owner,))]
                lessons.extend(dict(id=r['booking'],date=r.get('lesson_date',''),start=r.get('lesson_start',''),status='historical') for r in studio_read(c,'note',owner) if r.get('historical') is True and r.get('booking'))
                lessons.sort(key=lambda r:(r.get('date') or '',r.get('start') or ''),reverse=True)
            return jsonify(items=items,lessons=lessons,page=page,pages=pages,total=total)
        except (ValueError,TypeError,KeyError): return error('제목, 수업 지문 또는 첨부 파일을 확인해 주세요.')

@app.route('/api/studio/shared-recording/<item_id>',methods=['GET','POST'])
def shared_recording(item_id):
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    with db() as c:
        teacher=auth(); member=student(c)
        if not teacher and (not member or member['guest_trial']): return error('Sign in first.',403)
        if request.method=='POST' and teacher: return error('Only the student can share or remove a recording.',403)
        if request.method=='POST': c.execute('BEGIN IMMEDIATE')
        item=c.execute("SELECT i.id,i.owner FROM studio_items i JOIN students s ON s.id=i.owner WHERE i.id=? AND i.kind IN ('vocab','scrap')",(item_id,)).fetchone()
        if not item or (not teacher and item['owner']!=member['id']): return error('Learning item not found.',404)
        if request.method=='GET':
            if request.args.get('audio')=='1':
                r=c.execute('SELECT audio FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
                if not r: return error('Recording not found.',404)
                from flask import send_file
                response=send_file(BytesIO(r['audio']),mimetype='audio/wav',conditional=True,download_name='student-recording.wav',max_age=0)
                response.headers['Cache-Control']='private, no-store';response.headers['X-Content-Type-Options']='nosniff'
                return response
            r=c.execute('SELECT reference,duration,created FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
            response=jsonify(recording=dict(r) if r else None);response.headers['Cache-Control']='private, no-store';return response
        try: x=body()
        except ValueError: return error('Invalid request.')
        if x.get('action')=='delete':
            c.execute('DELETE FROM student_shared_recordings WHERE item_id=?',(item_id,));c.commit();return jsonify(recording=None)
        if x.get('action')!='share' or x.get('consent') is not True: return error('Choose to share the recording with your teacher.',403)
        if throttled('shared_recording'): return error('잠시 후 다시 시도해 주세요.',429)
        try:
            reference=studio_text(x,'reference',500)
            encoded=x.get('audio','')
            if not isinstance(encoded,str) or len(encoded)>1300000: raise ValueError('30초 이하 녹음만 공유할 수 있습니다.')
            audio=base64.b64decode(encoded,validate=True)
            if len(audio)>960044: raise ValueError('녹음 용량이 너무 큽니다.')
            with wave.open(BytesIO(audio),'rb') as w:
                frames=w.getnframes()
                if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000) or not 1600<=frames<=480000 or len(w.readframes(frames))!=frames*2: raise ValueError('녹음 형식을 확인해 주세요.')
            duration=round(frames/16000,1)
        except (ValueError,TypeError,wave.Error,EOFError): return error('녹음을 다시 시도해 주세요. (30초 이하)')
        previous=c.execute('SELECT 1 FROM student_shared_recordings WHERE item_id=?',(item_id,)).fetchone()
        if not previous and c.execute('SELECT COUNT(*) FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(item['owner'],)).fetchone()[0]>=50: return error('공유 녹음은 최대 50개까지 저장할 수 있습니다. 기존 녹음을 삭제해 주세요.',409)
        created=time.time()
        c.execute('INSERT INTO student_shared_recordings(item_id,reference,audio,duration,created) VALUES(?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET reference=excluded.reference,audio=excluded.audio,duration=excluded.duration,created=excluded.created',(item_id,reference,audio,duration,created));c.commit()
        return jsonify(recording=dict(reference=reference,duration=duration,created=created))

@app.get('/api/admin/student-learning')
def admin_student_learning():
    # Read only. Never expose the entire student population's personal notes through workspace().
    if not auth(): return error('Teacher access required.',403)
    owner=request.args.get('owner','')
    with db() as c:
        if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
        items=[] if request.args.get('view')=='garden' else studio_read(c,'vocab',owner)+studio_read(c,'scrap',owner)
        counts={r['activity']:r['n'] for r in c.execute('SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
        total=sum(counts.values()); last=next(iter(studio_read(c,'teacher_level_history',owner)),None)
        old=c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
        g=garden_growth_state((last or {}).get('level','unassessed'),total,old['completed'] if old else 0)
        recordings={} if request.args.get('view')=='garden' else {r['item_id']:dict(reference=r['reference'],duration=r['duration'],created=r['created']) for r in c.execute('SELECT r.item_id,r.reference,r.duration,r.created FROM student_shared_recordings r JOIN studio_items i ON i.id=r.item_id WHERE i.owner=?',(owner,))}
        response=jsonify(items=items,recordings=recordings,garden=dict(g,points=total,counts=counts));response.headers['Cache-Control']='private, no-store';return response

def contact_email_address(value):
    if not isinstance(value,str): raise ValueError('Invalid email.')
    value=value.strip().lower()
    if len(value)>200 or value.endswith('.invalid') or not re.fullmatch(r'[A-Za-z0-9.!#$%&*+/=?^_{}|~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}',value):
        raise ValueError('Invalid email.')
    return value

def contact_reply_email(c,row):
    if row['owner'].startswith('guest:'):
        return row.get('contact_email','')
    account=c.execute('SELECT email FROM students WHERE id=? AND verified=1',(row['owner'],)).fetchone()
    return account['email'] if account else ''

def send_contact_reply_email(address,reply_text,member):
    if not (PUBLIC and not STAGING and not REVIEW_MODE and MAIL_READY and (BANK_ENABLED or (CLIENT.startswith('live_') and SECRET.startswith('live_')))):
        return 'unavailable'
    try:
        address=contact_email_address(address)
        msg=EmailMessage();msg['From']=MAIL_FROM;msg['To']=address;msg['Subject']='[Blissful English Studio] 고객센터 답변'
        body_text='안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n문의하신 내용에 대한 답변입니다.\n\n'+reply_text
        if member: body_text+='\n\n로그인 후 고객센터에서도 답변을 확인하실 수 있습니다.\n'+BASE_URL
        msg.set_content(body_text+'\n\n감사합니다.\nBlissful English Studio')
        return 'sent' if deliver_email(msg) else 'failed_or_uncertain'
    except Exception:
        app.logger.warning('Contact reply delivery failed (details withheld)')
        return 'failed_or_uncertain'

def contact_public_item(row,teacher=False):
    result={k:v for k,v in row.items() if k not in ('guest_digest','contact_email')}
    result['replies']=[dict(r) if teacher else {k:v for k,v in r.items() if k!='email_state'} for r in row.get('replies',[])]
    if teacher and row.get('contact_email'): result['contact_email']=row['contact_email']
    return result

@app.route('/api/studio/contact',methods=['GET','POST'])
def customer_contact():
    if review_request(): return error('Unavailable in review mode.',403)
    if throttled('customer-contact'): return error('잠시 후 다시 시도해 주세요.',429)
    with db() as c:
        teacher=auth(); a=student(c); a=a if a and not a['guest_trial'] else None; owner=a['id'] if a else None
        try:
            x=body() if request.method=='POST' else {}
            if request.method=='GET':
                if not teacher and not owner: return jsonify(items=[])
                rows=studio_read(c,'customer_enquiry',None if teacher else owner)
                names=admin_student_display_names(c) if teacher else {}
                return jsonify(items=[dict(contact_public_item(r,teacher),**({'student_display_name':names.get(r['owner'],r.get('name',''))} if teacher else {})) for r in rows][:200])
            action=x.get('action')
            if action=='new' and not teacher:
                title=studio_text(x,'title',160); text=studio_text(x,'text',6000)
                name=a['name'] if a else studio_text(x,'name',100)
                payload={'title':title,'text':text,'name':name,'replies':[]}
                if not owner:
                    try: payload['contact_email']=contact_email_address(x.get('email'))
                    except ValueError: return error('답변받으실 이메일 주소를 확인해 주세요.')
                c.execute('BEGIN IMMEDIATE')
                studio_save(c,'customer_enquiry',owner or 'guest:'+secrets.token_hex(16),payload)
                c.commit(); return jsonify(ok=True)
            # Compatibility for already issued legacy tokens only. No new tokens are created.
            if action=='lookup' and not teacher:
                code=studio_text(x,'code',150); ident,sep,token=code.partition('.')
                row=next((r for r in studio_read(c,'customer_enquiry') if r['id']==ident and r['owner'].startswith('guest:')),None)
                if not sep or not row or not hmac.compare_digest(row.get('guest_digest',''),hashlib.sha256(token.encode()).hexdigest()): return error('접수번호를 확인해 주세요.',404)
                return jsonify(items=[contact_public_item(row)])
            if action=='reply' and teacher:
                ident=studio_text(x,'id',100); text=studio_text(x,'text',6000)
                c.execute('BEGIN IMMEDIATE')
                row=next((r for r in studio_read(c,'customer_enquiry') if r['id']==ident),None)
                if not row: return error('Inquiry not found.',404)
                payload={k:v for k,v in row.items() if k not in ('id','kind','owner','created')}
                if len(payload['replies'])>=100: return error('Reply limit reached.',409)
                address=contact_reply_email(c,row)
                reply={'id':secrets.token_hex(12),'text':text,'created':time.time(),'email_state':'sending' if address else 'no_email'}
                payload['replies'].append(reply)
                studio_save(c,'customer_enquiry',row['owner'],payload,ident)
                queue_content_notification(c,'contact_reply_notice',reply['id'],owner=row['owner'])
                c.commit()
                # Commit the website reply before external I/O; never hold a write lock during email delivery.
                state=send_contact_reply_email(address,text,not row['owner'].startswith('guest:')) if address else 'no_email'
                c.execute('BEGIN IMMEDIATE')
                fresh=next((r for r in studio_read(c,'customer_enquiry') if r['id']==ident),None)
                if fresh:
                    saved={k:v for k,v in fresh.items() if k not in ('id','kind','owner','created')}
                    for item in saved['replies']:
                        if item['id']==reply['id']: item['email_state']=state
                    studio_save(c,'customer_enquiry',fresh['owner'],saved,ident)
                c.commit()
                return jsonify(ok=True,email_state=state)
            return error('Invalid request.',403)
        except (ValueError,TypeError,KeyError): return error('문의 내용을 확인해 주세요.')

GARDEN_LIMIT=12
def garden_level_progress(c,owner):
    latest=next(iter(studio_read(c,'teacher_level_history',owner)),None)
    level=(latest or {}).get('level','unassessed')
    total=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=?',(owner,)).fetchone()[0]
    old=c.execute('SELECT completed FROM learning_garden_cycles WHERE owner=?',(owner,)).fetchone()
    result=garden_growth_state(level,total,old['completed'] if old else 0)
    if result['master_count'] and (not old or result['master_count']>old['completed']):
        c.execute('INSERT INTO learning_garden_cycles(owner,completed) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET completed=MAX(completed,excluded.completed)',(owner,result['master_count']))
    return result
GARDEN_MILESTONE_TEXT={5:'작은 새싹이 돋았어요!',15:'새로운 잎이 자랐어요!',35:'꽃봉오리가 생겼어요!',43:'꽃이 피기 시작했어요!',51:'꽃이 활짝 피었어요!',60:'첫 열매가 맺혔어요!',70:'열매가 점점 커지고 있어요!',80:'열매가 익어가고 있어요!',90:'열매가 탐스럽게 익었어요!',100:'Master · 새로운 씨앗이 생겼어요!'}
def garden_notice_text(obj):
    cycle,threshold=map(int,obj.split('-'))
    return GARDEN_MILESTONE_TEXT[threshold],('Master '+str(cycle+1)+'회 · ' if threshold==100 else '')+'나의 학습 정원에서 확인해 보세요.'
def queue_garden_growth(c,owner,before,after):
    # One notice per growth transition; if a level unlock skips stages, show the latest milestone.
    # An existing milestone (or later one in the same cycle) is never sent again.
    if owner==REVIEW_ID or owner.startswith('trialguest_'): return False
    cycle=after['master_count']
    if cycle>before['master_count']:
        cycle-=1; threshold=100
    else:
        reached=[n for n in GARDEN_MILESTONE_TEXT if before['growth_points']<n<=after['growth_points']]
        if not reached: return False
        threshold=max(reached)
    for r in c.execute("SELECT object_id FROM content_notification_events WHERE kind='garden_growth_notice' AND student_id=?",(owner,)):
        prior_cycle,prior_threshold=map(int,r['object_id'].split('-'))
        if (prior_cycle,prior_threshold)>=(cycle,threshold): return False
    obj=f'{cycle}-{threshold}'
    key=f'content:garden_growth_notice:{obj}:{owner}'
    return c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',(key,'garden_growth_notice',owner,obj,time.time())).rowcount==1

@app.route('/api/studio/garden',methods=['GET','POST'])
def learning_garden():
    if review_request(): return error('Unavailable in review mode.',403)
    with db() as c:
        a=student(c)
        if not a or a['guest_trial'] or auth(): return error('Member sign-in required.',403)
        owner=a['id']; day=now().date().isoformat(); awarded=False
        c.execute('BEGIN IMMEDIATE')
        before=garden_level_progress(c,owner)
        if request.method=='POST':
            x=body(); activity=x.get('activity'); item=x.get('item_hash')
            if activity not in ('read','listen','shadow') or not isinstance(item,str) or not re.fullmatch(r'[a-f0-9]{64}',item): return error('Invalid learning activity.')
            used=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?',(owner,day)).fetchone()[0]
            if used<GARDEN_LIMIT:
                awarded=c.execute('INSERT OR IGNORE INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',(owner,day,activity,item,time.time())).rowcount==1
        counts={r['activity']:r['n'] for r in c.execute('SELECT activity,COUNT(*) n FROM learning_garden WHERE owner=? GROUP BY activity',(owner,))}
        used=c.execute('SELECT COUNT(*) FROM learning_garden WHERE owner=? AND day=?',(owner,day)).fetchone()[0]
        growth=garden_level_progress(c,owner)
        if awarded: queue_garden_growth(c,owner,before,growth)
        c.commit()
        return jsonify(points=sum(counts.values()),counts=counts,today=used,limit=GARDEN_LIMIT,awarded=awarded,**growth)


# Standard and multilingual voices (no premium HD). Age labels are approximate prosody presets.
TTS_VOICES={'female': 'en-US-AvaMultilingualNeural', 'female2': 'en-US-EmmaMultilingualNeural', 'aria': 'en-US-AriaNeural', 'jenny': 'en-US-JennyNeural', 'sara': 'en-US-SaraNeural', 'ana': 'en-US-AnaNeural', 'male': 'en-US-AndrewMultilingualNeural', 'male2': 'en-US-BrianMultilingualNeural', 'guy': 'en-US-GuyNeural', 'davis': 'en-US-DavisNeural', 'tony': 'en-US-TonyNeural', 'sonia': 'en-GB-SoniaNeural', 'ryan': 'en-GB-RyanNeural', 'clara': 'en-CA-ClaraNeural', 'liam': 'en-CA-LiamNeural'}
TTS_MALE=('male', 'male2', 'guy', 'davis', 'tony', 'ryan', 'liam')
TTS_AGES={'young':(8,4),'adult':(0,0),'mature':(-8,-5)}
TTS_TONES={'natural':(0,0),'warm':(-3,-6),'bright':(5,8),'calm':(-4,-12),'professional':(-2,-3),'storytelling':(3,-8)}
def tts_options(x):
    voice=x.get('voice','female2'); age=x.get('age','adult'); tone=x.get('tone','natural')
    if voice not in TTS_VOICES or age not in TTS_AGES or tone not in TTS_TONES: raise ValueError('Invalid voice settings.')
    return voice,age,tone

TTS_DAILY_TOTAL=306000
TTS_DAILY_STUDENT=10000
TTS_MONTHLY_TOTAL=2400000
# Confirm paid-tier commercial output rights and processing region before public use.
TTS_PUBLIC_APPROVED=os.environ.get('AZURE_TTS_COMMERCIAL_APPROVED')=='1'
PRONUNCIATION_PUBLIC_APPROVED=os.environ.get('AZURE_PRONUNCIATION_APPROVED')=='1'
# Use the actual configured Speech region in the opt-in notice; unknown regions fail closed in public.
SPEECH_COUNTRIES={
    'koreacentral':'대한민국','koreasouth':'대한민국','japaneast':'일본','japanwest':'일본',
    'eastus':'미국','eastus2':'미국','westus':'미국','westus2':'미국','westus3':'미국',
    'centralus':'미국','northcentralus':'미국','southcentralus':'미국','westcentralus':'미국',
    'canadacentral':'캐나다','canadaeast':'캐나다','southeastasia':'싱가포르','eastasia':'홍콩',
    'australiaeast':'호주','australiasoutheast':'호주','australiacentral':'호주',
    'uksouth':'영국','ukwest':'영국','westeurope':'네덜란드','northeurope':'아일랜드',
    'francecentral':'프랑스','germanywestcentral':'독일','swedencentral':'스웨덴',
    'switzerlandnorth':'스위스','centralindia':'인도','southindia':'인도','westindia':'인도',
    'brazilsouth':'브라질','uaenorth':'아랍에미리트','southafricanorth':'남아프리카공화국',
    'italynorth':'이탈리아','spaincentral':'스페인','polandcentral':'폴란드','norwayeast':'노르웨이'}
def speech_processing_location():
    return (SPEECH_COUNTRIES[SPEECH_REGION]+' ('+SPEECH_REGION+')') if SPEECH_REGION in SPEECH_COUNTRIES else '처리 리전 확인 필요'
def tts_public_allowed(): return not PUBLIC or (TTS_PUBLIC_APPROVED and SPEECH_REGION in SPEECH_COUNTRIES)
def pronunciation_allowed():
    return (not (PUBLIC or CORE_LAUNCH)) or (PRONUNCIATION_PUBLIC_APPROVED and SPEECH_REGION in SPEECH_COUNTRIES)

TTS_DAILY_TEACHER=6000
READER_DAILY_DOCUMENTS=5
READER_DAILY_ALL_DOCUMENTS=150

def tts_reserve(owner, chars):
    # Combined app-wide daily character ceiling; counts attempted requests too.
    with db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS tts_usage(owner TEXT,day TEXT,chars INTEGER NOT NULL,PRIMARY KEY(owner,day))')
        c.execute('BEGIN IMMEDIATE'); day=now().date().isoformat()
        total=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day=?',(day,)).fetchone()[0]
        own=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day=? AND owner=?',(day,owner)).fetchone()[0]
        monthly=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day LIKE ?',(day[:7]+'-%',)).fetchone()[0]
        if monthly+chars>TTS_MONTHLY_TOTAL:
            warn_tts_budget(c,day,monthly,TTS_MONTHLY_TOTAL)
            c.commit()
            raise ValueError('이번 달 새 음성 생성 한도에 도달했습니다. 저장된 음성이나 기기 음성을 이용해 주세요.')
        if not learning_intro_active(date.fromisoformat(day)) and (total+chars>TTS_DAILY_TOTAL or own+chars>(TTS_DAILY_TEACHER if owner=='teacher' else TTS_DAILY_STUDENT)): raise ValueError('오늘의 음성 생성 한도에 도달했습니다. 기기 음성을 이용하거나 내일 다시 시도해 주세요.')
        c.execute('INSERT INTO tts_usage VALUES(?,?,?) ON CONFLICT(owner,day) DO UPDATE SET chars=chars+excluded.chars',(owner,day,chars))
        warn_tts_budget(c,day,monthly+chars,TTS_MONTHLY_TOTAL)
        c.commit()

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

def tts_audio(text,options):
    if not SPEECH_READY: raise ValueError('Azure Speech is not configured.')
    ssml=tts_ssml(text,options)
    req=Request('https://'+SPEECH_REGION+'.tts.speech.microsoft.com/cognitiveservices/v1',data=ssml.encode(),headers={'Ocp-Apim-Subscription-Key':SPEECH_KEY,'Content-Type':'application/ssml+xml','X-Microsoft-OutputFormat':'riff-24khz-16bit-mono-pcm','User-Agent':'BlissfulStudio'},method='POST')
    with urlopen(req,timeout=18) as resp: raw=resp.read(12000000)
    with wave.open(BytesIO(raw),'rb') as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,24000): raise ValueError('Unexpected audio format.')
        if not 0<w.getnframes()<=24000*180: raise ValueError('Audio too long.')
    return raw

def tts_audio_timed(text,options):
    if not SPEECH_READY: raise ValueError('Azure Speech is not configured.')
    try:
        import azure.cognitiveservices.speech as speechsdk
    except (ImportError,OSError) as exc:
        raise RuntimeError('Azure 단어 동기화 SDK가 설치되지 않았습니다. 서버 설정을 확인해 주세요.') from exc
    config=speechsdk.SpeechConfig(subscription=SPEECH_KEY,region=SPEECH_REGION)
    config.set_speech_synthesis_output_format(speechsdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm)
    config.speech_synthesis_voice_name=TTS_VOICES[options[0]]
    config.set_property(speechsdk.PropertyId.SpeechServiceResponse_RequestWordBoundary,'true')
    config.set_property(speechsdk.PropertyId.SpeechServiceResponse_SynthesisEventsSyncToAudio,'false')
    synth=speechsdk.SpeechSynthesizer(speech_config=config,audio_config=None)
    events=[]
    def boundary(evt):
        if evt.boundary_type==speechsdk.SpeechSynthesisBoundaryType.Word:
            events.append((evt.audio_offset/10000000.0,int(evt.text_offset),str(evt.text)))
    synth.synthesis_word_boundary.connect(boundary)
    try:
        # Plain text ensures unambiguous offsets for typical English material.
        plain=options[1:]==('adult','natural') and ('MultilingualNeural' in TTS_VOICES[options[0]] or not re.search(r'[가-힣ㄱ-ㅎㅏ-ㅣ]',text))
        if plain:
            result=synth.speak_text_async(text).get()
        else:
            result=synth.speak_ssml_async(tts_ssml(text,options)).get()
        if result.reason!=speechsdk.ResultReason.SynthesizingAudioCompleted:
            # Log SDK enum codes only; cancellation details can contain sensitive material.
            details=getattr(result,'cancellation_details',None)
            code=getattr(getattr(details,'error_code',None),'name','unknown')
            safe_codes={'NoError','AuthenticationFailure','BadRequest','TooManyRequests','Forbidden','ConnectionFailure','ServiceTimeout','ServiceError','ServiceUnavailable','RuntimeError'}
            app.logger.warning('Azure TTS synthesis failed: code=%s',code if code in safe_codes else 'unknown')
            raise RuntimeError('Azure 음성 생성에 실패했습니다. 잠시 후 다시 시도해 주세요.')
        raw=bytes(result.audio_data)
    finally:
        synth.synthesis_word_boundary.disconnect_all()
    with wave.open(BytesIO(raw),'rb') as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,24000) or not 0<w.getnframes()<=24000*180: raise ValueError('Unexpected audio format.')
        duration=w.getnframes()/24000
    return raw,[w for w in tts_word_positions(text,events,plain) if w['time']<=duration]

def valid_reading_voice(choice):
    return isinstance(choice,str) and choice in ((set(TTS_VOICES)-{'ana'})|{'device:google','device:microsoft'})

@app.route('/api/admin/speech-voice',methods=['GET','POST'])
def admin_speech_voice():
    if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
    with db() as c:
        if request.method=='POST':
            choice=body().get('voice')
            if not valid_reading_voice(choice): return error('Invalid voice.',400)
            c.execute('UPDATE teacher_identity SET speech_voice=? WHERE id=1',(choice,))
        row=c.execute('SELECT speech_voice FROM teacher_identity WHERE id=1').fetchone()
        response=jsonify(voice=row['speech_voice'] if row else 'device:google')
        response.headers['Cache-Control']='private, no-store'
        return response

@app.post('/api/student/speech-voice')
def student_speech_voice():
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    try:
        x=body(); choice=x.get('voice')
        if not valid_reading_voice(choice): raise ValueError('Invalid voice.')
        with db() as c:
            member=student(c)
            if not member or member['guest_trial'] or auth(): return error('Member sign-in required.',403)
            c.execute('UPDATE students SET speech_voice=? WHERE id=?',(choice,member['id']))
        return jsonify(voice=choice)
    except (ValueError,TypeError) as e: return error(str(e),400)

def reader_student_id():
    if auth() or review_request() or session.get('review_scope'): return None
    with db() as c:
        member=student(c)
        return member['id'] if member and not member['guest_trial'] else None

def reader_usage(c, owner, day):
    c.execute('CREATE TABLE IF NOT EXISTS tts_usage(owner TEXT,day TEXT,chars INTEGER NOT NULL,PRIMARY KEY(owner,day))')
    own=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day=? AND owner=?',(day,owner)).fetchone()[0]
    total=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day=?',(day,)).fetchone()[0]
    return own,total

def reader_document_count(c, owner, day):
    c.execute('CREATE TABLE IF NOT EXISTS reader_document_usage(owner TEXT,day TEXT,requests INTEGER NOT NULL,PRIMARY KEY(owner,day))')
    own=c.execute('SELECT COALESCE(SUM(requests),0) FROM reader_document_usage WHERE day=? AND owner=?',(day,owner)).fetchone()[0]
    total=c.execute('SELECT COALESCE(SUM(requests),0) FROM reader_document_usage WHERE day=?',(day,)).fetchone()[0]
    return own,total

@app.get('/api/student/reader/usage')
def student_reader_usage():
    owner=reader_student_id()
    if not owner: return error('Member sign-in required.',403)
    day=now().date().isoformat()
    with db() as c:
        own,total=reader_usage(c,owner,day)
        docs,all_docs=reader_document_count(c,owner,day)
        monthly=c.execute('SELECT COALESCE(SUM(chars),0) FROM tts_usage WHERE day LIKE ?',(day[:7]+'-%',)).fetchone()[0]
    introductory=learning_intro_active(date.fromisoformat(day))
    response=jsonify(day=day,introductory_unlimited=introductory,introductory_until=INTRO_END.isoformat() if introductory else None,voice_limit=TTS_MONTHLY_TOTAL if introductory else TTS_DAILY_STUDENT,voice_remaining=max(0,TTS_MONTHLY_TOTAL-monthly) if introductory else max(0,min(TTS_DAILY_STUDENT-own,TTS_DAILY_TOTAL-total,TTS_MONTHLY_TOTAL-monthly)),document_limit=None if introductory else READER_DAILY_DOCUMENTS,document_remaining=None if introductory else max(0,min(READER_DAILY_DOCUMENTS-docs,READER_DAILY_ALL_DOCUMENTS-all_docs)),voice_enabled=bool(SPEECH_READY and tts_public_allowed()),document_enabled=True)
    response.headers['Cache-Control']='private, no-store'
    return response

def reserve_reader_document(owner):
    day=now().date().isoformat()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        own,total=reader_document_count(c,owner,day)
        c.execute('DELETE FROM reader_document_usage WHERE day<>?',(day,))
        if not learning_intro_active(date.fromisoformat(day)) and (own>=READER_DAILY_DOCUMENTS or total>=READER_DAILY_ALL_DOCUMENTS): return False
        c.execute('INSERT INTO reader_document_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET requests=requests+1',(owner,day))
        c.commit()
    return True

def reader_library_owner():
    if review_request() or session.get('review_scope'): return None
    return 'teacher' if auth() else reader_student_id()

@app.route('/api/admin/reader/policy',methods=['GET','POST'])
def admin_reader_library_policy():
    if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
    with db() as c:
        if request.method=='POST':
            x=body(); student_limit=x.get('student_limit'); teacher_limit=x.get('teacher_limit')
            if type(student_limit) is not int or type(teacher_limit) is not int or not 1<=student_limit<=100 or not 1<=teacher_limit<=500:
                return error('학생 1–100개, 선생님 1–500개 범위로 설정해 주세요.')
            c.execute('UPDATE reader_library_policy SET student_limit=?,teacher_limit=? WHERE id=1',(student_limit,teacher_limit)); c.commit()
        response=jsonify(**reader_library_policy(c));response.headers['Cache-Control']='private, no-store';return response

@app.route('/api/reader/library',methods=['GET','POST'])
def reader_library():
    owner=reader_library_owner()
    if not owner: return error('Sign in first.',403)
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            stamp=time.time(); reader_library_prune(c,stamp)
            if request.method=='GET':
                rows=reader_library_list(c,owner)
                limit=reader_library_limit(owner,c)
                response=jsonify(items=rows,limit=limit,max_bytes=limit*READER_FILE_MAX,expiring=reader_library_expiring(c,owner,stamp))
            else:
                x=body(); ident=x.get('id'); action=x.get('action')
                if not isinstance(ident,str) or len(ident)!=32: return error('Document not found.',404)
                row=c.execute('SELECT * FROM reader_library WHERE owner=? AND id=?',(owner,ident)).fetchone()
                if not row: return error('Document not found.',404)
                if action=='open':
                    c.execute('UPDATE reader_library SET accessed=? WHERE id=? AND owner=?',(stamp,ident,owner))
                    response=jsonify(id=ident,name=row['name'],filename=row['filename'],data=base64.b64encode(row['raw']).decode('ascii'),pages=json.loads(row['pages']),position_page=row['position_page'],position_offset=row['position_offset'])
                elif action=='delete':
                    c.execute('DELETE FROM reader_library WHERE id=? AND owner=?',(ident,owner)); response=jsonify(ok=True)
                elif action=='rename':
                    name=x.get('name')
                    if not isinstance(name,str) or not name.strip() or len(name)>255: raise ValueError('Enter a document name.')
                    c.execute('UPDATE reader_library SET name=? WHERE id=? AND owner=?',(name.strip(),ident,owner)); response=jsonify(ok=True)
                elif action=='favorite':
                    if type(x.get('favorite')) is not bool: raise ValueError('Invalid favorite.')
                    c.execute('UPDATE reader_library SET favorite=? WHERE id=? AND owner=?',(int(x['favorite']),ident,owner)); response=jsonify(ok=True)
                elif action=='position':
                    page,offset=x.get('page'),x.get('offset')
                    if type(page) is not int or type(offset) is not int or not 0<=page<=500 or not 0<=offset<=6000: raise ValueError('Invalid reading position.')
                    c.execute('UPDATE reader_library SET position_page=?,position_offset=?,accessed=? WHERE id=? AND owner=?',(page,offset,stamp,ident,owner)); response=jsonify(ok=True)
                else: raise ValueError('Invalid action.')
            c.commit()
            response.headers['Cache-Control']='private, no-store'
            return response
    except (ValueError,TypeError) as exc: return error(str(exc),400)

@app.post('/api/admin/reader/document')
@app.post('/api/student/reader/document')
def teacher_reader_upload():
    student_route=request.path=='/api/student/reader/document'
    owner=reader_student_id() if student_route else None
    if (student_route and not owner) or (not student_route and (not auth() or review_request() or session.get('review_scope'))): return error('Sign in first.',403)
    if throttled('student-reader-document' if student_route else 'teacher-reader-document'): return error('Too many document requests. Try again shortly.',429)
    try:
        x=body(); name=x.get('name'); data=x.get('data'); scan_page=x.get('scan_page')
        if not isinstance(name,str) or len(name)>255 or not isinstance(data,str) or len(data)>2800000: raise ValueError('Invalid document.')
        extension=Path(name).suffix.lower()
        if scan_page is not None and (type(scan_page) is not int or extension!='.pdf'): raise ValueError('Invalid scan page.')
        raw=base64.b64decode(data,validate=True)
        if not raw or len(raw)>READER_FILE_MAX or extension not in ('.pdf','.docx','.txt'): raise ValueError('Choose a PDF, DOCX or TXT file of at most 2 MB.')
        save=x.get('save') is True
        library_owner=owner if student_route else 'teacher'
        digest=hashlib.sha256(raw).hexdigest()
        ident=None
        if save:
            with db() as c:
                reader_library_prune(c,time.time())
                saved=c.execute('SELECT id,name,pages,position_page,position_offset FROM reader_library WHERE owner=? AND digest=?',(library_owner,digest)).fetchone()
                if saved:
                    cached=json.loads(saved['pages'])
                    selected=cached if scan_page is None else [p for p in cached if p['page']==scan_page and p['text'].strip()]
                    if selected:
                        response=jsonify(pages=selected,id=saved['id'],name=saved['name'],position_page=saved['position_page'],position_offset=saved['position_offset']);response.headers['Cache-Control']='private, no-store';return response
                elif scan_page is None and not reader_library_has_capacity(c,library_owner,len(raw)):
                    return error('Saved documents limit reached. Delete an old document first.',409)
        if student_route and not reserve_reader_document(owner): return error('오늘의 문서 읽기 한도에 도달했습니다. 내일 다시 이용해 주세요.',429)
        pages=teacher_reader_document(raw,extension,scan_page)
        if save:
            with db() as c:
                c.execute('BEGIN IMMEDIATE')
                if library_owner!='teacher' and not c.execute('SELECT 1 FROM students WHERE id=?',(library_owner,)).fetchone(): return error('Sign in first.',403)
                reader_library_prune(c,time.time())
                if scan_page is None:
                    ident=reader_library_store(c,library_owner,Path(name).name,raw,pages,time.time())
                else:
                    existing=c.execute('SELECT id,pages FROM reader_library WHERE owner=? AND digest=?',(library_owner,digest)).fetchone()
                    if existing and pages and pages[0]['text'].strip():
                        prior=json.loads(existing['pages'])
                        updated=[pages[0] if p['page']==scan_page else p for p in prior]
                        if sum(len(p['text']) for p in updated)<=100000:
                            c.execute('UPDATE reader_library SET pages=? WHERE id=? AND owner=?',(json.dumps(updated,ensure_ascii=False),existing['id'],library_owner))
                            ident=existing['id']
                c.commit()
        response=jsonify(pages=pages,id=ident);response.headers['Cache-Control']='private, no-store';return response
    except (ValueError,TypeError,KeyError,UnicodeError,ET.ParseError) as exc:
        return error(str(exc) if isinstance(exc,ValueError) and not isinstance(exc,UnicodeError) else 'Unable to read this document.',400)
    except RuntimeError: return error('Document processing is busy or unavailable. Try again.',503)
    except Exception:
        app.logger.warning('Teacher Reader document extraction failed.')
        return error('Unable to open this document. Check the file or paste its text.',422)

@app.route('/api/studio/tts',methods=['GET','POST'])
def studio_tts():
    if review_request() or session.get('review_scope'): return error('Unavailable in review mode.',403)
    with db() as c:
        member=student(c); teacher=auth()
        if not teacher and (not member or member['guest_trial']): return error('Sign in first.',403)
        owner='teacher' if teacher else member['id']
    if request.method=='GET': return jsonify(enabled=bool(SPEECH_READY and tts_public_allowed()),processing_location=speech_processing_location())
    if not tts_public_allowed():
        app.logger.warning('Azure TTS unavailable: commercial approval or processing region not configured')
        return error('Azure 음성 서비스 준비 중입니다. 기기 음성을 이용해 주세요.',503)
    try:
        x=body()
        if x.get('consent') is not True: return error('음성 생성용 문장 전송에 동의해 주세요.',403)
        text=studio_text(x,'text',1200); options=tts_options(x)
        if not teacher and options[0]=='ana': return error('성인 음성을 선택해 주세요.',400)
        cache=SpeechCache(DB,SESSION_KEY or app.secret_key)
        with cache.lock():
            cache.prune()
            key=cache.path(owner,text,options)
            hit=cache.read(key)
            if hit is None:
                if not SPEECH_READY: return error('Azure 음성 서비스 준비 중입니다.',503)
                if throttled('tts'): return error('잠시 후 다시 시도해 주세요.',429)
                tts_reserve(owner,sum(2 if '\u3400'<=ch<='\u9fff' or '\U00020000'<=ch<='\U000323af' else 1 for ch in text))
                raw,words=tts_audio_timed(text,options)
                raw,mime=compress_speech(raw)
                # A concurrent withdrawal must not leave a new private audio file.
                with db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    if teacher or c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone():
                        try: cache.store(key,raw,words,mime)
                        except OSError: app.logger.warning('Speech cache write unavailable.')
                    c.commit()
            else:
                raw,words,mime=hit
        headers={'Cache-Control':'private, no-store','X-Speech-Cache':'hit' if hit is not None else 'miss'}
        if x.get('word_timing') is True:
            response=jsonify(audio=base64.b64encode(raw).decode('ascii'),words=words,mime=mime,cached=hit is not None)
            response.headers.update(headers)
            return response
        return Response(raw,mimetype=mime,headers=headers)
    except SpeechCacheBusy as e: return error(str(e),429)
    except (ValueError,TypeError) as e: return error(str(e),400)
    except RuntimeError as e:
        app.logger.warning('Azure TTS runtime failure: %s',type(e).__name__)
        return error('Azure 음성 생성에 실패했습니다.',502)
    except (OSError,wave.Error,EOFError) as e:
        app.logger.warning('Azure TTS audio failure: %s',type(e).__name__)
        return error('Azure 음성 생성에 실패했습니다. 다시 시도해 주세요.',502)

@app.route('/api/studio/pronunciation',methods=['GET','POST'])
def assess_pronunciation():
    if review_request(): return error('Unavailable in review mode.',403)
    with db() as c:
        teacher=auth(); a=student(c)
        if not teacher and (not a or a['guest_trial']): return error('Member sign-in required.',403)
        owner='teacher' if teacher else a['id']
        if request.method=='GET': return jsonify(enabled=bool(SPEECH_READY and pronunciation_allowed()),processing_location=speech_processing_location())
        if not SPEECH_READY or not pronunciation_allowed(): return error('발음 평가 서비스 준비 중입니다.',503)
        try:
            x=body()
            if x.get('consent') is not True: return error('음성 전송에 동의해 주세요.',403)
            reference=studio_text(x,'reference',500)
            if not re.search(r'[A-Za-z]',reference) or re.search(r'[가-힣]',reference): return error('영어 문장만 평가할 수 있습니다.')
            encoded=x.get('audio','')
            if not isinstance(encoded,str) or len(encoded)>1300000: return error('30초 이하 녹음만 평가할 수 있습니다.')
            audio=base64.b64decode(encoded,validate=True)
            with wave.open(BytesIO(audio),'rb') as w:
                if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,16000) or not 1600<=w.getnframes()<=480000 or len(w.readframes(w.getnframes()))!=w.getnframes()*2: return error('녹음 형식을 확인해 주세요.')
        except (ValueError,TypeError,wave.Error,EOFError): return error('녹음을 다시 시도해 주세요.')
        c.execute('BEGIN IMMEDIATE')
        stamp=now().date().isoformat()
        c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
        r=c.execute('SELECT uses FROM speech_daily WHERE owner=? AND day=?',(owner,stamp)).fetchone()
        if not learning_intro_active(date.fromisoformat(stamp)) and r and r['uses']>=5: return error('오늘의 발음 평가 5회를 모두 사용했습니다.',429)
        c.execute('INSERT INTO speech_daily VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET uses=uses+1',(owner,stamp));c.commit()
    params={'ReferenceText':reference,'GradingSystem':'HundredMark','Granularity':'Phoneme','PhonemeAlphabet':'IPA','Dimension':'Comprehensive','EnableMiscue':True,'EnableProsodyAssessment':False}
    req=Request('https://'+SPEECH_REGION+'.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1?language=en-US&format=detailed',data=audio,headers={'Ocp-Apim-Subscription-Key':SPEECH_KEY,'Content-Type':'audio/wav; codecs=audio/pcm; samplerate=16000','Pronunciation-Assessment':base64.b64encode(json.dumps(params).encode()).decode(),'Accept':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=25) as response: result=json.loads(response.read(2000000))
        best=result.get('NBest',[])
        if result.get('RecognitionStatus')!='Success' or not best: return error('음성을 인식하지 못했습니다. 다시 녹음해 주세요.',422)
        b=best[0]; scores=b.get('PronunciationAssessment',b)
        def score(v): return round(float(v)) if type(v) in (int,float) and math.isfinite(v) and 0<=v<=100 else None
        metrics={label:score(scores.get(key)) for label,key in [('accuracy','AccuracyScore'),('fluency','FluencyScore'),('completeness','CompletenessScore')]}
        if metrics['accuracy'] is None: return error('발음 점수를 받지 못했습니다.',502)
        words=[];tips=[]
        # Only describe target sounds actually returned by Azure, not inferred substitutions.
        phoneme_guides={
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

        for w in b.get('Words',[]):
            p=w.get('PronunciationAssessment',w); word=str(w.get('Word',''))[:100]; n=score(p.get('AccuracyScore')); tag=p.get('ErrorType','None')
            phones=[]
            for ph in w.get('Phonemes',[]):
                symbol=str(ph.get('Phoneme',''))[:20]; ps=score(ph.get('PronunciationAssessment',ph).get('AccuracyScore'))
                if symbol and ps is not None and ps<75: phones.append({'sound':symbol,'score':ps})
            phones.sort(key=lambda v:v['score'])
            if word and (tag in ('Omission','Insertion','Mispronunciation') or (n is not None and n<75) or phones):
                words.append({'word':word,'score':n,'issue':tag,'phonemes':phones[:3]})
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
                    guide=phoneme_guides.get(symbol)
                    if guide:
                        add_tip(w['word'],f"연습할 소리 /{symbol}/: {guide} 해당 소리 → 이 단어 → 원래 문장 순서로 따라 읽어 보세요.")
                    else:
                        add_tip(w['word'],f"연습할 소리 /{symbol}/: 세부 발음 방법은 확정하기 어렵습니다. 이 단어를 0.75배속으로 듣고 다시 따라 읽어 보세요.")
            else:
                add_tip(w['word'],'이 단어의 세부 오류는 확정할 수 없습니다. 0.75배속으로 듣고 음절 단위로 3번 따라 읽은 뒤 정상 속도로 문장을 다시 녹음하세요.')
        tips.extend(', '.join(names)+' — '+advice for advice,names in groups.items())
        if metrics['fluency'] is not None and metrics['fluency']<85: tips.append('유창성: 문장을 3–5단어씩 의미 단위로 나누고 구 안에서는 멈추지 마세요. 0.75배속으로 따라 읽은 후 1배속으로 한 번 더 녹음하세요.')
        if metrics['completeness'] is not None and metrics['completeness']<90: tips.append('완성도: 원문을 손가락으로 따라가며 빠뜨린 단어를 확인하세요. 천천히 한 번 완독한 후 다시 평가해 보세요.')
        if not tips: tips.append('뚜렷한 개선 대상이 발견되지 않았어요. 원어민 음성을 듣고 자연스러운 연결과 속도로 한 번 더 읽어 보세요.')
        return jsonify(metrics=metrics,words=words[:20],tips=tips)
    except (OSError,ValueError,KeyError,TypeError):
        return error('발음 평가 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',502)


# Google Calendar: a durable outbox, deterministic event IDs, and best-effort retries.
GOOGLE_CALENDAR_ID=os.environ.get('GOOGLE_CALENDAR_ID','').strip()
GOOGLE_CLIENT_ID=os.environ.get('GOOGLE_CALENDAR_CLIENT_ID','').strip()
GOOGLE_CLIENT_SECRET=os.environ.get('GOOGLE_CALENDAR_CLIENT_SECRET','').strip()
GOOGLE_REFRESH_TOKEN=os.environ.get('GOOGLE_CALENDAR_REFRESH_TOKEN','').strip()
def google_calendar_enabled():
    # The teacher's calendar is independent of payment and optional learning integrations.
    return bool(PUBLIC and GOOGLE_CALENDAR_ID and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN and not STAGING and not REVIEW_MODE and not review_request())

def google_access_token():
    data=urlencode({'client_id':GOOGLE_CLIENT_ID,'client_secret':GOOGLE_CLIENT_SECRET,'refresh_token':GOOGLE_REFRESH_TOKEN,'grant_type':'refresh_token'}).encode()
    req=Request('https://oauth2.googleapis.com/token',data=data,headers={'Content-Type':'application/x-www-form-urlencoded'},method='POST')
    with urlopen(req,timeout=4) as response: return json.loads(response.read(65536))['access_token']

def google_event_id(ident): return 'blissful'+hashlib.sha256(ident.encode()).hexdigest()
def google_event_payload(r):
    online=r['lesson_mode']=='online'
    loc=lesson_location_text(r)
    event={'id':google_event_id(r['id']),'summary':'Blissful · '+(r['name'] or 'Student')+' · '+loc,
      'start':{'dateTime':r['date']+'T'+r['start']+':00+09:00','timeZone':'Asia/Seoul'},
      'end':{'dateTime':r['date']+'T'+r['end']+':00+09:00','timeZone':'Asia/Seoul'},'location':r['meeting_url'] if online and r['meeting_url'] else loc,
      'visibility':'private','description':'Blissful English Studio · '+str(r['duration'])+' min'+(' · No show' if r['status']=='no_show' else ''),
      'extendedProperties':{'private':{'blissfulBookingId':r['id']}}}
    return event

def google_event_request(token,method,ident=None,payload=None):
    url='https://www.googleapis.com/calendar/v3/calendars/'+quote(GOOGLE_CALENDAR_ID,safe='')+'/events'+('/'+google_event_id(ident) if ident else '')+'?sendUpdates=none'
    req=Request(url,data=json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method=method)
    with urlopen(req,timeout=4) as response: return response.status

def google_sync_one(token,ident,r):
    if not r or not r['student_id'] or r['status'] not in ('paid','demo','no_show'):
        try: google_event_request(token,'DELETE',ident)
        except HTTPError as e:
            if e.code not in (404,410): raise
        return
    payload=google_event_payload(r)
    # Insert with stable ID; update on conflict. Retrying cannot create a second event.
    try: google_event_request(token,'POST',payload=payload)
    except HTTPError as e:
        if e.code!=409: raise
        google_event_request(token,'PATCH',ident,payload={k:v for k,v in payload.items() if k!='id'})

def sync_google_calendar(limit=13,seconds=10):
    if not google_calendar_enabled(): return {'enabled':False,'synced':0}
    # Coordinate workers without holding a database write lock during network calls.
    count=0
    deadline=time.monotonic()+seconds
    with open(Path(DB).resolve().parent/'.calendar-sync.lock','a+b') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return {'enabled':True,'synced':0,'busy':True}
        with db(DB) as c:
            queue=c.execute('SELECT * FROM calendar_outbox WHERE synced<revision ORDER BY touched,booking_id LIMIT ?',(limit,)).fetchall()
        if not queue: return {'enabled':True,'synced':0}
        try: token=google_access_token()
        except Exception as e:
            reason='Google authorization failed (HTTP '+str(e.code)+')' if isinstance(e,HTTPError) else 'Google authorization failed (network/configuration)'
            with db(DB) as c: c.execute('UPDATE calendar_outbox SET error=? WHERE synced<revision',(reason,))
            app.logger.warning('Calendar sync: %s',reason)
            return {'enabled':True,'synced':0,'failed':True}
        for item in queue:
            if time.monotonic()>deadline: break
            ident=item['booking_id']
            with db(DB) as c: r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            try: google_sync_one(token,ident,r)
            except Exception as e:
                with db(DB) as c: c.execute('UPDATE calendar_outbox SET error=?,touched=? WHERE booking_id=? AND revision=?',('Google API error '+str(getattr(e,'code','network')),time.time(),ident,item['revision']))
                continue
            with db(DB) as c: c.execute("UPDATE calendar_outbox SET synced=?,error='',last_synced=? WHERE booking_id=? AND revision=?",(item['revision'],time.time(),ident,item['revision']))
            count+=1
    return {'enabled':True,'synced':count}

def safe_calendar_sync(**kwargs):
    try: return sync_google_calendar(**kwargs)
    except Exception:
        app.logger.warning('Calendar sync failed; pending changes remain queued')
        return {'enabled':google_calendar_enabled(),'synced':0,'failed':True}

@app.get('/api/admin/calendar/status')
def admin_calendar_status():
    if not auth(): return error('Admin login required.',403)
    with db(DB) as c:
        pending=c.execute('SELECT count(*) FROM calendar_outbox WHERE synced<revision').fetchone()[0]
        failed=c.execute("SELECT count(*) FROM calendar_outbox WHERE synced<revision AND error<>''").fetchone()[0]
        last=c.execute('SELECT MAX(last_synced) FROM calendar_outbox').fetchone()[0]
        latest_error=c.execute("SELECT error FROM calendar_outbox WHERE synced<revision AND error<>'' ORDER BY touched DESC LIMIT 1").fetchone()
    configured=bool(GOOGLE_CALENDAR_ID and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN)
    reason='' if google_calendar_enabled() else 'Google 연동 정보가 누락되었습니다.' if not configured else '현재 운영 모드에서는 실제 Google Calendar에 반영하지 않습니다.'
    return jsonify(enabled=google_calendar_enabled(),configured=configured,pending=pending,failed=failed,last_synced=last,error=latest_error['error'] if latest_error else '',reason=reason)

@app.post('/api/admin/calendar/sync')
def admin_calendar_sync():
    if not auth(): return error('Admin login required.',403)
    if throttled('calendar-sync'): return error('Too many requests.',429)
    return jsonify(safe_calendar_sync())

calendar_wakeup=threading.Event()

def calendar_retry_worker():
    # One lightweight daemon per Render process; file lock serializes actual sync.
    while True:
        calendar_wakeup.clear()
        result=safe_calendar_sync(limit=30,seconds=20)
        if result.get('failed'):
            # Avoid hammering Google when credentials or network access fail.
            time.sleep(60)
        else:
            calendar_wakeup.wait(60)
            time.sleep(1)

@app.after_request
def calendar_sync_after_booking(resp):
    # The DB triggers are authoritative for all booking paths. Wake the worker
    # on successful writes without delaying the student's response.
    if request.method=='POST' and 200<=resp.status_code<300 and not session.get('review_scope') and google_calendar_enabled() and request.path in ('/api/book','/api/student/change','/api/admin/booking-change','/api/admin/meeting-link','/api/admin/remove','/api/admin/no-show','/api/studio/action','/api/student/withdraw'):
        calendar_wakeup.set()
    return resp

# Content Studio: explicitly authorized public-content publishing only.
def social_env(name): return os.environ.get(name,'').strip()
def social_enabled(): return auth() and not review_request()
def social_publish_enabled(): return social_enabled() and not REVIEW_MODE and not STAGING and PUBLIC

def social_publish_blockers():
    reasons=[]
    if REVIEW_MODE: reasons.append('REVIEW_MODE=1')
    if STAGING: reasons.append('Staging mode is active')
    if not PUBLIC: reasons.append('PUBLIC_DEPLOYMENT is not enabled')
    return reasons

def social_http(url,data,headers,timeout=50):
    with urlopen(Request(url,data=data,headers=headers,method='POST'),timeout=timeout) as r:
        return json.loads(r.read(1024*1024))

@app.get('/api/social-share/config')
def social_share_config():
    # JavaScript app key is intentionally public; never expose REST API or admin keys.
    key=social_env('KAKAO_JAVASCRIPT_KEY')
    return jsonify(kakao_key=key if re.fullmatch(r'[a-fA-F0-9]{32}',key) else '')

def studio_video_table(c):
    c.execute('CREATE TABLE IF NOT EXISTS studio_post_videos(post_id TEXT PRIMARY KEY, media BLOB NOT NULL)')

REGULAR_VIDEO_LIMIT=20*1024*1024

def regular_video_input(x):
    if 'post_video' not in x: return None
    value=x['post_video']
    if not isinstance(value,str) or len(value)>4*((REGULAR_VIDEO_LIMIT+2)//3): raise ValueError('MP4 영상은 최대 20 MB입니다.')
    raw=base64.b64decode(value,validate=True) if value else b''
    if raw and (not 16<len(raw)<=REGULAR_VIDEO_LIMIT or raw[4:8]!=b'ftyp'): raise ValueError('20 MB 이하 MP4 영상을 선택하세요.')
    return raw

def regular_store_video(c,page,ident,raw):
    studio_video_table(c)
    key='board:'+ident if page=='board' else ident
    if raw: c.execute('INSERT OR REPLACE INTO studio_post_videos VALUES(?,?)',(key,raw))
    else: c.execute('DELETE FROM studio_post_videos WHERE post_id=?',(key,))

@app.get('/api/studio/board-video/<ident>')
def studio_board_video(ident):
    if review_request() or session.get('review_scope') or len(ident)>100: return error('Not found.',404)
    with db(DB) as c:
        row=c.execute('SELECT visibility FROM board_posts WHERE id=?',(ident,)).fetchone()
        if not row: return error('Not found.',404)
        account=student(c)
        if not (auth() or row['visibility']=='public' or (row['visibility']=='members' and account and not account['guest_trial'])): return error('Not found.',404)
        studio_video_table(c); video=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',('board:'+ident,)).fetchone()
        if not video: return error('Not found.',404)
        from flask import send_file
        resp=send_file(BytesIO(video['media']),mimetype='video/mp4',conditional=True,max_age=0)
        resp.headers['Cache-Control']='private, no-store'; return resp

@app.get('/api/studio/content-video/<ident>')
def studio_content_video(ident):
    if review_request() or session.get('review_scope') or len(ident)>100: return error('Not found.',404)
    with db(DB) as c:
        row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone()
        if not row: return error('Not found.',404)
        payload=json.loads(row['payload'])
        if not payload.get('studio_video') or not (auth() or payload.get('published') is True): return error('Not found.',404)
        studio_video_table(c); video=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',(ident,)).fetchone()
        if not video: return error('Not found.',404)
        from flask import send_file
        resp=send_file(BytesIO(video['media']),mimetype='video/mp4',conditional=True,max_age=0)
        resp.headers['Cache-Control']='private, no-store'; return resp

def social_buffer(channel,caption,media,kind,mode,due,title="",ai_generated=False):
    key=social_env('BUFFER_API_KEY'); org=social_env('BUFFER_ORGANIZATION_ID')
    headers={'Authorization':'Bearer '+key}
    assets=[]
    if media:
        b64=lambda x:base64.b64encode(x.encode()).decode()
        filename='blissful.'+('mp4' if kind=='video' else 'png')
        asset=social_http('https://uploads.buffer.com/uploads',media,{**headers,'Tus-Resumable':'1.0.0','Content-Type':'application/offset+octet-stream','Upload-Length':str(len(media)),'Upload-Metadata':'filename '+b64(filename)+',organizationId '+b64(org)})
        if asset.get('status')!='ready' or not asset.get('id'): raise ValueError('Buffer media was not ready.')
        assets=[{kind:{'id':asset['id']}}]
    inp=dict(channelId=social_env('BUFFER_'+channel.upper()+'_CHANNEL_ID'),text=caption,assets=assets,schedulingType='automatic',mode=mode,needsApproval=False,tagIds=[])
    if due: inp['dueAt']=due
    if channel=='facebook': inp['metadata']={'facebook':{'type':'reel' if kind=='video' else 'post'}}
    if channel=='googlebusiness': inp['metadata']={'google':{'type':'whats_new'}}
    if channel=='instagram': inp['metadata']={'instagram':{'type':'reel' if kind=='video' else 'post','shouldShareToFeed':True}}
    if channel=='youtube': inp['metadata']={'youtube':{'title':str(title)[:100],'categoryId':'27','privacy':'public','madeForKids':False,'isAiGenerated':bool(ai_generated)}}
    if channel=='tiktok': inp['metadata']={'tiktok':{'isBrandOrganic':True,'isAiGenerated':bool(ai_generated)}}
    q='mutation($input: CreatePostInput!){createPost(input:$input){... on PostActionSuccess{post{id dueAt status}} ... on MutationError{message}}}'
    res=social_http('https://api.buffer.com',json.dumps({'query':q,'variables':{'input':inp}}).encode(),{**headers,'Content-Type':'application/json'})
    p=(res.get('data') or {}).get('createPost') or {}
    if not p.get('post'): raise ValueError('Buffer did not accept the post. Check your Buffer account and channel settings.')
    return {'id':p['post']['id'],'status':p['post'].get('status','accepted'),'due_at':p['post'].get('dueAt')}

REGULAR_SOCIAL_CHANNELS=('instagram','facebook','tiktok','youtube','googlebusiness')
REGULAR_CAPTION_LIMITS={'instagram':2200,'facebook':5000,'tiktok':2200,'youtube':5000,'googlebusiness':1500}

def regular_social_post(page,ident):
    if page not in ('daily','board') or not isinstance(ident,str) or not ident or len(ident)>100: raise ValueError('Invalid post.')
    with db(DB) as c:
        if page=='daily':
            row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone()
            post=json.loads(row['payload']) if row else None
            if not post or post.get('published') is not True or post.get('shareable') is not True: raise ValueError('공개 및 공유 허용된 게시글만 SNS에 발행할 수 있습니다.')
        else:
            row=c.execute("SELECT title,content,rich,attachment FROM board_posts WHERE id=? AND visibility='public' AND shareable=1 AND (author_id IS NULL OR author_id='')",(ident,)).fetchone()
            if not row: raise ValueError('관리자가 작성한 전체 공개 및 공유 허용 게시글만 발행할 수 있습니다.')
            post=dict(row); post['attachment']=json.loads(post['attachment']) if post.get('attachment') else None
        studio_video_table(c)
        key='board:'+ident if page=='board' else ident
        row=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',(key,)).fetchone()
        video=row['media'] if row else None
    return post,key,video

def regular_social_image(post):
    candidates=[]
    cards=post.get('cards') or []
    if cards and isinstance(cards[0],dict): candidates.append(cards[0].get('image'))
    rich=post.get('rich') or ''
    for match in re.finditer(r'data:image/(?:png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)',rich):
        candidates.append(match.group(1)); break
    att=post.get('attachment') or {}
    if isinstance(att,dict) and str(att.get('name','')).lower().endswith(('.png','.jpg','.jpeg')): candidates.append(att.get('data'))
    for value in candidates:
        if not isinstance(value,str) or len(value)>4300000: continue
        try:
            if value.startswith('data:image/'): value=value.split(',',1)[1]
            raw=base64.b64decode(value,validate=True)
            with Image.open(BytesIO(raw)) as im:
                if im.width*im.height>16000000 or min(im.size)<250: continue
                im=im.convert('RGB'); im.thumbnail((1920,1920))
                out=BytesIO(); im.save(out,format='PNG')
                data=out.getvalue()
                if 10000<=len(data)<=10000000: return data
        except (ValueError,OSError,Image.DecompressionBombError): continue
    return None

def regular_social_media(channel,image,video):
    if channel=='googlebusiness': return ('image',image) if image else ('',None)
    if channel=='youtube': return ('video',video) if video else (None,None)
    if video: return 'video',video
    if image: return 'image',image
    return ('',None) if channel=='facebook' else (None,None)

def regular_social_channels():
    connected=bool(social_env('BUFFER_API_KEY') and social_env('BUFFER_ORGANIZATION_ID'))
    return {ch:connected and bool(social_env('BUFFER_'+ch.upper()+'_CHANNEL_ID')) for ch in REGULAR_SOCIAL_CHANNELS}

def regular_publication_table(c):
    c.execute('CREATE TABLE IF NOT EXISTS social_publications(post_id TEXT NOT NULL,channel TEXT NOT NULL,status TEXT NOT NULL,remote_id TEXT,created REAL NOT NULL,PRIMARY KEY(post_id,channel))')

@app.post('/api/admin/post-social/options')
def regular_social_options():
    if not social_enabled(): return error('Administrator only.',403)
    try:
        x=body(); post,key,video=regular_social_post(x.get('page'),x.get('id')); image=regular_social_image(post)
        with db(DB) as c:
            regular_publication_table(c); submitted={r['channel']:r['status'] for r in c.execute('SELECT channel,status FROM social_publications WHERE post_id=?',(key,))}
        configured=regular_social_channels()
        return jsonify(channels={ch:dict(configured=configured[ch],kind=regular_social_media(ch,image,video)[0],submitted=submitted.get(ch)) for ch in REGULAR_SOCIAL_CHANNELS},publishing_allowed=social_publish_enabled(),publishing_blockers=social_publish_blockers())
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

@app.post('/api/admin/post-social/publish')
def regular_social_publish():
    if not social_publish_enabled(): return error('SNS 발행은 공개 운영 서버에서만 가능합니다.',403)
    try:
        x=body(); channel=x.get('channel'); caption=x.get('caption')
        if channel not in REGULAR_SOCIAL_CHANNELS or not regular_social_channels()[channel]: raise ValueError('먼저 Buffer 채널을 연결하세요.')
        if not isinstance(caption,str) or not caption.strip() or len(caption)>REGULAR_CAPTION_LIMITS[channel]: raise ValueError('게시글 설명 길이를 확인하세요.')
        post,key,video=regular_social_post(x.get('page'),x.get('id')); image=regular_social_image(post); kind,media=regular_social_media(channel,image,video)
        if kind is None: raise ValueError('이 채널에 필요한 이미지 또는 MP4 영상이 없습니다.')
        with db(DB) as c:
            regular_publication_table(c)
            if not c.execute('INSERT OR IGNORE INTO social_publications VALUES(?,?,?,?,?)',(key,channel,'sending',None,time.time())).rowcount: return error('이미 접수되었거나 확인 중입니다. Buffer에서 확인하세요.',409)
        try:
            result=social_buffer(channel,caption,media,kind,'shareNow',None,post['title'],x.get('ai_generated') is True)
        except Exception:
            with db(DB) as c: c.execute("UPDATE social_publications SET status='check_external' WHERE post_id=? AND channel=?",(key,channel))
            return error('Buffer 접수 여부를 확인할 수 없습니다. 중복 발행 방지를 위해 Buffer에서 먼저 확인하세요.',502)
        with db(DB) as c: c.execute('UPDATE social_publications SET status=?,remote_id=? WHERE post_id=? AND channel=?',('accepted',result['id'],key,channel))
        return jsonify(result)
    except (ValueError,TypeError,KeyError) as e: return error(str(e))

# Operations dashboard: no request bodies, query strings, student identifiers or secrets.
@app.after_request
def record_system_incident(response):
    # Health probes must never open a writable connection, especially if the DB is missing or locked.
    if request.endpoint=='staging_health' or response.status_code<500 or review_request() or STAGING: return response
    try:
        stamp=time.time()
        endpoint=(request.endpoint or 'unknown')[:100]
        if not Path(DB).is_file(): raise OSError('Database unavailable')
        with db(DB,timeout=.25) as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO system_incidents(bucket,endpoint,status,count,last_seen) VALUES(?,?,?,1,?) ON CONFLICT(bucket,endpoint,status) DO UPDATE SET count=count+1,last_seen=excluded.last_seen',(int(stamp//3600),endpoint,response.status_code,stamp))
            c.execute('DELETE FROM system_incidents WHERE last_seen<?',(stamp-30*86400,))
            c.execute('INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)',('system-error:'+str(int(stamp//3600))+':'+endpoint+':'+str(response.status_code),'system_error','__system__','HTTP '+str(response.status_code)+' · '+endpoint,stamp))
            c.execute("DELETE FROM teacher_notice_events WHERE kind='system_error' AND created<?",(stamp-30*86400,))
            c.commit()
    except (sqlite3.Error,OSError):
        app.logger.warning('Unable to persist system incident')
    return response

def collect_health_checks(c, current, latest, bank_sync, disk_warning):
    return health_diagnostics(c,current,latest_backup=latest,backup_configured=backup_enabled(),
        bank_sync=bank_sync,bank_auto_enabled=bank_auto_enabled(),calendar_enabled=google_calendar_enabled(),
        configured={'email':MAIL_READY,'paysync':cash_receipts_enabled(),
                    'openai':bool(os.environ.get('OPENAI_API_KEY','').strip()),
                    'azure':bool(SPEECH_READY and tts_public_allowed()),
                    'toss':bool(CLIENT.startswith('live_') and SECRET.startswith('live_'))},
        tts_ceiling=TTS_MONTHLY_TOTAL,openai_warning_budget=os.environ.get('OPENAI_BUDGET_WARNING_USD','25'),
        disk_warning=disk_warning)

def refresh_operational_alerts(current):
    # Reuse authenticated scheduled jobs, never block payment or booking writes.
    if not PUBLIC or STAGING or REVIEW_MODE: return
    try:
        files=[p for p in backup_files(backup_directory()) if p.name.startswith('blissful-daily-')]
        latest=max((p.stat().st_mtime for p in files),default=None)
        usage=shutil.disk_usage(Path(DB).resolve().parent)
        percent=100*usage.used/usage.total if usage.total else 0
        warning='critical' if percent>=95 else 'high' if percent>=85 else 'watch' if percent>=70 else 'normal'
        with db(DB,timeout=1) as c:
            bank=c.execute('SELECT checked,mode FROM bankapi_sync_state WHERE id=1').fetchone()
            checks=collect_health_checks(c,current,latest,dict(bank) if bank else None,warning)
            record_health_alerts(c,checks,current)
    except (sqlite3.Error,OSError,ValueError):
        app.logger.warning('Operational alert refresh unavailable')

@app.get('/api/admin/system-status')
def admin_system_status():
    if not auth(): return error('Teacher login required.',403)
    try:
        with db(DB) as c:
            incidents=[dict(r) for r in c.execute('SELECT endpoint,status,count,last_seen FROM system_incidents WHERE last_seen>=? ORDER BY last_seen DESC LIMIT 100',(time.time()-7*86400,))]
            integrity=operational_integrity(c,now())
            incident_count=c.execute('SELECT COALESCE(SUM(count),0) FROM system_incidents WHERE last_seen>=?',(time.time()-7*86400,)).fetchone()[0]
            bank_sync=c.execute('SELECT checked,mode,received,candidates,issued FROM bankapi_sync_state WHERE id=1').fetchone()
            unresolved=c.execute("SELECT COUNT(*) FROM pass_orders WHERE status IN ('processing','review')").fetchone()[0]
            failed=c.execute("SELECT COUNT(*) FROM notification_log WHERE state='failed_or_uncertain' AND claimed>=?",(time.time()-86400,)).fetchone()[0] if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notification_log'").fetchone() else None
        files=[p for p in backup_files(backup_directory()) if p.name.startswith('blissful-daily-')]
        latest=max((p.stat().st_mtime for p in files),default=None)
        usage=shutil.disk_usage(Path(DB).resolve().parent)
        used_percent=round(100*usage.used/usage.total,1) if usage.total else None
        warning='critical' if used_percent is not None and used_percent>=95 else 'high' if used_percent is not None and used_percent>=85 else 'watch' if used_percent is not None and used_percent>=70 else 'normal'
        db_bytes=Path(DB).stat().st_size
        backup_bytes=sum(p.stat().st_size for p in backup_files(backup_directory()))
        with db(DB) as c:
            checks=collect_health_checks(c,now(),latest,dict(bank_sync) if bank_sync else None,warning)
        response=jsonify(checks=checks,checked_at=time.time(),bankapi_sync=dict(bank_sync) if bank_sync else None,bankapi_auto_enabled=bank_auto_enabled(),disk={'total_bytes':usage.total,'used_bytes':usage.used,'free_bytes':usage.free,'used_percent':used_percent,'warning':warning,'database_bytes':db_bytes,'backup_bytes':backup_bytes},incidents=incidents,incident_count=incident_count,integrity=integrity,unresolved_payments=unresolved,failed_notifications=failed,latest_backup=latest,backup_configured=backup_enabled(),backup_stale=not latest or time.time()-latest>36*3600)
        response.headers['Cache-Control']='private, no-store'
        return response
    except (sqlite3.Error,OSError,ValueError):
        return error('System status unavailable.',503)

@app.post('/api/admin/database/restore-check')
def admin_database_restore_check():
    # Restore into an isolated temporary database. Never overwrite the live database.
    if not auth() or not ADMIN: return error('Teacher login required.',403)
    if throttled('restore-check'): return error('Try again later.',429)
    try:
        x=body(); password=x.get('password'); name=x.get('name')
        if not isinstance(password,str) or len(password)>256 or not hmac.compare_digest(password.encode(),ADMIN.encode()): return error('Check admin password.',401)
        if not isinstance(name,str) or not BACKUP_NAME.fullmatch(name): return error('Select a saved backup.',400)
        source=backup_directory()/name
        if not source.is_file() or source.is_symlink(): return error('Backup not found.',404)
        try:
            counts,elapsed=isolated_restore_drill(source)
        except (sqlite3.Error,OSError,ValueError):
            record_restore_evidence(name,'failed')
            raise
        record_restore_evidence(name,'passed')
        return jsonify(ok=True,name=name,counts=counts,elapsed_seconds=elapsed)
    except (sqlite3.Error,OSError,ValueError,TypeError):
        app.logger.warning('Isolated restore verification failed')
        return error('Restore verification failed.',503)


if os.environ.get('RENDER')=='true' and google_calendar_enabled():
    threading.Thread(target=calendar_retry_worker,name='calendar-retry',daemon=True).start()

from studio_diary import register_diary, mistake_candidates

def save_mistakes(c,owner,day,candidates,keys=None):
    existing={r['key']:r for r in studio_read(c,'mistake',owner)}
    chosen=([r for r in candidates if r['priority']][:2] if not keys else [r for r in candidates if r['key'] in keys])
    saved=0
    for r in chosen:
        if r['key'] in existing: continue
        if len(existing)>=300: break
        payload=dict(r,source_day=day,review_stage=0,next_review=(now().date()+timedelta(days=1)).isoformat(),mastered=False)
        ident=studio_save(c,'mistake',owner,payload)
        existing[r['key']]=dict(payload,id=ident);saved+=1
    return saved

def save_important_mistakes(c,owner,day,original,corrected,feedback):
    save_mistakes(c,owner,day,mistake_candidates(original,corrected,feedback))

MISTAKE_REVIEW_INTERVALS=(1,3,7,14,30)
def mistake_review_day(item):
    return item.get('next_review') or item.get('source_day','')

@app.get('/api/learning/overview')
def learning_overview():
    owner=reader_student_id()
    if not owner: return error('Member sign-in required.',403)
    current=now(); day=current.date().isoformat(); month=day[:7]
    with db() as c:
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        topics=c.execute('SELECT topic FROM diary_topics WHERE day=?',(day,)).fetchone() if 'diary_topics' in tables else None
        journals=[r['day'] for r in c.execute("SELECT day FROM private_diary WHERE owner=? AND day LIKE ? AND TRIM(original)<>''",(owner,month+'-%'))] if 'private_diary' in tables else []
        lessons=list(c.execute("SELECT date,duration FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND date LIKE ? AND (date<? OR (date=? AND end<=?))",(owner,month+'-%',day,day,current.strftime('%H:%M'))))
        activities=list(c.execute("SELECT day,activity,COUNT(*) n FROM learning_garden WHERE owner=? AND day LIKE ? GROUP BY day,activity",(owner,month+'-%')))
        notes=[note_display_metadata(c,r) for r in studio_read(c,'note',owner)]
        recent_note=max(notes,key=lambda r:r.get('lesson_date',''),default=None)
        homework=max((r for r in notes if r.get('hw_today')),key=lambda r:r.get('lesson_date',''),default=None)
        materials=studio_read(c,'lesson_material',owner)
        recent_material=max(materials,key=lambda r:r.get('updated',r['created']),default=None)
        mistakes=studio_read(c,'mistake',owner)
        vocab=c.execute("SELECT COUNT(*) FROM studio_items WHERE owner=? AND kind='vocab'",(owner,)).fetchone()[0]
        docs=[r for r in reader_library_list(c,owner) if not r['expires'] or r['expires']>current.timestamp()]
        latest=max(docs,key=lambda r:r['accessed'],default=None)
        days=set(journals)|{r['date'] for r in lessons}|{r['day'] for r in activities}
        response=jsonify(day=day,month=month,topic=topics['topic'] if topics else None,journal_done=day in journals,
            homework={'text':homework['hw_today'],'date':homework.get('lesson_date','')} if homework else None,
            latest_document={'name':latest['name'],'page':latest['position_page']+1} if latest else None,
            recent_note={'booking':recent_note.get('booking'),'title':recent_note.get('title','Lesson Note'),'date':recent_note.get('lesson_date','')} if recent_note else None,
            recent_material={'id':recent_material['id'],'title':recent_material.get('title','Lesson Material')} if recent_material else None,
            expiring_count=len(reader_library_expiring(c,owner,current.timestamp())),
            vocabulary=vocab,mistakes_due=sum(mistake_review_day(r)<=day for r in mistakes if not r.get('mastered')),
            progress=dict(lessons=len(lessons),minutes=sum(r['duration'] or 0 for r in lessons),journals=len(journals),days=len(days),read=sum(r['n'] for r in activities if r['activity']=='read'),listen=sum(r['n'] for r in activities if r['activity']=='listen'),shadow=sum(r['n'] for r in activities if r['activity']=='shadow')))
        response.headers['Cache-Control']='private, no-store';return response

@app.route('/api/learning/mistakes',methods=['GET','POST'])
def learning_mistakes():
    owner=reader_student_id()
    if not owner: return error('Member sign-in required.',403)
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            if request.method=='GET':
                day=request.args.get('day','')
                items=studio_read(c,'mistake',owner)
                if not day: response=jsonify(items=[dict(r,next_review=mistake_review_day(r)) for r in items],limit=300,today=now().date().isoformat())
                else:
                    row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,day)).fetchone()
                    candidates=mistake_candidates(row['original'],row['corrected'],row['feedback']) if row else []
                    saved={r['key'] for r in items}
                    response=jsonify(candidates=[dict(r,saved=r['key'] in saved) for r in candidates])
            else:
                x=body();action=x.get('action')
                if action=='save':
                    day=studio_text(x,'day',10); keys=x.get('keys',[])
                    if not isinstance(keys,list) or len(keys)>8 or any(not isinstance(k,str) or len(k)!=64 for k in keys): raise ValueError('Invalid selection.')
                    row=c.execute('SELECT original,corrected,feedback FROM private_diary WHERE owner=? AND day=?',(owner,day)).fetchone()
                    if not row: return error('Correction not found.',404)
                    candidates=mistake_candidates(row['original'],row['corrected'],row['feedback'])
                    if any(k not in {r['key'] for r in candidates} for k in keys): return error('Correction changed. Reopen it.',409)
                    count=save_mistakes(c,owner,day,candidates,keys); response=jsonify(saved=count)
                elif action=='review':
                    ident=studio_text(x,'id',100); remembered=x.get('remembered')
                    if type(remembered) is not bool: raise ValueError('Invalid review.')
                    row=c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner)).fetchone()
                    if not row: return error('Review item not found.',404)
                    item=json.loads(row['payload']); today=now().date(); stage=max(0,min(len(MISTAKE_REVIEW_INTERVALS),int(item.get('review_stage',0))))
                    if item.get('mastered') or mistake_review_day(item)>today.isoformat(): return error('아직 복습 날짜가 되지 않았어요.',409)
                    stage=min(stage+1,len(MISTAKE_REVIEW_INTERVALS)) if remembered else 0
                    item.update(review_stage=stage,mastered=stage==len(MISTAKE_REVIEW_INTERVALS),last_review=today.isoformat(),next_review=(today+timedelta(days=MISTAKE_REVIEW_INTERVALS[min(stage,len(MISTAKE_REVIEW_INTERVALS)-1)] if remembered else 1)).isoformat())
                    studio_save(c,'mistake',owner,item,ident);response=jsonify(ok=True)
                elif action=='delete':
                    ident=studio_text(x,'id',100)
                    c.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='mistake'",(ident,owner));response=jsonify(ok=True)
                else: raise ValueError('Invalid action.')
            c.commit()
            response.headers['Cache-Control']='private, no-store'
            return response
    except (ValueError,TypeError): return error('복습 항목을 확인해 주세요.',400)

register_diary(app, db, reader_student_id, now, teacher_allowed=auth,
               teacher_display_name=lambda c: teacher_identity(c)['username'],
               save_important_mistakes=save_important_mistakes)

if __name__=='__main__': app.run(host='127.0.0.1',port=int(os.environ.get('PORT','5000')),debug=False)
