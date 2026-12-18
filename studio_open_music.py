"""Discover Wikimedia audio through Openverse and verify original license metadata.

Only provider identifiers and reviewed metadata are stored; no audio is downloaded
or proxied by Studio. The catalog is not a warranty of third-party rights.
"""
from collections import OrderedDict, deque
from html import unescape
import json
import os
import re
from threading import Lock
from time import monotonic, time
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from flask import request

from studio_journal_tracks import open_song

OPENVERSE = 'https://api.openverse.org/v1/audio/'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
LICENSE = re.compile(r'https?://creativecommons\.org/(?:licenses/by/(?:1\.0|2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?')
_cache = OrderedDict()
_calls = deque()
_daily = deque()
_lock = Lock()
REVIEW_INTERVAL = 30 * 86400


def _fetch(url):
    """Bound metadata only; leave slow upstream I/O outside the cache lock."""
    now = monotonic()
    with _lock:
        cached = _cache.get(url)
        if cached and now - cached[0] < 900:
            return cached[1]
        while _calls and now - _calls[0] >= 60:
            _calls.popleft()
        while _daily and now - _daily[0] >= 86400:
            _daily.popleft()
        if len(_calls) >= 5 or len(_daily) >= 100:
            raise RuntimeError('catalog busy')
        _calls.append(now)
        _daily.append(now)
    req = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'BlissfulEnglishStudio/1.0 (music catalog; blissful-english.onrender.com)'})
    with urlopen(req, timeout=6) as response:
        data = json.loads(response.read(512 * 1024))
    with _lock:
        _cache[url] = (now, data)
        if len(_cache) > 128:
            _cache.popitem(last=False)
    return data


def canonical_license(value):
    if not isinstance(value, str) or not LICENSE.fullmatch(value):
        return None
    return 'https://' + value.split('://', 1)[1].rstrip('/') + '/'


def commons_file(url):
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    path = unquote(parsed.path)
    if parsed.scheme != 'https' or parsed.netloc != 'commons.wikimedia.org' or not path.startswith('/wiki/File:'):
        return None
    title = path[len('/wiki/'):].replace('_', ' ')
    return title if 6 < len(title) <= 500 and not any(ord(ch) < 32 for ch in title) else None


def audio_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    parsed = urlsplit(value)
    return value if parsed.scheme == 'https' and parsed.netloc == 'upload.wikimedia.org' and parsed.path.startswith('/wikipedia/commons/') else None


def _plain(value, limit=180):
    return unescape(re.sub(r'<[^>]*>', '', str(value or ''))).strip()[:limit]


def candidate(row):
    if not isinstance(row, dict):
        return None
    track = 'open:' + str(row.get('id', ''))
    source = commons_file(row.get('foreign_landing_url'))
    license_url = canonical_license(row.get('license_url'))
    duration = row.get('duration')
    if (not open_song(track) or row.get('source') != 'wikimedia_audio' or row.get('category') != 'music'
            or row.get('mature') is True or not source or not license_url or not audio_url(row.get('url'))
            or type(duration) not in (int, float) or not 5000 <= duration <= 1800000):
        return None
    expected = 'cc0' if '/zero/' in license_url else 'by'
    if row.get('license') != expected:
        return None
    title, artist = _plain(row.get('title')), _plain(row.get('creator'))
    if not title or (expected == 'by' and not artist):
        return None
    return dict(track=track, title=title, artist=artist or 'Unknown creator',
                license=license_url, source='https://commons.wikimedia.org/wiki/' + quote(source.replace(' ', '_')),
                seconds=int(duration // 1000))


def verify(track):
    row = _fetch(OPENVERSE + track[5:] + '/')
    item = candidate(row)
    if not item or item['track'] != track:
        return None
    params = dict(action='query', titles=commons_file(item['source']), prop='imageinfo',
                  iiprop='url|mime|extmetadata', format='json', formatversion=2, redirects=1)
    pages = _fetch(COMMONS + '?' + urlencode(params)).get('query', {}).get('pages', [])
    if len(pages) != 1 or pages[0].get('missing'):
        return None
    info = next(iter(pages[0].get('imageinfo', [])), {})
    metadata = info.get('extmetadata', {})
    original_license = canonical_license(metadata.get('LicenseUrl', {}).get('value'))
    original_artist = _plain(metadata.get('Artist', {}).get('value'))
    media = audio_url(info.get('url'))
    if (not media or original_license != item['license'] or not str(info.get('mime', '')).startswith(('audio/', 'application/ogg'))
            or unquote(urlsplit(media).path) != unquote(urlsplit(row['url']).path)
            or (not original_artist and '/licenses/by/' in original_license)
            or metadata.get('Restrictions', {}).get('value')):
        return None
    item.update(media=media, artist=original_artist or item['artist'], verified=True)
    return item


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


def register_open_music(app, db, diary_owner, reply):
    @app.get('/api/diary/open-music')
    def open_music_catalog():
        if os.environ.get('OPEN_MUSIC_DISABLED') == '1':
            return reply(503, error='Open Music을 사용할 수 없어요.')
        ids = request.args.get('ids')
        if ids is not None:
            tracks = ids.split(',')
            if not 1 <= len(tracks) <= 25 or not all(open_song(track) for track in tracks):
                return reply(400, error='음악 번호를 확인해 주세요.')
            # Only previously verified catalog metadata can be resolved publicly.
            return reply(items=resolve_reviews(db, tracks))
        if not diary_owner():
            return reply(403, error='로그인 후 음악을 검색해 주세요.')
        query = request.args.get('q', '').strip()
        if not 1 <= len(query) <= 100:
            return reply(400, error='음악 검색어를 확인해 주세요.')
        try:
            params = dict(q=query, license='cc0,by', category='music', source='wikimedia_audio',
                          mature='false', page_size=20)
            data = _fetch(OPENVERSE + '?' + urlencode(params))
            items = [item for row in data.get('results', []) if (item := candidate(row))]
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
            return reply(503, error='Open Music 검색을 사용할 수 없어요. 잠시 후 다시 시도해 주세요.')
        return reply(items=items)

    @app.post('/api/diary/open-music/verify')
    def open_music_verify():
        if not diary_owner():
            return reply(403, error='로그인 후 음악을 선택해 주세요.')
        if os.environ.get('OPEN_MUSIC_DISABLED') == '1':
            return reply(503, error='Open Music을 사용할 수 없어요.')
        data = request.get_json(silent=True)
        track = data.get('track') if isinstance(data, dict) else None
        if not open_song(track):
            return reply(400, error='음악 번호를 확인해 주세요.')
        try:
            item = verify(track)
        except (OSError, ValueError, AttributeError, TypeError, RuntimeError):
            return reply(503, error='원본 음원 정보를 확인할 수 없어요.')
        if not item:
            # If the original source no longer qualifies, prevent further playback.
            with db() as c:
                save_review(c, track, None)
            return reply(422, error='상업적 사용 및 편집 라이선스를 확인할 수 없어요.')
        with db() as c:
            save_review(c, track, item)
        return reply(item=item)
