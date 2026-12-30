"""A journal shared today also stands among the stories for a day.

The story holds only the entry's public address. Its words and paper are read when it is shown, so an edit
shows at once and an entry made private again is gone from every screen."""
import json
import time

from studio_diary_community import shared_story
from studio_diary_social import post_key
from studio_friend_rules import private_account


def share_journal(c, owner, day):
    from studio_stories import LIFETIME
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='journal_stories'").fetchone():
        return
    # Shared once. Saving again never restarts the day, and a story its writer removed stays removed.
    key, now = post_key(owner, day), time.time()
    if c.execute('INSERT OR IGNORE INTO journal_stories VALUES(?,?)', (key, owner)).rowcount:
        c.execute("INSERT OR IGNORE INTO stories VALUES(?,?,'journal',?,?,?,?)",
                  (key, owner, json.dumps(dict(post=key)), 'friends' if private_account(c, owner) else 'members', now, now + LIFETIME))


def journal_payload(c, row, viewer, today):
    """What this viewer may read of the entry now, or None when it is no longer shared."""
    return shared_story(c, json.loads(row['payload'])['post'], row['owner'], viewer, today)
