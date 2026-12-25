"""Teaching identities never set the legacy full-access teacher flag."""
import secrets
import re
import time

from flask import session
from studio_security import new_password_error, password_hash, password_matches
from studio_student_roster import listed_ids


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS instructors(
        login TEXT PRIMARY KEY, credential TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
        enabled INTEGER NOT NULL DEFAULT 1, ticket TEXT NOT NULL DEFAULT '')""")
    db.execute("""CREATE TABLE IF NOT EXISTS instructor_roster(
        login TEXT NOT NULL REFERENCES instructors(login) ON DELETE CASCADE,
        owner TEXT NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        PRIMARY KEY(login,owner))""")
    # The administrator explicitly designates one lead account. A display
    # name, username or an ordinary instructor assignment never grants access.
    db.execute('''CREATE TABLE IF NOT EXISTS speaking_lead(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        login TEXT NOT NULL REFERENCES instructors(login) ON DELETE CASCADE)''')


def lead(db):
    row = db.execute('SELECT login FROM speaking_lead WHERE singleton=1').fetchone()
    return row[0] if row else None


def designate(db, login, enabled):
    if enabled:
        db.execute('INSERT OR REPLACE INTO speaking_lead VALUES(1,?)', (login,))
    else:
        db.execute('DELETE FROM speaking_lead WHERE login=?', (login,))


def directory(db):
    people = db.execute("""SELECT id,name FROM students WHERE substr(id,1,11)<>'trialguest_'
                           ORDER BY name,id""")
    roster = {}
    for login, owner in db.execute('SELECT login,owner FROM instructor_roster'):
        roster.setdefault(login, []).append(owner)
    # Saving replaces the whole assignment, so never hide a student who is already assigned.
    shown = listed_ids(db).union(*roster.values())
    accounts = db.execute('SELECT login,enabled FROM instructors ORDER BY login')
    return dict(lead=lead(db), students=[dict(id=k, name=v) for k,v in people if k in shown],
                accounts=[dict(login=k, enabled=bool(v), owners=roster.get(k, [])) for k,v in accounts])


def login_name(data):
    name = data.get('login')
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{2,47}', name):
        raise ValueError('아이디는 영문, 숫자, 점, 밑줄, 하이픈으로 3~48자입니다.')
    return name.lower()


def set_roster(db, login, owners):
    if not isinstance(owners, list) or not all(isinstance(k, str) for k in owners):
        raise ValueError('학생 목록을 확인해 주세요.')
    db.execute('DELETE FROM instructor_roster WHERE login=?', (login,))
    for owner in set(owners):
        found = db.execute("""SELECT 1 FROM students WHERE id=? AND substr(id,1,11)<>'trialguest_'""",
                           (owner,)).fetchone()
        if not found:
            raise ValueError('학생 목록을 새로 확인해 주세요.')
        db.execute('INSERT INTO instructor_roster VALUES(?,?)', (login,owner))


def credential(data, login):
    password = data.get('password')
    problem = new_password_error(password, username=login)
    if problem:
        raise ValueError(problem)
    return password_hash(password)


def apply_review_role(db, login, action, data):
    # Ordinary roster edits leave the role alone unless the admin actually
    # changed the control. A disabled reviewer must be explicitly reappointed.
    if action in ('create', 'assign') and 'lead' in data:
        designate(db, login, data['lead'] is True)
    if action == 'disable':
        designate(db, login, False)


def manage(db, data):
    login = login_name(data)
    action = data.get('action')
    with db:
        db.execute('BEGIN IMMEDIATE')
        exists = db.execute('SELECT 1 FROM instructors WHERE login=?', (login,)).fetchone()
        if action == 'create' and not exists:
            db.execute('INSERT INTO instructors(login,credential) VALUES(?,?)', (login,credential(data,login)))
            set_roster(db, login, data.get('owners', []))
        elif action == 'assign' and exists:
            set_roster(db, login, data.get('owners'))
        elif action == 'reset' and exists:
            db.execute("""UPDATE instructors SET credential=?,version=version+1,enabled=1,ticket=''
                          WHERE login=?""", (credential(data,login),login))
        elif action == 'disable' and exists:
            db.execute("UPDATE instructors SET enabled=0,version=version+1,ticket='' WHERE login=?", (login,))
        else:
            raise ValueError('계정 상태와 아이디를 확인해 주세요.')
        apply_review_role(db, login, action, data)
    return directory(db)


def sign_in(db, data):
    login = login_name(data)
    row = db.execute('SELECT credential,version,enabled FROM instructors WHERE login=?', (login,)).fetchone()
    # Use a dummy scrypt hash for unknown accounts as well.
    stored = row[0] if row else '0'*32 + ':' + '0'*128
    if not password_matches(data.get('password'), stored) or not row or not row[2]:
        return False
    ticket = secrets.token_urlsafe(32)
    updated = db.execute('UPDATE instructors SET ticket=? WHERE login=? AND enabled=1 AND version=?',
                         (ticket,login,row[1]))
    if not updated.rowcount:
        return False
    session.clear()
    session.update(instructor=login, instructor_ticket=ticket, instructor_until=time.time()+8*3600)
    return True


def principal(db):
    if session.get('teacher') or session.get('student_id') or session.get('review_scope'):
        return None
    if session.get('instructor_until',0) <= time.time():
        return None
    row = db.execute("""SELECT login FROM instructors WHERE login=? AND enabled=1
                        AND ticket<>'' AND ticket=?""",
                     (session.get('instructor'),session.get('instructor_ticket'))).fetchone()
    return row[0] if row else None


def roster(db, login):
    return [dict(id=k,name=v) for k,v in db.execute("""SELECT s.id,s.name FROM students s
            JOIN instructor_roster r ON r.owner=s.id WHERE r.login=? ORDER BY s.name,s.id""",(login,))]
