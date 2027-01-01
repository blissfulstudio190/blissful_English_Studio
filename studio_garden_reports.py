"""Members report a comment, a conversation or a shared note. The teacher decides.

A report ends with its target. Only the reported words reach the teacher, never the rest of a conversation.
"""
from studio_support import contact_support
import time

import studio_request_context as context
from studio_http import private_json

REASONS = {'abuse': '욕설·비방', 'sexual': '음란·불쾌한 내용', 'privacy': '개인정보 노출',
           'spam': '광고·도배', 'other': '기타'}
DAILY_REPORTS = 20
MESSAGES = 5
KIND_NAMES = {'comment': 'Greenhouse 댓글', 'message': '회원 메시지', 'note': '오답노트 · 단어장',
              'story': '스토리', 'answer': '오늘의 질문 답'}


def report_schema(c):
    # The first table allowed three kinds only. Its open reports move here once; the empty table stays for a rollback.
    c.execute("""CREATE TABLE IF NOT EXISTS community_reports(
        kind TEXT NOT NULL, target TEXT NOT NULL, reporter TEXT NOT NULL, reported TEXT NOT NULL, reason TEXT NOT NULL,
        excerpt TEXT NOT NULL, created REAL NOT NULL, resolved REAL, PRIMARY KEY(kind,target,reporter))""")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='garden_reports'").fetchone():
        c.execute('INSERT OR IGNORE INTO community_reports SELECT * FROM garden_reports')
        c.execute('DELETE FROM garden_reports')
    c.execute("""CREATE TRIGGER IF NOT EXISTS community_reports_comment AFTER DELETE ON garden_comments BEGIN
        DELETE FROM community_reports WHERE kind='comment' AND target=OLD.id;
    END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS community_reports_member AFTER DELETE ON students BEGIN
        DELETE FROM community_reports WHERE reporter=OLD.id OR reported=OLD.id;
    END""")


def save_report(c, kind, target, me, reported, excerpt, reason):
    """The caller has checked that `me` can see the target. Returns the response."""
    if not isinstance(reason, str) or reason not in REASONS:
        return context.error('신고 이유를 선택해 주세요.')
    if me == reported:
        return context.error('내가 쓴 글은 신고할 수 없어요.')
    now = time.time()
    if c.execute('SELECT COUNT(*) FROM community_reports WHERE reporter=? AND created>?', (me, now - 86400)).fetchone()[0] >= DAILY_REPORTS:
        return context.error(contact_support('오늘은 더 신고할 수 없어요.'), 429)
    c.execute("""INSERT INTO community_reports VALUES(?,?,?,?,?,?,?,NULL) ON CONFLICT(kind,target,reporter)
        DO UPDATE SET reason=excluded.reason,excerpt=excluded.excerpt,created=excluded.created,resolved=NULL""",
        (kind, target, me, reported, reason, excerpt[:1500], now))
    return private_json(ok=True)


def report_comment(c, garden, me, data):
    row = isinstance(data.get('id'), str) and c.execute(
        'SELECT * FROM garden_comments WHERE id=? AND garden=?', (data['id'], garden)).fetchone()
    if not row:
        return context.error('이미 삭제된 댓글이에요.', 404)
    return save_report(c, 'comment', row['id'], me, row['author'], row['text'], data.get('reason'))


def report_messages(c, me, other, pair, data):
    rows = c.execute('SELECT body FROM friend_messages WHERE thread=? AND sender=? ORDER BY id DESC LIMIT ?',
                     (pair['thread'], other, MESSAGES)).fetchall() if pair else []
    if not rows:
        return context.error('신고할 메시지가 없어요.', 404)
    # The newest words matter most if the text must be cut.
    text = '\n'.join(r['body'][:280] for r in reversed(rows))
    return save_report(c, 'message', pair['thread'], me, other, text, data.get('reason'))


def report_list(c):
    items = {}
    for row in c.execute("""SELECT r.*,s.name AS real_name,s.nickname FROM community_reports r JOIN students s ON s.id=r.reported
            WHERE r.resolved IS NULL ORDER BY r.created DESC"""):
        item = items.setdefault((row['kind'], row['target'], row['reported']), dict(
            kind=row['kind'], target=row['target'], title=KIND_NAMES[row['kind']], text=row['excerpt'], reasons=[], count=0,
            name=row['real_name'] + (f" ({row['nickname']})" if row['nickname'] else '')))
        item['count'] += 1
        if REASONS[row['reason']] not in item['reasons']:
            item['reasons'].append(REASONS[row['reason']])
    return private_json(items=list(items.values()))


def decide(c, data):
    kind, target, remove = data.get('kind'), data.get('target'), data.get('remove')
    if not isinstance(kind, str) or not isinstance(target, str) or type(remove) is not bool or remove and kind == 'message':
        return context.error('처리 방법을 확인해 주세요.')
    if remove and kind == 'comment':
        c.execute('DELETE FROM garden_comments WHERE id=?', (target,))
    elif remove and kind == 'story':
        c.execute('DELETE FROM stories WHERE id=?', (target,))
    elif remove and kind == 'answer':
        c.execute("UPDATE daily_answers SET text='' WHERE id=?", (target,))
    elif remove:
        c.execute('INSERT OR REPLACE INTO shared_note_hidden VALUES(?,1)', (target,))
    # A settled report keeps no copy of the words.
    c.execute("UPDATE community_reports SET resolved=?,excerpt='' WHERE kind=? AND target=? AND resolved IS NULL",
              (time.time(), kind, target))
    return report_list(c)


def report_notices(c, reads):
    for row in c.execute("""SELECT kind,target,COUNT(*) AS total,MAX(created) AS latest FROM community_reports
            WHERE resolved IS NULL GROUP BY kind,target"""):
        key = f"garden_report:{row['kind']}:{row['target']}:{row['latest']}"
        yield dict(id=key, title='커뮤니티 신고 · 확인 필요', detail=f"{KIND_NAMES[row['kind']]} · 신고 {row['total']}건",
                   created=row['latest'], read=key in reads, target='garden_reports', note_id='')
