"""Member reports on shared journals and comments, and the teacher's decision.

A report names a post or one comment. It ends when its target is unshared or deleted,
and the reporter is never sent to a browser.
"""
from studio_support import contact_support
from flask import request

from studio_diary_comments import delete_comment
from studio_diary_community import PUBLIC_DIARY_TEXT, diary_display_names, requested_post, visible_post
from studio_diary_reports_schema import ensure_report_schema
from studio_diary_schema import ensure_diary_schema as schema
from studio_diary_sharing import set_visibility
from studio_diary_social import post_key

REASONS = {'abuse': '욕설·비방', 'sexual': '음란·불쾌한 내용', 'privacy': '개인정보 노출',
           'spam': '광고·도배', 'other': '기타'}
DAILY_REPORTS = 20
EXCERPT = 300


def comment_author(c, post, ident):
    row = c.execute('SELECT author FROM diary_comments WHERE id=? AND post_owner=? AND day=?',
                    (ident, post['owner'], post['day'])).fetchone()
    return row and row['author']


def save_report(c, post, comment, reporter, reason, stamp):
    """A repeated report is counted once. It reopens a target the teacher had kept."""
    c.execute("""INSERT INTO diary_reports(post_owner,day,comment_id,reporter,reason,created)
        VALUES(?,?,?,?,?,?) ON CONFLICT(post_owner,day,comment_id,reporter)
        DO UPDATE SET reason=excluded.reason,created=excluded.created,resolved_at=NULL
        WHERE diary_reports.resolved_at IS NOT NULL""",
        (post['owner'], post['day'], comment, reporter, reason, stamp))


def open_reports(c, labels):
    items = {}
    for row in c.execute(f"""SELECT r.post_owner,r.day,r.comment_id,r.reason,
            CASE WHEN r.comment_id='' THEN {PUBLIC_DIARY_TEXT} ELSE dc.text END AS text,
            CASE WHEN r.comment_id='' THEN r.post_owner ELSE dc.author END AS author
            FROM diary_reports r JOIN private_diary d ON d.owner=r.post_owner AND d.day=r.day
            LEFT JOIN diary_comments dc ON dc.id=r.comment_id
            WHERE r.resolved_at IS NULL ORDER BY r.created DESC,r.rowid DESC"""):
        key = (row['post_owner'], row['day'], row['comment_id'])
        item = items.setdefault(key, dict(
            post=post_key(row['post_owner'], row['day']), comment=row['comment_id'], day=row['day'][:10],
            display_name=labels.get(row['author'], 'Member'), text=(row['text'] or '')[:EXCERPT],
            reasons=[], count=0))
        item['count'] += 1
        if REASONS[row['reason']] not in item['reasons']:
            item['reasons'].append(REASONS[row['reason']])
    return list(items.values())


def register_diary_reports(app, db, diary_owner, teacher_allowed, teacher_display_name,
                           teacher_owner, now, reply):
    def requested_target(c, viewer, data):
        """The visible post and comment id, or an error reply."""
        key, comment = requested_post(data), data.get('comment', '') if isinstance(data, dict) else ''
        if not key or not isinstance(comment, str) or len(comment) > 64:
            return None, '', reply(400, error='게시글을 확인해 주세요.')
        post = visible_post(c, key, now().date().isoformat(), teacher_owner, viewer=viewer)
        if not post or comment and not comment_author(c, post, comment):
            return None, '', reply(404, error='이미 삭제되었거나 볼 수 없는 글입니다.')
        return post, comment, None

    @app.post('/api/diary/community/report')
    def report_shared_diary():
        reporter = diary_owner()
        if not reporter or teacher_allowed():
            return reply(403, error='회원 로그인 후 이용해 주세요.')
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('reason'), str) or data['reason'] not in REASONS:
            return reply(400, error='신고 이유를 선택해 주세요.')
        with db() as c:
            schema(c)
            ensure_report_schema(c)
            c.execute('BEGIN IMMEDIATE')
            post, comment, failure = requested_target(c, reporter, data)
            if failure is not None:
                return failure
            if reporter == (comment_author(c, post, comment) if comment else post['owner']):
                return reply(400, error='내가 쓴 글은 신고할 수 없습니다.')
            today = now().date().isoformat()
            if c.execute('SELECT COUNT(*) FROM diary_reports WHERE reporter=? AND substr(created,1,10)=?',
                         (reporter, today)).fetchone()[0] >= DAILY_REPORTS:
                return reply(429, error=contact_support('오늘은 더 신고할 수 없습니다.'))
            save_report(c, post, comment, reporter, data['reason'], now().isoformat())
            c.commit()
        return reply(ok=True)

    @app.route('/api/diary/community/reports', methods=['GET', 'POST'])
    def review_diary_reports():
        if not teacher_allowed():
            return reply(403, error='관리자 로그인이 필요합니다.')
        with db() as c:
            schema(c)
            ensure_report_schema(c)
            if request.method == 'POST':
                data = request.get_json(silent=True)
                action = data.get('action') if isinstance(data, dict) else None
                if action not in ('keep', 'remove'):
                    return reply(400, error='처리 방법을 확인해 주세요.')
                c.execute('BEGIN IMMEDIATE')
                post, comment, failure = requested_target(c, teacher_owner, data)
                if failure is not None:
                    return failure
                if action == 'keep':
                    c.execute("""UPDATE diary_reports SET resolved_at=? WHERE post_owner=? AND day=?
                        AND comment_id=? AND resolved_at IS NULL""",
                        (now().isoformat(), post['owner'], post['day'], comment))
                elif comment:
                    delete_comment(c, post['owner'], post['day'], teacher_owner, True, {'id': comment}, reply)
                else:
                    # Only the shared copy ends. The writer keeps the private journal.
                    set_visibility(c, post['owner'], post['day'], 'private', False, now)
                c.commit()
            labels = diary_display_names(c, teacher_display_name, teacher_owner)
            return reply(items=open_reports(c, labels))
