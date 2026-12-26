"""Members as others see them: shared names, neighbors, conversations and name search."""
import secrets

import studio_request_context as context
from studio_diary_community import TEACHER_DIARY_OWNER, diary_display_names
from studio_friend_rules import person_view, relation
from studio_http import private_json
from studio_nicknames import name_key

SCOPES = ('private', 'friends', 'members', 'public')


def profile(c, owner, audience='public'):
    # A new Greenhouse is 전체 공개 (owner decision, December 26, 2026). A saved audience is never changed here.
    # Opaque stable token is internal only: existing links and in-flight actions survive renames.
    c.execute("INSERT OR IGNORE INTO friend_profiles(owner,code,audience) VALUES(?,?,?)",
              (owner, secrets.token_hex(8), audience))
    return c.execute('SELECT * FROM friend_profiles WHERE owner=?', (owner,)).fetchone()


def member_names(c):
    """The same names shared journals show: an English first name, never a Korean or full family name."""
    names = diary_display_names(c, lambda _: 'Blissful', TEACHER_DIARY_OWNER)
    return {r['id']: names.get(r['id'], 'Member') for r in c.execute('SELECT id FROM students')}


def directory(c, me):
    mine = profile(c, me)
    people, names = [], member_names(c)
    for row in c.execute("""SELECT f.*,p.code,p.owner,p.audience,p.discoverable,
          (SELECT COUNT(*) FROM friend_messages m WHERE m.thread=f.thread AND m.sender<>?1 AND m.seen=0) AS unread,
          last.body AS last_text,last.sender AS last_sender,last.created AS last_created
        FROM friend_pairs f JOIN friend_profiles p ON p.owner=CASE WHEN f.a=?1 THEN f.b ELSE f.a END
        LEFT JOIN friend_messages last ON last.id=(SELECT MAX(m.id) FROM friend_messages m WHERE m.thread=f.thread)
        WHERE f.a=?1 OR f.b=?1 ORDER BY MAX(f.changed,COALESCE(last.created,0)) DESC""", (me,)):
        state = relation(row, me)
        if state == 'unavailable' or state == 'none' and not row['last_text']:
            continue
        view = dict(**person_view(row, me, state, names), unread=row['unread'] if state != 'blocked' else 0)
        if row['last_text'] and state != 'blocked':
            view['message'] = True
            view['last'] = dict(text=row['last_text'][:80], mine=row['last_sender'] == me, created=row['last_created'])
        people.append(view)
    return private_json(code=mine['code'], audience=mine['audience'], people=people,
                        discoverable=bool(mine['discoverable']))


def person(c, me, target):
    other = target['owner']
    pair = c.execute('SELECT * FROM friend_pairs WHERE a=? AND b=?',
                     tuple(sorted((me, other)))).fetchone()
    state = relation(pair, me)
    if me == other or state in ('blocked', 'unavailable'):
        return None
    return person_view(target, me, state, member_names(c))


def search(c, me, query):
    """Members who allow it, found by the exact name shared journals show, or by first name alone.

    A member with a nickname is found by that nickname only, so an English name never reveals who uses it.
    """
    key = ' '.join(query.split()).casefold() if isinstance(query, str) and len(query) <= 64 else ''
    if len(key) < 2:
        return context.error('이름을 두 글자 이상 입력해 주세요.')
    names = member_names(c)
    found = []
    for target in c.execute("""SELECT p.*,s.nickname_key,s.english_first_name AS first FROM friend_profiles p JOIN students s ON s.id=p.owner
        WHERE p.discoverable=1 AND p.owner<>? AND s.verified=1
          AND substr(s.id,1,11)<>'trialguest_' AND s.email NOT LIKE '%@invite.blissful.invalid'
          AND s.enrollment_status<>'withdrawn' ORDER BY p.owner""", (me,)).fetchall():
        if target['nickname_key']:
            match = name_key(key) == target['nickname_key']
        else:
            match = key in (names[target['owner']].casefold(), (target['first'] or '').strip().casefold())
        if match:
            result = person(c, me, target)
            if result:
                found.append(result)
    return private_json(people=found[:20], more=len(found) > 20)
