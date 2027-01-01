"""Owner-scoped aggregate progress; calendar boundaries use the studio clock."""
from collections import Counter
from calendar import monthrange
from datetime import timedelta

from studio_diary_topic_plan import topic_for
from studio_review_periods import period_starts
from studio_study_time import STUDY_AREAS, study_time_rows


def journal_days(c, owner, day, start='0000-01-01'):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_diary'").fetchone():
        return []
    return [row['day'] for row in c.execute(
        """SELECT substr(day,1,10) AS day FROM private_diary
           WHERE owner=? AND day>=? AND day<? AND TRIM(original)<>''""",
        (owner, start, day+'~\uffff'))]


def journal_daily_state(c, owner, day):
    """One owner/date-scoped completion decision, separate from writing activity.

    Old private autosaves lack evidence of an explicit Save. Keep their content
    and historical activity, but never claim that they are completed.
    """
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='private_diary'").fetchone():
        return '', None
    columns = {row[1] for row in c.execute('PRAGMA table_info(private_diary)')}
    completion = 'completed_at' if 'completed_at' in columns else 'NULL AS completed_at'
    rows = c.execute(f"""SELECT day, original, {completion} FROM private_diary
        WHERE owner=? AND day>=? AND day<? AND substr(day,1,10)=?
        ORDER BY updated DESC, day DESC""", (owner, day, day+'~\uffff', day))
    draft = None
    for row in rows:
        if not row['original'].strip():
            continue
        if row['completed_at']:
            return 'completed', row['day']
        if draft is None:
            draft = row['day']
    return ('in_progress', draft) if draft else ('', None)


def journal_summary(c, owner, day, *, include_prompt=False):
    """Use the member projection on My Progress, retaining the title-only default."""
    tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    topic = None
    if include_prompt and {'diary_topics', 'diary_images'} <= tables:
        # The diary schema is created lazily. An existing installation can
        # load its dashboard before anyone opens the updated diary editor.
        topic = topic_for(c, day, include_reflection='diary_topic_reflections' in tables)
    elif 'diary_topics' in tables:
        row = c.execute('SELECT topic FROM diary_topics WHERE day=?', (day,)).fetchone()
        if row:
            topic = dict(row) if include_prompt else row['topic']
    if 'private_diary' not in tables:
        return topic, [], None
    dates = journal_days(c, owner, day, day[:7]+'-01')
    latest = c.execute(
        "SELECT day FROM private_diary WHERE owner=? AND TRIM(original)<>'' ORDER BY updated DESC LIMIT 1",
        (owner,)).fetchone()
    return topic, dates, dict(id=latest['day']) if latest else None


def continue_learning(c, owner, stamp):
    """Resume only started work. Leave document pages and diary text in their own routes."""
    document = c.execute("""SELECT id,name FROM reader_library
        WHERE owner=? AND (expires IS NULL OR expires>?)
          AND (position_page>0 OR position_offset>0)
        ORDER BY accessed DESC,id LIMIT 1""", (owner, stamp)).fetchone()
    # The diary schema is upgraded lazily. An old row without completion
    # information may already be published, so wait for that upgrade.
    draft = None
    if any(row[1] == 'completed_at' for row in c.execute('PRAGMA table_info(private_diary)')):
        draft = c.execute("""SELECT day FROM private_diary
            WHERE owner=? AND completed_at IS NULL AND TRIM(original,char(9,10,13,32))<>''
            ORDER BY updated DESC,day DESC LIMIT 1""", (owner,)).fetchone()
    return dict(document=dict(document) if document else None, journal=draft['day'] if draft else None)


def rolling_month_start(today, months):
    """Inclusive start for the previous N calendar months through today."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    anchor = today.replace(year=year, month=month+1,
                           day=min(today.day, monthrange(year, month+1)[1]))
    return (anchor+timedelta(days=1)).isoformat()


def progress_periods(c, owner, current, *, journals=None, start='0000-01-01'):
    """Aggregate each source once; count a calendar day once across sources.

    All Time is all historical records assigned to the account (including
    explicitly transferred learning records), not an estimate of past activity.
    Only completed lessons and activity through the current local day count.
    """
    day = current.date().isoformat()
    year = day[:4]+'-01-01'
    daily = {}
    def record(when, key, count):
        if start <= when <= day:
            daily.setdefault(when, Counter())[key] += count

    for row in c.execute(
        """SELECT date,COUNT(*) lessons,COALESCE(SUM(duration),0) minutes
           FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND date>=?
           AND (date<? OR (date=? AND end<=?)) GROUP BY date""",
        (owner, start, day, day, current.strftime('%H:%M'))):
        record(row['date'], 'lessons', row['lessons'])
        record(row['date'], 'minutes', row['minutes'])
    for row in c.execute(
        """SELECT day,activity,COUNT(*) n FROM learning_garden
           WHERE owner=? AND day>=? AND day<=? GROUP BY day,activity""", (owner, start, day)):
        if row['activity'] in ('read', 'listen', 'shadow'):
            record(row['day'], row['activity'], row['n'])
        else:
            # Existing activity days (e.g. other recorded garden activity) still count.
            record(row['day'], 'other', row['n'])
    for when in (journal_days(c, owner, day, start) if journals is None else journals):
        record(when, 'journals', 1)
    studied = {}
    for row in study_time_rows(c, owner, start, day):
        studied.setdefault(row['day'], Counter())[row['area']] += row['seconds']
    for when, areas in studied.items():
        # Opening a page for a moment does not make a study day.
        if sum(areas.values()) >= 60:
            daily.setdefault(when, Counter())
    periods = {}
    today = current.date()
    bounds = {'all': '0000-01-01', 'year': year, **period_starts(today),
              'week': (today-timedelta(days=6)).isoformat()}
    bounds.update({f'months_{months}': rolling_month_start(today, months)
                   for months in (1, 3, 6, 12)})
    spans = {name: (lower, day) for name, lower in bounds.items()}
    # Past months with a record can be opened one by one. The current one is 'month'.
    for past in {when[:7] for when in daily} - {day[:7]}:
        spans[past] = (past+'-01', past+'-31')
    for name, (lower, upper) in spans.items():
        counts = Counter()
        seconds = Counter()
        for when, areas in studied.items():
            if lower <= when <= upper:
                seconds.update(areas)
        days = 0
        for when, values in daily.items():
            if lower <= when <= upper:
                counts.update(values)
                days += 1
        periods[name] = dict(lessons=counts['lessons'], minutes=counts['minutes'],
                             journals=counts['journals'], days=days,
                             study_minutes=sum(seconds.values()) // 60,
                             study_areas={area: seconds[area] // 60 for area in STUDY_AREAS},
                             **{kind: counts[kind] for kind in ('read','listen','shadow')})
    return periods


def monthly_progress(c, owner, current, journals):
    """Compatibility for callers that supply the month’s journal dates."""
    return progress_periods(c, owner, current, journals=journals,
                            start=current.date().isoformat()[:7]+'-01')['month']
