"""Student identity links and temporary signup proofs.

Account creation and account reuse have separate transaction boundaries.
Signup attaches a link after profile validation. A returning member receives
a session only if their link and the verified student still agree inside the
same transaction. Neither operation copies or updates a student's private data.
"""
from studio_support import contact_support
import secrets
import sqlite3
import time

from flask import session

import studio_account_mail as mail
import studio_request_context as context
import studio_settings as settings
import studio_social_providers as providers


# This marker intentionally cannot pass the password hash parser. Email
# recovery replaces it with a real hash before password-only operations.
PASSWORD_UNSET = 'social-only'


def pending(c):
    # The ticket visible in the form prevents tabs from submitting each
    # other's signup. The signed session proof is required independently.
    proof = session.get('social_proof')
    if not proof:
        return None
    row = c.execute('SELECT * FROM student_social_flows WHERE digest=? AND subject IS NOT NULL AND expires>?',
                    (providers.digest(proof), time.time())).fetchone()
    return row if row and row['provider'] in providers.available() else None


def public_pending():
    # Expose the pending email only to its own browser. Never include the
    # raw provider ID, session proof or mailbox challenge in the bootstrap.
    if not session.get('social_proof'):
        return None
    with context.db() as c:
        row = pending(c)
        if row:
            return dict(provider=row['provider'], email=row['email'], ticket=row['digest'],
                        target=row['target'], verified=bool(row['verified']), sent=bool(row['sent']))
    return None


def attach(c, student_id, email, ticket):
    """Consume a browser-bound proof only inside a verified signup transaction."""
    row = pending(c)
    if not row or row['digest'] != ticket or not row['verified'] or row['email'] != email:
        raise ValueError('간편 로그인 인증이 만료되었어요. 다시 시도해 주세요.')
    link(c, row['provider'], row['subject'], student_id)
    c.execute('DELETE FROM student_social_flows WHERE digest=?', (row['digest'],))


def link(c, provider, subject, student_id):
    """Insert only. Both unique constraints are intentional.

    Another student cannot claim an existing subject. A second subject
    from this provider cannot silently replace an existing login method.
    """
    try:
        c.execute('INSERT INTO student_social_accounts(provider,subject,student_id) VALUES(?,?,?)',
                  (provider, subject, student_id))
    except sqlite3.IntegrityError:
        raise ValueError('이미 연결된 계정이 있어요. 기존 로그인 방법을 이용해 주세요.') from None


def login(c, member, flow, sign_in):
    # Placeholder accounts must go through the ordinary claim process.
    # A provider credential is never an admin or reviewer credential.
    if (not member['verified'] or member['id'] == settings.REVIEW_ID or member['id'].startswith('trialguest_')
            or member['email'].endswith(('@invite.blissful.invalid', '@guest.blissful.invalid'))):
        raise ValueError('로그인할 수 없는 계정입니다.')
    sign_in(c, member, bool(flow['remember']))


def complete(c, flow, email, sign_in):
    """Called only after issuer-hosted email verification or a fresh Studio mailbox code."""
    matches = c.execute("""SELECT id,email,verified,session_version FROM students
                           WHERE email=? COLLATE NOCASE LIMIT 2""", (email,)).fetchall()
    if len(matches) > 1:
        raise ValueError(contact_support('계정 확인을 위해'))
    # Recheck the mailbox inside the same write transaction as the link and
    # session creation. Leave passes, bookings and learning rows untouched.
    if matches:
        member = matches[0]
        link(c, flow['provider'], flow['subject'], member['id'])
        c.execute('DELETE FROM student_social_flows WHERE digest=?', (flow['digest'],))
        login(c, member, flow, sign_in)
        return True
    # Reuse signup's existing verified-email grant. No student record until
    # profile, current consent, phone policy and any invitation all pass.
    signup = secrets.token_urlsafe(32)
    c.execute("""UPDATE student_social_flows SET email=?, verified=1, code_hash=NULL, sent=NULL
                 WHERE digest=?""", (email, flow['digest']))
    c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified) VALUES(?,?,?,?,1)',
              (mail.signup_digest(signup), email, flow['expires'], time.time()))
    session['signup_proof'] = signup
    session.pop('signup_link_digest', None)
    return False
