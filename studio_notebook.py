"""Student-owned vocabulary and saved posts. Callers authenticate the owner and hold the write transaction."""
import json
import time

from studio_board import scrap_snapshot
import studio_toofish_stats as toofish_stats
from studio_items import StudioActionError, decode_item, studio_save, studio_text
from studio_post_slides import LEVELS, add_slide_scrap
from studio_question_rules import attempt_id
from studio_vocab_details import dictionary_details, folder_name, normalized, same_meaning
from studio_vocab_review import set_vocab_mastered
from studio_request_context import now


NOTEBOOK_ACTIONS = ('scrap_add', 'daily_scrap_add', 'scrap_delete', 'vocab_add', 'vocab_update', 'vocab_delete',
                    'vocab_review', 'scrap_excerpt', 'scrap_update', 'scrap_progress', 'slide_scrap_add')


def notebook_items(db, owner):
    """The teacher view shows vocabulary first, with the newest item first in each section."""
    rows = db.execute("""SELECT id,kind,owner,created,payload FROM studio_items
                         WHERE owner=? AND kind IN ('vocab','scrap') ORDER BY kind DESC,created DESC""", (owner,))
    return [decode_item(row) for row in rows]


def check_notebook_account(owner, data):
    """Reject stale selection dialogs after another tab changes accounts."""
    if 'account' in data and data['account'] != owner:
        raise StudioActionError('로그인을 다시 확인해 주세요.', 403)


def speaking_origin(data):
    # An attempt can be in progress or never archived. Only the owner-scoped
    # speaking answers endpoint may resolve this opaque reference to an answer.
    exam, mode, question = (data.get(key) for key in ('source_exam', 'source_mode', 'source_question'))
    if exam not in ('opic', 'toss') or mode not in ('practice', 'exam'):
        raise ValueError('Invalid exam.')
    if type(question) is not int or not 1 <= question <= (15 if exam == 'opic' else 11):
        raise ValueError('Invalid question number.')
    if data.get('source_page') is not None:
        raise ValueError('Invalid source page.')
    return dict(source_kind='speaking', source_id=attempt_id(data.get('source_id')),
                source_exam=exam, source_mode=mode, source_question=question)


# Links are optional metadata, not permission grants. No private document titles are
# copied into the teacher-visible notebook; only the expressly selected text is saved.
def notebook_origin(db, owner, data, restricted):
    kind = studio_text(data, 'source_kind', 24, required=False)
    if not kind:
        return {}
    if restricted:
        raise StudioActionError('Member sign-in required.', 403)
    if kind == 'speaking':
        return speaking_origin(data)
    if kind not in ('reader', 'journal', 'material', 'lesson_note', 'community', 'manual', 'my_note', 'toofish', 'toofish_scrap'):
        raise ValueError('Invalid notebook source.')
    ident = studio_text(data, 'source_id', 160, required=False)
    if kind in ('toofish', 'toofish_scrap'):
        if not ident or data.get('source_page') is not None:
            raise ValueError('Invalid notebook source.')
        if kind == 'toofish_scrap':
            post = toofish_stats.scrap_origin(db, owner, ident)
            if post is None:
                raise StudioActionError('Source not found.', 404)
            # An old or deleted saved copy remains usable even without an attributable post.
            return dict(source_kind='toofish', source_id=post) if post else dict(source_kind='community')
        if not toofish_stats.published_post(db, ident):
            raise StudioActionError('Source not found.', 404)
        return dict(source_kind='toofish', source_id=ident)
    if ident:
        if kind == 'reader':
            valid = db.execute("SELECT 1 FROM reader_library WHERE id=? AND owner=? AND (expires IS NULL OR expires>?)",
                               (ident, owner, time.time())).fetchone()
        elif kind == 'journal':
            valid = db.execute("SELECT 1 FROM private_diary WHERE day=? AND owner=?", (ident, owner)).fetchone()
        elif kind == 'my_note':
            valid = db.execute("SELECT 1 FROM student_notes WHERE id=? AND owner=?", (ident, owner)).fetchone()
        elif kind in ('material', 'lesson_note'):
            valid = db.execute("SELECT 1 FROM studio_items WHERE id=? AND owner=? AND kind=?",
                               (ident, owner, 'lesson_material' if kind == 'material' else 'note')).fetchone()
        else:
            # Public community text is explicitly copied by the user. Do not store
            # an unverified public-post identifier or retrieve a private journal.
            raise ValueError('Invalid notebook source.')
        if not valid:
            raise StudioActionError('Source not found.', 404)
    origin = dict(source_kind=kind)
    if ident:
        origin['source_id'] = ident
    page = data.get('source_page')
    if page is not None:
        if kind not in ('reader', 'material', 'lesson_note') or type(page) is not int or not 1 <= page <= 100000:
            raise ValueError('Invalid source page.')
        origin['source_page'] = page
    return origin


def save_excerpt(db, owner, data, restricted):
    text = studio_text(data, 'text', 4000)
    title = studio_text(data, 'title', 160, required=False)
    origin = notebook_origin(db, owner, data, restricted)
    rows = db.execute("""SELECT json_extract(payload,'$.source_type') source_type,
        json_extract(payload,'$.text') text,json_extract(payload,'$.source_kind') source_kind,
        json_extract(payload,'$.source_id') source_id,json_extract(payload,'$.source_page') source_page,
        json_extract(payload,'$.source_exam') source_exam,json_extract(payload,'$.source_mode') source_mode,
        json_extract(payload,'$.source_question') source_question
        FROM studio_items WHERE kind='scrap' AND owner=?""", (owner,))
    count = 0
    for row in rows:
        count += 1
        previous = dict(row)
        if previous.get('source_type') == 'excerpt' and previous.get('text') == text and all(
                previous.get(key) == value for key, value in origin.items()):
            return True
    if count >= 300:
        raise ValueError('최대 300개까지 스크랩할 수 있습니다.')
    studio_save(db, 'scrap', owner, dict(title=title or 'Saved excerpt', text=text,
                source_type='excerpt', memo=studio_text(data, 'memo', 1000, required=False), **origin))
    return False


def update_saved_item(db, owner, kind, data, edits):
    ident = studio_text(data, 'id', 100)
    row = db.execute("SELECT payload FROM studio_items WHERE kind=? AND id=? AND owner=?",
                     (kind, ident, owner)).fetchone()
    if not row:
        raise StudioActionError('Notebook item not found.', 404)
    payload = json.loads(row['payload'])
    payload.update(edits)
    studio_save(db, kind, owner, payload, ident)


def lesson_place(data):
    """Where a member stopped in a scrap's picture lesson, and the words answered wrong so far."""
    lesson = data.get('lesson')
    if not isinstance(lesson, dict):
        raise ValueError('Invalid lesson progress.')
    step, total, done, missed = (lesson.get(key) for key in ('step', 'total', 'done', 'missed'))
    if type(step) is not int or type(total) is not int or not 0 <= step <= total <= 140 or type(done) is not bool:
        raise ValueError('Invalid lesson progress.')
    if not isinstance(missed, list) or len(missed) > 120 or any(not isinstance(word, str) or len(word) > 200 for word in missed):
        raise ValueError('Invalid lesson progress.')
    if 'level' in lesson and lesson['level'] not in LEVELS:
        raise ValueError('Invalid lesson progress.')
    # The picture or word itself, so the place follows it when the post's pictures change order.
    at = lesson.get('at', '')
    if not isinstance(at, str) or len(at) > 200:
        raise ValueError('Invalid lesson progress.')
    return dict(step=step, total=total, done=done, missed=missed, **({'level': lesson['level']} if 'level' in lesson else {}),
                **({'at': at} if at else {}))


def add_expression(db, owner, data, restricted):
    expression = studio_text(data, 'expression', 200)
    meaning = studio_text(data, 'meaning', 1000, required=False)
    details = dictionary_details(data)
    key = normalized(expression)
    count = 0
    # Keep Python Unicode case folding for older Korean and English entries.
    # Stream just the comparison fields, even if a legacy entry carries other large fields.
    for previous, definition in db.execute("""SELECT json_extract(payload,'$.expression'), json_extract(payload,'$.meaning')
                                              FROM studio_items WHERE kind='vocab' AND owner=?""", (owner,)):
        count += 1
        if key != normalized(previous):
            continue
        # Dictionary wording varies between lookups, so compare its glosses. Typed meanings stay exact.
        if not meaning or (definition or '') == meaning or (data.get('from_dictionary') is True and same_meaning(definition, meaning)):
            return True
    if count >= 300:
        raise ValueError('최대 300개까지 저장할 수 있습니다.')
    payload = dict(expression=expression, meaning=meaning, **details, **notebook_origin(db, owner, data, restricted))
    if data.get('material_id'):
        if restricted:
            raise StudioActionError('Member sign-in required.', 403)
        material = studio_text(data, 'material_id', 100)
        if not db.execute("SELECT 1 FROM studio_items WHERE kind='lesson_material' AND id=? AND owner=?", (material,owner)).fetchone():
            raise StudioActionError('Material not found.', 404)
        payload['material_id'] = material
    studio_save(db, 'vocab', owner, payload)
    if payload.get('source_kind') == 'toofish' and payload.get('source_id'):
        toofish_stats.record_vocabulary_add(db, payload['source_id'])
    return False


def add_scrap(db, owner, post_id, daily):
    snapshot = scrap_snapshot(db, post_id, daily)
    if snapshot is None:
        raise StudioActionError('Post not found.', 404)
    count, saved = db.execute("""SELECT COUNT(*), MAX(CASE WHEN json_valid(payload)
                                 THEN json_extract(payload,'$.post_id')=? END) FROM studio_items
                                 WHERE kind='scrap' AND owner=?""", (snapshot['post_id'], owner)).fetchone()
    if saved:
        return True
    if count >= 300:
        raise ValueError('최대 300개까지 스크랩할 수 있습니다.')
    studio_save(db, 'scrap', owner, snapshot)
    return False


def update_notebook(db, owner, action, data, *, restricted, review_scope):
    check_notebook_account(owner, data)
    if action == 'vocab_add':
        return add_expression(db, owner, data, restricted or bool(review_scope and data.get('source_kind') in ('toofish', 'toofish_scrap')))
    if action == 'vocab_update':
        edits = {'meaning': studio_text(data, 'meaning', 1000, required=False)}
        if 'expression' in data:
            edits['expression'] = studio_text(data, 'expression', 200)
        if 'folder' in data:
            edits['folder'] = folder_name(data)
        update_saved_item(db, owner, 'vocab', data, edits)
    elif action == 'vocab_review':
        if restricted:
            raise StudioActionError('Member sign-in required.', 403)
        if type(data.get('mastered')) is not bool:
            raise ValueError('Invalid review status.')
        try:
            set_vocab_mastered(db, owner, studio_text(data, 'id', 100), data['mastered'], now().date())
        except LookupError as exc:
            raise StudioActionError(str(exc), 404) from exc
    elif action == 'vocab_delete':
        db.execute("DELETE FROM studio_items WHERE kind='vocab' AND id=? AND owner=?", (studio_text(data,'id',100),owner))
    elif restricted:
        raise StudioActionError('Member sign-in required.', 403)
    elif action == 'scrap_excerpt':
        return save_excerpt(db, owner, data, restricted)
    elif action == 'scrap_update':
        update_saved_item(db, owner, 'scrap', data, {'memo': studio_text(data, 'memo', 1000, required=False)})
    elif action == 'scrap_progress':
        update_saved_item(db, owner, 'scrap', data, {'lesson': lesson_place(data)})
    elif action == 'scrap_delete':
        db.execute("DELETE FROM studio_items WHERE kind='scrap' AND id=? AND owner=?", (studio_text(data,'id',100),owner))
    elif action in ('scrap_add', 'daily_scrap_add', 'slide_scrap_add'):
        if review_scope:
            if action != 'scrap_add':
                raise StudioActionError('Member sign-in required.', 403)
            raise StudioActionError('Post not found.', 404)
        if action == 'slide_scrap_add':
            return add_slide_scrap(db, owner, data)
        return add_scrap(db, owner, studio_text(data, 'post_id', 100), action == 'daily_scrap_add')
    else:
        raise ValueError('Invalid notebook action.')
    return False
