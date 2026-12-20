"""Private expression writing for vocabulary and mistake items.

Both target types share the same draft, revision, consent, proofreading budget
and correction pipeline. Only the item owner may read or change their draft.
The existing table and endpoint remain compatible with vocabulary clients.
"""
import json
import os

from flask import request

from studio_items import studio_read, studio_text
from studio_learning_rules import mistake_candidates


def init_vocab_practice(c):
    c.execute("""CREATE TABLE IF NOT EXISTS vocab_writing_practice (
        item_id TEXT PRIMARY KEY, expression TEXT NOT NULL, original TEXT NOT NULL,
        corrected TEXT NOT NULL DEFAULT '', feedback TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS vocab_writing_item_deleted
        AFTER DELETE ON studio_items WHEN OLD.kind='vocab' BEGIN
        DELETE FROM vocab_writing_practice WHERE item_id=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS mistake_writing_item_deleted
        AFTER DELETE ON studio_items WHEN OLD.kind='mistake' BEGIN
        DELETE FROM vocab_writing_practice WHERE item_id=OLD.id; END""")


def enabled():
    # Separate explicit operational approval; this does not enable journal AI.
    return os.environ.get('VOCAB_AI_APPROVED') == '1' and bool(os.environ.get('OPENAI_API_KEY'))


def expression_for(c, owner, ident, kind='vocab'):
    row = c.execute("SELECT payload FROM studio_items WHERE id=? AND owner=? AND kind=?",
                    (ident, owner, kind)).fetchone()
    if not row:
        return None
    expression = json.loads(row['payload']).get('expression' if kind == 'vocab' else 'after')
    return expression if isinstance(expression, str) and expression.strip() else None


def practice_state(c, ident, expression):
    row = c.execute('SELECT * FROM vocab_writing_practice WHERE item_id=?', (ident,)).fetchone()
    if not row:
        return dict(original='', corrected='', feedback='', revision=0)
    same = row['expression'] == expression
    return dict(original=row['original'], corrected=row['corrected'] if same else '',
                feedback=row['feedback'] if same else '', revision=row['revision'])


def normalized(value):
    return ' '.join(str(value or '').casefold().split())


def linked_mistakes(c, owner, ident, expression, kind='vocab'):
    """Explicit links; vocabulary also recognizes previously saved matching phrases."""
    return [r for r in studio_read(c, 'mistake', owner)
            if r['id'] != ident and (ident in (r.get(f'source_{kind}_ids') or []) or
                (kind == 'vocab' and normalized(r.get('after')) == normalized(expression)))]


def result(c, owner, ident, expression, kind='vocab'):
    practice = practice_state(c, ident, expression)
    mistakes = linked_mistakes(c, owner, ident, expression, kind)
    keys = {r['key'] for r in mistakes if r.get('key')}
    if kind == 'mistake':
        keys.update(r['key'] for r in studio_read(c, 'mistake', owner) if r['id'] == ident and r.get('key'))
    candidates = mistake_candidates(practice['original'], practice['corrected'], practice['feedback'])
    return dict(practice=practice, ai_enabled=enabled(),
                candidates=[dict(r, saved=r['key'] in keys) for r in candidates if r['priority']],
                mistakes=mistakes)


def save_draft(c, ident, expression, original, revision):
    row = c.execute('SELECT expression,original FROM vocab_writing_practice WHERE item_id=?', (ident,)).fetchone()
    if row and row['expression'] == expression and row['original'] == original:
        return revision
    revision += 1
    c.execute("""INSERT INTO vocab_writing_practice(item_id,expression,original,corrected,feedback,revision)
        VALUES(?,?,?,'','',?) ON CONFLICT(item_id) DO UPDATE SET
        expression=excluded.expression,original=excluded.original,corrected='',feedback='',revision=excluded.revision""",
        (ident, expression, original, revision))
    return revision


def register_vocab_practice(app, db, member_id, now, reply, schema,
                            reserve_correction, request_correction, correction_failure):
    # Avoid importing the journal route module at import time.
    from studio_mistake_review import save_mistakes

    @app.route('/api/learning/vocab-practice', methods=['GET', 'POST'])
    def vocab_practice():
        owner = member_id()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')
        data = request.get_json(silent=True) if request.method == 'POST' else dict(id=request.args.get('id', ''), kind=request.args.get('kind', 'vocab'))
        if not isinstance(data, dict):
            return reply(400, error='잘못된 요청입니다.')
        try:
            ident = studio_text(data, 'id', 100)
        except ValueError:
            return reply(400, error='표현을 확인해 주세요.')
        kind = data.get('kind', 'vocab')
        if kind not in ('vocab', 'mistake'):
            return reply(400, error='연습 항목을 확인해 주세요.')
        today = now().date().isoformat()
        reservation = kind + ':' + ident
        with db() as c:
            if request.method == 'POST':
                schema(c)
                c.execute('BEGIN IMMEDIATE')
            expression = expression_for(c, owner, ident, kind)
            if expression is None:
                return reply(404, error='저장한 표현을 찾을 수 없습니다.')
            if request.method == 'GET':
                return reply(**result(c, owner, ident, expression, kind))
            if not c.execute('SELECT 1 FROM students WHERE id=?', (owner,)).fetchone():
                return reply(403, error='회원 로그인 후 이용해 주세요.')
            action = data.get('action')
            state = practice_state(c, ident, expression)
            revision = data.get('revision')
            if type(revision) is not int or revision != state['revision']:
                return reply(409, error='다른 화면에서 변경된 연습입니다. 다시 열어 주세요.')
            if action == 'save_mistakes':
                keys = data.get('keys')
                candidates = [r for r in mistake_candidates(state['original'], state['corrected'], state['feedback']) if r['priority']]
                valid = {r['key'] for r in candidates}
                if (not isinstance(keys, list) or not 1 <= len(keys) <= 8 or
                        any(not isinstance(k, str) or k not in valid for k in keys)):
                    return reply(400, error='저장할 교정 항목을 선택해 주세요.')
                saved = save_mistakes(c, owner, today, candidates, keys,
                                      **{'source_vocab_id' if kind == 'vocab' else 'source_mistake_id': ident})
                payload = result(c, owner, ident, expression, kind)
                c.commit()
                return reply(saved=saved, **payload)
            if action not in ('save', 'correct'):
                return reply(400, error='잘못된 요청입니다.')
            try:
                original = studio_text(data, 'original', 500, required=action == 'correct')
            except ValueError:
                return reply(400, error='영어 문장을 500자 이내로 입력해 주세요.')
            if action == 'correct':
                if not enabled():
                    return reply(503, error='현재 AI 교정 기능을 이용할 수 없습니다.')
                if data.get('consent') is not True:
                    return reply(403, error='AI 문장 전송에 동의해 주세요.')
                if original == state['original'] and state['corrected']:
                    return reply(**result(c, owner, ident, expression, kind))
            revision = save_draft(c, ident, expression, original, revision)
            if action == 'save':
                payload = result(c, owner, ident, expression, kind)
                c.commit()
                return reply(**payload)
            token, error = reserve_correction(c, owner, reservation, today)
            if error is not None:
                return error
        try:
            corrected, feedback = request_correction(original, today, target_expression=expression)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            return correction_failure(owner, reservation, today, token, exc)
        with db() as c:
            schema(c)
            c.execute('BEGIN IMMEDIATE')
            released = c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                                 (owner, reservation, token))
            if not released.rowcount:
                return reply(409, error='연습이 변경되었어요. 다시 열어 주세요.')
            if expression_for(c, owner, ident, kind) != expression:
                c.commit()
                return reply(409, error='표현이 변경되었어요. 다시 열어 주세요.')
            updated = c.execute("""UPDATE vocab_writing_practice SET corrected=?,feedback=?,revision=revision+1
                WHERE item_id=? AND expression=? AND original=? AND revision=?""",
                (corrected, feedback, ident, expression, original, revision))
            if not updated.rowcount:
                c.commit()
                return reply(409, error='연습 문장이 변경되었어요. 다시 열어 주세요.')
            payload = result(c, owner, ident, expression, kind)
            c.commit()
        return reply(**payload)
