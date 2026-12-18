"""Monthly learning progress and journal summary for the student dashboard."""
from collections import Counter


def journal_summary(c, owner, day):
    """Older fixture databases may omit diary tables; treat those as empty."""
    tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    topic = None
    if 'diary_topics' in tables:
        row = c.execute('SELECT topic FROM diary_topics WHERE day=?', (day,)).fetchone()
        topic = row['topic'] if row else None
    if 'private_diary' not in tables:
        return topic, [], None
    month = day[:7]
    dates = [row['day'] for row in c.execute(
        "SELECT substr(day,1,10) AS day FROM private_diary WHERE owner=? AND day LIKE ? AND TRIM(original)<>''",
        (owner, month + '-%'))]
    latest = c.execute(
        "SELECT day FROM private_diary WHERE owner=? AND TRIM(original)<>'' ORDER BY updated DESC LIMIT 1",
        (owner,)).fetchone()
    return topic, dates, dict(id=latest['day']) if latest else None


def monthly_progress(c, owner, current, journals):
    """Count only completed lessons and recorded activity within the local month."""
    day = current.date().isoformat()
    month = day[:7]
    lessons = list(c.execute(
        """SELECT date,duration FROM bookings WHERE student_id=? AND status IN ('paid','demo')
           AND date LIKE ? AND (date<? OR (date=? AND end<=?))""",
        (owner, month + '-%', day, day, current.strftime('%H:%M'))))
    activities = list(c.execute(
        "SELECT day,activity,COUNT(*) n FROM learning_garden WHERE owner=? AND day LIKE ? GROUP BY day,activity",
        (owner, month + '-%')))
    counts = Counter()
    for row in activities:
        counts[row['activity']] += row['n']
    days = set(journals) | {row['date'] for row in lessons} | {row['day'] for row in activities}
    return dict(lessons=len(lessons), minutes=sum(row['duration'] or 0 for row in lessons),
                journals=len(journals), days=len(days),
                **{kind: counts[kind] for kind in ('read', 'listen', 'shadow')})
