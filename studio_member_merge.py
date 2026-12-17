from studio_items import studio_read, studio_save
from studio_web import app


def merge_private_student_records(c, source, target):
    """Move teacher-created records into a verified member, in the caller's transaction."""
    old, new = source['id'], target['id']
    if old == new:
        raise ValueError('같은 프로필은 병합할 수 없습니다.')
    if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND status IN ('pending','bank_pending','card_pending','processing','review','refund_pending')",(old,)).fetchone() or c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('pending','processing','review')",(old,)).fetchone():
        raise ValueError('처리 중인 결제 또는 예약을 먼저 정리해 주세요.')
    if c.execute("SELECT 1 FROM lesson_note_drafts a JOIN lesson_note_drafts b ON a.booking=b.booking WHERE a.owner=? AND b.owner=?",(old,new)).fetchone():
        raise ValueError('양쪽에 같은 수업일지 초안이 있습니다. 먼저 초안을 저장해 주세요.')
    # Keep both accounts' records, original IDs, dates, pass balances and visibility kinds.
    # Never replace the member's credentials or silently discard a conflicting record.
    tables = {
        'pass_orders':'student_id', 'pass_adjustments':'student_id', 'manual_payment_receipts':'student_id', 'accounting_entries':'student_id',
        'booking_events':'student_id', 'studio_items':'owner',
        'lesson_note_drafts':'owner', 'teacher_notice_events':'owner',
        'content_notification_events':'student_id', 'site_reminders':'owner',
        'site_notification_reads':'owner', 'learning_garden':'owner',
        'learning_garden_cycles':'owner', 'referral_codes':'student_id',
        'board_posts':'author_id', 'board_comments':'student_id',
        'board_comment_likes':'student_id', 'board_scrap_events':'student_id',
        'post_thanks':'student_id',
    }
    existing={r['name'] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table,column in tables.items():
        if table in existing:
            c.execute(f'UPDATE "{table}" SET "{column}"=? WHERE "{column}"=?',(new,old))
    if 'site_notification_dismissals' in existing:
        c.execute('INSERT OR IGNORE INTO site_notification_dismissals(owner,event_key) SELECT ?,event_key FROM site_notification_dismissals WHERE owner=?',(new,old))
        c.execute('DELETE FROM site_notification_dismissals WHERE owner=?',(old,))
    c.execute('UPDATE bookings SET student_id=?,name=?,email=?,phone=? WHERE student_id=?',(new,target['name'],target['email'],target['phone'],old))
    for item in studio_read(c,'referral'):
        if item.get('referrer')==old:
            if item['owner']==new:
                raise ValueError('추천 기록이 충돌합니다. 병합할 수 없습니다.')
            payload={k:v for k,v in item.items() if k not in ('id','kind','owner','created')}
            payload['referrer']=new
            studio_save(c,'referral',item['owner'],payload,item['id'])
    if len(studio_read(c,'referral',new))>1:
        raise ValueError('양쪽에 추천 기록이 있습니다. 병합할 수 없습니다.')
    if not target['birth_date'] and source['birth_date']:
        c.execute('UPDATE students SET birth_date=? WHERE id=?',(source['birth_date'],new))
    # A private placeholder never has an authenticated session. Revoke any obsolete tokens.
    for table,column in (('account_tokens','student_id'),('student_remember_sessions','student_id'),('student_invitations','student_id')):
        c.execute(f'DELETE FROM "{table}" WHERE "{column}"=?',(old,))
    # If future features add another owner table, fail closed rather than deleting its records.
    owner_columns={'owner','student_id','author_id','post_owner','author','referrer'}
    for table in existing-{'students'}:
        quoted='"'+table.replace('"','""')+'"'
        for column in {r['name'] for r in c.execute('PRAGMA table_info('+quoted+')')} & owner_columns:
            if c.execute('SELECT 1 FROM '+quoted+' WHERE "'+column+'"=? LIMIT 1',(old,)).fetchone():
                raise ValueError('별도 연결이 필요한 기록이 있어 병합하지 않았습니다.')
    c.execute('DELETE FROM students WHERE id=?',(old,))
    app.logger.info('Teacher merged private student profile %s into %s',old,new)
