"""Audience-filtered journal feeds and legacy direct shares, excluding private feedback."""
import hashlib
import re
from flask import request
import studio_settings as settings
from studio_diary_design import read_published_card
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_sharing import MEMBER_POST, set_visibility
from studio_journal_tracks import music_clip


TEACHER_DIARY_OWNER = "__studio_teacher_private_diary__"
SEARCH_POLICY = "public-search-v1"
# One visibility filter for feed, individual access, and search projections.
_ELIGIBLE_POST = """(u.id IS NOT NULL OR d.owner=?) AND substr(d.day,1,10)<=?
    AND length(trim(d.original))>0"""
PUBLIC_DIARY_FILTER = _ELIGIBLE_POST + " AND s.visibility='public'"
_MEMBER_FEED_FILTER = _ELIGIBLE_POST + f" AND (s.visibility='public' OR ({MEMBER_POST}))"
PUBLIC_DIARY_TEXT = """CASE WHEN EXISTS(SELECT 1 FROM diary_manual_publications m
    WHERE m.owner=d.owner AND m.day=d.day) THEN d.original
    WHEN length(trim(d.corrected))>0 THEN d.corrected ELSE d.original END"""
PUBLIC_DIARY_TITLE = "COALESCE(NULLIF(dt.title,''),CASE WHEN style.free_topic THEN 'Free writing' ELSE t.topic END)"


def feed_filter(viewer):
    return _MEMBER_FEED_FILTER if viewer else PUBLIC_DIARY_FILTER


def journal_search_available():
    return not settings.STAGING and not settings.REVIEW_MODE


def diary_display_names(c, teacher_display_name, teacher_owner):
    # Match names case-insensitively; never expose the full surname or Korean name.
    from collections import Counter
    rows=c.execute("SELECT id,english_first_name,english_last_name,english_middle_initial FROM students").fetchall()
    names={}
    for row in rows:
        first=(row['english_first_name'] or '').strip()
        last=(row['english_last_name'] or '').strip()[:1].upper()
        middle=(row['english_middle_initial'] or '').strip().upper()
        if first:
            names[row['id']]=(first,last,middle)
    first_counts=Counter(first.casefold() for first,last,middle in names.values())
    base_counts=Counter((first.casefold(),last.casefold()) for first,last,middle in names.values())
    labels={}
    for owner,(first,last,middle) in names.items():
        if first_counts[first.casefold()]==1:
            labels[owner]=first
        elif base_counts[(first.casefold(),last.casefold())]==1:
            labels[owner]=' '.join(x for x in (first,last) if x)
        else:
            labels[owner]=' '.join(x for x in (first,middle,last) if x)
    labels[teacher_owner]=teacher_display_name(c)
    return labels

def post_key(owner, day):
    return hashlib.sha256(('diary-post:'+owner+':'+day).encode()).hexdigest()

def visible_post(c, key, today, teacher_owner, *, viewer, owner=None):
    rows=c.execute(f"""SELECT d.owner,d.day,s.visibility FROM private_diary d
        JOIN diary_sharing s ON d.owner=s.owner AND d.day=s.day
        LEFT JOIN students u ON u.id=d.owner
        WHERE {feed_filter(viewer)} AND (? IS NULL OR d.owner=?)""",
        (teacher_owner,today,owner,owner))
    return next((r for r in rows if post_key(r['owner'],r['day'])==key),None)


def register_diary_community(app, db, diary_owner, teacher_allowed, teacher_display_name,
                             teacher_owner, now, reply, topic_for, image_response, valid_day):

    @app.get('/api/diary/community')
    def diary_community():
        # Publish the explicitly shared text, retaining legacy corrected posts and explicitly authored publications. Never expose private feedback or a separate original.
        today=now().date().isoformat()
        page=request.args.get('page','1')
        if not page.isdecimal() or len(page)>4 or not 1<=int(page)<=1000:
            return reply(400,error='페이지를 확인해 주세요.')
        day=request.args.get('day','')
        if day and (not valid_day(day) or day>today):
            return reply(400,error='날짜를 확인해 주세요.')
        viewer=diary_owner()
        member=bool(viewer)
        with db() as c:
            schema(c)
            rows=c.execute(f"""SELECT d.owner,d.day,{PUBLIC_DIARY_TEXT} AS corrected,s.visibility,s.shared_at,
                CASE WHEN style.share_music=1 THEN style.track END AS music_id,
                CASE WHEN style.share_music=1 THEN style.clip_start END AS music_start,
                CASE WHEN style.share_music=1 THEN style.clip_length END AS music_length,
                style.published_card, rich.before_image AS published_before, rich.after_image AS published_after,
                {PUBLIC_DIARY_TITLE} AS topic_title,
                search.post_key AS search_post_key,
                image.position AS image_position
                FROM diary_sharing s JOIN private_diary d ON d.owner=s.owner AND d.day=s.day
                LEFT JOIN students u ON u.id=s.owner
                LEFT JOIN diary_topics t ON t.day=substr(d.day,1,10)
                LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
                LEFT JOIN diary_rich_publications rp ON rp.owner=d.owner AND rp.day=d.day
                LEFT JOIN diary_rich_text rich ON rich.owner=rp.owner AND rich.day=rp.day
                LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day
                LEFT JOIN diary_search_publications search ON search.owner=d.owner AND search.day=d.day AND search.policy_revision=?
                LEFT JOIN diary_images image ON image.scope='student' AND image.owner=d.owner AND image.day=d.day
                WHERE {feed_filter(viewer)} AND (?='' OR substr(d.day,1,10)=?)
                ORDER BY s.shared_at DESC,d.day DESC,s.owner LIMIT 21 OFFSET ?""",
                (SEARCH_POLICY,teacher_owner,today,day,day,(int(page)-1)*20)).fetchall()
            labels=diary_display_names(c, teacher_display_name, teacher_owner)
            items=[]
            for row in rows[:20]:
                item=dict(row)
                owner=item.pop('owner')
                item['display_name']=labels.get(owner,'Student')
                item['can_delete']=viewer==owner
                if item['can_delete']:
                    item['edit_entry_id']=item['day']
                clip=music_clip(item.pop('music_id'),item.pop('music_start'),item.pop('music_length'))
                if clip:
                    item['music']=clip
                card = read_published_card(item.pop('published_card'))
                if card:
                    item['card_design'] = card
                before, after = item.pop('published_before'), item.pop('published_after')
                if before is not None:
                    item['journal_rich'] = [before, after]
                item['post_key']=post_key(owner,item['day'])
                search_key=item.pop('search_post_key')
                if item['visibility']=='public' and search_key==item['post_key'] and journal_search_available():
                    item['search_path']='/public/journal/'+search_key
                position = item.pop('image_position')
                if position is not None:
                    item['image_url']='/api/diary/community/image?post='+item['post_key']
                    item['image_position']=position
                item['day']=item['day'][:10]
                items.append(item)
            return reply(items=items,has_more=len(rows)>20,
                         member=member,today=today,topic=topic_for(c,day or today))


    @app.post('/api/diary/community/delete')
    def delete_public_diary():
        # Remove only the public projection; preserve the author's own journal.
        owner=diary_owner()
        if not owner:
            return reply(403,error='회원 로그인 후 이용해 주세요.')
        data=request.get_json(silent=True)
        key=data.get('post','') if isinstance(data,dict) else ''
        if not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{64}',key):
            return reply(400,error='게시글을 확인해 주세요.')
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            post=visible_post(c,key,now().date().isoformat(),teacher_owner,viewer=owner,owner=owner)
            if not post:
                return reply(404,error='삭제할 게시글이 없습니다.')
            set_visibility(c,owner,post['day'],'private',False,now)
            c.commit()
        return reply(ok=True)

    @app.get('/api/admin/diary/shared')
    def teacher_shared_diaries():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        with db() as c:
            schema(c)
            rows=c.execute("""SELECT d.owner,d.day,d.original,d.corrected,t.shared_at,
                COALESCE(NULLIF(dt.title,''),CASE WHEN style.free_topic THEN 'Free writing' ELSE topic.topic END,'') AS topic_title,
                image.position AS image_position
                FROM diary_teacher_sharing t JOIN private_diary d ON d.owner=t.owner AND d.day=t.day
                JOIN students u ON u.id=d.owner
                LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
                LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day
                LEFT JOIN diary_topics topic ON topic.day=substr(d.day,1,10)
                LEFT JOIN diary_images image ON image.scope='student' AND image.owner=d.owner AND image.day=d.day
                ORDER BY t.shared_at DESC LIMIT 366""").fetchall()
            labels=diary_display_names(c, teacher_display_name, teacher_owner)
            items=[]
            for row in rows:
                item=dict(row)
                owner=item.pop('owner')
                item['display_name']=labels.get(owner,'Student')
                position = item.pop('image_position')
                if position is not None:
                    item['image_url']='/api/admin/diary/shared/image?post='+post_key(owner,item['day'])
                    item['image_position']=position
                item['day']=item['day'][:10]
                items.append(item)
            return reply(items=items)

    @app.get('/api/admin/diary/shared/image')
    def teacher_shared_image():
        key=request.args.get('post','')
        if not teacher_allowed() or not re.fullmatch(r'[0-9a-f]{64}',key):
            return reply(404,error='이미지가 없습니다.')
        with db() as c:
            schema(c)
            rows=c.execute("""SELECT t.owner,t.day FROM diary_teacher_sharing t
                JOIN private_diary d ON d.owner=t.owner AND d.day=t.day
                JOIN students u ON u.id=t.owner""")
            row=next((r for r in rows if post_key(r['owner'],r['day'])==key),None)
            if not row: return reply(404,error='이미지가 없습니다.')
            return image_response(c,'student',row['owner'],row['day'])
