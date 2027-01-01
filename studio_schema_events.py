"""Operations, community, booking audit and notification tables."""
from studio_attachment_files import init_attachment_files
from studio_native_push import native_push_init
from studio_notification_state import TEACHER_NOTICE_LABELS, init_dismissals
from studio_speech_config import DEFAULT_READING_VOICE


def operations_and_trial(c):
    """Maintain restore evidence, incidents and trial verification tables."""
    c.execute("CREATE TABLE IF NOT EXISTS backup_restore_evidence(name TEXT PRIMARY KEY,state TEXT NOT NULL CHECK(state IN ('passed','failed')),checked_at REAL NOT NULL)")
    c.execute('CREATE TABLE IF NOT EXISTS system_incidents(bucket INTEGER NOT NULL,endpoint TEXT NOT NULL,status INTEGER NOT NULL,count INTEGER NOT NULL DEFAULT 1,last_seen REAL NOT NULL,PRIMARY KEY(bucket,endpoint,status))')
    c.execute('CREATE TABLE IF NOT EXISTS trial_guest_phones(phone TEXT PRIMARY KEY, student_id TEXT UNIQUE NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS trial_sms_attempts(phone TEXT NOT NULL, issued REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS trial_sms_time ON trial_sms_attempts(phone,issued)')
    c.execute('CREATE TABLE IF NOT EXISTS trial_sms_challenges(id TEXT PRIMARY KEY, phone TEXT NOT NULL, digest TEXT NOT NULL, expires REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0, ready INTEGER NOT NULL DEFAULT 0)')

def community(c):
    """Maintain board visibility, comments, and like cleanup triggers."""
    init_attachment_files(c)
    c.execute("CREATE TABLE IF NOT EXISTS board_posts(id TEXT PRIMARY KEY,title TEXT NOT NULL,content TEXT NOT NULL,category TEXT NOT NULL,pinned INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL)")

    c.execute('CREATE TABLE IF NOT EXISTS studio_post_videos(post_id TEXT PRIMARY KEY, media BLOB NOT NULL)')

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

def booking_events(c):
    """Create the booking audit table and lookup indexes."""
    c.execute("CREATE TABLE IF NOT EXISTS booking_events(id INTEGER PRIMARY KEY AUTOINCREMENT,booking_id TEXT NOT NULL,student_id TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,created REAL NOT NULL,old_date TEXT,old_start TEXT,old_end TEXT,new_date TEXT,new_start TEXT,new_end TEXT,duration INTEGER)")
    # NULL distinguishes historical events without evidence from a zero refund.
    if 'pass_returned' not in {r['name'] for r in c.execute('PRAGMA table_info(booking_events)')}:
        c.execute('ALTER TABLE booking_events ADD COLUMN pass_returned REAL')
    c.execute('CREATE INDEX IF NOT EXISTS booking_events_booking ON booking_events(booking_id,id)')
    c.execute('CREATE INDEX IF NOT EXISTS booking_events_owner ON booking_events(student_id,created DESC)')

def teacher_notifications(c):
    """Migrate teacher preferences and push devices."""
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
    cols={r['name'] for r in c.execute('PRAGMA table_info(teacher_identity)')}
    if 'speech_voice' not in cols:
        c.execute(f"ALTER TABLE teacher_identity ADD COLUMN speech_voice TEXT NOT NULL DEFAULT '{DEFAULT_READING_VOICE}'")
    c.execute("INSERT OR IGNORE INTO teacher_identity(id,username,speech_voice) VALUES(1,'Blissful',?)",(DEFAULT_READING_VOICE,))
    # The studio owner requested Emma in place of the previous Google default.
    # Apply once; any later Google or other voice selection persists.
    if 'dictionary_mode' not in cols:
        c.execute("ALTER TABLE teacher_identity ADD COLUMN dictionary_mode TEXT NOT NULL DEFAULT 'ko'")
    if 'speech_voice_default_v3' not in cols:
        c.execute("ALTER TABLE teacher_identity ADD COLUMN speech_voice_default_v3 INTEGER NOT NULL DEFAULT 1")
        c.execute("UPDATE teacher_identity SET speech_voice=? WHERE id=1 AND speech_voice='device:google'",(DEFAULT_READING_VOICE,))
    # Migrate the legacy default without overwriting a subsequently customized username.
    c.execute("UPDATE teacher_identity SET username='Blissful' WHERE id=1 AND username='teacher' AND NOT EXISTS (SELECT 1 FROM students WHERE username='Blissful' COLLATE NOCASE)")
    c.execute('CREATE INDEX IF NOT EXISTS push_owner ON push_subscriptions(student_id)')
    native_push_init(c)

def booking_audit(c):
    """Backfill known booking state and create the original audit triggers."""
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

def content_notifications(c):
    """Maintain read and reminder state and the board scrap ledger."""
    c.execute("CREATE TABLE IF NOT EXISTS content_notification_events(event_key TEXT PRIMARY KEY,kind TEXT NOT NULL,student_id TEXT NOT NULL,object_id TEXT NOT NULL,created REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS content_notification_owner ON content_notification_events(student_id,created)")
    c.execute("CREATE INDEX IF NOT EXISTS content_notification_recent ON content_notification_events(created)")
    c.execute("CREATE TABLE IF NOT EXISTS site_notification_reads(owner TEXT NOT NULL,event_key TEXT NOT NULL,PRIMARY KEY(owner,event_key))")
    init_dismissals(c)
    c.execute("CREATE TABLE IF NOT EXISTS site_reminders(event_key TEXT PRIMARY KEY,owner TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL,created REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS site_reminder_owner ON site_reminders(owner,created DESC)")
    c.execute("CREATE TABLE IF NOT EXISTS board_scrap_events(student_id TEXT NOT NULL,post_id TEXT NOT NULL,PRIMARY KEY(student_id,post_id))")
