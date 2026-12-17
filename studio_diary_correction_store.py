"""Owner-scoped correction reuse and daily provider usage projections."""
import hashlib


def apply_correction_if_unchanged(c, owner, day, original, corrected, feedback):
    """Apply the provider result only while the entry still contains the submitted text."""
    result = c.execute(
        """UPDATE private_diary SET corrected=?, feedback=?
           WHERE owner=? AND day=? AND original=?""",
        (corrected, feedback, owner, day, original),
    )
    return result.rowcount == 1


def remember_correction(c, owner, day, original, corrected, feedback, saved_at):
    if not corrected:
        return
    key = hashlib.sha256(original.encode('utf-8')).hexdigest()
    c.execute("""INSERT INTO diary_correction_cache VALUES(?,?,?,?,?,?)
        ON CONFLICT(owner,day,text_hash) DO UPDATE SET corrected=excluded.corrected,
        feedback=excluded.feedback,saved_at=excluded.saved_at""",
        (owner,day,key,corrected,feedback,saved_at))
    c.execute("""DELETE FROM diary_correction_cache WHERE owner=? AND day=? AND text_hash NOT IN
        (SELECT text_hash FROM diary_correction_cache WHERE owner=? AND day=?
        ORDER BY saved_at DESC,rowid DESC LIMIT 20)""",(owner,day,owner,day))

def find_correction(c, owner, day, original):
    # Prefer existing saved entries, including corrections created before this feature.
    row = c.execute("""SELECT corrected,feedback FROM private_diary
        WHERE owner=? AND original=? AND corrected<>'' ORDER BY updated DESC LIMIT 1""",
        (owner,original)).fetchone()
    if row:
        return row
    key = hashlib.sha256(original.encode('utf-8')).hexdigest()
    return c.execute("""SELECT corrected,feedback FROM diary_correction_cache
        WHERE owner=? AND text_hash=? ORDER BY (day=?) DESC,saved_at DESC LIMIT 1""",
        (owner,key,day)).fetchone()


def correction_usage(c, owner, today):
    """Return personal, shared and failed uses in one query."""
    return c.execute("""SELECT
        COALESCE(SUM(CASE WHEN owner=? THEN uses ELSE 0 END),0),
        COALESCE(SUM(uses),0),
        (SELECT COALESCE(SUM(uses),0) FROM diary_ai_failed_calls WHERE day=?)
        FROM diary_ai_usage WHERE day=?""", (owner,today,today)).fetchone()
