import base64
import json
import os
import re
from io import BytesIO
from urllib.request import Request, urlopen

from flask import jsonify, session

import studio_request_context as context
import studio_settings as settings
from studio_request_context import auth, error, review_request


# Content Studio: explicitly authorized public-content publishing only.
def social_env(name): return os.environ.get(name,'').strip()


def social_enabled(): return auth() and not review_request()


def social_publish_enabled(): return social_enabled() and not settings.REVIEW_MODE and not settings.STAGING and settings.PUBLIC


def social_publish_blockers():
    reasons=[]
    if settings.REVIEW_MODE: reasons.append('REVIEW_MODE=1')
    if settings.STAGING: reasons.append('Staging mode is active')
    if not settings.PUBLIC: reasons.append('PUBLIC_DEPLOYMENT is not enabled')
    return reasons


def social_http(url,data,headers,timeout=50):
    with urlopen(Request(url,data=data,headers=headers,method='POST'),timeout=timeout) as r:
        return json.loads(r.read(1024*1024))


REGULAR_VIDEO_LIMIT=20*1024*1024


def regular_video_input(x):
    if 'post_video' not in x: return None
    value=x['post_video']
    if not isinstance(value,str) or len(value)>4*((REGULAR_VIDEO_LIMIT+2)//3): raise ValueError('MP4 영상은 최대 20 MB입니다.')
    raw=base64.b64decode(value,validate=True) if value else b''
    if raw and (not 16<len(raw)<=REGULAR_VIDEO_LIMIT or raw[4:8]!=b'ftyp'): raise ValueError('20 MB 이하 MP4 영상을 선택하세요.')
    return raw


def regular_store_video(c,page,ident,raw):
    key='board:'+ident if page=='board' else ident
    if raw: c.execute('INSERT OR REPLACE INTO studio_post_videos VALUES(?,?)',(key,raw))
    else: c.execute('DELETE FROM studio_post_videos WHERE post_id=?',(key,))


def register_routes(app):
    @app.get('/api/social-share/config')
    def social_share_config():
        # JavaScript app key is intentionally public; never expose REST API or admin keys.
        key=social_env('KAKAO_JAVASCRIPT_KEY')
        return jsonify(kakao_key=key if re.fullmatch(r'[a-fA-F0-9]{32}',key) else '')

    @app.get('/api/studio/board-video/<ident>')
    def studio_board_video(ident):
        if review_request() or session.get('review_scope') or len(ident)>100: return error('Not found.',404)
        with context.db(settings.DB) as c:
            row=c.execute('SELECT visibility FROM board_posts WHERE id=?',(ident,)).fetchone()
            if not row: return error('Not found.',404)
            account=context.student(c)
            if not (auth() or row['visibility']=='public' or (row['visibility']=='members' and account and not account['guest_trial'])): return error('Not found.',404)
            video=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',('board:'+ident,)).fetchone()
            if not video: return error('Not found.',404)
            from flask import send_file
            resp=send_file(BytesIO(video['media']),mimetype='video/mp4',conditional=True,max_age=0)
            resp.headers['Cache-Control']='private, no-store'; return resp

    @app.get('/api/studio/content-video/<ident>')
    def studio_content_video(ident):
        if review_request() or session.get('review_scope') or len(ident)>100: return error('Not found.',404)
        with context.db(settings.DB) as c:
            row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone()
            if not row: return error('Not found.',404)
            payload=json.loads(row['payload'])
            if not payload.get('studio_video') or not (auth() or payload.get('published') is True): return error('Not found.',404)
            video=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',(ident,)).fetchone()
            if not video: return error('Not found.',404)
            from flask import send_file
            resp=send_file(BytesIO(video['media']),mimetype='video/mp4',conditional=True,max_age=0)
            resp.headers['Cache-Control']='private, no-store'; return resp
