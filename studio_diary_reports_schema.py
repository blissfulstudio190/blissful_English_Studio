"""Reports end with their target, so no copy of a withdrawn post or comment remains."""


def ensure_report_schema(c):
    # An empty comment_id is a report on the post itself.
    c.execute("""CREATE TABLE IF NOT EXISTS diary_reports (
        post_owner TEXT NOT NULL, day TEXT NOT NULL, comment_id TEXT NOT NULL DEFAULT '',
        reporter TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL, resolved_at TEXT,
        PRIMARY KEY(post_owner,day,comment_id,reporter))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_reports_unshared
        AFTER DELETE ON diary_sharing BEGIN
        DELETE FROM diary_reports WHERE post_owner=OLD.owner AND day=OLD.day; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_reports_comment_deleted
        AFTER DELETE ON diary_comments BEGIN
        DELETE FROM diary_reports WHERE comment_id=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS diary_reports_student_deleted
        AFTER DELETE ON students BEGIN
        DELETE FROM diary_reports WHERE reporter=OLD.id OR post_owner=OLD.id; END""")


def report_notices(c, reads):
    """One bell notice for each reported post or comment that still needs a decision."""
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='diary_reports'").fetchone():
        return
    for row in c.execute("""SELECT post_owner,day,comment_id,COUNT(*) AS total,
            MAX(created) AS latest,CAST(strftime('%s',MAX(created)) AS REAL) AS stamp FROM diary_reports
            WHERE resolved_at IS NULL GROUP BY post_owner,day,comment_id"""):
        # A new report on the same target makes a new notice.
        key = ':'.join(('diary_report', row['comment_id'] or row['post_owner'] + '~' + row['day'], row['latest']))
        yield dict(id=key, title='게시판 신고 · 확인 필요', created=row['stamp'], read=key in reads,
                   detail=('댓글' if row['comment_id'] else '게시글') + ' · 신고 ' + str(row['total']) + '건',
                   target='board', note_id='')
