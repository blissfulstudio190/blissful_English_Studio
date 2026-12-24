"""The lead instructor's note on one saved mock exam. It outlives re-saves, not deletion."""

from studio_notice_visibility import queue_content_notification
from studio_question_rules import attempt_id
from studio_speaking_review import assigned_lead

LIMIT = 1000
NOTICE = 'exam_comment_notice'


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS speaking_comments(
        owner TEXT NOT NULL, attempt TEXT NOT NULL, instructor TEXT NOT NULL, text TEXT NOT NULL,
        created INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(owner,attempt),
        FOREIGN KEY(owner,attempt) REFERENCES speaking_results(owner,attempt) ON DELETE CASCADE)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS remove_speaking_comment AFTER DELETE ON speaking_results
        BEGIN DELETE FROM speaking_comments WHERE owner=OLD.owner AND attempt=OLD.attempt; END""")


def saved_exam(db, owner, attempt):
    return db.execute("""SELECT 1 FROM speaking_results WHERE owner=? AND attempt=?
                         AND json_extract(summary,'$.mode')='exam'""", (owner, attempt)).fetchone()


def write(db, key, login, data, now, notify=queue_content_notification):
    owner, attempt = key
    if data.get('action') == 'delete':
        db.execute('DELETE FROM speaking_comments WHERE owner=? AND attempt=?', key)
        return ''
    text = data.get('text')
    if data.get('action') != 'save' or not isinstance(text, str) or not 1 <= len(text.strip()) <= LIMIT:
        raise ValueError('Invalid comment')
    text = text.strip()
    changed = db.execute('UPDATE speaking_comments SET text=?,instructor=?,updated=? WHERE owner=? AND attempt=?',
                         (text, login, now, *key)).rowcount
    if not changed:
        db.execute('INSERT INTO speaking_comments VALUES(?,?,?,?,?,?)', (*key, login, text, now, now))
        # The event key is unique per exam, so an edit or a rewritten comment stays quiet.
        notify(db, NOTICE, attempt, owner)
    return text


def register_comments(app, context, reply, ensure_results):
    @app.post('/api/studio/speaking-comment')
    def speaking_comment():
        data = context.body()
        with context.db() as db, db:
            # Check the session, role and assignment inside the write transaction.
            db.execute('BEGIN IMMEDIATE')
            login = assigned_lead(db, context, data.get('owner'))
            if not login:
                return context.error('담당 학생의 원본 열람 권한이 있는 계정만 작성할 수 있습니다.', 403)
            try:
                key = (data['owner'], attempt_id(data.get('attempt')))
                ensure_results(db)
                if not saved_exam(db, *key):
                    return context.error('저장된 실전 모의고사가 없습니다.', 404)
                install(db)
                return reply(dict(comment=write(db, key, login, data, int(context.now().timestamp()))))
            except (ValueError, TypeError):
                return context.error(f'코멘트를 {LIMIT}자 이내로 작성해 주세요.')
