"""Audience-filtered journal feeds, excluding private feedback."""
import base64
from studio_diary_photos import shared_photo_links
from studio_diary_social import feed_item, post_key
from studio_friend_rules import follow_states
import re
from flask import Response, request
import studio_settings as settings
from studio_diary_design import read_published_card
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_sharing import JOURNAL_ORDER, MEMBER_POST, set_visibility
from studio_diary_topic_plan import topic_for
from studio_journal_tracks import music_clip
from studio_http import PRIVATE_CACHE
from studio_nicknames import name_key, nickname_owners


TEACHER_DIARY_OWNER = "__studio_teacher_private_diary__"
SEARCH_POLICY = "public-search-v1"
# One visibility filter for feed, individual access, and search projections.
_ELIGIBLE_POST = """(u.id IS NOT NULL OR d.owner=?) AND substr(d.day,1,10)<=?
    AND length(trim(d.original))>0"""
PUBLIC_DIARY_FILTER = _ELIGIBLE_POST + " AND s.visibility='public'"
_MEMBER_FEED_FILTER = _ELIGIBLE_POST + f" AND (s.visibility='public' OR ({MEMBER_POST}))"
CURRENT_DIARY_TEXT = """CASE WHEN EXISTS(SELECT 1 FROM diary_manual_publications m
    WHERE m.owner=d.owner AND m.day=d.day) THEN d.original
    WHEN length(trim(d.corrected))>0 THEN d.corrected ELSE d.original END"""


def _saved(column, otherwise):
    """Readers get the version last saved, not an edit in progress (studio_diary_saved)."""
    return f"COALESCE((SELECT saved.{column} FROM diary_saved_versions saved WHERE saved.owner=d.owner AND saved.day=d.day),{otherwise})"


PUBLIC_DIARY_TEXT = _saved('text', CURRENT_DIARY_TEXT)
PUBLIC_OWN_TITLE = _saved('title', "COALESCE(dt.title,'')")
_FREE_TOPIC = _saved('free_topic', 'COALESCE(style.free_topic,0)')
# Only the author's own title can replace the neutral label in search results.
CURRENT_DIARY_TITLE = "COALESCE(NULLIF(dt.title,''),CASE WHEN style.free_topic THEN 'Free writing' ELSE '' END)"
PUBLIC_DIARY_TITLE = f"COALESCE(NULLIF({PUBLIC_OWN_TITLE},''),CASE WHEN {_FREE_TOPIC} THEN 'Free writing' ELSE '' END)"
# The song that readers hear. Queries name the saved version `saved` and the writer's design `style`.
SHARED_MUSIC = ','.join(f'''CASE WHEN saved.owner IS NOT NULL THEN saved.{column}
    WHEN style.share_music=1 THEN style.{column} END AS {name}''' for column, name in
    (('track','music_id'), ('clip_start','music_start'), ('clip_length','music_length')))
# The board shows the shared prompt too, so an untitled entry can carry its question.
FEED_DIARY_TITLE = f"COALESCE(NULLIF({PUBLIC_OWN_TITLE},''),CASE WHEN {_FREE_TOPIC} THEN 'Free writing' ELSE COALESCE(t.topic,'') END)"


def journals_ready(c):
    """Journal tables are created on first use, and an older database has no saved versions yet."""
    found = {row[0] for row in c.execute("""SELECT name FROM sqlite_master
        WHERE name IN ('diary_member_publications','diary_saved_versions')""")}
    if 'diary_member_publications' in found and 'diary_saved_versions' not in found:
        schema(c)
    return 'diary_member_publications' in found


def feed_filter(viewer):
    return _MEMBER_FEED_FILTER if viewer else PUBLIC_DIARY_FILTER


def journal_search_available():
    return not settings.STAGING and not settings.REVIEW_MODE


def diary_display_names(c, teacher_display_name, teacher_owner):
    # Match names case-insensitively; never expose the full surname or Korean name.
    from collections import Counter
    rows=c.execute("SELECT id,nickname,nickname_key,english_first_name,english_last_name,english_middle_initial FROM students").fetchall()
    names={}
    nicknames={row['id']:row['nickname'] for row in rows if row['nickname']}
    # A member who joins later never shows the same label as an existing nickname.
    used={row['nickname_key'] for row in rows if row['nickname_key']}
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
        if owner in nicknames:
            labels[owner]=nicknames[owner]
        elif first_counts[first.casefold()]==1 and name_key(first) not in used:
            labels[owner]=first
        elif base_counts[(first.casefold(),last.casefold())]==1 and name_key(first+last) not in used:
            labels[owner]=' '.join(x for x in (first,last) if x)
        else:
            labels[owner]=' '.join(x for x in (first,middle,last) if x)
    labels={**nicknames,**labels}
    labels[teacher_owner]=teacher_display_name(c)
    return labels

def visible_post(c, key, today, teacher_owner, *, viewer, owner=None):
    rows=c.execute(f"""SELECT d.owner,d.day,s.visibility FROM private_diary d
        JOIN diary_sharing s ON d.owner=s.owner AND d.day=s.day
        LEFT JOIN students u ON u.id=d.owner
        WHERE {feed_filter(viewer)} AND (? IS NULL OR d.owner=?)""",
        (teacher_owner,today,owner,owner))
    return next((r for r in rows if post_key(r['owner'],r['day'])==key),None)


def latest_shared(c, owners, viewer, today):
    """Each writer's newest journal this viewer may read, as the board would show it."""
    owners = list(owners)
    if not owners or not journals_ready(c):
        return {}
    found = {}
    for row in c.execute(f"""SELECT d.owner,d.day FROM private_diary d
            JOIN diary_sharing s ON d.owner=s.owner AND d.day=s.day
            LEFT JOIN students u ON u.id=d.owner
            WHERE {feed_filter(viewer)} AND d.owner IN ({','.join('?' * len(owners))})
            ORDER BY {JOURNAL_ORDER}""", (TEACHER_DIARY_OWNER, today, *owners)):
        found.setdefault(row['owner'], row['day'])
    result = {}
    for owner, day in found.items():
        text, title = c.execute(f"""SELECT {PUBLIC_DIARY_TEXT},{PUBLIC_OWN_TITLE} FROM private_diary d
            LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day WHERE d.owner=? AND d.day=?""", (owner, day)).fetchone()
        result[owner] = dict(post=post_key(owner, day), day=day[:10], title=title or '', text=text or '')
    return result


def shared_story(c, key, owner, viewer, today):
    """One shared journal as a story: its title, first words, paper and the song its writer agreed to share."""
    post = visible_post(c, key, today, TEACHER_DIARY_OWNER, viewer=viewer, owner=owner)
    if not post or not journals_ready(c):
        return None
    text, title, card, *clip = c.execute(f"""SELECT {PUBLIC_DIARY_TEXT},{PUBLIC_OWN_TITLE},style.published_card,
        {SHARED_MUSIC} FROM private_diary d
        LEFT JOIN diary_saved_versions saved ON saved.owner=d.owner AND saved.day=d.day
        LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day
        LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
        WHERE d.owner=? AND d.day=?""", (post['owner'], post['day'])).fetchone()
    words = ' '.join((text or '').split())
    story = dict(post=key, title=title or '', text=words if len(words) <= 220 else words[:219].rsplit(' ', 1)[0] + '…',
                 layout=(read_published_card(card) or {}).get('layout', 'plain'))
    music = music_clip(*clip)
    return dict(story, music=music) if music else story


def recent_shared(c, owner, viewer, today, limit=5):
    """One writer's newest shared journals, for their profile: a title or the first words."""
    if not journals_ready(c):
        return []
    rows = c.execute(f"""SELECT d.owner,d.day,{PUBLIC_DIARY_TEXT} AS text,{PUBLIC_OWN_TITLE} AS title FROM private_diary d
        JOIN diary_sharing s ON d.owner=s.owner AND d.day=s.day LEFT JOIN students u ON u.id=d.owner
        LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day
        WHERE {feed_filter(viewer)} AND d.owner=? ORDER BY {JOURNAL_ORDER} LIMIT ?""",
        (TEACHER_DIARY_OWNER, today, owner, limit))
    return [dict(post=post_key(r['owner'], r['day']), day=r['day'][:10], title=r['title'] or ' '.join((r['text'] or '').split())[:70])
            for r in rows]


def set_post_like(c, post, owner, liked):
    if liked:
        c.execute('INSERT OR IGNORE INTO diary_post_likes VALUES(?,?,?)', (post['owner'], post['day'], owner))
    else:
        c.execute('DELETE FROM diary_post_likes WHERE post_owner=? AND day=? AND owner=?',
                  (post['owner'], post['day'], owner))
    return c.execute('SELECT COUNT(*) FROM diary_post_likes WHERE post_owner=? AND day=?',
                     (post['owner'], post['day'])).fetchone()[0]


def requested_post(data):
    key = data.get('post') if isinstance(data, dict) else None
    return key if isinstance(key, str) and re.fullmatch(r'[0-9a-f]{64}', key) else None


def register_post_reactions(app, db, diary_owner, author_photos, teacher_owner, now, reply):
    """Likes and author photos follow the same audience check as the post itself."""

    @app.post('/api/diary/community/like')
    def like_shared_diary():
        owner = diary_owner()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')
        data = request.get_json(silent=True)
        key = requested_post(data)
        if not key or type(data.get('liked')) is not bool:
            return reply(400, error='게시글을 확인해 주세요.')
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            post = visible_post(c, key, now().date().isoformat(), teacher_owner, viewer=owner)
            if not post:
                return reply(404, error='게시글을 볼 수 없습니다.')
            likes = set_post_like(c, post, owner, data['liked'])
            c.commit()
        return reply(liked=data['liked'], likes=likes)

    @app.get('/api/diary/community/photo')
    def shared_diary_author_photo():
        # Profile photos stay with signed-in members, even on a fully public post.
        viewer, key = diary_owner(), requested_post(request.args.to_dict())
        photo = None
        if viewer and key:
            with db() as c:
                schema(c)
                post = visible_post(c, key, now().date().isoformat(), teacher_owner, viewer=viewer)
                if post:
                    photo = author_photos(c, [post['owner']]).get(post['owner'])
        if not photo:
            return reply(404, error='이미지가 없습니다.')
        return Response(base64.b64decode(photo.partition(',')[2]), mimetype='image/jpeg', headers={
            'Cache-Control': PRIVATE_CACHE, 'X-Content-Type-Options': 'nosniff',
            'Cross-Origin-Resource-Policy': 'same-origin'})


def register_diary_community(app, db, diary_owner, teacher_display_name,
                             teacher_owner, now, reply, valid_day, author_photos):
    register_post_reactions(app, db, diary_owner, author_photos, teacher_owner, now, reply)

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
        wanted=request.args.get('post','')
        if wanted and not re.fullmatch(r'[0-9a-f]{64}',wanted):
            return reply(400,error='게시글을 확인해 주세요.')
        with db() as c:
            schema(c)
            only=visible_post(c,wanted,today,teacher_owner,viewer=viewer) if wanted else None
            if wanted and not only:
                return reply(404,error='이 일기는 더 이상 공유되지 않아요.')
            rows=c.execute(f"""SELECT d.owner,d.day,{PUBLIC_DIARY_TEXT} AS corrected,s.visibility,s.shared_at,
                {SHARED_MUSIC},
                style.published_card,
                CASE WHEN rp.owner IS NULL THEN NULL WHEN saved.owner IS NOT NULL THEN saved.before_image ELSE rich.before_image END AS published_before,
                CASE WHEN rp.owner IS NULL THEN NULL WHEN saved.owner IS NOT NULL THEN saved.after_image ELSE rich.after_image END AS published_after,
                {FEED_DIARY_TITLE} AS topic_title,
                (t.topic IS NOT NULL AND {PUBLIC_OWN_TITLE}='' AND {_FREE_TOPIC}=0) AS uses_topic,
                search.post_key AS search_post_key,
                (SELECT COUNT(*) FROM diary_post_likes l WHERE l.post_owner=d.owner AND l.day=d.day) AS likes,
                EXISTS(SELECT 1 FROM diary_post_likes l WHERE l.post_owner=d.owner AND l.day=d.day AND l.owner=?) AS liked,
                (SELECT COUNT(*) FROM diary_comments dc WHERE dc.post_owner=d.owner AND dc.day=d.day
                    AND (? OR NOT EXISTS(SELECT 1 FROM diary_member_comments mc WHERE mc.comment_id=dc.id))) AS comments,
                image.position AS image_position
                FROM diary_sharing s JOIN private_diary d ON d.owner=s.owner AND d.day=s.day
                LEFT JOIN students u ON u.id=s.owner
                LEFT JOIN diary_topics t ON t.day=substr(d.day,1,10)
                LEFT JOIN diary_designs style ON style.owner=d.owner AND style.day=d.day
                LEFT JOIN diary_rich_publications rp ON rp.owner=d.owner AND rp.day=d.day
                LEFT JOIN diary_rich_text rich ON rich.owner=rp.owner AND rich.day=rp.day
                LEFT JOIN diary_titles dt ON dt.owner=d.owner AND dt.day=d.day
                LEFT JOIN diary_search_publications search ON search.owner=d.owner AND search.day=d.day AND search.policy_revision=?
                LEFT JOIN diary_saved_versions saved ON saved.owner=d.owner AND saved.day=d.day
                LEFT JOIN diary_images image ON image.scope=CASE WHEN saved.owner IS NULL THEN 'student' ELSE 'shared' END AND image.owner=d.owner AND image.day=d.day
                WHERE {feed_filter(viewer)} AND (?='' OR substr(d.day,1,10)=?)
                AND (? IS NULL OR (d.owner=? AND d.day=?))
                ORDER BY {JOURNAL_ORDER} LIMIT 21 OFFSET ?""",
                (viewer or '',member,SEARCH_POLICY,teacher_owner,today,day,day,only and only['owner'],only and only['owner'],only and only['day'],(int(page)-1)*20)).fetchall()
            labels=diary_display_names(c, teacher_display_name, teacher_owner)
            photos=author_photos(c, {row['owner'] for row in rows[:20]}) if viewer else {}
            real_names=nickname_owners(c) if viewer==teacher_owner else {}
            follows=follow_states(c, viewer, {row['owner'] for row in rows[:20]}-{teacher_owner}) if viewer!=teacher_owner else {}
            items=[]
            for row in rows[:20]:
                item = feed_item(row, viewer, labels.get(row['owner'], 'Member'))
                if row['owner'] in real_names:
                    item['real_name']=real_names[row['owner']]
                if photos.get(row['owner']):
                    item['author_photo']='/api/diary/community/photo?post='+item['post_key']
                if row['owner'] in follows:
                    item['follow'] = follows[row['owner']]
                if row['uses_topic']:
                    item['uses_topic'] = True
                if viewer and row['owner'] == teacher_owner:
                    item['studio_author'] = True
                clip = music_clip(row['music_id'], row['music_start'], row['music_length'])
                if clip:
                    item['music']=clip
                card = read_published_card(row['published_card'])
                if card:
                    item['card_design'] = card
                if row['published_before'] is not None:
                    item['journal_rich'] = [shared_photo_links(row[part], item['post_key']) for part in ('published_before', 'published_after')]
                search_key=row['search_post_key']
                if item['visibility']=='public' and search_key==item['post_key'] and journal_search_available():
                    item['search_path']='/public/journal/'+search_key
                position = row['image_position']
                if position is not None:
                    item['image_url']='/api/diary/community/image?post='+item['post_key']
                    item['image_position']=position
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
