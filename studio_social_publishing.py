import base64
import json
import re
import time
from io import BytesIO

from PIL import Image
from flask import jsonify

import studio_request_context as context
import studio_settings as settings
import studio_social_media as social_media
from studio_attachment_files import stored_file
from studio_request_context import body, error


def social_buffer(channel,caption,media,kind,mode,due,title="",ai_generated=False):
    key=social_media.social_env('BUFFER_API_KEY'); org=social_media.social_env('BUFFER_ORGANIZATION_ID')
    headers={'Authorization':'Bearer '+key}
    assets=[]
    if media:
        b64=lambda x:base64.b64encode(x.encode()).decode()
        filename='blissful.'+('mp4' if kind=='video' else 'png')
        asset=social_media.social_http('https://uploads.buffer.com/uploads',media,{**headers,'Tus-Resumable':'1.0.0','Content-Type':'application/offset+octet-stream','Upload-Length':str(len(media)),'Upload-Metadata':'filename '+b64(filename)+',organizationId '+b64(org)})
        if asset.get('status')!='ready' or not asset.get('id'): raise ValueError('Buffer media was not ready.')
        assets=[{kind:{'id':asset['id']}}]
    inp=dict(channelId=social_media.social_env('BUFFER_'+channel.upper()+'_CHANNEL_ID'),text=caption,assets=assets,schedulingType='automatic',mode=mode,needsApproval=False,tagIds=[])
    if due: inp['dueAt']=due
    if channel=='facebook': inp['metadata']={'facebook':{'type':'reel' if kind=='video' else 'post'}}
    if channel=='googlebusiness': inp['metadata']={'google':{'type':'whats_new'}}
    if channel=='instagram': inp['metadata']={'instagram':{'type':'reel' if kind=='video' else 'post','shouldShareToFeed':True}}
    if channel=='youtube': inp['metadata']={'youtube':{'title':str(title)[:100],'categoryId':'27','privacy':'public','madeForKids':False,'isAiGenerated':bool(ai_generated)}}
    if channel=='tiktok': inp['metadata']={'tiktok':{'isBrandOrganic':True,'isAiGenerated':bool(ai_generated)}}
    q='mutation($input: CreatePostInput!){createPost(input:$input){... on PostActionSuccess{post{id dueAt status}} ... on MutationError{message}}}'
    res=social_media.social_http('https://api.buffer.com',json.dumps({'query':q,'variables':{'input':inp}}).encode(),{**headers,'Content-Type':'application/json'})
    p=(res.get('data') or {}).get('createPost') or {}
    if not p.get('post'): raise ValueError('Buffer did not accept the post. Check your Buffer account and channel settings.')
    return {'id':p['post']['id'],'status':p['post'].get('status','accepted'),'due_at':p['post'].get('dueAt')}


REGULAR_SOCIAL_CHANNELS=('instagram','facebook','tiktok','youtube','googlebusiness')
REGULAR_CAPTION_LIMITS={'instagram':2200,'facebook':5000,'tiktok':2200,'youtube':5000,'googlebusiness':1500}


def regular_social_post(page,ident):
    if page not in ('daily','board') or not isinstance(ident,str) or not ident or len(ident)>100: raise ValueError('Invalid post.')
    with context.db(settings.DB) as c:
        if page=='daily':
            row=c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'",(ident,)).fetchone()
            post=json.loads(row['payload']) if row else None
            if not post or post.get('published') is not True or post.get('shareable') is not True: raise ValueError('공개 및 공유 허용된 게시글만 SNS에 발행할 수 있습니다.')
            if post.get('slides'): post['slide_image']=base64.b64encode(stored_file(c,post['slides'][0]['id'])['data']).decode('ascii')
        else:
            row=c.execute("SELECT title,content,rich,attachment FROM board_posts WHERE id=? AND visibility='public' AND shareable=1 AND (author_id IS NULL OR author_id='')",(ident,)).fetchone()
            if not row: raise ValueError('관리자가 작성한 전체 공개 및 공유 허용 게시글만 발행할 수 있습니다.')
            post=dict(row); post['attachment']=json.loads(post['attachment']) if post.get('attachment') else None
        key='board:'+ident if page=='board' else ident
        row=c.execute('SELECT media FROM studio_post_videos WHERE post_id=?',(key,)).fetchone()
        video=row['media'] if row else None
    return post,key,video


def regular_social_image(post):
    candidates=[post.get('slide_image')]
    cards=post.get('cards') or []
    if cards and isinstance(cards[0],dict): candidates.append(cards[0].get('image'))
    rich=post.get('rich') or ''
    for match in re.finditer(r'data:image/(?:png|jpeg|webp|gif);base64,([A-Za-z0-9+/=]+)',rich):
        candidates.append(match.group(1)); break
    att=post.get('attachment') or {}
    if isinstance(att,dict) and str(att.get('name','')).lower().endswith(('.png','.jpg','.jpeg')): candidates.append(att.get('data'))
    for value in candidates:
        if not isinstance(value,str) or len(value)>4300000: continue
        try:
            if value.startswith('data:image/'): value=value.split(',',1)[1]
            raw=base64.b64decode(value,validate=True)
            with Image.open(BytesIO(raw)) as im:
                if im.width*im.height>16000000 or min(im.size)<250: continue
                im=im.convert('RGB'); im.thumbnail((1920,1920))
                out=BytesIO(); im.save(out,format='PNG')
                data=out.getvalue()
                if 10000<=len(data)<=10000000: return data
        except (ValueError,OSError,Image.DecompressionBombError): continue
    return None


def regular_social_media(channel,image,video):
    if channel=='googlebusiness': return ('image',image) if image else ('',None)
    if channel=='youtube': return ('video',video) if video else (None,None)
    if video: return 'video',video
    if image: return 'image',image
    return ('',None) if channel=='facebook' else (None,None)


def regular_social_channels():
    connected=bool(social_media.social_env('BUFFER_API_KEY') and social_media.social_env('BUFFER_ORGANIZATION_ID'))
    return {ch:connected and bool(social_media.social_env('BUFFER_'+ch.upper()+'_CHANNEL_ID')) for ch in REGULAR_SOCIAL_CHANNELS}


def regular_publication_table(c):
    c.execute('CREATE TABLE IF NOT EXISTS social_publications(post_id TEXT NOT NULL,channel TEXT NOT NULL,status TEXT NOT NULL,remote_id TEXT,created REAL NOT NULL,PRIMARY KEY(post_id,channel))')


def register_routes(app):
    @app.post('/api/admin/post-social/options')
    def regular_social_options():
        if not social_media.social_enabled(): return error('Administrator only.',403)
        try:
            x=body(); post,key,video=regular_social_post(x.get('page'),x.get('id')); image=regular_social_image(post)
            with context.db(settings.DB) as c:
                regular_publication_table(c); submitted={r['channel']:r['status'] for r in c.execute('SELECT channel,status FROM social_publications WHERE post_id=?',(key,))}
            configured=regular_social_channels()
            return jsonify(channels={ch:dict(configured=configured[ch],kind=regular_social_media(ch,image,video)[0],submitted=submitted.get(ch)) for ch in REGULAR_SOCIAL_CHANNELS},publishing_allowed=social_media.social_publish_enabled(),publishing_blockers=social_media.social_publish_blockers())
        except (ValueError,TypeError,KeyError) as e: return error(str(e))

    @app.post('/api/admin/post-social/publish')
    def regular_social_publish():
        if not social_media.social_publish_enabled(): return error('SNS 발행은 공개 운영 서버에서만 가능합니다.',403)
        try:
            x=body(); channel=x.get('channel'); caption=x.get('caption')
            if channel not in REGULAR_SOCIAL_CHANNELS or not regular_social_channels()[channel]: raise ValueError('먼저 Buffer 채널을 연결하세요.')
            if not isinstance(caption,str) or not caption.strip() or len(caption)>REGULAR_CAPTION_LIMITS[channel]: raise ValueError('게시글 설명 길이를 확인하세요.')
            post,key,video=regular_social_post(x.get('page'),x.get('id')); image=regular_social_image(post); kind,media=regular_social_media(channel,image,video)
            if kind is None: raise ValueError('이 채널에 필요한 이미지 또는 MP4 영상이 없습니다.')
            with context.db(settings.DB) as c:
                regular_publication_table(c)
                if not c.execute('INSERT OR IGNORE INTO social_publications VALUES(?,?,?,?,?)',(key,channel,'sending',None,time.time())).rowcount: return error('이미 접수되었거나 확인 중입니다. Buffer에서 확인하세요.',409)
            try:
                result=social_buffer(channel,caption,media,kind,'shareNow',None,post['title'],x.get('ai_generated') is True)
            except Exception:
                with context.db(settings.DB) as c: c.execute("UPDATE social_publications SET status='check_external' WHERE post_id=? AND channel=?",(key,channel))
                return error('Buffer 접수 여부를 확인할 수 없습니다. 중복 발행 방지를 위해 Buffer에서 먼저 확인하세요.',502)
            with context.db(settings.DB) as c: c.execute('UPDATE social_publications SET status=?,remote_id=? WHERE post_id=? AND channel=?',('accepted',result['id'],key,channel))
            return jsonify(result)
        except (ValueError,TypeError,KeyError) as e: return error(str(e))
