"""Monthly planner for daily diary topics: list a month and publish many dates."""
from flask import request
from studio_diary_images import image_from_payload, image_position, set_image
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_topic_plan import month_records, put_topic, topic_for
from studio_diary_topics import clean_topic, save_topic, update_topic
from studio_request_context import optional_post_object

MAX_BULK_TOPICS = 100
EDITABLE = ('topic', 'hint', 'example', 'image', 'image_position')


def month_topics(c, month, today):
    """Every configured date in a month. A published date shows what students see."""
    drafts = month_records(c, month, draft=True)
    items = {day: dict(item, status='draft', pending=False) for day, item in drafts.items()}
    for day, item in month_records(c, month).items():
        items[day] = dict(item, status='published', pending=day in drafts)
    return dict(month=month, today=today, items=[items[day] for day in sorted(items)])


def clean_month_items(items, valid_day, max_chars):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BULK_TOPICS:
        raise ValueError(f'한 번에 {MAX_BULK_TOPICS}개 날짜까지 저장할 수 있습니다.')
    cleaned = {}
    for item in items:
        if not isinstance(item, dict) or not valid_day(item.get('day')) or item['day'] in cleaned:
            raise ValueError('날짜를 확인해 주세요.')
        if item.get('delete') is True:
            cleaned[item['day']] = None
            continue
        changes = {name: item[name] for name in EDITABLE if name in item}
        try:
            # Validate every date, photos included, before the first write.
            clean_topic(changes, example_required=False)
            image_from_payload(changes)
            image_position(changes, max_chars)
        except ValueError as exc:
            raise ValueError(item['day']+' · '+str(exc)) from None
        cleaned[item['day']] = changes
    return cleaned


def save_month_topics(c, cleaned, now, max_chars):
    """Publish each date. A field missing from the request keeps its saved value."""
    for day, changes in cleaned.items():
        if changes is None:
            update_topic(c, day, 'delete', {}, now, max_chars)
            update_topic(c, day, 'discard', {}, now, max_chars)
            continue
        published = topic_for(c, day, admin=True)
        prior = published or topic_for(c, day, admin=True, draft=True) or {}
        data = {**{name: prior[name] for name in ('hint', 'example', 'reflection') if name in prior}, **changes}
        if not published:
            save_topic(c, day, data, 'approve', now, max_chars)
            continue
        # A newer draft of a published date stays in the week view for review.
        put_topic(c, day, clean_topic(data, example_required=False), now().isoformat(), draft=False,
                  reflection=prior.get('reflection'))
        set_image(c, 'topic', '', day, image_from_payload(data),
                  image_position(data, max_chars) if 'image_position' in data else None)


def register_diary_topic_months(app, db, teacher_allowed, now, reply, valid_day, max_chars):
    @app.route('/api/admin/diary/topics/month', methods=['GET','POST'])
    def teacher_diary_month():
        if not teacher_allowed():
            return reply(403,error='관리자 로그인 후 이용해 주세요.')
        today = now().date().isoformat()
        data = optional_post_object()
        if data is None:
            return reply(400,error='잘못된 요청입니다.')
        month = data.get('month',request.args.get('month',today[:7]))
        if not isinstance(month,str) or not valid_day(month+'-01'):
            return reply(400,error='월을 확인해 주세요.')
        with db() as c:
            schema(c)
            if request.method == 'POST':
                try:
                    cleaned = clean_month_items(data.get('items'),valid_day,max_chars)
                    c.execute('BEGIN IMMEDIATE')
                    save_month_topics(c,cleaned,now,max_chars)
                except ValueError as exc:
                    return reply(400,error=str(exc))
                c.commit()
            return reply(**month_topics(c,month,today))
