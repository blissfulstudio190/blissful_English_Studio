"""First-party aggregate Toofish engagement. No visitor identifiers or word text are stored here."""
import json

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS toofish_post_stats(
        post_id TEXT PRIMARY KEY, views INTEGER NOT NULL DEFAULT 0,
        vocabulary_adds INTEGER NOT NULL DEFAULT 0)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS toofish_post_stats_deleted AFTER DELETE ON studio_items
        WHEN OLD.kind='daily_marketing' AND OLD.owner='public_marketing'
        BEGIN DELETE FROM toofish_post_stats WHERE post_id=OLD.id; END""")


def published_post(c, ident):
    return c.execute("""SELECT 1 FROM studio_items WHERE id=? AND kind='daily_marketing'
        AND owner='public_marketing' AND CASE WHEN json_valid(payload)
        THEN json_type(payload,'$.published')='true' END""", (ident,)).fetchone() is not None


def record_view(c, ident):
    # Visibility and the increment are one atomic write, including a concurrent withdrawal.
    return c.execute("""INSERT INTO toofish_post_stats(post_id,views)
        SELECT id,1 FROM studio_items WHERE id=? AND kind='daily_marketing'
        AND owner='public_marketing' AND CASE WHEN json_valid(payload)
        THEN json_type(payload,'$.published')='true' END
        ON CONFLICT(post_id) DO UPDATE SET views=views+1""", (ident,)).rowcount == 1


def record_vocabulary_add(c, ident):
    # Called in the same transaction as a successfully inserted, nonduplicate vocabulary item.
    c.execute("""INSERT INTO toofish_post_stats(post_id,vocabulary_adds)
        SELECT id,1 FROM studio_items WHERE id=? AND kind='daily_marketing' AND owner='public_marketing'
        ON CONFLICT(post_id) DO UPDATE SET vocabulary_adds=vocabulary_adds+1""", (ident,))


def legacy_slide_posts(posts):
    """An old single-picture scrap had no post ID. Attribute only unambiguous current pictures."""
    owners = {}
    for post in posts:
        for slide in post.get('slides') or []:
            if isinstance(slide, dict) and isinstance(slide.get('id'), str):
                owners.setdefault(slide['id'], set()).add(post['id'])
    return {slide: next(iter(ids)) for slide, ids in owners.items() if len(ids) == 1}


def scrap_origin(c, owner, ident):
    """Resolve an owner's saved copy, without requiring a now-withdrawn post to be public."""
    row = c.execute("""SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind='scrap'
        AND json_valid(payload)""", (ident, owner)).fetchone()
    if not row:
        return None
    item = json.loads(row[0])
    key = item.get('post_id')
    if isinstance(key, str) and key.startswith('daily:'):
        return key[6:]
    if item.get('source_type') == 'slide' and item.get('source_kind') == 'toofish':
        return item.get('source_id')
    if item.get('source_type') == 'slide' and isinstance(item.get('slide'), dict):
        matches = c.execute("""SELECT DISTINCT p.id FROM studio_items p, json_each(
            CASE WHEN json_valid(p.payload) THEN p.payload ELSE '{}' END,'$.slides') s
            WHERE p.kind='daily_marketing' AND p.owner='public_marketing'
            AND CASE WHEN s.type='object' THEN json_extract(s.value,'$.id') END=? LIMIT 2""", (item['slide'].get('id'),)).fetchall()
        if len(matches) == 1:
            return matches[0][0]
    return ''


def attach(c, posts):
    """Only the authenticated admin list calls this. Return counts, not member records."""
    if not posts:
        return
    keys = json.dumps([p['id'] for p in posts])
    counts = {row['post_id']: dict(views=row['views'], vocabulary_adds=row['vocabulary_adds'])
              for row in c.execute("""SELECT * FROM toofish_post_stats
                  WHERE post_id IN (SELECT value FROM json_each(?))""", (keys,))}
    # Count each member once for a whole post and/or any pictures from it. Historical
    # whole-post scraps already carry their ID; old slides are matched conservatively.
    scraps = dict(c.execute("""WITH saved AS (
        SELECT owner, CASE WHEN json_valid(payload) THEN payload ELSE '{}' END AS data
        FROM studio_items WHERE kind='scrap'
    ), attributed AS (
        SELECT owner, CASE
          WHEN json_extract(data,'$.post_id') LIKE 'daily:%' THEN substr(json_extract(data,'$.post_id'),7)
          WHEN json_extract(data,'$.source_kind')='toofish' AND json_extract(data,'$.source_type')='slide'
            THEN json_extract(data,'$.source_id')
          WHEN json_extract(data,'$.source_type')='slide' THEN (
            SELECT value FROM json_each(?) WHERE key=json_extract(data,'$.slide.id'))
        END AS post_id FROM saved
    ) SELECT post_id, COUNT(DISTINCT owner) FROM attributed
        WHERE post_id IN (SELECT value FROM json_each(?))
          AND substr(owner,1,11)<>'trialguest_'
          AND EXISTS(SELECT 1 FROM students WHERE id=owner) GROUP BY post_id""",
        (json.dumps(legacy_slide_posts(posts)), keys)))
    for post in posts:
        post['engagement'] = dict(views=0, vocabulary_adds=0) | counts.get(post['id'], {})
        post['engagement']['scrappers'] = scraps.get(post['id'], 0)
