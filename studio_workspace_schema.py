"""Install workspace tables and teacher event triggers on the explicitly selected database."""
import studio_request_context as context
import studio_toofish_stats as toofish_stats
from studio_learning_insights import init_learning_insights
from studio_daily_question import schema as daily_question_schema
from studio_shared_notes import schema as shared_notes_schema
from studio_stories import schema as stories_schema
from studio_study_time import init_study_time
from studio_ten_minutes import init_ten_minutes
from studio_learning_encouragement import encouragement_schema
from studio_vocab_practice import init_vocab_practice


# Extended studio workspace. All writes are checked against the authenticated account.
def init_workspace(database):
  with context.db(database) as c:
    c.execute('CREATE TABLE IF NOT EXISTS studio_items(id TEXT PRIMARY KEY, kind TEXT NOT NULL, owner TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS studio_items_owner ON studio_items(kind,owner)')
    c.execute('CREATE INDEX IF NOT EXISTS studio_items_owner_created ON studio_items(owner,created DESC)')
    c.execute("CREATE INDEX IF NOT EXISTS studio_directory_levels ON studio_items(owner,created DESC) WHERE kind='teacher_level_history'")
    toofish_stats.init(c)
    shared_notes_schema(c)
    daily_question_schema(c)
    stories_schema(c)
    # Attachments live inside payload. These covering indexes answer the navigation
    # badge and the notice poll without reading or parsing any attachment. A damaged
    # row must not stop the server from starting; queries repeat these expressions.
    c.execute("""CREATE INDEX IF NOT EXISTS studio_items_note_booking
        ON studio_items(kind,owner,CASE WHEN json_valid(payload) THEN json_extract(payload,'$.booking') END) WHERE kind='note'""")
    c.execute("""CREATE INDEX IF NOT EXISTS studio_items_material_title
        ON studio_items(kind,owner,created DESC,id,CASE WHEN json_valid(payload) THEN json_extract(payload,'$.title') END) WHERE kind='lesson_material'""")
    init_learning_insights(c)
    encouragement_schema(c)
    init_vocab_practice(c)
    init_study_time(c)
    init_ten_minutes(c)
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
    c.execute('CREATE INDEX IF NOT EXISTS pass_adjustment_history ON pass_adjustments(student_id,created DESC)')


def install_teacher_notice_triggers(database):
    with context.db(database) as c:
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
