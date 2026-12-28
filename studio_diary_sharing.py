"""Owner-scoped visibility changes for journal entries in the caller's transaction."""

import json


FEED_SCOPES = ('member_only', 'public')
# Both queries use s for diary_sharing. A stored visibility alone is insufficient.
MEMBER_POST = """s.visibility='member_only' AND EXISTS (
    SELECT 1 FROM diary_member_publications mp WHERE mp.owner=s.owner AND mp.day=s.day)"""


# Journals stand by the day they were written for, then by when each was first
# written. Editing, correcting or sharing again never moves one. rowid is kept by
# the upsert that saves an edit; shared_at and updated are not.
JOURNAL_ORDER = 'substr(d.day,1,10) DESC,d.rowid DESC'


def unpublish(c, owner, day):
    c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?', (owner, day))


def set_visibility(c, owner, day, visibility, share_music, now, card=None):
    if visibility not in ('private', *FEED_SCOPES):
        raise ValueError('Invalid journal audience')
    # Keep private autosaves separate from the design last confirmed in the preview.
    snapshot = json.dumps(card, sort_keys=True) if card else None
    media = c.execute("""UPDATE diary_designs SET share_music=?, published_card=?
        WHERE owner=? AND day=? AND (share_music<>? OR published_card IS NOT ?)""",
        (int(share_music), snapshot, owner, day, int(share_music), snapshot))
    if visibility == 'private':
        c.execute('DELETE FROM diary_sharing WHERE owner=? AND day=?', (owner,day))
        return
    if visibility == 'member_only':
        c.execute('DELETE FROM diary_search_publications WHERE owner=? AND day=?', (owner,day))
        c.execute('INSERT OR IGNORE INTO diary_member_publications VALUES(?,?)', (owner,day))
    else:
        c.execute('DELETE FROM diary_member_publications WHERE owner=? AND day=?', (owner,day))
    c.execute("""INSERT INTO diary_sharing VALUES(?,?,?,?)
        ON CONFLICT(owner,day) DO UPDATE SET visibility=excluded.visibility,
        shared_at=CASE WHEN diary_sharing.visibility=excluded.visibility AND ?=0
                  THEN diary_sharing.shared_at ELSE excluded.shared_at END""",
        (owner,day,visibility,now().isoformat(),media.rowcount))
