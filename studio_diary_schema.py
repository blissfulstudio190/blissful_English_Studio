"""Initialize journal persistence and owner-scoped cleanup triggers."""

from studio_diary_rich import ensure_rich_publication_schema
from studio_diary_saved import ensure_saved_version_schema
from studio_diary_photos import ensure_photo_schema


def ensure_diary_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS private_diary (
        owner TEXT NOT NULL, day TEXT NOT NULL, original TEXT NOT NULL,
        corrected TEXT NOT NULL DEFAULT '', feedback TEXT NOT NULL DEFAULT '',
        updated TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_designs (
        owner TEXT NOT NULL, day TEXT NOT NULL, layout TEXT, font TEXT,
        ratio TEXT, photo TEXT, track TEXT, clip_start INTEGER, clip_length INTEGER,
        share_music INTEGER NOT NULL DEFAULT 0, mood TEXT, alignment TEXT, zoom INTEGER, crop_x INTEGER, crop_y INTEGER,
        free_topic INTEGER NOT NULL DEFAULT 0, published_card TEXT,
        PRIMARY KEY(owner,day))""")
    columns = {column[1] for column in c.execute('PRAGMA table_info(diary_designs)')}
    for column, kind in [('track','TEXT'), ('clip_start','INTEGER'), ('clip_length','INTEGER'),
                         ('share_music','INTEGER NOT NULL DEFAULT 0'), ('mood','TEXT'), ('alignment','TEXT'), ('zoom','INTEGER'),
                         ('crop_x','INTEGER'), ('crop_y','INTEGER'), ('published_card','TEXT')]:
        if column not in columns:
            c.execute(f'ALTER TABLE diary_designs ADD COLUMN {column} {kind}')
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_design_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_designs WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_rich_text (
        owner TEXT NOT NULL, day TEXT NOT NULL, before_image TEXT NOT NULL,
        after_image TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_rich_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_rich_text WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_titles (
        owner TEXT NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL,
        PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_titles_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_titles WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_correction_requests (
        owner TEXT NOT NULL, day TEXT NOT NULL, token TEXT NOT NULL, started REAL NOT NULL,
        PRIMARY KEY(owner, day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_correction_request_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_correction_requests WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_ai_usage (
        owner TEXT NOT NULL, day TEXT NOT NULL, uses INTEGER NOT NULL,
        PRIMARY KEY(owner,day))""")
    # Keep a bounded per-entry history of successful corrections, private to the owner.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_correction_cache (
        owner TEXT NOT NULL, day TEXT NOT NULL, text_hash TEXT NOT NULL,
        corrected TEXT NOT NULL, feedback TEXT NOT NULL, saved_at TEXT NOT NULL,
        PRIMARY KEY(owner,day,text_hash))""")
    c.execute("CREATE INDEX IF NOT EXISTS diary_correction_cache_lookup ON diary_correction_cache(owner,text_hash)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_correction_cache_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_correction_cache WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_correction_cache_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_correction_cache WHERE owner=OLD.id;
        END""")
    # The correction a writer is still working through, private to the owner.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_comparisons (
        owner TEXT NOT NULL, day TEXT NOT NULL, original TEXT NOT NULL,
        corrected TEXT NOT NULL, feedback TEXT NOT NULL, kept TEXT NOT NULL,
        PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comparison_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_comparisons WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comparison_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_comparisons WHERE owner=OLD.id;
        END""")
    # Keep failed provider calls in the shared cost ceiling without charging a student's success quota.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_ai_failed_calls (
        day TEXT PRIMARY KEY, uses INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_topics (
        day TEXT PRIMARY KEY, topic TEXT NOT NULL, hint TEXT NOT NULL DEFAULT '',
        example TEXT NOT NULL, updated TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_topic_drafts (
        day TEXT PRIMARY KEY, topic TEXT NOT NULL, hint TEXT NOT NULL,
        example TEXT NOT NULL, updated TEXT NOT NULL)""")
    # Keep the original topic records compatible with five-column writers.
    # Replacing a prompt always drops its previous member-only details, even
    # for a plain topic saved by an older server during a rolling update.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_topic_reflections (
        scope TEXT NOT NULL CHECK(scope IN ('topic','draft')), day TEXT NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY(scope,day))""")
    for scope, table in (('topic', 'diary_topics'), ('draft', 'diary_topic_drafts')):
        for event in ('UPDATE', 'DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS diary_reflection_{scope}_{event}
                AFTER {event} ON {table} BEGIN
                DELETE FROM diary_topic_reflections WHERE scope='{scope}' AND day=OLD.day;
                END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_topic_ai_usage (
        day TEXT PRIMARY KEY, uses INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_sharing (
        owner TEXT NOT NULL, day TEXT NOT NULL,
        visibility TEXT NOT NULL CHECK(visibility IN ('member_only','public')),
        shared_at TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    # The old member_only rows were treated as private. Only new, explicit
    # publications get this marker, so an upgrade cannot revive an old post.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_member_publications (
        owner TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_member_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_member_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    # Autosaves and explicit Save used the same row in older versions. Only
    # actual published entries have unambiguous historical confirmation.
    if 'completed_at' not in {r[1] for r in c.execute('PRAGMA table_info(private_diary)')}:
        c.execute('ALTER TABLE private_diary ADD COLUMN completed_at TEXT')
        c.execute("""UPDATE private_diary SET completed_at=(
            SELECT s.shared_at FROM diary_sharing s WHERE s.owner=private_diary.owner
              AND s.day=private_diary.day AND (s.visibility='public' OR
                (s.visibility='member_only' AND EXISTS (SELECT 1 FROM diary_member_publications m
                 WHERE m.owner=s.owner AND m.day=s.day))))
            WHERE completed_at IS NULL""")
    # A later change to public must not broaden a commenter's audience.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_member_comments (
        comment_id TEXT PRIMARY KEY)""")
    # Explicit student-authored publication; legacy posts retain their chosen text.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_manual_publications (
        owner TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_manual_publication_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_manual_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    # Legacy public posts stay in the feed but are never silently opted into search.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_search_publications (
        owner TEXT NOT NULL, day TEXT NOT NULL, post_key TEXT NOT NULL UNIQUE,
        policy_revision TEXT NOT NULL, confirmed_at TEXT NOT NULL, PRIMARY KEY(owner,day))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_search_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_search_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_search_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_search_publications WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_unshare_music
        AFTER DELETE ON diary_sharing BEGIN
        UPDATE diary_designs SET share_music=0 WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_unshare_card
        AFTER DELETE ON diary_sharing BEGIN
        UPDATE diary_designs SET published_card=NULL WHERE owner=OLD.owner AND day=OLD.day;
        END""")
    ensure_rich_publication_schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS diary_images (
        scope TEXT NOT NULL, owner TEXT NOT NULL, day TEXT NOT NULL,
        image BLOB NOT NULL, position INTEGER NOT NULL DEFAULT -1, PRIMARY KEY(scope,owner,day))""")
    if 'position' not in {r[1] for r in c.execute('PRAGMA table_info(diary_images)')}:
        c.execute('ALTER TABLE diary_images ADD COLUMN position INTEGER NOT NULL DEFAULT -1')
    ensure_saved_version_schema(c)
    ensure_photo_schema(c)
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_image_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_images WHERE scope='student' AND owner=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_image_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_images WHERE scope='student' AND owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_recordings (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, day TEXT NOT NULL,
        reference TEXT NOT NULL, audio BLOB NOT NULL, created TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS diary_recordings_owner ON diary_recordings(owner,day,created)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_recordings_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM diary_recordings WHERE owner=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_recordings_entry_deleted
        AFTER DELETE ON private_diary BEGIN
        DELETE FROM diary_recordings WHERE owner=OLD.owner AND day=OLD.day; END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_comments (
        id TEXT PRIMARY KEY, post_owner TEXT NOT NULL, day TEXT NOT NULL,
        author TEXT NOT NULL, text TEXT NOT NULL, created TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS diary_comments_post ON diary_comments(post_owner,day,created)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_member_comment_created
        AFTER INSERT ON diary_comments WHEN EXISTS (
            SELECT 1 FROM diary_sharing WHERE owner=NEW.post_owner
            AND day=NEW.day AND visibility='member_only')
        BEGIN INSERT INTO diary_member_comments VALUES(NEW.id); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_member_comment_deleted
        AFTER DELETE ON diary_comments BEGIN
        DELETE FROM diary_member_comments WHERE comment_id=OLD.id;
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS diary_comment_likes (
        comment_id TEXT NOT NULL, owner TEXT NOT NULL, PRIMARY KEY(comment_id,owner))""")
    # A reply hangs under one first-level comment. Deleting that comment keeps its replies as comments of their own.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_comment_replies (
        comment_id TEXT PRIMARY KEY, parent_id TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS diary_comment_reply_parent ON diary_comment_replies(parent_id)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comment_replies_deleted
        AFTER DELETE ON diary_comments BEGIN
        DELETE FROM diary_comment_replies WHERE comment_id=OLD.id OR parent_id=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comment_likes_deleted
        AFTER DELETE ON diary_comments BEGIN
        DELETE FROM diary_comment_likes WHERE comment_id=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comment_likes_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_comment_likes WHERE owner=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comments_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_comments WHERE author=OLD.id OR post_owner=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_comments_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_comments WHERE post_owner=OLD.owner AND day=OLD.day;
        END""")
    # One like per member and post. Retracting a post or closing either account removes them.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_post_likes (
        post_owner TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL,
        PRIMARY KEY(post_owner,day,owner))""")
    # When a like arrived, for the writer's notice. Likes from before this table stay silent.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_like_news (
        post_owner TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL, created REAL NOT NULL,
        PRIMARY KEY(post_owner,day,owner))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_like_news_added
        AFTER INSERT ON diary_post_likes WHEN NEW.owner<>NEW.post_owner BEGIN
        INSERT OR IGNORE INTO diary_like_news VALUES(NEW.post_owner,NEW.day,NEW.owner,CAST(strftime('%s','now') AS REAL));
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_like_news_removed
        AFTER DELETE ON diary_post_likes BEGIN
        DELETE FROM diary_like_news WHERE post_owner=OLD.post_owner AND day=OLD.day AND owner=OLD.owner;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_post_likes_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_post_likes WHERE post_owner=OLD.owner AND day=OLD.day;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_post_likes_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_post_likes WHERE owner=OLD.id OR post_owner=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_sharing_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_sharing WHERE owner=OLD.id;
        END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS private_diary_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM private_diary WHERE owner=OLD.id;
        DELETE FROM diary_ai_usage WHERE owner=OLD.id;
        END""")

