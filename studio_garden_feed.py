"""The garden feed, visits, who watered and who can be tagged. Every view checks the audience first."""
import hashlib
import re
import time

import studio_request_context as context
from studio_diary_community import latest_shared, recent_shared
from studio_friend_directory import member_names, person, profile
from studio_friend_rules import FOLLOW_JOINS, permitted, relation
from studio_garden_care import appearance, art_seed, care, garden_order, greenhouse
from studio_garden_comments import comment_count, encouragement_count, encouragement_page, save_encouragement
from studio_garden_messages import next_water_message
from studio_garden_progress import garden_level_progress
from studio_garden_water_history import cycle_scope, record_water, water_count
from studio_garden_writing import dressed
from studio_http import private_json
from studio_shared_notes import shared_by

FEED_PAGE = 12


def waterers(c, me, day='', scope=None):
    """Who watered my Greenhouse: (member, days watered, last day), the latest first. Only its owner asks."""
    extra = ' AND '+scope.clause('w.owner','w.day','w.visitor') if scope is not None else ''
    params = dict(me=me, day=day, **(scope.params() if scope is not None else {}))
    return [tuple(row) for row in c.execute("""SELECT w.visitor,COUNT(*),MAX(w.day) FROM garden_water w
        WHERE w.owner=:me AND (:day='' OR w.day=:day) AND NOT EXISTS(SELECT 1 FROM friend_pairs b
            WHERE b.state='blocked' AND b.a=MIN(w.visitor,:me) AND b.b=MAX(w.visitor,:me))
        """+extra+""" GROUP BY w.visitor ORDER BY MAX(w.day) DESC,MAX(w.rowid) DESC""", params)]


def waterer_rows(c, me, scope, offset=0):
    names, people = member_names(c), []
    rows = waterers(c, me, scope=scope)
    for owner, times, day in rows[offset:offset+200]:
        if owner == '~question':
            people.append(dict(name='오늘의 질문', question=True, times=times, day=day))
            continue
        if owner == me:
            people.append(dict(name=names.get(me, 'Member'), mine=True, times=times, day=day))
            continue
        view = person(c, me, profile(c, owner, 'friends'))
        if view:
            people.append(dict(**view, times=times, day=day))
    return dict(people=people, more=len(rows)>offset+200)


def waterer_list(c, me):
    return private_json(people=waterer_rows(c, me, cycle_scope(c, me))['people'])


def plant_history(c, me, cycle, offset=0, water_offset=0):
    current=cycle_scope(c, me).cycle
    if type(cycle) is not int or not 0<=cycle<current:
        return context.error('이 식물의 기록을 찾을 수 없어요.',404)
    scope=cycle_scope(c, me, cycle, current)
    return private_json(drops=water_count(c, me, scope),
        waterers=waterer_rows(c, me, scope, water_offset),
        encouragements=encouragement_page(c, me, me, member_names(c), offset=offset, scope=scope))


def taggable(c, me, garden):
    """Members who can be called into this garden's comments: visible to me, its owner, or already talking there."""
    names, here = member_names(c), {garden, *(r[0] for r in c.execute('SELECT author FROM garden_comments WHERE garden=?', (garden,)))}
    for row in c.execute("""SELECT p.*,f.state,f.sender,w.state AS follow
        FROM friend_profiles p JOIN students s ON s.id=p.owner """ + FOLLOW_JOINS + """
        WHERE p.owner<>:me AND s.verified=1 AND substr(s.id,1,11)<>'trialguest_'
          AND s.email NOT LIKE '%@invite.blissful.invalid' AND s.enrollment_status<>'withdrawn'""", dict(me=me)):
        state = relation(row, me, row['follow'])
        if state not in ('blocked', 'unavailable') and (row['owner'] in here or permitted(row['audience'], me, row['owner'], state)):
            yield row, names.get(row['owner'], 'Member'), (state != 'following', row['owner'] not in here)


def together(c, me, other):
    """Days on which two members watered each other. It only grows: a missed day takes nothing away."""
    return c.execute("""SELECT COUNT(*) FROM garden_water x JOIN garden_water y ON y.day=x.day AND y.owner=x.visitor AND y.visitor=x.owner
        WHERE x.owner=? AND x.visitor=?""", (other, me)).fetchone()[0]


def public_nicknames(c, owners):
    """Only a chosen nickname for an already-authorized public garden; no account-name fallback."""
    if not owners:
        return {}
    marks = ','.join('?' for _ in owners)
    return {r['id']: r['nickname'] for r in c.execute(
        f"SELECT id,nickname FROM students WHERE id IN ({marks}) AND nickname IS NOT NULL AND nickname<>''", tuple(owners))}


def garden_view(c, me, target, today, names=None, journals=None, nicknames=None):
    """The one garden projection an authorized visitor sees, in a visit or in the feed."""
    other = target['owner']
    mine = me == other
    growth = garden_level_progress(c, other, persist=False)
    order = garden_order(c, other, growth)
    scope = cycle_scope(c, other, growth['master_count'], growth['master_count'])
    # Signed-in members and teachers see the existing social display name.
    # A signed-out visitor sees only an explicitly chosen nickname on a public garden.
    # Journal, comments and member actions remain independently gated.
    reader = bool(me or context.auth())
    if reader:
        names = names if names is not None else member_names(c)
    elif target['audience'] == 'public':
        names = names if names is not None else public_nicknames(c, [other])
    else:
        names = {}
    journal = (latest_shared(c, [other], me, today) if journals is None else journals).get(other) if reader else None
    house = greenhouse(c, other, growth, order)
    # Which plants these are opens the owner's own entries from those days. Nobody else is told.
    cycles = house.pop('pot_cycles')
    if mine:
        house['pot_cycles'] = cycles
    return {**dict(name=names.get(other), seed=art_seed(other), mine=mine, can_water=bool(me)),
            **(dict(comments=comment_count(c, other, me), encouragements=encouragement_count(c, other, me, scope), journal=None) if reader else {}),
            **(dict(together=together(c, me, other), watering_nickname=(nicknames if nicknames is not None else public_nicknames(c, [other])).get(other)) if me and not mine else {}),
            **appearance(growth, order, own=mine), **house, **dressed(c, other, house['look'], journal),
            **care(c, other, today, me, scope)}


def feed(c, me, data, today):
    """Gardens whose owners opened them to this viewer, shuffled once per opening of the feed.

    The audience each member chose is the only way in: 전체 공개 for anyone, 회원 전체 for
    signed-in members, 팔로워만 for accepted followers. A block hides both sides.
    The caller's own garden comes first, under the same rule: 나만 보기 stays out.
    """
    seed, after = data.get('seed'), data.get('after', '')
    if type(seed) is not int or not 0 <= seed < 2**32 or not isinstance(after, str) \
            or not re.fullmatch(r'(?:[01][a-f0-9]{16})?', after):
        return context.error('요청을 확인해 주세요.')
    ranked = []
    for row in c.execute("""SELECT p.*,f.state,f.sender,w.state AS follow,
          EXISTS(SELECT 1 FROM learning_garden g WHERE g.owner=p.owner) AS planted
        FROM friend_profiles p JOIN students s ON s.id=p.owner """ + FOLLOW_JOINS + """
        WHERE p.audience<>'private' AND s.verified=1
          AND substr(s.id,1,11)<>'trialguest_' AND s.email NOT LIKE '%@invite.blissful.invalid'
          AND s.enrollment_status<>'withdrawn'""", dict(me=me or '')):
        state = relation(row, me, row['follow'])
        if permitted(row['audience'], me, row['owner'], state):
            # Gardens that are still bare come after the growing ones.
            order = hashlib.sha256(f"{seed}:{row['code']}".encode()).hexdigest()[:16]
            # A member's own garden leads the feed, as others see it.
            ranked.append(('0' * 17 if row['owner'] == me else f"{int(not row['planted'])}{order}", state, row))
    ranked.sort(key=lambda entry: entry[0])
    rest = [entry for entry in ranked if entry[0] > after]
    page = rest[:FEED_PAGE]
    names = (member_names(c) if me or context.auth() else
             public_nicknames(c, [row['owner'] for _, _, row in page if row['audience'] == 'public'])) if page else {}
    journals = latest_shared(c, [row['owner'] for _, _, row in page], me, today) if me or context.auth() else {}
    nicknames = public_nicknames(c, [row['owner'] for _, _, row in page if row['owner'] != me]) if me else {}
    return private_json(more=len(rest) > FEED_PAGE, after=page[-1][0] if page else after,
                        items=[dict(code=row['code'], state=state, **garden_view(c, me, row, today, names, journals, nicknames))
                               for _, state, row in page])


def garden_visit(c, me, target, today, water, encouragement=None):
    """Render an authorized visit, including the next message only after a new watering."""
    other = target['owner']
    result = {}
    if water:
        # The confirmed action saves water and optional encouragement together.
        # Roll back even the message rotation and notification if saving the text fails.
        if encouragement is not None:
            c.execute('SAVEPOINT confirmed_watering')
        # A stale tab may have missed a successful watering earlier today.
        result['water_added'] = record_water(c, other, today, me)
        if result['water_added']:
            if other != me:
                c.execute('INSERT OR REPLACE INTO garden_water_news VALUES(?,?,?)', (other, today, time.time()))
            result['water_message'] = next_water_message(c, me)
        if encouragement is not None:
            if encouragement:
                failure = save_encouragement(c, other, me, today, {'text': encouragement})
                if failure:
                    c.execute('ROLLBACK TO confirmed_watering')
                    c.execute('RELEASE confirmed_watering')
                    return failure
            c.execute('RELEASE confirmed_watering')
            result['encouragement_page'] = encouragement_page(c, other, me, member_names(c), scope=cycle_scope(c, other))
    # A visit is also the member's page: what they share, together in one place. A watering keeps what is on screen.
    shared = dict(journals=recent_shared(c, other, me, today), notes=shared_by(c, me, other)) if me and not water else {}
    return private_json(**result, **shared, **garden_view(c, me, target, today))
