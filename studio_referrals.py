import json
import secrets

import studio_request_context as context
import studio_teacher_bookings as teacher_bookings
from studio_items import StudioActionError, studio_save, studio_text


def referral_code(c, owner):
    # Stable per-account alias, with a uniqueness constraint for concurrent requests.
    while True:
        row=c.execute('SELECT code FROM referral_codes WHERE student_id=?',(owner,)).fetchone()
        if row: return row['code']
        code=''.join(secrets.choice('23456789ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(8))
        c.execute('INSERT OR IGNORE INTO referral_codes(student_id,code) VALUES(?,?)',(owner,code))


def submit_referral(c, owner, data):
    if context.throttled('referral'):
        raise StudioActionError('Too many attempts. Try again later.', 429)
    code = studio_text(data, 'code', 100)
    ref = c.execute('SELECT id FROM students WHERE id=?', (code,)).fetchone()
    if not ref:
        ref = c.execute('SELECT s.id FROM referral_codes r JOIN students s ON s.id=r.student_id WHERE r.code=?',
                        (code.upper(),)).fetchone()
    if not ref or ref['id'] == owner or c.execute("SELECT 1 FROM studio_items WHERE kind='referral' AND owner=? LIMIT 1", (owner,)).fetchone():
        raise ValueError('Invalid code or referral already submitted.')
    studio_save(c, 'referral', owner, dict(referrer=ref['id'], state='pending'))


def reward_referral(c, owner, data):
    ident = data.get('id')
    if not isinstance(ident, str):
        raise ValueError('The referred student must finish a lesson from a regular purchased bundle.')
    row = c.execute("SELECT payload FROM studio_items WHERE kind='referral' AND owner=? AND id=?", (owner,ident)).fetchone()
    referral = json.loads(row['payload']) if row else {}
    if referral.get('state') != 'pending' or not teacher_bookings.studio_completed(c,owner,regular=True):
        raise ValueError('The referred student must finish a lesson from a regular purchased bundle.')
    teacher_bookings.studio_grant(c, referral['referrer'], 50, 1, 'Referral reward')
    studio_save(c, 'referral', owner, dict(referrer=referral['referrer'],state='approved'), data['id'])
