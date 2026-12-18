"""Persist verified audio references; expired rights are rechecked before playback."""
import json
import os
from time import time

from studio_journal_tracks import open_song
from studio_open_music_provider import verify

REVIEW_INTERVAL = 30 * 86400

def ensure_open_music(c):
    c.execute("""CREATE TABLE IF NOT EXISTS diary_open_music (
        track TEXT PRIMARY KEY, metadata TEXT NOT NULL, seconds INTEGER NOT NULL,
        checked_at INTEGER NOT NULL)""")


def valid_open_clip(c, clip):
    """A syntax-valid provider ID alone never authorizes attaching music."""
    track = clip.get('track') if isinstance(clip, dict) else None
    if not open_song(track):
        return True
    if os.environ.get('OPEN_MUSIC_DISABLED') == '1':
        return False
    ensure_open_music(c)
    row = c.execute('SELECT seconds FROM diary_open_music WHERE track=? AND checked_at>=?',
                    (track, int(time())-REVIEW_INTERVAL)).fetchone()
    return bool(row and type(clip.get('start')) is int and type(clip.get('length')) is int
                and clip['start'] + clip['length'] <= row[0])


def save_review(c, track, item):
    ensure_open_music(c)
    if item is None:
        c.execute('DELETE FROM diary_open_music WHERE track=?', (track,))
    else:
        c.execute("""INSERT INTO diary_open_music VALUES(?,?,?,?)
            ON CONFLICT(track) DO UPDATE SET metadata=excluded.metadata, seconds=excluded.seconds,
            checked_at=excluded.checked_at""", (track, json.dumps(item), item['seconds'], int(time())))
    c.commit()


def resolve_reviews(db, tracks):
    """Refresh expired references outside the DB transaction; never play stale rights."""
    with db() as c:
        ensure_open_music(c)
        rows = c.execute('SELECT track,metadata,checked_at FROM diary_open_music WHERE track IN (' +
                         ','.join('?' for _ in tracks) + ')', tracks).fetchall()
    cutoff = int(time()) - REVIEW_INTERVAL
    items = [json.loads(row[1]) for row in rows if row[2] >= cutoff]
    for track in [row[0] for row in rows if row[2] < cutoff][:1]:
        try:
            item = verify(track)
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
            continue
        with db() as c:
            save_review(c, track, item)
        if item:
            items.append(item)
    return items


