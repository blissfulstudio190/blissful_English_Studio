"""Read-only search projection of expressly published Favbread journal text."""
from studio_diary_community import (
    PUBLIC_DIARY_FILTER, PUBLIC_DIARY_TEXT, PUBLIC_DIARY_TITLE,
    TEACHER_DIARY_OWNER, SEARCH_POLICY, post_key,
)


def record_search_publication(c, owner, day, revision, confirmed_at):
    """Only the current publication flow can opt a journal into discovery."""
    if revision == SEARCH_POLICY:
        c.execute("""INSERT INTO diary_search_publications(owner,day,post_key,policy_revision,confirmed_at)
                     VALUES(?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                         policy_revision=excluded.policy_revision,confirmed_at=excluded.confirmed_at""",
                  (owner, day, post_key(owner, day), revision, confirmed_at))


def search_publications(c, today, key=None):
    # Journal tables are created lazily. A fresh installation has no search posts;
    # crawlers must not initialize the schema or modify any record.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='diary_search_publications'").fetchone():
        return []
    fields = 'search.post_key'
    args = (TEACHER_DIARY_OWNER, today, SEARCH_POLICY)
    details = ''
    if key is not None:
        # Search is read-only; older databases may not have initialized the new table yet.
        manual_table = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='diary_manual_publications'").fetchone()
        text = PUBLIC_DIARY_TEXT if manual_table else "CASE WHEN length(trim(d.corrected))>0 THEN d.corrected ELSE d.original END"
        fields += f", substr(d.day,1,10) AS day, {text} AS content, {PUBLIC_DIARY_TITLE} AS title"
        args += (key,)
        details = """LEFT JOIN diary_topics t ON t.day=substr(d.day,1,10)
            LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
            LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day"""
    sql = f"""SELECT {fields} FROM diary_search_publications search
        JOIN diary_sharing s ON search.owner=s.owner AND search.day=s.day
        JOIN private_diary d ON d.owner=s.owner AND d.day=s.day
        LEFT JOIN students u ON u.id=d.owner
        {details}
        WHERE {PUBLIC_DIARY_FILTER} AND search.policy_revision=?"""
    if key is not None:
        sql += ' AND search.post_key=?'
    return [dict(row) for row in c.execute(sql, args)]
