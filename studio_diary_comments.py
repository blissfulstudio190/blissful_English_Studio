"""Journal discussion with post and comment audience checks."""
import base64
import re
import uuid
from studio_diary_social import comment_item
from flask import Response, request
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_community import visible_post, diary_display_names
from studio_http import PRIVATE_CACHE
from studio_nicknames import nickname_owners


def delete_comment(c, owner, day, author, teacher, data, reply):
    ident=data.get('id')
    if not isinstance(ident,str): return reply(400,error='댓글을 확인해 주세요.')
    result=c.execute("""DELETE FROM diary_comments WHERE id=? AND post_owner=? AND day=?
        AND (author=? OR ?)""",(ident,owner,day,author or '',bool(teacher)))
    if not result.rowcount: return reply(403,error='삭제 권한이 없습니다.')


def like_comment(c, owner, day, author, data, reply):
    ident=data.get('id')
    liked=data.get('liked')
    if not isinstance(ident,str) or type(liked) is not bool:
        return reply(400,error='댓글을 확인해 주세요.')
    if not c.execute('SELECT 1 FROM diary_comments WHERE id=? AND post_owner=? AND day=?',(ident,owner,day)).fetchone():
        return reply(404,error='댓글을 찾을 수 없습니다.')
    if liked:
        c.execute('INSERT OR IGNORE INTO diary_comment_likes VALUES(?,?)',(ident,author))
    else:
        c.execute('DELETE FROM diary_comment_likes WHERE comment_id=? AND owner=?',(ident,author))


def add_comment(c, owner, day, author, data, now, reply):
    value=data.get('text')
    if not isinstance(value,str) or not 1<=len(value.strip())<=1000:
        return reply(400,error='댓글을 1–1000자로 작성해 주세요.')
    if c.execute('SELECT COUNT(*) FROM diary_comments WHERE author=? AND substr(created,1,10)=?',(author,now().date().isoformat())).fetchone()[0]>=50:
        return reply(429,error='오늘의 댓글 작성 한도에 도달했습니다.')
    if c.execute('SELECT COUNT(*) FROM diary_comments WHERE post_owner=? AND day=?',(owner,day)).fetchone()[0]>=500:
        return reply(409,error='이 게시글의 댓글 한도에 도달했습니다.')
    parent=data.get('parent')
    if parent is not None and (not isinstance(parent,str) or not c.execute("""SELECT 1 FROM diary_comments WHERE id=? AND post_owner=? AND day=?
            AND NOT EXISTS(SELECT 1 FROM diary_comment_replies r WHERE r.comment_id=diary_comments.id)""",(parent,owner,day)).fetchone()):
        return reply(404,error='이미 삭제된 댓글이에요.')
    ident=uuid.uuid4().hex
    c.execute('INSERT INTO diary_comments VALUES(?,?,?,?,?,?)',(ident,owner,day,author,value.strip(),now().isoformat()))
    if parent:
        c.execute('INSERT INTO diary_comment_replies VALUES(?,?)',(ident,parent))


def mutate_comment(c, owner, day, author, teacher, action, data, now, reply):
    if action == 'delete':
        return delete_comment(c, owner, day, author, teacher, data, reply)
    if action == 'like' and author:
        return like_comment(c, owner, day, author, data, reply)
    if action == 'add' and author:
        return add_comment(c, owner, day, author, data, now, reply)
    return reply(400, error='잘못된 요청입니다.')


def register_diary_comments(app, db, diary_owner, teacher_allowed, teacher_display_name,
                            teacher_owner, now, reply, author_photos=lambda c,owners: {}):
    @app.get('/api/diary/community/comment-photo')
    def diary_comment_photo():
        # Profile photos stay with signed-in members, even on a fully public post.
        viewer,key,photo=diary_owner(),request.args.get('post',''),None
        if viewer and re.fullmatch(r'[0-9a-f]{64}',key):
            with db() as c:
                schema(c)
                post=visible_post(c,key,now().date().isoformat(),teacher_owner,viewer=viewer)
                row=c.execute('SELECT author FROM diary_comments WHERE id=? AND post_owner=? AND day=?',
                              (request.args.get('comment',''),post['owner'],post['day'])).fetchone() if post else None
                photo=author_photos(c,[row['author']]).get(row['author']) if row else None
        if not photo:
            return reply(404,error='이미지가 없습니다.')
        return Response(base64.b64decode(photo.partition(',')[2]),mimetype='image/jpeg',headers={
            'Cache-Control':PRIVATE_CACHE,'X-Content-Type-Options':'nosniff','Cross-Origin-Resource-Policy':'same-origin'})

    @app.route('/api/diary/community/comments',methods=['GET','POST'])
    def diary_comments():
        teacher=teacher_allowed()
        author=diary_owner()
        data=request.get_json(silent=True) if request.method=='POST' else request.args
        if data is None or not hasattr(data,'get'):
            return reply(400,error='잘못된 요청입니다.')
        key=data.get('post')
        if not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{64}',key):
            return reply(400,error='게시글을 확인해 주세요.')
        if request.method=='POST' and not author and not teacher:
            return reply(403,error='회원 로그인 후 이용해 주세요.')
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE' if request.method=='POST' else 'BEGIN')
            post=visible_post(c,key,now().date().isoformat(),teacher_owner,viewer=author)
            if not post:
                return reply(404,error='게시글을 볼 수 없습니다.')
            owner,day=post['owner'],post['day']
            if request.method=='POST':
                action=data.get('action','add')
                failure = mutate_comment(c, owner, day, author, teacher, action, data, now, reply)
                if failure is not None:
                    return failure
                c.commit()
            labels=diary_display_names(c, teacher_display_name, teacher_owner)
            real_names=nickname_owners(c) if teacher else {}
            comments=[]
            rows=c.execute("""SELECT dc.id,dc.author,dc.text,dc.created,
                (SELECT r.parent_id FROM diary_comment_replies r WHERE r.comment_id=dc.id) AS parent,
                (SELECT COUNT(*) FROM diary_comment_likes l WHERE l.comment_id=dc.id) AS likes,
                EXISTS(SELECT 1 FROM diary_comment_likes l WHERE l.comment_id=dc.id AND l.owner=?) AS liked
                FROM diary_comments dc WHERE dc.post_owner=? AND dc.day=?
                AND (? OR NOT EXISTS(SELECT 1 FROM diary_member_comments mc WHERE mc.comment_id=dc.id))
                ORDER BY dc.created DESC,dc.id DESC""",
                (author or '',owner,day,bool(author))).fetchall()
            photos=author_photos(c,{row['author'] for row in rows}) if author and rows else {}
            faces,shown={},{row['id'] for row in rows}
            for row in rows:
                if photos.get(row['author']):
                    faces.setdefault(row['author'],f"/api/diary/community/comment-photo?post={key}&comment={row['id']}")
                comments.append(comment_item(row, author, labels.get(row['author'], 'Member'),
                                             moderator=teacher))
                # Whoever may read the post may read a reply, but never learn of a hidden comment above it.
                comments[-1].update(parent=row['parent'] if row['parent'] in shown else None,
                                    photo=faces.get(row['author']),owner=row['author']==owner)
                if row['author'] in real_names:
                    comments[-1]['real_name']=real_names[row['author']]
            if len(comments)>3:
                comments.sort(key=lambda x:x['likes'],reverse=True)
            return reply(comments=comments,can_comment=bool(author))
