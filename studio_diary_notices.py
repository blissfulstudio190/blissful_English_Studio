"""Likes and comments on shared journals, for the notification panel on the site only."""
import time
from datetime import datetime

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, visible_post
from studio_diary_social import post_key
from studio_friend_directory import member_names

NEWS_SECONDS = 14 * 86400
# A block in either direction hides both people's news.
_NOT_BLOCKED = """NOT EXISTS(SELECT 1 FROM friend_pairs b WHERE b.state='blocked'
    AND b.a=MIN({who},:me) AND b.b=MAX({who},:me))"""


def notice_rows(c, me, reads):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='diary_like_news'").fetchone():
        return []
    since = time.time() - NEWS_SECONDS
    likes = {}
    for row in c.execute("SELECT * FROM diary_like_news n WHERE post_owner=:me AND created>:since AND "
                         + _NOT_BLOCKED.format(who='n.owner') + ' ORDER BY created DESC LIMIT 200', dict(me=me, since=since)):
        likes.setdefault(row['day'], []).append(row)
    # Comments on my journal, and answers to a comment of mine on someone else's.
    comments = c.execute("""SELECT d.*,p.author AS answered FROM diary_comments d
        LEFT JOIN diary_comment_replies r ON r.comment_id=d.id LEFT JOIN diary_comments p ON p.id=r.parent_id
        WHERE d.author<>:me AND (d.post_owner=:me OR p.author=:me) AND """ + _NOT_BLOCKED.format(who='d.author')
                         + ' ORDER BY d.created DESC LIMIT 50', dict(me=me)).fetchall()
    if not likes and not comments:
        return []
    names, rows = member_names(c), []
    today = context.now().date().isoformat()

    def add(key, title, detail, created, owner, day, target):
        rows.append(dict(id=key, title=title, detail=detail, created=created, read=key in reads,
                         target=target, note_id=post_key(owner, day)))
    for day, given in likes.items():
        people = [names.get(row['owner'], 'Member') for row in given]
        add(f"journal_like:{post_key(me, day)[:16]}:{len(given)}:{given[0]['created']:.0f}", '내 일기를 좋아해요',
            ', '.join(people[:3]) + (f' 외 {len(people) - 3}명' if len(people) > 3 else ''), given[0]['created'], me, day, 'journal_post')
    for row in comments:
        created = datetime.fromisoformat(row['created']).timestamp()
        if created <= since:
            continue
        if row['post_owner'] != me and not visible_post(c, post_key(row['post_owner'], row['day']), today, TEACHER_DIARY_OWNER, viewer=me):
            continue
        add('journal_comment:' + row['id'], '내 댓글에 답글이 달렸어요' if row['answered'] == me else '내 일기에 새 댓글',
            ('스튜디오' if row['author'] == TEACHER_DIARY_OWNER else names.get(row['author'], 'Member')) + ' · ' + row['text'][:80],
            created, row['post_owner'], row['day'], 'journal_comment')
    return rows
