"""Who counts as a neighbor, what each side may see, and what is waiting for them."""


def relation(pair, me):
    if not pair or pair['state'] == 'inactive':
        return 'none'
    if pair['state'] == 'pending':
        return 'sent' if pair['sender'] == me else 'received'
    if pair['state'] == 'blocked' and pair['sender'] != me:
        return 'unavailable'
    return pair['state']


def permitted(scope, me, owner, state):
    if state in ('blocked', 'unavailable'):
        return False
    return (me == owner or scope == 'public' or (scope == 'members' and bool(me))
            or (scope == 'friends' and state == 'friends'))


def person_view(target, me, state, names):
    """The shared minimal friend projection excludes private profile fields."""
    other = target['owner']
    visit = permitted(target['audience'], me, other, state)
    return dict(name=names.get(other, 'Member'), code=target['code'], state=state, visit=visit,
                message=state == 'friends' or state in ('none', 'sent', 'received') and bool(visit or target['discoverable']))


def news_count(c, me):
    """Waiting requests and unread messages shown by the list, without creating a garden profile."""
    count = 0
    for row in c.execute("""SELECT f.*,(SELECT COUNT(*) FROM friend_messages m WHERE m.thread=f.thread
          AND m.sender<>? AND m.seen=0) AS unread FROM friend_pairs f
        JOIN friend_profiles p ON p.owner=CASE WHEN f.a=? THEN f.b ELSE f.a END
        WHERE f.a=? OR f.b=?""", (me, me, me, me)):
        state = relation(row, me)
        count += (state == 'received') + (row['unread'] if state not in ('blocked', 'unavailable') else 0)
    return count
