"""Community news for the notification panel, on the site only."""
from studio_friend_directory import member_names
from studio_friend_rules import permitted, relation
from studio_garden_comments import new_comments
from studio_garden_feed import waterers


def notice_rows(c, me, reads):
    """What waits for this member: requests to answer, unread messages and new comments."""
    rows, waiting = [], c.execute("""SELECT f.*,p.owner,p.code,
          (SELECT MAX(m.id) FROM friend_messages m WHERE m.thread=f.thread AND m.sender<>?1 AND m.seen=0) AS latest,
          (SELECT MAX(m.created) FROM friend_messages m WHERE m.thread=f.thread AND m.sender<>?1 AND m.seen=0) AS latest_at
        FROM friend_pairs f JOIN friend_profiles p ON p.owner=CASE WHEN f.a=?1 THEN f.b ELSE f.a END
        WHERE f.a=?1 OR f.b=?1""", (me,)).fetchall()
    comments = new_comments(c, me)
    waiting = [(row, relation(row, me)) for row in waiting]
    waiting = [(row, state) for row, state in waiting
               if state == 'received' or row['latest'] and state not in ('blocked', 'unavailable')]
    waters = c.execute('SELECT day,created FROM garden_water_news WHERE owner=? ORDER BY day DESC LIMIT 7', (me,)).fetchall()
    if not waiting and not comments and not waters:
        return rows
    names = member_names(c)

    def add(key, title, detail, created, target, code=''):
        rows.append(dict(id=key, title=title, detail=detail, created=created, read=key in reads, target=target, note_id=code))
    for row, state in waiting:
        name = names.get(row['owner'], 'Member')
        if state == 'received':
            add(f"neighbor_request:{row['thread']}:{row['changed']:.0f}", '새 이웃 신청', name, row['changed'], 'neighbor_requests')
        if row['latest']:
            add(f"neighbor_message:{row['latest']}", '새 메시지', name, row['latest_at'], 'neighbor_message', row['code'])
    for row in waters:
        givers = [names.get(owner, 'Member') for owner, _, _ in waterers(c, me, row['day']) if owner not in (me, '~question')]
        if givers:
            add(f"garden_water:{row['day']}:{len(givers)}", '내 Greenhouse에 물을 줬어요',
                ', '.join(givers[:3]) + (f' 외 {len(givers) - 3}명' if len(givers) > 3 else ''), row['created'], 'waterers')
    for row in comments:
        target = c.execute('SELECT * FROM friend_profiles WHERE owner=?', (row['garden'],)).fetchone()
        mine = row['garden'] == me
        if not target or not mine and not permitted(target['audience'], me, row['garden'], relation(c.execute(
                'SELECT * FROM friend_pairs WHERE a=? AND b=?', tuple(sorted((me, row['garden'])))).fetchone(), me)):
            continue
        add('garden_comment:' + row['id'], '댓글에서 나를 태그했어요' if row['tagged'] else '내 Greenhouse에 새 댓글' if mine else 'Greenhouse 댓글에 답글',
            names.get(row['author'], 'Member') + ' · ' + row['text'][:80], row['created'], 'greenhouse', target['code'])
    return rows
