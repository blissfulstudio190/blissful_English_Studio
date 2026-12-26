"""One easy question a day, answered with a tap or a line, and one weekly goal shared by everyone.

There is no ranking and no list of who has not answered. A line goes to the teacher only unless its
writer opens it to members, with or without the name.
"""
from datetime import date, timedelta
import json
from pathlib import Path
import time
import uuid

from flask import request

import studio_request_context as context
from studio_friend_directory import member_names
from studio_garden_reports import save_report
from studio_http import private_json

STUDIO = '__studio__'
POOL = json.loads((Path(__file__).resolve().parent / 'frontend/shared/daily-questions.json').read_text(encoding='utf-8'))
TEXT_LIMIT = 200
SMALLEST_GOAL = 5
# Shown in the owner's list of water in place of a member.
QUESTION_WATER = '~question'
_READABLE = """(a.owner=:me OR a.owner=:studio OR a.audience='members' AND NOT EXISTS(SELECT 1 FROM friend_pairs b
    WHERE b.state='blocked' AND b.a=MIN(a.owner,:me) AND b.b=MAX(a.owner,:me)))"""


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS daily_questions(
        day TEXT PRIMARY KEY NOT NULL, question TEXT NOT NULL, ko TEXT NOT NULL, choices TEXT NOT NULL, starter TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS daily_answers(
        id TEXT PRIMARY KEY NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL, choice INTEGER, text TEXT NOT NULL,
        audience TEXT NOT NULL CHECK(audience IN ('teacher','members')), anonymous INTEGER NOT NULL, created REAL NOT NULL,
        UNIQUE(day,owner))""")
    c.execute("""CREATE TABLE IF NOT EXISTS daily_answer_hearts(
        answer TEXT NOT NULL, owner TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(answer,owner))""")
    c.execute('CREATE TABLE IF NOT EXISTS daily_question_goal(id INTEGER PRIMARY KEY CHECK(id=1), goal INTEGER NOT NULL)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_daily_answers AFTER DELETE ON students BEGIN
        DELETE FROM daily_answers WHERE owner=OLD.id;
        DELETE FROM daily_answer_hearts WHERE owner=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_daily_answer_hearts AFTER DELETE ON daily_answers BEGIN
        DELETE FROM daily_answer_hearts WHERE answer=OLD.id;
        DELETE FROM community_reports WHERE kind='answer' AND target=OLD.id;
    END""")


def question(c, day):
    row = c.execute('SELECT * FROM daily_questions WHERE day=?', (day,)).fetchone()
    if row:
        return dict(day=day, q=row['question'], ko=row['ko'], choices=json.loads(row['choices']), starter=row['starter'])
    entry = POOL[date.fromisoformat(day).toordinal() % len(POOL)]
    return dict(day=day, q=entry[0], ko=entry[1], choices=entry[2:6], starter=entry[6])


def keep_question(c, item):
    c.execute("""INSERT INTO daily_questions VALUES(:day,:q,:ko,:choices,:starter) ON CONFLICT(day) DO UPDATE SET
        question=excluded.question,ko=excluded.ko,choices=excluded.choices,starter=excluded.starter""",
        dict(item, choices=json.dumps(item['choices'], ensure_ascii=False)))


def week_start(day):
    value = date.fromisoformat(day)
    return value - timedelta(days=value.weekday())


def _total(c, monday):
    return c.execute('SELECT COUNT(*) FROM daily_answers WHERE owner<>? AND day>=? AND day<?',
                     (STUDIO, monday.isoformat(), (monday + timedelta(days=7)).isoformat())).fetchone()[0]


def goal(c, today):
    """The teacher's number, or last week's total: something the group has already managed once."""
    row = c.execute('SELECT goal FROM daily_question_goal').fetchone()
    chosen = row[0] if row else 0
    monday = week_start(today)
    total = _total(c, monday)
    target = chosen or max(SMALLEST_GOAL, _total(c, monday - timedelta(days=7)))
    return dict(goal=target, total=total, chosen=chosen)


def party(c, me, today):
    """Butterflies for everyone who took part, once the week's goal is met."""
    week = goal(c, today)
    return week['total'] >= week['goal'] and c.execute('SELECT 1 FROM daily_answers WHERE owner=? AND day>=? LIMIT 1',
                                                       (me, week_start(today).isoformat())).fetchone() is not None


def answers(c, day, me, teacher):
    names = member_names(c)
    items = []
    for row in c.execute(f"""SELECT a.*,(SELECT COUNT(*) FROM daily_answer_hearts h WHERE h.answer=a.id) AS hearts,
            EXISTS(SELECT 1 FROM daily_answer_hearts h WHERE h.answer=a.id AND h.owner=:me) AS liked,
            EXISTS(SELECT 1 FROM daily_answer_hearts h WHERE h.answer=a.id AND h.owner=:studio) AS teacher_liked
            FROM daily_answers a WHERE a.day=:day AND a.text<>'' AND (:teacher OR {_READABLE})
            ORDER BY a.owner=:studio DESC,a.created DESC LIMIT 100""",
            dict(day=day, me=STUDIO if teacher else me, studio=STUDIO, teacher=bool(teacher))):
        mine = row['owner'] == (STUDIO if teacher else me)
        name = '선생님' if row['owner'] == STUDIO else names.get(row['owner'], 'Member')
        if row['anonymous'] and not teacher and not mine:
            name = '이름 숨김'
        items.append(dict(id=row['id'], name=name, text=row['text'], hearts=row['hearts'], liked=bool(row['liked']), mine=mine,
                          teacher_liked=bool(row['teacher_liked']), studio=row['owner'] == STUDIO,
                          audience='hidden' if row['anonymous'] else row['audience']))
    return items


def today_view(c, me, teacher, today):
    owner = STUDIO if teacher else me
    mine = c.execute('SELECT choice FROM daily_answers WHERE day=? AND owner=?', (today, owner)).fetchone()
    result = dict(question(c, today), answered=bool(mine), choice=mine['choice'] if mine else None, **goal(c, today))
    if not teacher:
        result.pop('chosen')
        result['party'] = party(c, me, today)
    # Others' answers open after one's own, so nobody has to go first against a full list.
    if mine or teacher:
        counts = [0] * len(result['choices'])
        for row in c.execute('SELECT choice,COUNT(*) FROM daily_answers WHERE day=? AND choice IS NOT NULL GROUP BY choice', (today,)):
            if row[0] < len(counts):
                counts[row[0]] = row[1]
        result.update(counts=counts, answers=answers(c, today, me, teacher))
    return private_json(**result)


def answer(c, me, teacher, data, today):
    owner, choice, text = STUDIO if teacher else me, data.get('choice'), data.get('text', '')
    item, audience = question(c, today), data.get('audience', 'teacher')
    picked = type(choice) is int and 0 <= choice < len(item['choices'])
    if not isinstance(text, str) or len(text.strip()) > TEXT_LIMIT or audience not in ('teacher', 'members', 'hidden') \
            or choice is not None and not picked or not picked and not text.strip():
        return context.error(f'보기를 고르거나 {TEXT_LIMIT}자 안에서 답해 주세요.')
    # What was asked must stay as it was once someone has answered.
    keep_question(c, item)
    added = c.execute('INSERT OR IGNORE INTO daily_answers VALUES(?,?,?,?,?,?,?,?)',
                      (uuid.uuid4().hex, today, owner, choice, text.strip(), 'members' if teacher or audience != 'teacher' else 'teacher',
                       int(audience == 'hidden' and not teacher), time.time())).rowcount
    if added and not teacher:
        c.execute('INSERT OR IGNORE INTO garden_water VALUES(?,?,?)', (me, today, QUESTION_WATER))
    return None


def heart(c, me, teacher, data, today):
    ident, liked, owner = data.get('id'), data.get('liked'), STUDIO if teacher else me
    if not isinstance(ident, str) or type(liked) is not bool or not c.execute(
            f'SELECT 1 FROM daily_answers a WHERE a.id=:id AND a.day=:day AND (:teacher OR {_READABLE})',
            dict(id=ident, day=today, teacher=bool(teacher), me=owner, studio=STUDIO)).fetchone():
        return context.error('이 답은 더 이상 볼 수 없어요.', 404)
    if liked:
        c.execute('INSERT OR IGNORE INTO daily_answer_hearts VALUES(?,?,?)', (ident, owner, time.time()))
    else:
        c.execute('DELETE FROM daily_answer_hearts WHERE answer=? AND owner=?', (ident, owner))
    return None


def erase(c, me, teacher, data):
    """Take the words away and keep the day's visit, so the shared count never drops for it."""
    ident = data.get('id')
    if not isinstance(ident, str) or not c.execute("UPDATE daily_answers SET text='' WHERE id=? AND (? OR owner=?)",
                                                   (ident, bool(teacher), me or '')).rowcount:
        return context.error('이 답은 더 이상 볼 수 없어요.', 404)
    return None


def report(c, me, data, today):
    row = isinstance(data.get('id'), str) and c.execute(
        f'SELECT a.* FROM daily_answers a WHERE a.id=:id AND a.day=:day AND a.owner<>:studio AND {_READABLE}',
        dict(id=data['id'], day=today, me=me, studio=STUDIO)).fetchone()
    if not row:
        return context.error('이 답은 더 이상 볼 수 없어요.', 404)
    return save_report(c, 'answer', row['id'], me, row['owner'], row['text'], data.get('reason'))


def week_view(c, today, start=None):
    monday = week_start(start or today)
    counts = dict(tuple(r) for r in c.execute('SELECT day,COUNT(*) FROM daily_answers WHERE owner<>? GROUP BY day', (STUDIO,)))
    days = []
    for offset in range(7):
        day = (monday + timedelta(days=offset)).isoformat()
        days.append(dict(question(c, day), answers=counts.get(day, 0), editable=day >= today and not counts.get(day)))
    return private_json(days=days, today=today, **goal(c, today))


def save_week(c, data, today):
    """Save the days that changed. A day somebody answered keeps its question."""
    days = data.get('days', [])
    for item in days if isinstance(days, list) and len(days) <= 7 else [None]:
        try:
            day = date.fromisoformat(item['day']).isoformat()
            choices = [[emoji.strip(), text.strip()] for emoji, text in item['choices']]
            words = [item[key].strip() for key in ('q', 'ko', 'starter')]
        except (TypeError, KeyError, ValueError, AttributeError):
            return context.error('질문을 확인해 주세요.')
        if not today <= day <= (date.fromisoformat(today) + timedelta(days=60)).isoformat() or not 1 <= len(words[0]) <= 160 \
                or len(words[1]) > 160 or len(words[2]) > 60 or not 2 <= len(choices) <= 4 \
                or any(not 1 <= len(t) <= 60 or len(e) > 12 for e, t in choices):
            return context.error('질문은 160자, 보기는 2~4개를 60자 안에서 적어 주세요.')
        if c.execute('SELECT 1 FROM daily_answers WHERE day=? AND owner<>?', (day, STUDIO)).fetchone():
            return context.error('이미 답이 달린 질문은 바꿀 수 없어요.', 409)
        keep_question(c, dict(day=day, q=words[0], ko=words[1], choices=choices, starter=words[2] and words[2] + ' '))
    if 'goal' in data:
        if type(data['goal']) is not int or not 0 <= data['goal'] <= 1000:
            return context.error('목표는 0~1000으로 적어 주세요. 0이면 자동이에요.')
        c.execute('INSERT OR REPLACE INTO daily_question_goal VALUES(1,?)', (data['goal'],))
    return None


def notice_rows(c, me, reads, today):
    """Only the teacher's heart is announced: one quiet reply to an answer."""
    for row in c.execute("""SELECT a.id,a.text,h.created FROM daily_answers a JOIN daily_answer_hearts h ON h.answer=a.id AND h.owner=?
            WHERE a.owner=? AND a.day>=?""", (STUDIO, me, (date.fromisoformat(today) - timedelta(days=7)).isoformat())):
        key = 'daily_heart:' + row['id']
        yield dict(id=key, title='선생님이 내 답에 ♥를 눌렀어요', detail=row['text'][:80] or '오늘의 질문', created=row['created'],
                   read=key in reads, target='daily_question', note_id='')


def register_routes(app):
    @app.post('/api/daily-question')
    def daily_question():
        data = request.get_json(silent=True)
        action = data.get('action') if isinstance(data, dict) else None
        if action not in ('today', 'answer', 'heart', 'erase', 'report', 'week', 'save') or context.review_request():
            return context.error('요청을 확인해 주세요.')
        today = context.now().date().isoformat()
        with context.db() as c:
            c.execute('BEGIN' if action in ('today', 'week') else 'BEGIN IMMEDIATE')
            me, teacher = context.learning_member_id(c), context.auth()
            if not me and not teacher or action in ('week', 'save') and not teacher or action == 'report' and not me:
                return context.error('로그인 후 이용해 주세요.', 403)
            if action == 'week':
                start = data.get('start')
                try:
                    return week_view(c, today, date.fromisoformat(start).isoformat() if start else None)
                except (TypeError, ValueError):
                    return context.error('요청을 확인해 주세요.')
            if action == 'report':
                result = report(c, me, data, today)
            else:
                failure = None
                if action == 'answer':
                    failure = answer(c, me, teacher, data, today)
                elif action == 'heart':
                    failure = heart(c, me, teacher, data, today)
                elif action == 'erase':
                    failure = erase(c, me, teacher, data)
                elif action == 'save':
                    failure = save_week(c, data, today)
                result = failure or (week_view(c, today, None) if action == 'save' else today_view(c, me, teacher, today))
            if not isinstance(result, tuple):
                c.commit()
            return result
