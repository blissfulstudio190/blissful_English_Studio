"""Account-scoped notification visibility; source records are never modified."""

def init_dismissals(c):
    c.execute("CREATE TABLE IF NOT EXISTS site_notification_dismissals(owner TEXT NOT NULL,event_key TEXT NOT NULL,PRIMARY KEY(owner,event_key))")


def dismissed_notice_ids(c, owner):
    return {row[0] for row in c.execute("SELECT event_key FROM site_notification_dismissals WHERE owner=?", (owner,))}


def dismiss_notices(c, owner, candidates, ids=None):
    """Only dismiss notifications generated for the authenticated account."""
    wanted = None if ids is None else set(ids)
    c.executemany(
        "INSERT OR IGNORE INTO site_notification_dismissals(owner,event_key) VALUES(?,?)",
        ((owner, row["id"]) for row in candidates if wanted is None or row["id"] in wanted),
    )
