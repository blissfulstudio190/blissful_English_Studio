import json
import secrets
import time

from flask import jsonify, request, session

from studio_board import board_post_access, daily_comment_access
import studio_notice_visibility as notice_visibility
import studio_request_context as context
import studio_social_media as social_media
import studio_teacher_profile as teacher_profile
from studio_board import attach_discussion, comments_for_posts, saved_post_ids, thanks_for_posts
from studio_attachment_files import chosen_attachment
from studio_items import studio_text
from studio_markup import clean_rich
from studio_request_context import auth, body, error, review_request, teacher_required


def board_list():
    with context.db() as c:
        account=context.student(c)
        teacher = auth()
        member = bool(teacher or (account and not account['guest_trial']))
        saved = saved_post_ids(c, account['id']) if account else set()
        visibility = ''
        if not teacher:
            visibility = "WHERE visibility IN ('public','members')" if member else "WHERE visibility='public'"
        posts = []
        for row in c.execute(f"""SELECT p.*, EXISTS(SELECT 1 FROM studio_post_videos
                                      WHERE post_id='board:' || p.id) AS studio_video
                                  FROM board_posts p {visibility} ORDER BY pinned DESC,created DESC,id DESC"""):
            post = dict(row)
            author = post.pop('author_id', None)
            post.update(studio_video=bool(post['studio_video']), mine=bool(account and not account['guest_trial'] and author==account['id']),
                        studio_authored=not bool(author), attachment=json.loads(post['attachment']) if post['attachment'] else None,
                        scrapped=post['id'] in saved)
            posts.append(post)
        attach_discussion(c, posts, account, teacher_profile.teacher_identity(c) if member and posts else None, real_names=teacher)
        return jsonify(posts=posts)


def comment_rows(c,post_key,account):
    return comments_for_posts(c, [post_key], account['id'] if account else None, teacher_profile.teacher_identity(c))[post_key]


def register_routes(app):
    app.get('/api/board')(board_list)

    @app.post('/api/daily-beatitudes/thanks',defaults={'daily':True})
    @app.post('/api/board/thanks')
    def post_thanks(daily=False):
        try: x=body(); post=studio_text(x,'post_id',100)
        except ValueError as e: return error(str(e))
        selected=x.get('thanked')
        if type(selected) is not bool: return error('Invalid reaction.')
        if context.throttled('post-thanks'): return error('잠시 후 다시 시도해 주세요.',429)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if auth() or not account or account['guest_trial'] or review_request() or session.get('review_scope'): return error('회원 로그인이 필요합니다.',403)
            if not (daily_comment_access(c,post) if daily else board_post_access(c,post)): return error('Post not found.',404)
            key='daily:'+post if daily else post
            if selected:
                if key not in saved_post_ids(c, account['id']): return error('먼저 게시글을 스크랩해 주세요.',403)
                c.execute('INSERT OR IGNORE INTO post_thanks(post_key,student_id) VALUES(?,?)',(key,account['id']))
            else:
                c.execute('DELETE FROM post_thanks WHERE post_key=? AND student_id=?',(key,account['id']))
            result = thanks_for_posts(c, [key], account['id'])[key]
            c.commit()
            return jsonify(**result)

    @app.post('/api/daily-beatitudes/comment/like',defaults={'daily':True})
    @app.post('/api/board/comment/like')
    def comment_like(daily=False):
        try: x=body()
        except ValueError as e: return error(str(e))
        ident=x.get('id'); liked=x.get('liked')
        if not isinstance(ident,str) or type(liked) is not bool: return error('Invalid like.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            a=context.student(c)
            if not a or a['guest_trial'] or review_request(): return error('Member sign-in required.',403)
            r=c.execute('SELECT post_id FROM board_comments WHERE id=?',(ident,)).fetchone()
            if not r or r['post_id'].startswith('daily:')!=daily: return error('Comment not found.',404)
            if daily:
                if not daily_comment_access(c,r['post_id'][6:]): return error('Comment not found.',404)
            elif not board_post_access(c,r['post_id']): return error('Comment not found.',404)
            if liked: c.execute('INSERT OR IGNORE INTO board_comment_likes VALUES(?,?)',(ident,a['id']))
            else: c.execute('DELETE FROM board_comment_likes WHERE comment_id=? AND student_id=?',(ident,a['id']))
            count=c.execute('SELECT count(*) FROM board_comment_likes WHERE comment_id=?',(ident,)).fetchone()[0]
            c.commit()
        return jsonify(liked=liked,like_count=count)

    @app.post('/api/daily-beatitudes/comment/add',defaults={'daily':True})
    @app.post('/api/board/comment/add')
    def comment_add(daily=False):
        try: x=body()
        except ValueError as e: return error(str(e))
        post=x.get('post_id'); content=x.get('content')
        if not isinstance(post,str) or not isinstance(content,str) or not content.strip() or len(content.strip())>1000: return error('Enter a comment of up to 1,000 characters.')
        with context.db() as c:
            account=context.student(c)
            if not auth() and (not account or account['guest_trial']): return error('Member sign-in required.',403)
            if context.throttled('board-comment'): return error('Too many comments. Try again in five minutes.',429)
            c.execute('BEGIN IMMEDIATE')
            if not context.student(c) and not auth(): return error('Please sign in.',401)
            if daily:
                if not daily_comment_access(c,post,auth()): return error('Post not found.',404)
            elif not board_post_access(c,post,auth()): return error('Post not found.',404)
            post_key='daily:'+post if daily else post
            parent_id=x.get('parent_id') or None
            parent=None
            if parent_id:
                if not isinstance(parent_id,str): return error('Invalid reply.')
                parent=c.execute('SELECT id,student_id,parent_id FROM board_comments WHERE id=? AND post_id=?',(parent_id,post_key)).fetchone()
                if not parent: return error('Comment not found.',404)
                if parent['parent_id']: return error('대댓글에는 답글을 달 수 없습니다.',400)
            comment_id=secrets.token_hex(16)
            owner=account['id'] if account else None
            c.execute('INSERT INTO board_comments(id,post_id,student_id,name,content,created,parent_id) VALUES(?,?,?,?,?,?,?)',(comment_id,post_key,owner,account['public_id'] if account else 'teacher',content.strip(),context.now().timestamp(),parent_id))
            if parent and parent['student_id'] and parent['student_id']!=owner:
                recipient=parent['student_id']
                if c.execute('SELECT 1 FROM students WHERE id=?',(recipient,)).fetchone():
                    c.execute('INSERT OR IGNORE INTO content_notification_events VALUES(?,?,?,?,?)',('content:comment_reply_notice:'+comment_id+':'+recipient,'comment_reply_notice',recipient,comment_id,time.time()))
            c.commit()
        return jsonify(ok=True)

    @app.post('/api/daily-beatitudes/comment/delete',defaults={'daily':True})
    @app.post('/api/board/comment/delete')
    def comment_delete(daily=False):
        try: x=body()
        except ValueError as e: return error(str(e))
        ident=x.get('id')
        if not isinstance(ident,str): return error('Invalid comment.')
        with context.db() as c:
            account=context.student(c)
            if not auth() and (not account or account['guest_trial']): return error('Member sign-in required.',403)
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT student_id,post_id FROM board_comments WHERE id=?',(ident,)).fetchone()
            if not r or r['post_id'].startswith('daily:')!=daily: return error('Comment not found.',404)
            if daily and not daily_comment_access(c,r['post_id'][6:],auth()): return error('Comment not found.',404)
            if not daily and not board_post_access(c,r['post_id'],auth()): return error('Comment not found.',404)
            if not auth() and (not account or r['student_id']!=account['id']): return error('You can only delete your own comments.',403)
            c.execute('DELETE FROM board_comments WHERE id=?',(ident,));c.commit()
        return jsonify(ok=True)

    @app.post('/api/admin/board/save')
    @teacher_required('Admin access required.')
    def board_save():
        request.max_content_length=34*1024*1024
        try: x=body(); video=social_media.regular_video_input(x)
        except ValueError as e: return error(str(e))
        title=x.get('title'); content=x.get('content'); category=x.get('category'); ident=x.get('id',''); pinned=x.get('pinned',False)
        if not isinstance(title,str) or not isinstance(content,str) or not isinstance(ident,str) or not isinstance(pinned,bool) or category not in ('Notice','Lesson materials','English tips','General'):
            return error('Invalid post.')
        title=title.strip(); content=content.strip()
        if not title or len(title)>120 or not content or len(content)>3000: return error('Enter a title (up to 120 characters) and post (up to 3,000 characters).')
        visibility=x.get('visibility','public'); shareable=x.get('shareable',True)
        if visibility not in ('public','members','private') or type(shareable) is not bool: return error('Invalid visibility or sharing setting.')
        if visibility=='private': shareable=False
        try: rich=clean_rich(x.get('rich'))
        except (ValueError,TypeError) as e: return error(str(e))
        t=context.now().timestamp()
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            old=c.execute('SELECT visibility,attachment FROM board_posts WHERE id=?',(ident,)).fetchone() if ident else None
            try: attachment=chosen_attachment(c,x,json.loads(old['attachment']) if old and old['attachment'] else None)
            except (ValueError,TypeError) as e: return error(str(e))
            if ident:
                r=c.execute('UPDATE board_posts SET title=?,content=?,category=?,pinned=?,updated=?,visibility=?,shareable=?,rich=?,attachment=? WHERE id=?',(title,content,category,int(pinned),t,visibility,int(shareable),rich,json.dumps(attachment) if attachment else None,ident))
                if not r.rowcount: return error('Post not found.',404)
                if old and old['visibility']=='private' and visibility!='private': notice_visibility.queue_content_notification(c,'student_board_notice',ident)
            else:
                ident=secrets.token_hex(16)
                c.execute('INSERT INTO board_posts(id,title,content,category,pinned,created,updated,visibility,shareable,rich,attachment) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,title,content,category,int(pinned),t,t,visibility,int(shareable),rich,json.dumps(attachment) if attachment else None))
                if visibility!='private': notice_visibility.queue_content_notification(c,'student_board_notice',ident)
            if video is not None: social_media.regular_store_video(c,'board',ident,video)
            c.commit()
        return jsonify(ok=True,id=ident)

    @app.post('/api/admin/board/delete')
    @teacher_required('Admin access required.')
    def board_delete():
        try: x=body()
        except ValueError as e: return error(str(e))
        ident=x.get('id')
        if not isinstance(ident,str) or not ident: return error('Invalid post.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('DELETE FROM board_posts WHERE id=?',(ident,))
            if not r.rowcount: return error('Post not found.',404)
            c.execute('DELETE FROM board_comments WHERE post_id=?',(ident,));c.execute('DELETE FROM studio_post_videos WHERE post_id=?',('board:'+ident,));c.commit()
        return jsonify(ok=True)
