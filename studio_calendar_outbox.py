"""Install the booking triggers that durably enqueue Google Calendar updates."""
import time
from datetime import datetime

import studio_request_context as context
import studio_settings as settings


def init_calendar_outbox():
    with context.db(settings.DB) as c:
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
        c.execute("INSERT OR IGNORE INTO calendar_outbox(booking_id,touched) SELECT id,? FROM bookings WHERE student_id IS NOT NULL AND status IN ('paid','demo') AND date>=?",(time.time(),datetime.now(settings.KST).date().isoformat()))
