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
    c.execute('CREATE TABLE IF NOT EXISTS garden_comment_likes(comment TEXT NOT NULL, member TEXT NOT NULL, PRIMARY KEY(comment,member))')
    c.execute('CREATE TABLE IF NOT EXISTS garden_comment_pins(garden TEXT PRIMARY KEY NOT NULL, comment TEXT NOT NULL)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_comment_likes AFTER DELETE ON garden_comments BEGIN
        DELETE FROM garden_comment_likes WHERE comment=OLD.id;
        DELETE FROM garden_comment_pins WHERE comment=OLD.id;
    END""")
    # A reply hangs under one first-level comment. Deleting that comment keeps its replies as comments of their own.
    c.execute('CREATE TABLE IF NOT EXISTS garden_comment_replies(comment TEXT PRIMARY KEY NOT NULL, parent TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS garden_reply_parent ON garden_comment_replies(parent)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_comment_replies AFTER DELETE ON garden_comments BEGIN
        DELETE FROM garden_comment_replies WHERE comment=OLD.id OR parent=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_liker AFTER DELETE ON students BEGIN
        DELETE FROM garden_comment_likes WHERE member=OLD.id;
        DELETE FROM garden_comment_pins WHERE garden=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_comments AFTER DELETE ON students BEGIN
        DELETE FROM garden_comments WHERE garden=OLD.id OR author=OLD.id;
    END""")
    encouragement_schema(c)


def encouragement_schema(c):
    # A receipt stays after its message is deleted: a watering can never be reused.
    c.execute('''CREATE TABLE IF NOT EXISTS garden_water_encouragements(
        garden TEXT NOT NULL, day TEXT NOT NULL, author TEXT NOT NULL,
        comment TEXT NOT NULL UNIQUE, PRIMARY KEY(garden,day,author))''')
    c.execute('''CREATE TRIGGER IF NOT EXISTS remove_garden_encouragements AFTER DELETE ON students BEGIN
        DELETE FROM garden_water_encouragements WHERE garden=OLD.id OR author=OLD.id;
    END''')


def encouragement_count(c, garden, me, scope=None):
    extra = ' AND '+scope.clause('e.garden','e.day','e.author') if scope is not None else ''
    return c.execute('''SELECT COUNT(*) FROM garden_comments gc
        JOIN garden_water_encouragements e ON e.comment=gc.id
        WHERE gc.garden=:garden AND ''' + _NOT_BLOCKED + extra,
        dict(garden=garden, me=me or '', **(scope.params() if scope is not None else {}))).fetchone()[0]


def encouragement_page(c, garden, me, names, teacher=False, offset=0, scope=None):
    extra = ' AND '+scope.clause('e.garden','e.day','e.author') if scope is not None else ''
    rows = c.execute('''SELECT gc.*,p.code,
        s.avatar IS NOT NULL AS has_photo FROM garden_comments gc
        JOIN garden_water_encouragements e ON e.comment=gc.id
        JOIN students s ON s.id=gc.author
        LEFT JOIN friend_profiles p ON p.owner=gc.author
        WHERE gc.garden=:garden AND ''' + _NOT_BLOCKED + extra +
        ' ORDER BY gc.created DESC,gc.id DESC LIMIT 6 OFFSET :offset',
        dict(garden=garden, me=me or '', offset=offset, **(scope.params() if scope is not None else {}))).fetchall()
    garden_code = c.execute('SELECT code FROM friend_profiles WHERE owner=?', (garden,)).fetchone()
    return dict(items=[dict(id=r['id'], name=names.get(r['author'], 'Member'),
        code=r['code'], text=r['text'], created=r['created'], mine=r['author']==me,
        can_delete=bool(teacher or me in (r['author'], garden)),
        photo=(f"/api/friends/comment-photo?garden={garden_code[0]}&comment={r['id']}"
               if garden_code and r['has_photo'] else None)) for r in rows[:5]],
        more=len(rows)>5, count=encouragement_count(c, garden, me, scope))


def save_encouragement(c, garden, me, today, data):
    text = data.get('text')
    if not me or me == garden:
        return context.error('다른 회원에게만 응원을 보낼 수 있어요.', 403)
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= TEXT_LIMIT:
        return context.error(f'응원은 1~{TEXT_LIMIT}자로 입력해 주세요.')
    if not c.execute('SELECT 1 FROM garden_water WHERE owner=? AND day=? AND visitor=?',
                     (garden,today,me)).fetchone():
        return context.error('먼저 오늘의 물을 줘 주세요.', 409)
    previous = c.execute('''SELECT gc.text FROM garden_water_encouragements e
        LEFT JOIN garden_comments gc ON gc.id=e.comment
        WHERE e.garden=? AND e.day=? AND e.author=?''', (garden,today,me)).fetchone()
    if previous:
        # Safe retry after a lost response; different text or a deleted message cannot reuse the receipt.
        return None if previous[0] == text.strip() else context.error('오늘의 응원은 이미 보냈어요.', 409)
    now = time.time()
    if c.execute('SELECT COUNT(*) FROM garden_comments WHERE author=? AND created>?',
                 (me, now-86400)).fetchone()[0] >= DAILY_LIMIT:
        return context.error('오늘은 응원을 더 보낼 수 없어요.', 429)
    ident = uuid.uuid4().hex
    c.execute('INSERT INTO garden_comments VALUES(?,?,?,?,?)', (ident,garden,me,text.strip(),now))
    c.execute('INSERT INTO garden_water_encouragements VALUES(?,?,?,?)', (garden,today,me,ident))
    return None


def comment_count(c, garden, me):
    return c.execute('SELECT COUNT(*) FROM garden_comments gc WHERE gc.garden=:garden AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=gc.id) AND ' + _NOT_BLOCKED,
                     dict(garden=garden, me=me or '')).fetchone()[0]


def comment_list(c, garden, me, names, teacher=False):
    rows = c.execute("""SELECT gc.*,(SELECT COUNT(*) FROM garden_comment_likes l WHERE l.comment=gc.id) AS likes,
        EXISTS(SELECT 1 FROM garden_comment_likes l WHERE l.comment=gc.id AND l.member=:me) AS liked,
        EXISTS(SELECT 1 FROM garden_comment_pins p WHERE p.comment=gc.id) AS pinned,
        (SELECT r.parent FROM garden_comment_replies r WHERE r.comment=gc.id) AS parent,
        EXISTS(SELECT 1 FROM students s WHERE s.id=gc.author AND s.avatar IS NOT NULL) AS has_photo
        FROM garden_comments gc WHERE gc.garden=:garden AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=gc.id) AND """ + _NOT_BLOCKED
                     + ' ORDER BY pinned DESC,gc.created,gc.rowid', dict(garden=garden, me=me or '')).fetchall()
    tags = {}
    for tag in c.execute("""SELECT t.comment,t.label,p.code FROM garden_comment_tags t
            JOIN garden_comments gc ON gc.id=t.comment JOIN friend_profiles p ON p.owner=t.member
            WHERE gc.garden=?""", (garden,)):
        tags.setdefault(tag['comment'], []).append(dict(name=tag['label'], code=tag['code']))
    codes = dict(tuple(r) for r in c.execute('SELECT owner,code FROM friend_profiles'))
    # One address for each writer, so a long talk loads a face once.
    faces = {}
    for r in rows:
        if r['has_photo']:
            faces.setdefault(r['author'], f"/api/friends/comment-photo?garden={codes.get(garden, '')}&comment={r['id']}")
    return [dict(id=r['id'], code=codes.get(r['author'], ''), name=names.get(r['author'], 'Member'), text=r['text'], created=r['created'], tags=tags.get(r['id'], []),
                 parent=r['parent'], photo=faces.get(r['author']), likes=r['likes'], liked=bool(r['liked']), pinned=bool(r['pinned']), mine=r['author'] == me, owner=r['author'] == garden,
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
        return context.error('이 정원에는 댓글을 더 쓸 수 없어요.', 409)
    parent = data.get('parent')
    if parent is not None and (not isinstance(parent, str) or not c.execute(
            'SELECT 1 FROM garden_comments gc WHERE gc.id=:id AND gc.garden=:garden AND ' + _NOT_BLOCKED
            + ' AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=gc.id) AND NOT EXISTS(SELECT 1 FROM garden_comment_replies r WHERE r.comment=gc.id)',
            dict(id=parent, garden=garden, me=me)).fetchone()):
        return context.error('이미 삭제된 댓글이에요.', 404)
    ident = uuid.uuid4().hex
    c.execute('INSERT INTO garden_comments VALUES(?,?,?,?,?)', (ident, garden, me, text.strip(), now))
    if parent:
        c.execute('INSERT INTO garden_comment_replies VALUES(?,?)', (ident, parent))
    c.executemany('INSERT OR IGNORE INTO garden_comment_tags VALUES(?,?,?)',
                  [(ident, member, name) for member, name in tagged if '@' + name in text][:TAG_LIMIT])
    return None


def comment_photo(c, garden, me, ident):
    """The writer's current photo, for someone who may read the comment."""
    row = c.execute('SELECT s.avatar FROM garden_comments gc JOIN students s ON s.id=gc.author WHERE gc.id=:id AND gc.garden=:garden AND '
                    + _NOT_BLOCKED, dict(id=ident, garden=garden, me=me or '')).fetchone()
    return row['avatar'] if row else None


def mark_comment(c, garden, me, data):
    """Like a comment, or keep one at the top of one's own Greenhouse."""
    ident, on = data.get('id'), data.get('on')
    if type(on) is not bool or not isinstance(ident, str) or not c.execute(
            'SELECT 1 FROM garden_comments gc WHERE gc.id=:id AND gc.garden=:garden AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=gc.id) AND ' + _NOT_BLOCKED,
            dict(id=ident, garden=garden, me=me)).fetchone():
        return context.error('이미 삭제된 댓글이에요.', 404)
    if data['action'] == 'pin':
        if me != garden:
            return context.error('내 정원의 댓글만 고정할 수 있어요.', 403)
        c.execute('DELETE FROM garden_comment_pins WHERE garden=?', (garden,))
        if on:
            c.execute('INSERT INTO garden_comment_pins VALUES(?,?)', (garden, ident))
    elif on:
        c.execute('INSERT OR IGNORE INTO garden_comment_likes VALUES(?,?)', (ident, me))
    else:
        c.execute('DELETE FROM garden_comment_likes WHERE comment=? AND member=?', (ident, me))
    return None


def new_comments(c, me):
    """Comments on my Greenhouse, ones that tag me or answer mine, and the owner's answers where I commented before."""
    tagged = 'EXISTS(SELECT 1 FROM garden_comment_tags t WHERE t.comment=gc.id AND t.member=:me)'
    return c.execute(f'SELECT gc.*,{tagged} AS tagged FROM garden_comments gc WHERE gc.author<>:me AND ' + _NOT_BLOCKED + f"""
        AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=gc.id)
        AND ({tagged} OR gc.garden=:me OR EXISTS(SELECT 1 FROM garden_comment_replies r JOIN garden_comments p ON p.id=r.parent
             WHERE r.comment=gc.id AND p.author=:me) OR gc.author=gc.garden AND EXISTS(SELECT 1 FROM garden_comments mine
             WHERE mine.garden=gc.garden AND mine.author=:me AND mine.created<gc.created
             AND NOT EXISTS(SELECT 1 FROM garden_water_encouragements e WHERE e.comment=mine.id)))
        ORDER BY gc.created DESC LIMIT 50""", dict(me=me)).fetchall()
