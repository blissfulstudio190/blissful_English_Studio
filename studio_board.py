"""Read reactions and public comment identities for already-visible board or Beatitudes posts."""
import json

from studio_post_slides import attach_quizzes, attach_whole_posts, has_note


def thanks_for_posts(db, keys, owner):
    fields = {key: dict(thanks_count=0, thanked=False) for key in keys}
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"""SELECT post_key, COUNT(*) AS total, MAX(student_id=?) AS mine
                          FROM post_thanks WHERE post_key IN ({marks}) GROUP BY post_key""", (owner, *keys))
    for row in rows:
        fields[row['post_key']] = dict(thanks_count=row['total'], thanked=bool(row['mine']))
    return fields


def comments_for_posts(db, keys, owner, teacher, *, real_names=False):
    """real_names adds the registered name beside a nickname. Only the teacher's own requests set it."""
    comments = {key: [] for key in keys}
    marks = ','.join('?' for _ in keys)
    rows = db.execute(f"""
        SELECT bc.*, s.avatar, CASE WHEN s.nickname IS NOT NULL THEN s.name END AS nickname_owner,
               COALESCE(NULLIF(s.nickname,''),
                        NULLIF(english_display_name(s.english_first_name,s.english_last_name,s.english_middle_initial),''),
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
        if real_names and row['nickname_owner']:
            comments[row['post_id']][-1]['real_name'] = row['nickname_owner']
    return comments


def attach_discussion(db, posts, account, teacher, *, prefix='', real_names=False):
    """Keep anonymous comments empty. Bound each IN list below SQLite's legacy variable limit."""
    owner = account['id'] if account else None
    for start in range(0, len(posts), 400):
        batch = posts[start:start + 400]
        keys = [prefix + post['id'] for post in batch]
        thanks = thanks_for_posts(db, keys, owner)
        comments = comments_for_posts(db, keys, owner, teacher, real_names=real_names) if teacher is not None else {}
        for key, post in zip(keys, batch):
            post.update(thanks[key], comments=comments.get(key, []))


def saved_post_ids(db, owner):
    """List an owner's saved keys without loading saved content, images, or attachments."""
    return {row[0] for row in db.execute("""SELECT json_extract(payload, '$.post_id') FROM studio_items
                                             WHERE kind='scrap' AND owner=? AND json_valid(payload)""", (owner,))}


def scrap_snapshot(db, ident, daily):
    """Build the original stored snapshot only for a currently visible source post."""
    if daily:
        row = db.execute("""SELECT created,payload FROM studio_items WHERE id=?
                            AND kind='daily_marketing' AND owner='public_marketing'""", (ident,)).fetchone()
        if not row:
            return None
        source = json.loads(row['payload'])
        if source.get('published') is not True:
            return None
        slides = dict(slides=source['slides']) if source.get('slides') else {}
        cuts = (source.get('pdf_study') or {}).get('cuts')
        if cuts:
            slides['pdf_cuts'] = cuts
        return dict(slides, post_id='daily:' + ident, source_type='daily', title=source['title'], text=source['content'],
                    expression=source.get('expression', ''), category=source['category'], post_created=row['created'],
                    rich=source.get('rich'), attachment=source.get('attachment'), cards=source.get('cards', []),
                    source=source.get('source'), url=source.get('url'), studio_video=bool(source.get('studio_video')))
    row = db.execute("""SELECT title,content,category,created,rich,attachment,author_id FROM board_posts
                        WHERE id=? AND visibility IN ('public','members')""", (ident,)).fetchone()
    if not row:
        return None
    return dict(post_id=ident, title=row['title'], text=row['content'], category=row['category'],
                post_created=row['created'], rich=row['rich'], studio_authored=not bool(row['author_id']),
                attachment=json.loads(row['attachment']) if row['attachment'] else None)


def fill_kept_cuts(db, scraps):
    """Cuts kept before their words were written borrow them from the post while it is public."""
    cuts = [cut for item in scraps for cut in [item.get('slide'), *(item.get('slides') or [])]
            if isinstance(cut, dict) and not has_note(cut)]
    if not cuts:
        return
    rows = db.execute("""SELECT s.value FROM studio_items i, json_each(i.payload,'$.slides') s
        WHERE i.kind='daily_marketing' AND i.owner='public_marketing' AND json_type(i.payload,'$.published')='true'
        AND json_extract(s.value,'$.id') IN (SELECT value FROM json_each(?))""", (json.dumps([cut['id'] for cut in cuts]),))
    written = {cut['id']: cut for cut in (json.loads(row[0]) for row in rows) if has_note(cut)}
    for cut in cuts:
        cut.update({key: value for key, value in written.get(cut['id'], {}).items() if key in ('text', 'meaning', 'words')})


def attach_daily_sources(db, scraps):
    """Fill missing legacy snapshot fields only from still-published daily posts."""
    fill_kept_cuts(db, scraps)
    attach_whole_posts(db, scraps)
    daily = [item for item in scraps if str(item.get('post_id', '')).startswith('daily:')]
    if not daily:
        attach_quizzes(db, scraps)
        return
    keys = [item['post_id'][6:] for item in daily]
    rows = db.execute("""SELECT id, json_extract(payload,'$.source','$.url','$.studio_video','$.slides','$.pdf_study.cuts') AS fields
                         FROM studio_items WHERE kind='daily_marketing' AND owner='public_marketing'
                         AND id IN (SELECT value FROM json_each(?)) AND json_type(payload,'$.published')='true'""",
                      (json.dumps(keys),))
    sources = {row['id']: json.loads(row['fields']) for row in rows}
    for item, key in zip(daily, keys):
        if key in sources:
            for field, value in zip(('source','url','studio_video'), sources[key]):
                item.setdefault(field, value)
            # A post kept before its pictures were copied uses the ones still public.
            if sources[key][3] and 'slides' not in item:
                item.update(slides=sources[key][3], slides_live=True)
            # The passages of a PDF may be written, or corrected, after the post was kept.
            if sources[key][4] is not None:
                item['pdf_cuts'] = sources[key][4]
        else:
            item['studio_video'] = False
    attach_quizzes(db, scraps)


def board_post_access(c, ident, administrator=False):
    row=c.execute('SELECT visibility FROM board_posts WHERE id=?',(ident,)).fetchone()
    return bool(row and (administrator or row['visibility'] in ('public','members')))


def daily_comment_access(c, post, administrator=False):
    r=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(post,)).fetchone()
    return bool(r and (administrator or json.loads(r['payload']).get('published') is True))
