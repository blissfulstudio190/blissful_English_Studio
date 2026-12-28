"""Who liked a shared journal. The post's own audience check comes first, and only signed-in people see names."""
import re

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, diary_display_names, visible_post
from studio_diary_schema import ensure_diary_schema
from studio_friend_directory import person, profile
from studio_http import private_json
from studio_nicknames import nickname_owners
from studio_teacher_profile import teacher_identity

SHOWN = 200


def liker_list(c, me, key, today, teacher):
    """The latest first. A block hides both members from each other, so the list can be shorter than the count."""
    if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{64}', key):
        return context.error('게시글을 확인해 주세요.')
    ensure_diary_schema(c)
    viewer = TEACHER_DIARY_OWNER if teacher else me
    post = visible_post(c, key, today, TEACHER_DIARY_OWNER, viewer=viewer)
    if not post:
        return context.error('게시글을 볼 수 없습니다.', 404)
    names = diary_display_names(c, lambda c: teacher_identity(c)['username'], TEACHER_DIARY_OWNER)
    real_names = nickname_owners(c) if teacher else {}
    people = []
    for (owner,) in c.execute("""SELECT owner FROM diary_post_likes WHERE post_owner=? AND day=?
            ORDER BY rowid DESC LIMIT ?""", (post['owner'], post['day'], SHOWN)).fetchall():
        view = dict(name=names.get(owner, 'Member'))
        if owner == viewer:
            view['mine'] = True
        elif teacher and owner in real_names:
            view['real_name'] = real_names[owner]
        elif not teacher and owner != TEACHER_DIARY_OWNER:
            # A like never opens a Greenhouse its owner has not seen yet.
            view = person(c, me, profile(c, owner, 'friends'))
        if view:
            people.append(view)
    return private_json(people=people)
