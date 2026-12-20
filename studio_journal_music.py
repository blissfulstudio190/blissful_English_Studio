"""Metadata-only Apple Music search for My Journal.

The provider receives a search term, a chart region, or numeric song IDs.
Playback belongs to the official embedded player. Neither audio files nor
preview URLs belong in Studio's diary data or its public API.
"""
import re
from urllib.parse import urlencode
from urllib.request import urlopen

from flask import request

import studio_diary_trending as trending
from studio_journal_tracks import SONG_ID
from studio_journal_catalog_transport import CatalogCache, fetch_json

ARTWORK = re.compile(r'https://is[0-9]+-ssl\.mzstatic\.com/image/[a-zA-Z0-9./_%-]+')
_GENRE_CHARTS = {
    'jazz': 11, 'bossaNova': 1221, 'piano': 100010, 'classical': 5,
    'soundtrack': 16, 'acoustic': 1066, 'worship': 1103,
}
_REGIONAL_GENRES = {'kr': '51', 'us': '14'}  # K-Pop and Pop
_budget = CatalogCache(19)
_cache, _calls = _budget.cache, _budget.calls


def _chart_entry(entry):
    """Read only song metadata from the iTunes Top Songs feed."""
    return dict(kind='song', trackId=entry.get('id', {}).get('attributes', {}).get('im:id'),
                trackName=entry.get('im:name', {}).get('label'),
                artistName=entry.get('im:artist', {}).get('label'))


def _songs(payload, genre_id=None):
    """Normalize chart and search responses to the same public fields."""
    # The feeds use different keys for IDs and names. A catalog result may
    # also include albums and videos, which the song player cannot display.
    feed = payload.get('feed', {})
    rows = payload.get('results', feed.get('results', []))
    if 'entry' in feed:
        entries = feed['entry']
        rows = map(_chart_entry, [entries] if isinstance(entries, dict) else entries)
    seen = set()
    for row in rows:
        if genre_id and not any(str(g.get('genreId')) == genre_id for g in row.get('genres', [])):
            continue
        song = str(row.get('trackId') or row.get('id'))
        title = row.get('trackName') or row.get('name')
        artist = row.get('artistName')
        art = row.get('artworkUrl100', '')
        if row.get('kind') not in ('song', 'songs') or not SONG_ID.fullmatch(song):
            continue
        if not all(isinstance(v, str) and v.strip() for v in (title, artist)) or song in seen:
            continue
        seen.add(song)
        yield dict(track='apple:'+song, title=title[:180], artist=artist[:150],
                   art=art if ARTWORK.fullmatch(art) else '')


def _catalog(url, genre_id=None):
    """Use the common bounded metadata cache, with Apple's independent budget."""
    def load():
        return list(_songs(fetch_json(url, opener=urlopen), genre_id))[:25]
    return _budget.get((url, genre_id) if genre_id else url, load)


def register_music_catalog(app, diary_owner, reply):
    charts = trending.start(_catalog, _songs)

    @app.get('/api/diary/music')
    def journal_catalog():
        # ID lookup is needed on anonymous public posts. The discovery UI
        # is limited to journal authors, and accepts no provider URLs.
        query = request.args.get('q', '').strip()
        chart = request.args.get('chart')
        genre = request.args.get('genre')
        genre_id = None
        ranked = False
        ids = request.args.get('ids', '').split(',')
        if 'ids' in request.args:
            if len(ids)>25 or not all(SONG_ID.fullmatch(value) for value in ids):
                return reply(400, error='음악 번호를 확인해 주세요.')
            url = 'https://itunes.apple.com/lookup?' + urlencode(dict(id=','.join(ids), country='us'))
        elif not diary_owner():
            return reply(403, error='로그인 후 음악을 검색해 주세요.')
        elif chart == 'trending':
            return reply(**trending.snapshot(charts))
        elif chart in ('kr','us'):
            # Keep unfiltered regional requests compatible with the original API.
            genre_id = _REGIONAL_GENRES[chart] if genre == chart else None
            limit = 100 if genre_id else 25
            url = f'https://rss.marketingtools.apple.com/api/v2/{chart}/music/most-played/{limit}/songs.json'
            ranked = True
        elif genre in _GENRE_CHARTS:
            url = f'https://itunes.apple.com/us/rss/topsongs/limit=25/genre={_GENRE_CHARTS[genre]}/json'
            ranked = True
        elif 1 <= len(query) <= 100:
            url = 'https://itunes.apple.com/search?' + urlencode(dict(term=query, entity='song', country='us', limit=25))
        else:
            return reply(400, error='곡명 또는 가수 이름을 확인해 주세요.')
        try:
            items = _catalog(url, genre_id) if genre_id else _catalog(url)
        except (OSError, ValueError, AttributeError, TypeError):
            return reply(503, error='Apple Music을 불러올 수 없어요. 잠시 후 다시 시도해 주세요.')
        if items is None:
            return reply(429, error='음악 검색이 많아요. 잠시 후 다시 시도해 주세요.')
        return reply(items=items, ranked=ranked)
