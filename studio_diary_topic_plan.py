"""Calendar and review operations on existing daily topics. All callers own the transaction."""
import hashlib
import json
from datetime import date, datetime, timedelta
from unicodedata import normalize

from studio_diary_images import set_image


REFLECTION_LIMITS = dict(title=100, quote=500, reference=120, quote_ko=500,
                         reading_ko=700, thought=300, thought_ko=300)


class ChangedTopic(ValueError):
    """A different editor has changed one of the selected dates."""

    def __init__(self):
        super().__init__('다른 곳에서 주제가 변경됐어요. 최신 내용을 확인한 뒤 다시 시도해 주세요.')


def seven_days(start):
    if not start or start > date.max - timedelta(days=6):
        raise ValueError('시작 날짜를 확인해 주세요.')
    return [(start + timedelta(days=offset)).isoformat() for offset in range(7)]


def _record(row):
    record = dict(row)
    reflection = record.pop('reflection', None)
    if reflection:
        fields = json.loads(reflection)
        record['reflection'] = {key: fields[key] for key in REFLECTION_LIMITS if key in fields}
    return record


def _topics(c, first, last, *, admin, draft, include_reflection=False):
    # One metadata read per scope, even for a whole week. Never pull the photo
    # bytes into the calendar or reveal draft URLs in a public response.
    table = 'diary_topic_drafts' if draft else 'diary_topics'
    scope = 'draft' if draft else 'topic'
    # Favbread calls the public projection, which never selects a reflection.
    extra = ',r.payload AS reflection' if admin or include_reflection else ''
    join = 'LEFT JOIN diary_topic_reflections r ON r.scope=:scope AND r.day=t.day' if extra else ''
    rows = c.execute(f"""SELECT t.day,t.topic,t.hint,t.example,t.updated,i.position AS image_position{extra}
        FROM {table} t LEFT JOIN diary_images i
        ON i.scope=:scope AND i.owner='' AND i.day=t.day
        {join} WHERE t.day BETWEEN :first AND :last""",
        dict(scope=scope, first=first, last=last))
    topics = {}
    for row in rows:
        item = _record(row)
        day = item['day']
        position = item.pop('image_position')
        if not draft:
            item['source'] = 'teacher'
        if position is not None:
            item['image_url'] = ('/api/admin/diary/topic/image?scope='+scope+'&day='+day
                                 if admin else '/api/diary/topic/image?day='+day)
            item['image_position'] = position
        topics[day] = item
    return topics


def month_records(c, month, *, draft=False):
    """Teacher view of every date in a month, with photo URLs but no photo bytes."""
    records = _topics(c, month+'-01', month+'-31', admin=True, draft=draft)
    for record in records.values():
        record.pop('updated')
    return records


def topic_for(c, day, *, admin=False, draft=False, include_reflection=False):
    item = _topics(c, day, day, admin=admin, draft=draft, include_reflection=include_reflection).get(day)
    if item:
        item.pop('updated')
    return item


def teacher_items(c, days):
    approved = _topics(c, days[0], days[-1], admin=True, draft=False)
    drafts = _topics(c, days[0], days[-1], admin=True, draft=True)
    items = []
    for day in days:
        # Include both timestamps and the actual text, so saving a revised draft
        # or replacing its published counterpart invalidates a previous review.
        item = dict(day=day, topic=approved.get(day), draft=drafts.get(day))
        item['version'] = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
        for record in (item['topic'], item['draft']):
            if record:
                record.pop('updated')
        items.append(item)
    return items


def teacher_topic(c, day, today):
    return dict(today=today, **teacher_items(c, [day])[0])


def pending_count(c):
    return c.execute('SELECT COUNT(*) FROM diary_topic_drafts').fetchone()[0]


def _key(topic):
    return ' '.join(normalize('NFKC', topic).casefold().split())


def duplicate_dates(c, prompts):
    """Match only teacher prompts, including drafts and dates beyond the history picker."""
    matches = {_key(prompt): set() for prompt in prompts.values()}
    if matches:
        for day, topic in c.execute("""SELECT day,topic FROM diary_topics
                                      UNION ALL SELECT day,topic FROM diary_topic_drafts"""):
            key = _key(topic)
            if key in matches:
                matches[key].add(day)
    return {day: sorted(matches[_key(prompt)] - {day}, reverse=True) for day, prompt in prompts.items()}


def weekly_plan(c, start, today):
    days = seven_days(start)
    items = teacher_items(c, days)
    # Dates are unique, but there may be identical prompts on multiple dates.
    prompts = {item['day']: (item['draft'] or item['topic'])['topic']
               for item in items if item['draft'] or item['topic']}
    matches = duplicate_dates(c, prompts)
    for item in items:
        item['duplicates'] = matches.get(item['day'], [])
    history = c.execute("""SELECT t.day,t.topic,t.hint,t.example,r.payload AS reflection
                            FROM diary_topics t LEFT JOIN diary_topic_reflections r
                              ON r.scope='topic' AND r.day=t.day
                            WHERE t.day<=? ORDER BY t.day DESC LIMIT 120""", (today,))
    return dict(day=days[0], today=today, items=items,
                history=[_record(row) for row in history], pending_count=pending_count(c))


def reviewed_items(c, refs, valid_day):
    # Check every revision before the first write. An empty target needs a
    # version too, or a late drag could overwrite a newly added draft.
    if not isinstance(refs, list) or not 1 <= len(refs) <= 7:
        raise ValueError('날짜를 1개에서 7개까지 선택해 주세요.')
    selected = {}
    for ref in refs:
        if not isinstance(ref, dict) or not valid_day(ref.get('day')) or not isinstance(ref.get('version'), str):
            raise ValueError('날짜와 검토한 주제를 확인해 주세요.')
        day = ref['day']
        if day in selected:
            raise ValueError('서로 다른 날짜를 선택해 주세요.')
        item = teacher_items(c, [day])[0]
        if item['version'] != ref['version']:
            raise ChangedTopic()
        selected[day] = item
    return list(selected.values())


def put_topic(c, day, values, updated, *, draft, reflection=None):
    table = 'diary_topic_drafts' if draft else 'diary_topics'
    # Even on a coarse clock, replacing a photo without changing the text must
    # invalidate earlier reviews. Avoid reading image blobs for version checks.
    previous = c.execute(f'SELECT updated FROM {table} WHERE day=?', (day,)).fetchone()
    if previous and previous[0][:19] == updated[:19]:
        current, prior = datetime.fromisoformat(updated), datetime.fromisoformat(previous[0])
        if current.tzinfo == prior.tzinfo and current <= prior:
            updated = (prior + timedelta(microseconds=1)).isoformat()
    c.execute(f"""INSERT INTO {table}(day,topic,hint,example,updated) VALUES(?,?,?,?,?)
        ON CONFLICT(day) DO UPDATE SET topic=excluded.topic,hint=excluded.hint,
        example=excluded.example,updated=excluded.updated""", (day, *values, updated))
    if reflection:
        c.execute("""INSERT INTO diary_topic_reflections(scope,day,payload) VALUES(?,?,?)""",
                  ('draft' if draft else 'topic', day, json.dumps(reflection, ensure_ascii=False)))


def move_drafts(c, source, target, updated):
    """Swap draft contents and pictures without moving anything already approved."""
    if not source['draft']:
        raise ValueError('이동할 초안을 선택해 주세요.')
    photos = {row['day']: row for row in c.execute("""SELECT day,image,position FROM diary_images
              WHERE scope='draft' AND owner='' AND day IN (?,?)""", (source['day'], target['day']))}
    for old, day in ((source, target['day']), (target, source['day'])):
        draft = old['draft']
        if draft:
            put_topic(c, day, (draft['topic'], draft['hint'], draft['example']), updated,
                      draft=True, reflection=draft.get('reflection'))
        else:
            c.execute('DELETE FROM diary_topic_drafts WHERE day=?', (day,))
        photo = photos.get(old['day']) if draft else None
        set_image(c, 'draft', '', day, photo['image'] if photo else b'', photo['position'] if photo else None)
