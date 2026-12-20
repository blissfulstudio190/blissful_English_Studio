"""Verify discoverable open audio against the canonical Wikimedia file metadata."""
from html import unescape
import re
from urllib.parse import quote, unquote, urlencode, urlsplit

from studio_journal_tracks import open_song
from studio_journal_catalog_transport import CatalogCache, fetch_json

OPENVERSE = 'https://api.openverse.org/v1/audio/'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
LICENSE = re.compile(r'https?://creativecommons\.org/(?:licenses/by/(?:1\.0|2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?')
_budget = CatalogCache(5, 100)

def _fetch(url):
    data = _budget.get(url, lambda: fetch_json(url))
    if data is None:
        raise RuntimeError('catalog busy')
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


def search(query, page=1):
    params = dict(q=query, license='cc0,by', category='music', source='wikimedia_audio',
                  mature='false', page_size=20, page=page)
    data = _fetch(OPENVERSE + '?' + urlencode(params))
    items = [item for row in data.get('results', []) if (item := candidate(row))]
    # A page can have no eligible candidates even when more pages exist.
    count = data.get('page_count')
    return items, type(count) is int and page < count
