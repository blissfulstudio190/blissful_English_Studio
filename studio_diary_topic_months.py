"""Monthly planner for daily diary topics: list a month and publish many dates."""
from flask import request
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_topic_plan import put_topic, topic_for
from studio_diary_topics import clean_topic, save_topic, update_topic
from studio_request_context import optional_post_object

MAX_BULK_TOPICS = 100


def month_topics(c, month, today):
    """Every configured date in a month, without loading examples or photo bytes."""
    items = {}
    for row in c.execute("SELECT day,topic,hint FROM diary_topics WHERE substr(day,1,7)=?", (month,)):
        items[row['day']] = dict(day=row['day'], topic=row['topic'], hint=row['hint'],
                                 status='published', pending=False)
    for row in c.execute("SELECT day,topic,hint FROM diary_topic_drafts WHERE substr(day,1,7)=?", (month,)):
        if row['day'] in items:
            items[row['day']]['pending'] = True
        else:
            items[row['day']] = dict(day=row['day'], topic=row['topic'], hint=row['hint'],
                                     status='draft', pending=False)
    return dict(month=month, today=today, items=[items[day] for day in sorted(items)])


def clean_month_items(items, valid_day):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_BULK_TOPICS:
        raise ValueError(f'한 번에 {MAX_BULK_TOPICS}개 날짜까지 저장할 수 있습니다.')
    cleaned = {}
    for item in items:
        if not isinstance(item, dict) or not valid_day(item.get('day')) or item['day'] in cleaned:
            raise ValueError('날짜를 확인해 주세요.')
        if item.get('delete') is True:
            cleaned[item['day']] = None
            continue
        try:
            topic, hint, _ = clean_topic(dict(topic=item.get('topic', ''), hint=item.get('hint', '')), False)
        except ValueError as exc:
            raise ValueError(item['day']+' · '+str(exc)) from None
        cleaned[item['day']] = topic, hint
    return cleaned


def save_month_topics(c, cleaned, now, max_chars):
    """Publish each date. Examples, photos and reflections already on a date are kept."""
    for day, values in cleaned.items():
        if values is None:
            update_topic(c, day, 'delete', {}, now, max_chars)
            update_topic(c, day, 'discard', {}, now, max_chars)
            continue
        topic, hint = values
        # The list edits two fields only. Carry over everything it does not show.
        published = topic_for(c, day, admin=True)
        if published:
            put_topic(c, day, (topic, hint, published['example']), now().isoformat(), draft=False,
                      reflection=published.get('reflection'))
            continue
        draft = topic_for(c, day, admin=True, draft=True) or {}
        data = dict(topic=topic, hint=hint, example=draft.get('example', ''), reflection=draft.get('reflection'))
        save_topic(c, day, data, 'approve', now, max_chars, example_required=False)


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
                    cleaned = clean_month_items(data.get('items'),valid_day)
                    c.execute('BEGIN IMMEDIATE')
                    save_month_topics(c,cleaned,now,max_chars)
                except ValueError as exc:
                    return reply(400,error=str(exc))
                c.commit()
            return reply(**month_topics(c,month,today))
