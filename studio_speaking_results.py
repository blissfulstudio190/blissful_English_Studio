"""Saved summaries are available to the owning student and the authenticated teacher."""
import json

from studio_question_rules import attempt_id
from studio_request_context import active_member
import studio_mock_guests as mock_guests
import studio_speaking_archive as archive
import studio_speaking_comments as comments
import studio_speaking_report as reports
from studio_speaking_review import register_review

TASKS = {
    'opic': ('Introduction', 'Description', 'Routine', 'Past experience',
             'Role-play: ask questions', 'Role-play: solve a problem', 'Related experience',
             'Comparison', 'Opinion'),
    'toss': ('Read aloud', 'Describe a picture', 'Respond to questions',
             'Use provided information', 'Express an opinion')
}
RANGES = {
    'opic': ['NL–NH', 'NH–IL', 'IL–IM1', 'IM1–IM2', 'IM2–IM3', 'IM3–IH', 'IH–AL'],
    'toss': ['0–50', '40–80', '60–100', '90–130', '120–160', '150–180', '170–200']
}
GOALS = {'opic': 'NL NM NH IL IM1 IM2 IM3 IH AL'.split(),
         'toss': [str(i) for i in range(0, 201, 10)]}
CATEGORIES = ('task', 'grammar', 'vocabulary', 'organization', 'detail', 'transcript_match')


def checked(value, options):
    if not isinstance(value, str) or value not in options:
        raise ValueError('Unexpected field')
    return value


def number(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError('Invalid count')
    return value


def exercise(row, exam):
    from studio_question_rules import identifier
    # Older clients only submit task categories. Keep those summaries readable
    # without inventing a prompt or attributing them to the difficulty sample.
    if 'id' not in row:
        return {}
    key = identifier(row['id'])
    if not key.startswith(exam + ':'):
        raise ValueError('Invalid exam')
    tags = ('article', 'tense', 'agreement', 'preposition', 'plural')
    details = sorted({checked(code, tags) for code in row.get('grammar', [])})
    # Accuracy is an optional measurement. Missing assessments are not zero.
    task = dict(id=key, grammar=details, level=number(row.get('level', 0), 6))
    if row.get('accuracy') is not None:
        task['accuracy'] = number(row['accuracy'], 100)
    return task


def task_rows(rows, exam):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 15:
        raise ValueError('Invalid tasks')
    output = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('issues'), list):
            raise ValueError('Invalid row')
        issues = sorted({checked(key, CATEGORIES) for key in row['issues']})
        output.append(dict(**exercise(row, exam), task=checked(row.get('task'), TASKS[exam]), issues=issues,
                           recorded=row.get('recorded') is True, assessed=row.get('assessed') is True))
    return output


def delivery(data, mode):
    """Average exam pronunciation numbers. A missing check is absent, never zero."""
    row = data.get('delivery')
    if row is None:
        return {}
    if mode != 'exam' or not isinstance(row, dict) or number(row.get('checked'), 15) < 1:
        raise ValueError('Invalid delivery')
    result = dict(checked=row['checked'], accuracy=number(row.get('accuracy'), 100))
    if row.get('fluency') is not None:
        result['fluency'] = number(row['fluency'], 100)
    # Earlier reports covered only the first 30 seconds of up to three answers.
    if row.get('full') is True:
        result['full'] = True
    return dict(delivery=result)


def summary(data):
    exam = checked(data.get('exam'), TASKS)
    mode = checked(data.get('mode'), ('exam', 'practice'))
    rows = task_rows(data.get('tasks'), exam)
    band = checked(data.get('band', ''), ['', *RANGES[exam]])
    if mode == 'exam' and len(rows) not in ((12, 15) if exam == 'opic' else (11,)):
        raise ValueError('Incomplete exam')
    if band and (mode != 'exam' or not all(row['recorded'] for row in rows)):
        raise ValueError('Practice cannot have a band')
    metrics = {key: number(data.get(key), cap) for key, cap in
               [('seconds', 36000), ('words', 50000), ('distinct', 50000), ('fillers', 50000),
                ('wpm', 2000), ('pauses', 10000), ('samples', 15), ('audioSamples', 15)]}
    return dict(exam=exam, mode=mode, goal=checked(data.get('goal'), ['', *GOALS[exam]]),
                tasks=rows, band=band, **metrics, **delivery(data, mode))


def ensure_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS speaking_results (
        owner TEXT REFERENCES students(id) ON DELETE CASCADE,
        attempt TEXT NOT NULL, created INTEGER NOT NULL, summary TEXT NOT NULL, PRIMARY KEY(owner,attempt))""")
    # Exams are saved automatically, and the studio's connections do not enforce
    # foreign keys. Closing an account must still remove every saved recording.
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_speaking_results AFTER DELETE ON students
        BEGIN DELETE FROM speaking_results WHERE owner=OLD.id; END""")


def has_results(c, owner):
    ensure_table(c)
    return c.execute('SELECT 1 FROM speaking_results WHERE owner=? LIMIT 1', (owner,)).fetchone() is not None


def list_results(c, owner):
    ensure_table(c)
    archive.install(c)
    sql = '''SELECT attempt,created,summary,EXISTS(
        SELECT 1 FROM speaking_answers a WHERE a.owner=r.owner AND a.attempt=r.attempt)
        FROM speaking_results r WHERE owner=?'''
    rows = c.execute(sql + ' ORDER BY created DESC, rowid DESC LIMIT 60', (owner,))
    return [dict(json.loads(data), attempt=attempt, created=created, archived=bool(saved))
            for attempt, created, data, saved in rows]


def update_result(c, owner, data, created):
    ensure_table(c)
    action = checked(data.get('action'), ('save', 'delete'))
    attempt = attempt_id(data.get('attempt'))
    for part in (archive, reports, comments):
        part.install(c)
    # Decode media before taking the write lock. No raw content is
    # interpolated into the summary returned by list_results.
    if action == 'save':
        result = summary(data)
        answers = archive.prepare(data, result)
        report = reports.prepare(data, result, answers)
    with c:
        c.execute('BEGIN IMMEDIATE')
        if action == 'save':
            payload = json.dumps(result, ensure_ascii=False)
            # Keep the original timestamp and replace the corresponding
            # answer set when the learner saves newly generated feedback.
            c.execute("""INSERT INTO speaking_results(owner,attempt,created,summary) VALUES(?,?,?,?)
                         ON CONFLICT(owner,attempt) DO UPDATE SET summary=excluded.summary""",
                      (owner, attempt, created, payload))
            archive.replace(c, owner, attempt, answers, result['tasks'])
            reports.replace(c, owner, attempt, report)
            c.execute("""DELETE FROM speaking_results WHERE owner=? AND rowid NOT IN (
                SELECT rowid FROM speaking_results WHERE owner=? ORDER BY created DESC,rowid DESC LIMIT 60)""",
                      (owner, owner))
        else:
            c.execute('DELETE FROM speaking_results WHERE owner=? AND attempt=?', (owner, attempt))
    return list_results(c, owner)


def register_results(app, context, reply):
    register_review(app, context, reply)
    comments.register_comments(app, context, reply, ensure_table)

    @app.route('/api/studio/speaking-results', methods=['GET', 'POST'])
    def speaking_results():
        from flask import request
        if context.review_request():
            return context.error('사용할 수 없습니다.', 403)
        with context.db() as c:
            if request.method == 'GET' and context.auth():
                return reply({'rows': list_results(c, request.args.get('owner', ''))})
            student = active_member(c, member_lookup=context.student)
            if not student or context.auth():
                return context.error('회원 로그인이 필요합니다.', 403)
            owner = str(student['id'])
            if request.method == 'GET':
                from studio_question_bank import bank
                result = dict(account=owner, rows=list_results(c, owner))
                if request.args.get('practice') == '1':
                    result['library'] = bank(c, context.now())
                return reply(result)
            try:
                # The application default is 5 MiB. Only authenticated learners
                # can submit a full session with up to 48 MiB of encoded audio.
                request.max_content_length = 66 * 1024 * 1024
                data = context.body()
                if data.get('account') != owner:
                    return context.error('로그인을 확인해 주세요.', 403)
                if mock_guests.is_guest(owner) and data.get('action') == 'save':
                    ensure_table(c)
                    archive.install(c)
                    full = mock_guests.storage_error(c, owner, data.get('attempt'))
                    if full:
                        return context.error(full, 429)
                rows = update_result(c, owner, data, int(context.now().timestamp()))
                return reply({'account': owner, 'rows': rows})
            except (ValueError, TypeError, AttributeError):
                return context.error('결과를 확인해 주세요.')
