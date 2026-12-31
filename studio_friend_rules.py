"""Who follows whom, what each side may see, and what is waiting for them.

`member_follows` holds one direction per row. `friend_pairs` keeps the conversation of two members and a block.
"""

# The ways one member stands toward another: none, requested, following, blocked (by me) or unavailable (blocked by them).
FOLLOW_JOINS = """LEFT JOIN friend_pairs f ON f.a=MIN(p.owner,:me) AND f.b=MAX(p.owner,:me)
    LEFT JOIN member_follows w ON w.follower=:me AND w.followed=p.owner
    LEFT JOIN member_follows r ON r.follower=p.owner AND r.followed=:me"""


def follow_schema(c):
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='member_follows'").fetchone():
        return
    c.execute("""CREATE TABLE member_follows(
        follower TEXT NOT NULL, followed TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('requested','following')),
        created REAL NOT NULL, instant INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(follower,followed))""")
    c.execute('CREATE INDEX member_followers ON member_follows(followed,state)')
    c.execute("""CREATE TRIGGER remove_member_follows AFTER DELETE ON students BEGIN
        DELETE FROM member_follows WHERE follower=OLD.id OR followed=OLD.id;
    END""")
    # Neighbors had accepted each other, so they follow each other. A waiting request stays one. The old rows are kept.
    c.execute("""INSERT INTO member_follows(follower,followed,state,created)
        SELECT a,b,'following',COALESCE(changed,0) FROM friend_pairs WHERE state='friends'
        UNION ALL SELECT b,a,'following',COALESCE(changed,0) FROM friend_pairs WHERE state='friends'
        UNION ALL SELECT sender,CASE WHEN sender=a THEN b ELSE a END,'requested',COALESCE(changed,0)
          FROM friend_pairs WHERE state='pending'""")


def private_account(c, owner):
    """비공개 계정: follows wait for an answer, and nothing the member keeps here reaches past followers."""
    return bool(c.execute('SELECT 1 FROM friend_profiles WHERE owner=? AND private=1', (owner,)).fetchone())


def asks_first(target):
    """An open Greenhouse is followed at once. A closed account or Greenhouse answers each request (owner request, December 31, 2026)."""
    return bool(target['private']) or target['audience'] not in ('members', 'public')


def accept_waiting(c, owner, now):
    c.execute("UPDATE member_follows SET state='following',created=? WHERE followed=? AND state='requested'", (now, owner))


def narrow(c, owner):
    """Nothing a private account keeps reaches past its followers. 나만 보기 stays as it is."""
    for table in ('friend_profiles', 'shared_notes', 'stories'):
        if c.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
            c.execute(f"UPDATE {table} SET audience='friends' WHERE owner=? AND audience IN ('members','public')", (owner,))


def account_schema(c):
    """Members who had to answer every follow until now keep doing so, as a private account they can open."""
    if 'private' in {r['name'] for r in c.execute('PRAGMA table_info(friend_profiles)')}:
        return
    c.execute('ALTER TABLE friend_profiles ADD COLUMN private INTEGER NOT NULL DEFAULT 0 CHECK(private IN (0,1))')
    c.execute("UPDATE friend_profiles SET private=1 WHERE audience IN ('private','friends')")
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='shared_notes'").fetchone():
        c.execute("UPDATE friend_profiles SET private=1 WHERE owner IN (SELECT owner FROM shared_notes WHERE audience='friends')")
    for row in c.execute('SELECT owner FROM friend_profiles WHERE private=1').fetchall():
        narrow(c, row['owner'])


def follow_state(c, follower, followed):
    row = c.execute('SELECT state FROM member_follows WHERE follower=? AND followed=?', (follower, followed)).fetchone()
    return row['state'] if row else 'none'


def follow_states(c, me, owners):
    """How I stand toward each writer, for the Follow label on a shared journal. Blocked pairs are left out."""
    owners = {owner for owner in owners if owner != me}
    if not me or not owners or not c.execute("SELECT 1 FROM sqlite_master WHERE name='member_follows'").fetchone():
        return {}
    marks = ','.join('?' * len(owners))
    states = dict.fromkeys(owners, 'none')
    states.update((r['followed'], r['state']) for r in c.execute(
        f'SELECT followed,state FROM member_follows WHERE follower=? AND followed IN ({marks})', (me, *owners)))
    for r in c.execute("SELECT a,b FROM friend_pairs WHERE state='blocked' AND (a=? OR b=?)", (me, me)):
        states.pop(r['b'] if r['a'] == me else r['a'], None)
    return states


def relation(pair, me, follow='none'):
    """How `me` stands toward the other member. A block of either side comes before a follow."""
    if pair and pair['state'] == 'blocked':
        return 'blocked' if pair['sender'] == me else 'unavailable'
    return follow or 'none'


def standing(c, me, other):
    """The pair row and my relation to another member."""
    pair = c.execute('SELECT * FROM friend_pairs WHERE a=? AND b=?', tuple(sorted((me, other)))).fetchone() if me else None
    return pair, relation(pair, me, follow_state(c, me, other) if me else 'none')


def permitted(scope, me, owner, state):
    if state in ('blocked', 'unavailable'):
        return False
    return (me == owner or scope == 'public' or (scope == 'members' and bool(me))
            or (scope == 'friends' and state == 'following'))


def open_to_messages(target, me, state, follower):
    """Someone I follow, who follows me, or whose Greenhouse I can see. Being found by name opens nothing by itself."""
    return state not in ('blocked', 'unavailable') and bool(
        'following' in (state, follower) or permitted(target['audience'], me, target['owner'], state))


def person_view(target, me, state, names, follower='none'):
    """The shared minimal projection excludes private profile fields. It never says how many followers someone has."""
    other = target['owner']
    return dict(name=names.get(other, 'Member'), code=target['code'], state=state, follower=follower,
                visit=permitted(target['audience'], me, other, state), message=open_to_messages(target, me, state, follower))


def news_count(c, me):
    """Waiting requests and unread messages shown by the list, without creating a garden profile."""
    waiting = c.execute("SELECT COUNT(*) FROM member_follows WHERE followed=? AND state='requested'", (me,)).fetchone()[0]
    return waiting + unread_count(c, me)


def unread_count(c, me):
    return c.execute("""SELECT COUNT(*) FROM friend_pairs f JOIN friend_messages m ON m.thread=f.thread
        WHERE (f.a=?1 OR f.b=?1) AND f.state<>'blocked' AND m.sender<>?1 AND m.seen=0""", (me,)).fetchone()[0]
