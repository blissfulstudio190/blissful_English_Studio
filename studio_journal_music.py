"""Metadata-only Apple Music search for My Journal.

The provider receives a search term, a chart region, or numeric song IDs.
Playback belongs to the official embedded player. Neither audio files nor
preview URLs belong in Studio's diary data or its public API.
"""
from collections import OrderedDict, deque
import json
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import request

SONG_ID = re.compile(r'[1-9][0-9]{3,11}')
ARTWORK = re.compile(r'https://is[0-9]+-ssl\.mzstatic\.com/image/[a-zA-Z0-9./_%-]+')
_cache = OrderedDict()
_calls = deque()
_lock = Lock()


def apple_song(track):
    return isinstance(track, str) and track.startswith('apple:') and bool(SONG_ID.fullmatch(track[6:]))


def _songs(payload):
    """Normalize chart and search responses to the same public fields."""
    # The feeds use different keys for IDs and names. A catalog result may
    # also include albums and videos, which the song player cannot display.
    rows = payload.get('results', payload.get('feed', {}).get('results', []))
    seen = set()
    for row in rows:
        song = str(row.get('trackId') or row.get('id'))
        title = row.get('trackName') or row.get('name')
        artist = row.get('artistName')
        art = row.get('artworkUrl100', '')
        if row.get('kind') not in ('song', 'songs') or not SONG_ID.fullmatch(song):
            continue
        if not title or not artist or song in seen:
            continue
        seen.add(song)
        yield dict(track='apple:'+song, title=title[:180], artist=artist[:150],
                   art=art if ARTWORK.fullmatch(art) else '')


def _catalog(url):
    """Cache only successful results, with a bounded per-worker request budget."""
    # Reserve the request under lock, then release it before network I/O.
    # This keeps slow provider responses from blocking cached chart reads.
    now = monotonic()
    with _lock:
        cached = _cache.get(url)
        if cached and now-cached[0] < 900:
            return cached[1]
        while _calls and now-_calls[0] >= 60:
            _calls.popleft()
        if len(_calls) >= 19:
            return None
        _calls.append(now)
    req = Request(url, headers={'Accept':'application/json', 'User-Agent':'BlissfulEnglishStudio/1.0'})
    with urlopen(req, timeout=6) as response:
        songs = list(_songs(json.loads(response.read(512*1024))))
    with _lock:
        _cache[url] = (now, songs)
        if len(_cache) > 128:
            _cache.popitem(last=False)
    return songs


def register_music_catalog(app, diary_owner, reply):
    @app.get('/api/diary/music')
    def journal_catalog():
        # ID lookup is needed on anonymous public posts. The discovery UI
        # is limited to journal authors, and accepts no provider URLs.
        query = request.args.get('q', '').strip()
        chart = request.args.get('chart')
        ids = request.args.get('ids', '').split(',')
        if 'ids' in request.args:
            if len(ids)>25 or not all(SONG_ID.fullmatch(value) for value in ids):
                return reply(400, error='음악 번호를 확인해 주세요.')
            url = 'https://itunes.apple.com/lookup?' + urlencode(dict(id=','.join(ids), country='us'))
        elif not diary_owner():
            return reply(403, error='로그인 후 음악을 검색해 주세요.')
        elif chart in ('kr','us'):
            url = f'https://rss.applemarketingtools.com/api/v2/{chart}/music/most-played/25/songs.json'
        elif 1 <= len(query) <= 100:
            url = 'https://itunes.apple.com/search?' + urlencode(dict(term=query, entity='song', country='us', limit=25))
        else:
            return reply(400, error='곡명 또는 가수 이름을 확인해 주세요.')
        try:
            items = _catalog(url)
        except (OSError, ValueError, AttributeError, TypeError):
            return reply(503, error='Apple Music을 불러올 수 없어요. 잠시 후 다시 시도해 주세요.')
        if items is None:
            return reply(429, error='음악 검색이 많아요. 잠시 후 다시 시도해 주세요.')
        return reply(items=items)
