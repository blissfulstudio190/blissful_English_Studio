"""Community news for the notification panel, on the site only."""
import time

from studio_friend_directory import member_names
from studio_friend_rules import permitted, standing
from studio_garden_comments import new_comments
from studio_garden_feed import waterers


def notice_rows(c, me, reads):
    """What waits for this member: requests to answer, new followers, unread messages and new comments."""
    rows, waiting = [], c.execute("""SELECT f.*,p.owner,p.code,
          (SELECT MAX(m.id) FROM friend_messages m WHERE m.thread=f.thread AND m.sender<>?1 AND m.seen=0) AS latest,
          (SELECT MAX(m.created) FROM friend_messages m WHERE m.thread=f.thread AND m.sender<>?1 AND m.seen=0) AS latest_at
        FROM friend_pairs f JOIN friend_profiles p ON p.owner=CASE WHEN f.a=?1 THEN f.b ELSE f.a END
        WHERE (f.a=?1 OR f.b=?1) AND f.state<>'blocked'""", (me,)).fetchall()
    # A follow that needed no answer is news for two weeks. One I accepted myself is not.
    follows = c.execute("""SELECT w.*,p.code FROM member_follows w JOIN friend_profiles p ON p.owner=w.follower
        WHERE w.followed=? AND (w.state='requested' OR w.instant=1 AND w.created>?) ORDER BY w.created DESC LIMIT 50""",
                        (me, time.time() - 14 * 86400)).fetchall()
    comments = new_comments(c, me)
    waiting = [row for row in waiting if row['latest']]
    waters = c.execute('SELECT day,created FROM garden_water_news WHERE owner=? ORDER BY day DESC LIMIT 7', (me,)).fetchall()
    if not waiting and not follows and not comments and not waters:
        return rows
    names = member_names(c)

    def add(key, title, detail, created, target, code=''):
        rows.append(dict(id=key, title=title, detail=detail, created=created, read=key in reads, target=target, note_id=code))
    for row in follows:
        asked = row['state'] == 'requested'
        add(f"follow:{row['code']}:{row['created']:.0f}:{row['state']}", '새 팔로우 요청' if asked else '새 팔로워',
            names.get(row['follower'], 'Member'), row['created'], 'followers')
    for row in waiting:
        add(f"neighbor_message:{row['latest']}", '새 메시지', names.get(row['owner'], 'Member'), row['latest_at'], 'neighbor_message', row['code'])
    for row in waters:
        givers = [names.get(owner, 'Member') for owner, _, _ in waterers(c, me, row['day']) if owner not in (me, '~question')]
        if givers:
            encouraged = c.execute('''SELECT 1 FROM garden_water_encouragements e
                JOIN garden_comments gc ON gc.id=e.comment WHERE e.garden=? AND e.day=?
                AND NOT EXISTS(SELECT 1 FROM friend_pairs b WHERE b.state='blocked'
                  AND b.a=MIN(e.author,e.garden) AND b.b=MAX(e.author,e.garden)) LIMIT 1''',
                (me,row['day'])).fetchone()
            garden_code=c.execute('SELECT code FROM friend_profiles WHERE owner=?',(me,)).fetchone()
            add(f"garden_water:{row['day']}:{len(givers)}", '내 정원에 물과 응원을 줬어요' if encouraged else '내 정원에 물을 줬어요',
                ', '.join(givers[:3]) + (f' 외 {len(givers) - 3}명' if len(givers) > 3 else ''), row['created'], 'greenhouse' if garden_code else 'waterers', garden_code[0] if garden_code else '')
    for row in comments:
        target = c.execute('SELECT * FROM friend_profiles WHERE owner=?', (row['garden'],)).fetchone()
        mine = row['garden'] == me
        if not target or not mine and not permitted(target['audience'], me, row['garden'], standing(c, me, row['garden'])[1]):
            continue
        add('garden_comment:' + row['id'], '댓글에서 나를 태그했어요' if row['tagged'] else '내 정원에 새 댓글' if mine else '정원 댓글에 답글',
            names.get(row['author'], 'Member') + ' · ' + row['text'][:80], row['created'], 'greenhouse', target['code'])
    return rows

