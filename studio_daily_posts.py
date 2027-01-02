import re
from urllib.parse import urlsplit

from flask import jsonify, request

import studio_notice_visibility as notice_visibility
import studio_pdf_study as pdf_study
import studio_request_context as context
import studio_slide_captions as slide_captions
import studio_social_media as social_media
import studio_teacher_profile as teacher_profile
import studio_toofish_stats as toofish_stats
from studio_board import attach_discussion, saved_post_ids
from studio_attachment_files import chosen_attachment
from studio_journal_tracks import valid_music
from studio_post_slides import chosen_slides, next_episodes, noted_slides, post_series, quiz_levels, saved_slide_ids
from studio_http import private_json
from studio_items import studio_read, studio_save, studio_text
from studio_markup import clean_rich
from studio_request_context import auth, body, error, teacher_required


# Public marketing content is isolated from member-only board posts and private notes.
DAILY_SOURCES = ('Instagram','YouTube','TikTok','직접 작성')
DAILY_CATEGORIES = ('Daily Quotes', 'Daily English', 'Business English', 'Movie English', 'Book Recommendations (책과 함께 커피한잔)', 'Studio news')


def daily_url(source, value):
    if source=='직접 작성': return ''
    from urllib.parse import parse_qs
    try:
        u=urlsplit(value); host=(u.hostname or '').lower(); parts=[p for p in u.path.split('/') if p]
        if u.scheme!='https' or u.username or u.password or u.port: raise ValueError()
        if source=='YouTube':
            kind=parts[0] if parts else ''; ident=''
            if host=='youtu.be': ident=kind
            elif host in ('youtube.com','www.youtube.com','m.youtube.com'):
                if kind=='watch': ident=parse_qs(u.query).get('v',[''])[0]
                elif kind in ('shorts','embed','live') and len(parts)>1: ident=parts[1]
            if re.fullmatch(r'[A-Za-z0-9_-]{11}',ident): return 'https://www.youtube.com/'+('shorts/'+ident if kind=='shorts' else 'watch?v='+ident)
        elif source=='Instagram' and host in ('instagram.com','www.instagram.com') and len(parts)>=2 and parts[0] in ('p','reel','reels','tv') and re.fullmatch(r'[A-Za-z0-9_-]{3,80}',parts[1]):
            return 'https://www.instagram.com/'+('reel' if parts[0]=='reels' else parts[0])+'/'+parts[1]+'/'
        elif source=='TikTok' and host in ('tiktok.com','www.tiktok.com','m.tiktok.com') and len(parts)>=3 and re.fullmatch(r'@[A-Za-z0-9._]+',parts[0]) and parts[1]=='video' and re.fullmatch(r'[0-9]{5,30}',parts[2]):
            return 'https://www.tiktok.com/'+'/'.join(parts[:3])
    except (ValueError,TypeError): pass
    raise ValueError('지원하는 SNS의 전체 HTTPS 게시물 URL을 입력해 주세요.')


def daily_public_fields(r):
    return {**{k:r.get(k) for k in ('id','source','category','url','title','expression','content','published','cta','created','rich','attachment')},'shareable':r.get('shareable',True),'promotion':r.get('promotion',False),'cards':r.get('cards',[]),'slides':r.get('slides',[]),'pdf_cuts':(r.get('pdf_study') or {}).get('cuts') or [],'series':r.get('series') or '','episode':r.get('episode'),'music':r.get('music'),'studio_video':bool(r.get('studio_video'))}


def daily_author(c, photo):
    """Toofish is the board; the studio's own profile wrote the post. A visitor sees the name without the photo."""
    teacher = teacher_profile.teacher_identity(c)
    return dict(username=teacher['username'], avatar=teacher['avatar'] if photo else None)


def register_routes(app):
    @app.get('/api/daily-beatitudes')
    def daily_public():
        with context.db() as c:
            account=context.student(c)
            saved=saved_post_ids(c, account['id']) if account and not account['guest_trial'] else set()
            cuts=saved_slide_ids(c, account['id']) if account and not account['guest_trial'] else set()
            posts = [dict(daily_public_fields(row), scrapped='daily:' + row['id'] in saved,
                          scrapped_slides=[s['id'] for s in row.get('slides') or [] if s['id'] in cuts])
                     for row in studio_read(c, 'daily_marketing', 'public_marketing') if row.get('published') is True]
            following = next_episodes(posts)
            for post in posts: post['next_episode'] = following[post['id']]['id'] if post['id'] in following else None
            member = auth() or (account and not account['guest_trial'])
            attach_discussion(c, posts, account, teacher_profile.teacher_identity(c) if member and posts else None, prefix='daily:', real_names=auth())
            return jsonify(posts=posts, author=daily_author(c, bool(member)))

    @app.post('/api/daily-beatitudes/view')
    def daily_view():
        try: ident=studio_text(body(),'post_id',100)
        except ValueError as e: return error(str(e))
        # Keep administration, review and opted-out browsers out of the aggregates.
        if auth() or context.in_review_scope() or request.cookies.get('blissful_analytics_excluded') == '1':
            return jsonify(ok=True)
        if context.throttled('toofish-post-view', limit=120):
            return error('Too many views.',429)
        with context.db() as c:
            if not toofish_stats.record_view(c, ident):
                return error('Post not found.',404)
        return jsonify(ok=True)

    @app.get('/api/admin/daily-beatitudes')
    @teacher_required('Admin access required.')
    def daily_admin():
        with context.db() as c:
            posts = [dict(daily_public_fields(row), quiz=row.get('quiz')) for row in studio_read(c, 'daily_marketing', 'public_marketing')]
            # Drafts are never the next episode, so the teacher sees the same order as the readers.
            following = next_episodes([post for post in posts if post['published'] is True])
            for post in posts: post['next_episode'] = following[post['id']]['id'] if post['id'] in following else None
            attach_discussion(c, posts, None, teacher_profile.teacher_identity(c) if posts else None, prefix='daily:', real_names=True)
            toofish_stats.attach(c, posts)
            return jsonify(posts=posts, author=daily_author(c, True))

    @app.post('/api/admin/lesson-page')
    @teacher_required('Admin access required.')
    def lesson_page():
        if context.in_review_scope(): return error('Unavailable in review mode.',403)
        try:
            with context.db() as c: return private_json(**pdf_study.lesson_page(c,body()))
        except TimeoutError: return error('잠시 후 다시 시도해 주세요.',503)
        except (ValueError,TypeError,OSError): return error('PDF를 열 수 없어요. 파일을 확인해 주세요.')

    @app.post('/api/admin/daily-beatitudes/save')
    @teacher_required('Admin access required.')
    def daily_save():
        request.max_content_length=34*1024*1024
        try:
            x=body(); video=social_media.regular_video_input(x); source=x.get('source'); category=x.get('category'); ident=studio_text(x,'id',100,False)
            if source not in DAILY_SOURCES or category not in DAILY_CATEGORIES or type(x.get('published')) is not bool or type(x.get('cta')) is not bool: raise ValueError('Invalid post.')
            payload=dict(source=source,category=category,url=daily_url(source,studio_text(x,'url',1000,False)),title=studio_text(x,'title',120),expression=studio_text(x,'expression',250,False),content=studio_text(x,'content',6000),published=x['published'],cta=x['cta'],rich=clean_rich(x.get('rich')),shareable=x.get('shareable',True))
            if x.get('music') is not None and not valid_music(x['music']): raise ValueError('배경음악을 다시 선택해 주세요.')
            if type(payload['shareable']) is not bool or type(x.get('promotion',False)) is not bool: raise ValueError('Invalid sharing setting.')
            payload['promotion']=x.get('promotion',False)
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if ident and not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone(): return error('Post not found.',404)
                old=next((r for r in studio_read(c,'daily_marketing','public_marketing') if r['id']==ident),None) if ident else None
                payload['attachment']=chosen_attachment(c,x,(old or {}).get('attachment'))
                payload['music']=x['music'] if 'music' in x else (old or {}).get('music')
                payload['slides']=chosen_slides(c,x,(old or {}).get('slides'))
                payload['pdf_study']=pdf_study.saved_study(x,payload,old or {})
                # Without pictures the editor's lines are the passages of the PDF.
                if payload['slides'] or not pdf_study.pdf_key(payload): payload['slides']=noted_slides(payload['slides'],x.get('slide_notes'))
                payload.update(post_series(x,old or {}))
                payload['quiz']=quiz_levels(x,pdf_study.post_cuts(payload),old or {})
                if old and old.get('cards'): payload['cards']=old['cards']
                if video is not None: payload['studio_video']=bool(video)
                elif old and old.get('studio_video'): payload['studio_video']=True
                was_published=bool(old and (old.get('notification_published') or old.get('published')))
                payload['notification_published']=was_published or payload['published']
                ident=studio_save(c,'daily_marketing','public_marketing',payload,ident or None)
                if video is not None: social_media.regular_store_video(c,'daily',ident,video)
                if payload['published'] and not was_published:
                    notice_visibility.queue_content_notification(c,'beatitudes_notice',ident)
                    if payload['promotion']: notice_visibility.queue_content_notification(c,'promotion_notice',ident)
                c.commit()
            # The post is already public; its empty cuts are written a little later.
            drafting=len(slide_captions.unread(payload)) if slide_captions.enabled() and not context.in_review_scope() else 0
            reading=slide_captions.enabled() and not context.in_review_scope() and pdf_study.waiting(payload)
            if drafting or reading or (payload['published'] and slide_captions.enabled() and context.is_live_member_environment()): slide_captions.wake()
            return jsonify(ok=True,id=ident,drafting=drafting,reading=reading)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))

    @app.post('/api/admin/daily-beatitudes/delete')
    @teacher_required('Admin access required.')
    def daily_delete():
        try: ident=studio_text(body(),'id',100)
        except (ValueError,TypeError) as e: return error(str(e))
        with context.db() as c:
            r=c.execute("DELETE FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,))
            if not r.rowcount: return error('Post not found.',404)
            c.execute('DELETE FROM board_comments WHERE post_id=?',('daily:'+ident,));c.execute('DELETE FROM studio_post_videos WHERE post_id=?',(ident,));c.commit()
        return jsonify(ok=True)
