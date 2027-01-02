"""Member, booking base tables and legacy preference migrations."""
import time

from studio_app_devices import device_schema
from studio_documents import reader_library_init, reader_library_prune
from studio_nicknames import nickname_column
from studio_notification_state import NOTIFICATION_KINDS
from studio_speech_config import DEFAULT_READING_VOICE


def core_tables(c):
    """Create the base booking, account, learning and member tables."""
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
    c.execute('CREATE INDEX IF NOT EXISTS bookings_student_schedule ON bookings(student_id,date,start)')
    c.execute("CREATE INDEX IF NOT EXISTS bookings_pending_expiry ON bookings(expires) WHERE status='pending'")
    c.execute('CREATE TABLE IF NOT EXISTS student_calendar_subscriptions(owner TEXT PRIMARY KEY, nonce TEXT UNIQUE NOT NULL, last_fetched REAL)')
    if 'last_fetched' not in {r['name'] for r in c.execute('PRAGMA table_info(student_calendar_subscriptions)')}:
        c.execute('ALTER TABLE student_calendar_subscriptions ADD COLUMN last_fetched REAL')
    c.execute('CREATE TABLE IF NOT EXISTS lesson_note_drafts(id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, booking TEXT NOT NULL, payload TEXT NOT NULL, updated REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS lesson_note_draft_owner ON lesson_note_drafts(owner,booking,id DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS withdrawn_students(id TEXT PRIMARY KEY, name TEXT NOT NULL, withdrawn_at REAL NOT NULL, reason TEXT NOT NULL, detail TEXT NOT NULL)')
    # A nullable consent time distinguishes new, explicitly named records from legacy anonymous feedback.
    if 'name_consent_at' not in {r['name'] for r in c.execute('PRAGMA table_info(withdrawn_students)')}:
        c.execute('ALTER TABLE withdrawn_students ADD COLUMN name_consent_at REAL')
    c.execute('CREATE INDEX IF NOT EXISTS withdrawn_students_date ON withdrawn_students(withdrawn_at DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS learning_garden(owner TEXT NOT NULL, day TEXT NOT NULL, activity TEXT NOT NULL, item_hash TEXT NOT NULL, PRIMARY KEY(owner,day,activity,item_hash))')
    if 'created' not in {r['name'] for r in c.execute('PRAGMA table_info(learning_garden)')}: c.execute('ALTER TABLE learning_garden ADD COLUMN created REAL')
    c.execute('CREATE TABLE IF NOT EXISTS learning_garden_cycles(owner TEXT PRIMARY KEY, completed INTEGER NOT NULL DEFAULT 0)')

def booking_locations(c):
    """Migrate booking location and meeting metadata."""
    booking_cols={r['name'] for r in c.execute('PRAGMA table_info(bookings)')}
    if 'lesson_mode' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN lesson_mode TEXT NOT NULL DEFAULT 'in_person'")
    if 'lesson_location' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN lesson_location TEXT NOT NULL DEFAULT 'yeongdeungpo'")
    if 'meeting_url' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN meeting_url TEXT NOT NULL DEFAULT ''")
    if 'attendance' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN attendance TEXT NOT NULL DEFAULT ''")
    if 'meeting_updated' not in booking_cols: c.execute("ALTER TABLE bookings ADD COLUMN meeting_updated REAL NOT NULL DEFAULT 0")

def member_profile(c):
    """Add profile fields and preserve the explicit speech voice migration."""
    cols={r['name'] for r in c.execute('PRAGMA table_info(students)')}
    for name,typ in [('verified','INTEGER NOT NULL DEFAULT 0'),('session_version','INTEGER NOT NULL DEFAULT 0'),('policy_version','TEXT'),('consented_at','REAL'),('avatar','TEXT'),('phone_verified','INTEGER NOT NULL DEFAULT 0'),('username','TEXT'),('booking_reminder','INTEGER NOT NULL DEFAULT 0'),('renewal_reminder','INTEGER NOT NULL DEFAULT 0'),('email_notifications','INTEGER NOT NULL DEFAULT 1'),('push_notifications','INTEGER NOT NULL DEFAULT 0'),('admin_change_reminder','INTEGER NOT NULL DEFAULT 0')]:
        if name not in cols: c.execute(f'ALTER TABLE students ADD COLUMN {name} {typ}')
    if 'speech_voice' not in cols: c.execute(f"ALTER TABLE students ADD COLUMN speech_voice TEXT NOT NULL DEFAULT '{DEFAULT_READING_VOICE}'")
    # Keep the legacy migration marker, but do not reset existing saved voices.
    if 'speech_voice_default_v2' not in cols:
        c.execute("ALTER TABLE students ADD COLUMN speech_voice_default_v2 INTEGER NOT NULL DEFAULT 1")
    c.execute("UPDATE students SET speech_voice=? WHERE speech_voice IN ('device','ana') OR speech_voice IS NULL OR speech_voice=''", (DEFAULT_READING_VOICE,))
    # Old installations have a Google column default. Registration/invitations
    # insert without a voice choice; only normalize these new rows, never updates.
    c.execute("DROP TRIGGER IF EXISTS students_google_voice_default")
    c.execute(f"""CREATE TRIGGER IF NOT EXISTS students_emma_voice_default AFTER INSERT ON students
        WHEN NEW.speech_voice='device:google' BEGIN UPDATE students SET speech_voice='{DEFAULT_READING_VOICE}' WHERE id=NEW.id; END""")
    if 'dictionary_mode' not in cols: c.execute("ALTER TABLE students ADD COLUMN dictionary_mode TEXT NOT NULL DEFAULT 'ko'")
    if 'birth_date' not in cols: c.execute('ALTER TABLE students ADD COLUMN birth_date TEXT')
    for key in ('guest_contact_email','guest_focus','english_last_name','english_first_name','english_middle_initial'):
        if key not in cols: c.execute('ALTER TABLE students ADD COLUMN '+key+' TEXT')
    nickname_column(c)

def member_notifications(c):
    """Migrate event and channel flags as one transaction."""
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

def member_tokens(c):
    """Maintain identity indexes, sign-in and signup tokens."""
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS students_username_unique ON students(username COLLATE NOCASE) WHERE username IS NOT NULL')
    c.execute('CREATE TABLE IF NOT EXISTS account_tokens(digest TEXT PRIMARY KEY, student_id TEXT NOT NULL, email TEXT NOT NULL, purpose TEXT NOT NULL, expires REAL NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS student_remember_sessions(digest TEXT PRIMARY KEY, student_id TEXT NOT NULL, version INTEGER NOT NULL, expires REAL NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS admin_sessions(digest TEXT PRIMARY KEY, expires REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS remember_session_owner ON student_remember_sessions(student_id)')
    c.execute('CREATE INDEX IF NOT EXISTS token_owner ON account_tokens(student_id,purpose)')
    c.execute('CREATE TABLE IF NOT EXISTS referral_codes(student_id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE)')
    c.execute('CREATE TABLE IF NOT EXISTS signup_tokens(digest TEXT PRIMARY KEY, email TEXT NOT NULL, expires REAL NOT NULL, issued REAL NOT NULL, verified INTEGER NOT NULL DEFAULT 0)')
    # Each issuer subject has one owner. A member can connect one identity
    # per issuer, while a new issuer can link to the same student ID.
    # SQLite foreign keys are not enabled here, so withdrawal deletes the
    # mapping explicitly alongside remembered sessions.
    c.execute("""CREATE TABLE IF NOT EXISTS student_social_accounts(
        provider TEXT NOT NULL, subject TEXT NOT NULL, student_id TEXT NOT NULL,
        PRIMARY KEY(provider,subject), UNIQUE(student_id,provider))""")
    c.execute("""CREATE TABLE IF NOT EXISTS student_social_flows(
        digest TEXT PRIMARY KEY, provider TEXT NOT NULL, expires REAL NOT NULL,
        target TEXT NOT NULL, remember INTEGER NOT NULL DEFAULT 0,
        subject TEXT, email TEXT, verified INTEGER NOT NULL DEFAULT 0,
        code_hash TEXT, sent REAL, attempts INTEGER NOT NULL DEFAULT 0)""")
    c.execute('CREATE INDEX IF NOT EXISTS social_expiry ON student_social_flows(expires)')
    device_schema(c)
    signup_cols={r['name'] for r in c.execute('PRAGMA table_info(signup_tokens)')}
    if 'code_digest' not in signup_cols: c.execute('ALTER TABLE signup_tokens ADD COLUMN code_digest TEXT')
    if 'code_attempts' not in signup_cols: c.execute('ALTER TABLE signup_tokens ADD COLUMN code_attempts INTEGER NOT NULL DEFAULT 0')
    c.execute('CREATE INDEX IF NOT EXISTS signup_email ON signup_tokens(email,verified,issued)')
