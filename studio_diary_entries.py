"""Read private journal entries and their saved presentation in one owner-scoped query."""
import json

from studio_diary_design import unpack_design
from studio_diary_sharing import FEED_SCOPES, MEMBER_POST
from studio_diary_social import post_key


def journal_item(row):
    item = dict(row)
    # Only an entry in the shared journal has hearts and comments to show its writer.
    owner, likes, comments = item.pop('owner'), item.pop('likes'), item.pop('comments')
    if item['visibility'] in FEED_SCOPES:
        item.update(post_key=post_key(owner, item['day']), likes=likes, comments=comments)
    unpack_design(item)
    # The private editor may resume unfinished entries only, independently
    # for the daily prompt and free writing. Do not expose the timestamp.
    item['completed'] = bool(item.pop('completed_at'))
    if item.pop('share_music') and item['visibility'] in FEED_SCOPES:
        item['share_music']=True
    if item.pop('free_topic'):
        item['free_topic'] = True
    base = item.pop('compare_original'), item.pop('compare_corrected'), item.pop('compare_feedback'), item.pop('compare_kept')
    if base[1]:
        item['comparison'] = dict(original=base[0], corrected=base[1], feedback=base[2], kept=json.loads(base[3]))
    item['entry_id']=item['day']
    item['day']=item['day'][:10]
    before, after = item.pop('before_image'), item.pop('after_image')
    item['rich'] = [before, after] if before is not None else None
    position = item.pop('position')
    if position is not None:
        item['image_url'] = '/api/student/diary/image?day=' + item['day'] + '&entry_id=' + item['entry_id']
        item['image_position'] = position
    return item


def journal_entries(c, owner, day=None):
    # Each optional join has one row per entry. The covering index counts
    # only this owner's recordings without loading audio or image content.
    count_recordings = """(SELECT COUNT(*) FROM diary_recordings a
                           WHERE a.owner=d.owner AND a.day=d.day) AS recording_count,""" if day is None else ''
    query = f"""SELECT d.owner, d.day, d.original, d.corrected, d.feedback, d.updated, d.completed_at,
        CASE WHEN {MEMBER_POST} THEN 'member_only'
             WHEN s.visibility='public' THEN 'public' ELSE 'private' END AS visibility,
        COALESCE(t.title,'') AS custom_title,
        COALESCE(NULLIF(t.title,''),CASE WHEN style.free_topic THEN 'Free writing' ELSE topic.topic END,'') AS topic_title,
        style.layout, style.font, style.ratio, style.photo, style.track, style.clip_start, style.clip_length, style.free_topic, style.share_music,
        style.mood, style.alignment AS align, style.zoom, style.crop_x AS x, style.crop_y AS y,
        k.original AS compare_original, k.corrected AS compare_corrected, k.feedback AS compare_feedback, k.kept AS compare_kept,
        {count_recordings} (SELECT COUNT(*) FROM diary_post_likes l WHERE l.post_owner=d.owner AND l.day=d.day) AS likes,
        (SELECT COUNT(*) FROM diary_comments dc WHERE dc.post_owner=d.owner AND dc.day=d.day) AS comments,
        r.before_image, r.after_image, i.position
        FROM private_diary d
        LEFT JOIN diary_sharing s USING(owner,day)
        LEFT JOIN diary_designs style USING(owner,day)
        LEFT JOIN diary_titles t USING(owner,day)
        LEFT JOIN diary_rich_text r USING(owner,day)
        LEFT JOIN diary_comparisons k USING(owner,day)
        LEFT JOIN diary_images i ON i.scope='student' AND i.owner=d.owner AND i.day=d.day
        LEFT JOIN diary_topics topic ON topic.day=substr(d.day,1,10)
        WHERE d.owner=?"""
    params = (owner,)
    if day is not None:
        query += ' AND d.day=?'
        params = (owner, day)
    for row in c.execute(query + ' ORDER BY substr(d.day,1,10) DESC,d.updated DESC,d.day DESC LIMIT 366', params):
        yield journal_item(row)
