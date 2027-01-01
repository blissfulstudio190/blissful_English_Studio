"""The one student roster behind the Students list and every teacher-side student picker."""
import hashlib
import json
import re
import unicodedata

from flask import request

import studio_request_context as context
from studio_http import private_json
from studio_pro import pro_members
from studio_student_preview_data import ELIGIBLE as PREVIEW_ELIGIBLE

PLACEHOLDER = '@invite.blissful.invalid'
# Placeholder addresses are internal; show the invited address, or nothing.
CONTACT = f"""CASE WHEN students.email LIKE '%{PLACEHOLDER}'
    THEN COALESCE((SELECT NULLIF(i.email,students.email) FROM student_invitations i
                   WHERE i.student_id=students.id AND i.activated_at IS NULL),'')
    ELSE COALESCE(guest_contact_email,students.email) END"""
IDENTITY = f"""id,name,phone,enrollment_status,{CONTACT} AS email,
    (SELECT delivery_state FROM student_invitations i WHERE i.student_id=students.id) AS invitation_delivery,
    EXISTS(SELECT 1 FROM student_invitations i
           WHERE i.student_id=students.id AND i.activated_at IS NULL) AS invited_pending"""
# Do not use public_id here. It may contain an English first and last name.
ALIAS = "COALESCE(NULLIF(TRIM(nickname),''),board_public_id(id)) AS student_alias"
PROFILE = f"""{ALIAS},({PREVIEW_ELIGIBLE}) AS preview_eligible,created,birth_date,username,nickname,
    english_first_name,english_last_name,english_middle_initial,guest_focus,
    COALESCE(english_display_name(english_first_name,english_last_name,english_middle_initial),
             username,board_public_id(id)) AS public_id,avatar,
    (SELECT created FROM student_invitations i WHERE i.student_id=students.id) AS invited_at,
    (SELECT sent_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_sent_at,
    (SELECT activated_at FROM student_invitations i WHERE i.student_id=students.id) AS invitation_activated_at"""


def is_guest(ident):
    return ident.startswith('trialguest_')


def _name_and_phone(row):
    digits = re.sub(r'\D', '', row['phone'] or '')
    if digits.startswith('8210'):
        digits = '0' + digits[2:]
    name = ' '.join(unicodedata.normalize('NFKC', row['name'] or '').split()).lower()
    return (name, digits) if name and digits else None


def mark_duplicates(rows):
    """Flag a trial or unclaimed teacher profile whose owner also has a member account.

    A shared phone alone is not enough: families register several students with it.
    """
    def member(row):
        return not is_guest(row['id']) and not row['invited_pending']
    members = [r for r in rows if member(r) and r['enrollment_status'] != 'withdrawn']
    emails = {(r['email'] or '').lower() for r in members} - {''}
    people = {_name_and_phone(r) for r in members} - {None}
    for row in rows:
        row['duplicate'] = not member(row) and (
            (row['email'] or '').lower() in emails or _name_and_phone(row) in people)
    return rows


def ledger_rows(c):
    """Named choices for the financial ledger do not need contacts or avatars."""
    fields = ('id','name','birth_date','invited_pending','invitation_delivery','duplicate','enrollment_status')
    rows = mark_duplicates([dict(r) for r in c.execute(
        f'SELECT {IDENTITY},birth_date FROM students ORDER BY name')])
    return [{k: row[k] for k in fields} for row in rows]


# Identity fields stay on the server for duplicate detection. New profile
# columns are private unless explicitly approved for use in classroom lists.
DIRECTORY_FIELDS = ('id', 'nickname', 'student_alias', 'enrollment_status', 'created',
                    'invited_pending', 'invitation_delivery', 'invited_at', 'invitation_sent_at',
                    'invitation_activated_at', 'duplicate', 'pro', 'preview_eligible')


def classroom_rows(c, profile=None):
    # Avoid loading everyone's profile photos and English names on every poll.
    pro = pro_members(c)
    rows = mark_duplicates([dict(r, pro=pro.get(r['id'])) for r in c.execute(f"""
        SELECT {IDENTITY},{ALIAS},nickname,created,({PREVIEW_ELIGIBLE}) AS preview_eligible,
               (SELECT created FROM student_invitations WHERE student_id=students.id) AS invited_at,
               (SELECT sent_at FROM student_invitations WHERE student_id=students.id) AS invitation_sent_at,
               (SELECT activated_at FROM student_invitations WHERE student_id=students.id) AS invitation_activated_at
        FROM students""")])
    result = []
    for row in rows:
        if row['id'] == profile:
            details = c.execute(f'SELECT {PROFILE} FROM students WHERE id=?', (profile,)).fetchone()
            if details:
                result.append(dict(row, **dict(details)))
                continue
        result.append({k: row[k] for k in DIRECTORY_FIELDS})
    return sorted(result, key=lambda row: (row['student_alias'].casefold(), row['id']))


def listed_ids(c, statuses=('active',)):
    """Server counterpart of studentRoster() for lists that do not load the workspace."""
    rows = mark_duplicates([dict(r) for r in c.execute(f'SELECT {IDENTITY} FROM students')])
    return {r['id'] for r in rows if not r['duplicate'] and r['enrollment_status'] in statuses
            and (not r['invited_pending'] or r['invitation_delivery'] == 'private')}


@context.teacher_required('Admin sign-in required.')
def student_roster():
    """Let an open list follow changes without downloading an unchanged roster."""
    with context.db() as c:
        rows = classroom_rows(c)
    revision = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:24]
    if request.args.get('revision') == revision:
        return private_json(revision=revision)
    return private_json(revision=revision, students=rows)


def register_routes(app):
    app.get('/api/admin/student-roster')(student_roster)
