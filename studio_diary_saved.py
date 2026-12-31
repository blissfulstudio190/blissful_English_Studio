"""What readers of a shared journal see while its writer edits it.

An autosave changes the writer's own copy. The version last saved with 게시하기 is kept here from
the first such autosave until the next 게시하기, and every reader gets it (owner request,
December 31, 2026). No row means that the writer's copy is the saved version.
"""


def ensure_saved_version_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS diary_saved_versions (
        owner TEXT NOT NULL, day TEXT NOT NULL, text TEXT NOT NULL, title TEXT NOT NULL,
        free_topic INTEGER NOT NULL, before_image TEXT, after_image TEXT,
        track TEXT, clip_start INTEGER, clip_length INTEGER, PRIMARY KEY(owner,day))""")
    for name, table in (('unshared', 'diary_sharing'), ('entry_deleted', 'private_diary')):
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS diary_saved_version_{name}
            AFTER DELETE ON {table} BEGIN
            DELETE FROM diary_saved_versions WHERE owner=OLD.owner AND day=OLD.day;
            END""")
    # The saved photo is kept beside the writer's own under its own scope.
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_saved_version_image
        AFTER DELETE ON diary_saved_versions BEGIN
        DELETE FROM diary_images WHERE scope='shared' AND owner=OLD.owner AND day=OLD.day;
        END""")


def keep_saved_version(c, owner, day, text):
    """Call before an autosave changes an entry. `text` is the SQL for its published text."""
    kept = c.execute(f"""INSERT OR IGNORE INTO diary_saved_versions
        SELECT d.owner,d.day,{text},COALESCE(t.title,''),COALESCE(style.free_topic,0),r.before_image,r.after_image,
            CASE WHEN style.share_music=1 THEN style.track END,CASE WHEN style.share_music=1 THEN style.clip_start END,
            CASE WHEN style.share_music=1 THEN style.clip_length END
        FROM private_diary d JOIN diary_sharing s ON s.owner=d.owner AND s.day=d.day
        LEFT JOIN diary_titles t ON t.owner=d.owner AND t.day=d.day
        LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
        LEFT JOIN diary_rich_text r ON r.owner=d.owner AND r.day=d.day
        WHERE d.owner=? AND d.day=?""", (owner, day)).rowcount
    if kept == 1:
        c.execute("""INSERT OR REPLACE INTO diary_images(scope,owner,day,image,position)
            SELECT 'shared',owner,day,image,position FROM diary_images WHERE scope='student' AND owner=? AND day=?""", (owner, day))


def release_saved_version(c, owner, day):
    """The writer saved: their copy is what readers see again."""
    c.execute('DELETE FROM diary_saved_versions WHERE owner=? AND day=?', (owner, day))


def shared_image_scope(c, owner, day):
    return 'shared' if c.execute('SELECT 1 FROM diary_saved_versions WHERE owner=? AND day=?', (owner, day)).fetchone() else 'student'
