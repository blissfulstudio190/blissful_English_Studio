"""The teacher's week of questions, and the one route for the question of the day."""
from datetime import date, timedelta

from flask import request

import studio_request_context as context
from studio_daily_question import STUDIO, answer, erase, goal, heart, keep_question, question, report, today_view, week_start
from studio_http import private_json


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
