"""Comments members leave on a Greenhouse. Whoever may open the garden may read and write them."""
import time
import uuid

import studio_request_context as context

TEXT_LIMIT = 500
TAG_LIMIT = 5
DAILY_LIMIT = 50
GARDEN_LIMIT = 500
# A block hides both sides' comments from each other, wherever they were written.
_NOT_BLOCKED = """NOT EXISTS(SELECT 1 FROM friend_pairs b WHERE b.state='blocked'
    AND b.a=MIN(gc.author,:me) AND b.b=MAX(gc.author,:me))"""


def comment_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS garden_comments(
        id TEXT PRIMARY KEY NOT NULL, garden TEXT NOT NULL, author TEXT NOT NULL,
        text TEXT NOT NULL, created REAL NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS garden_comment_list ON garden_comments(garden,created)')
    c.execute('CREATE INDEX IF NOT EXISTS garden_comment_author ON garden_comments(author,created)')
    # The name as it was written, so a tag still reads right after a nickname changes.
    c.execute("""CREATE TABLE IF NOT EXISTS garden_comment_tags(
        comment TEXT NOT NULL, member TEXT NOT NULL, label TEXT NOT NULL, PRIMARY KEY(comment,member))""")
    c.execute('CREATE INDEX IF NOT EXISTS garden_tag_member ON garden_comment_tags(member)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_comment_tags AFTER DELETE ON garden_comments BEGIN
        DELETE FROM garden_comment_tags WHERE comment=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_tagged_member AFTER DELETE ON students BEGIN
        DELETE FROM garden_comment_tags WHERE member=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_comments AFTER DELETE ON students BEGIN
        DELETE FROM garden_comments WHERE garden=OLD.id OR author=OLD.id;
    END""")


def comment_count(c, garden, me):
    return c.execute('SELECT COUNT(*) FROM garden_comments gc WHERE gc.garden=:garden AND ' + _NOT_BLOCKED,
                     dict(garden=garden, me=me or '')).fetchone()[0]


def comment_list(c, garden, me, names, teacher=False):
    rows = c.execute('SELECT * FROM garden_comments gc WHERE gc.garden=:garden AND ' + _NOT_BLOCKED
                     + ' ORDER BY gc.created,gc.rowid', dict(garden=garden, me=me or '')).fetchall()
    tags = {}
    for tag in c.execute("""SELECT t.comment,t.label,p.code FROM garden_comment_tags t
            JOIN garden_comments gc ON gc.id=t.comment JOIN friend_profiles p ON p.owner=t.member
            WHERE gc.garden=?""", (garden,)):
        tags.setdefault(tag['comment'], []).append(dict(name=tag['label'], code=tag['code']))
    return [dict(id=r['id'], name=names.get(r['author'], 'Member'), text=r['text'], created=r['created'], tags=tags.get(r['id'], []),
                 mine=r['author'] == me, owner=r['author'] == garden,
                 can_delete=bool(teacher or me in (r['author'], garden))) for r in rows]


def change_comment(c, garden, me, data, teacher=False, tagged=()):
    """Add or delete one comment. Returns an error response, or None when it is done."""
    if data['action'] == 'uncomment':
        ident = data.get('id')
        if not isinstance(ident, str) or not c.execute(
                'DELETE FROM garden_comments WHERE id=? AND garden=? AND (? OR author=? OR garden=?)',
                (ident, garden, bool(teacher), me or '', me or '')).rowcount:
            return context.error('이미 삭제됐거나 삭제할 수 없는 댓글이에요.', 404)
        return None
    text = data.get('text')
    if not me:
        return context.error('로그인 후 이용해 주세요.', 403)
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= TEXT_LIMIT:
        return context.error(f'댓글은 1~{TEXT_LIMIT}자로 입력해 주세요.')
    now = time.time()
    if c.execute('SELECT COUNT(*) FROM garden_comments WHERE author=? AND created>?',
                 (me, now - 86400)).fetchone()[0] >= DAILY_LIMIT:
        return context.error('오늘은 댓글을 더 쓸 수 없어요. 내일 다시 남겨 주세요.', 429)
    if c.execute('SELECT COUNT(*) FROM garden_comments WHERE garden=?', (garden,)).fetchone()[0] >= GARDEN_LIMIT:
        return context.error('이 Greenhouse에는 댓글을 더 쓸 수 없어요.', 409)
    ident = uuid.uuid4().hex
    c.execute('INSERT INTO garden_comments VALUES(?,?,?,?,?)', (ident, garden, me, text.strip(), now))
    c.executemany('INSERT OR IGNORE INTO garden_comment_tags VALUES(?,?,?)',
                  [(ident, member, name) for member, name in tagged if '@' + name in text][:TAG_LIMIT])
    return None


def new_comments(c, me):
    """Comments on my Greenhouse, ones that tag me, and the owner's answers where I commented before."""
    tagged = 'EXISTS(SELECT 1 FROM garden_comment_tags t WHERE t.comment=gc.id AND t.member=:me)'
    return c.execute(f'SELECT gc.*,{tagged} AS tagged FROM garden_comments gc WHERE gc.author<>:me AND ' + _NOT_BLOCKED + f"""
        AND ({tagged} OR gc.garden=:me OR gc.author=gc.garden AND EXISTS(SELECT 1 FROM garden_comments mine
             WHERE mine.garden=gc.garden AND mine.author=:me AND mine.created<gc.created))
        ORDER BY gc.created DESC LIMIT 50""", dict(me=me)).fetchall()
