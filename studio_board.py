"""Read reactions and public comment identities for already-visible board or Beatitudes posts."""


def thanks_for_posts(db, keys, owner):
    fields = {key: dict(thanks_count=0, thanked=False) for key in keys}
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"""SELECT post_key, COUNT(*) AS total, MAX(student_id=?) AS mine
                          FROM post_thanks WHERE post_key IN ({marks}) GROUP BY post_key""", (owner, *keys))
    for row in rows:
        fields[row['post_key']] = dict(thanks_count=row['total'], thanked=bool(row['mine']))
    return fields


def comments_for_posts(db, keys, owner, teacher):
    comments = {key: [] for key in keys}
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"""
        SELECT bc.*, s.avatar,
               COALESCE(NULLIF(english_display_name(s.english_first_name,s.english_last_name,s.english_middle_initial),''),
                        NULLIF(s.username,''), board_public_id(bc.student_id)) AS public_id,
               (SELECT COUNT(*) FROM board_comment_likes WHERE comment_id=bc.id) AS like_count,
               EXISTS(SELECT 1 FROM board_comment_likes WHERE comment_id=bc.id AND student_id=?) AS liked
        FROM board_comments bc LEFT JOIN students s ON s.id=bc.student_id
        WHERE bc.post_id IN ({marks}) ORDER BY bc.post_id,bc.created,bc.id
    """, (owner, *keys))
    for row in rows:
        is_teacher = row['student_id'] is None and row['name'] == 'teacher'
        name = teacher['username'] if is_teacher else row['public_id']
        comments[row['post_id']].append(dict(
            id=row['id'], name=name, public_id=name, content=row['content'], parent_id=row['parent_id'],
            created=row['created'], avatar=teacher['avatar'] if is_teacher else row['avatar'],
            teacher=is_teacher, mine=bool(owner and row['student_id'] == owner),
            like_count=row['like_count'], liked=bool(row['liked']),
        ))
    return comments


def attach_discussion(db, posts, account, teacher, *, prefix=''):
    """Keep anonymous comments empty. Bound each IN list below SQLite's legacy variable limit."""
    owner = account['id'] if account else None
    for start in range(0, len(posts), 400):
        batch = posts[start:start + 400]
        keys = [prefix + post['id'] for post in batch]
        thanks = thanks_for_posts(db, keys, owner)
        comments = comments_for_posts(db, keys, owner, teacher) if teacher is not None else {}
        for key, post in zip(keys, batch):
            post.update(thanks[key], comments=comments.get(key, []))
