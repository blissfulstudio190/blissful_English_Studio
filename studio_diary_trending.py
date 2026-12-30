"""Shared, metadata-only journal charts. No member data enters the refresh job."""
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
import json
import logging
import os
from pathlib import Path
import re
from threading import Thread
from time import sleep
import unicodedata
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from studio_journal_catalog_transport import fetch_json
from studio_journal_tracks import apple_song

_KST = ZoneInfo('Asia/Seoul')
_LOG = logging.getLogger(__name__)
_HOT_100 = 'https://raw.githubusercontent.com/mhollingshead/billboard-hot-100/main/recent.json'
_KR = 'https://rss.marketingtools.apple.com/api/v2/kr/music/most-played/50/songs.json'
_INITIAL = '2026-12-19'
_SEED = {
    'kr': [
        (913803072, 'Love Options', '베스티'),
        (6841269754, 'Love is Blind', '코드 쿤스트, 정국'),
        (6818511627, '체포하겠어', '아일릿'),
        (6820428730, 'NEON', 'A2O, A2O LITE'),
        (6790439171, 'KISS N TELL', 'aespa'),
        (6781521710, '꿈꾸던 어른이 되었나요?', '머무르'),
        (6828335406, 'With', '리센느'),
        (6844928168, 'NO F*****Y (feat. Young B & ARAHEUN)', '식케이, 릴 모쉬핏'),
        (1887671067, 'REDRED', '코르티스'),
        (1892954841, 'Heavy Serenade', 'NMIXX'),
    ],
    'billboard': [
        (1306397187, 'All I Want for Christmas Is You', 'Mariah Carey'),
        (1683590711, 'Last Christmas', 'Wham!'),
        (1358462132, 'Jingle Bell Rock', 'Bobby Helms'),
        (1444032015, 'Rockin’ Around the Christmas Tree', 'Brenda Lee'),
        (171434594, 'It’s the Most Wonderful Time of the Year', 'Andy Williams'),
        (1596142161, 'Santa Tell Me', 'Ariana Grande'),
        (1588484614, 'Underneath the Tree', 'Kelly Clarkson'),
        (1642419610, 'Sleigh Ride', 'The Ronettes'),
        (716169895, 'The Christmas Song (Merry Christmas to You)', 'Nat King Cole'),
        (1653057741, 'Feliz Navidad', 'José Feliciano'),
    ],
}


def _seed(key):
    return dict(date=_INITIAL, items=[dict(track='apple:'+str(i), title=t, artist=a)
                                      for i, t, a in _SEED[key]])


def _valid(entry):
    if (not isinstance(entry, dict) or not isinstance(entry.get('items'), list)
            or not isinstance(entry.get('retry', 0), (int, float))):
        return False
    try:
        if date.fromisoformat(entry['date']) < date.fromisoformat(_INITIAL):
            return False
    except (KeyError, ValueError, TypeError):
        return False
    rows = entry['items']
    return (10 <= len(rows) <= 25 and
            all(isinstance(s, dict) and apple_song(s.get('track')) and
                all(isinstance(s.get(k), str) and 0 < len(s[k]) <= 180 for k in ('title', 'artist'))
                for s in rows) and len({s['track'] for s in rows}) == len(rows))


def _read(path):
    try:
        raw = json.loads(path.read_text(encoding='utf-8')) if path else {}
    except (OSError, ValueError):
        raw = {}
    return {k: raw[k] if isinstance(raw, dict) and _valid(raw.get(k)) else _seed(k)
            for k in _SEED}


def snapshot(path=None):
    charts = _read(path)
    # Reserve all ten Hot 100 songs and draw further down the longer KR feed for overlaps.
    hot = charts['billboard']['items'][:10]
    reserved = {s['track'] for s in hot}
    recordings = {_key(s['title'], s['artist']) for s in hot}
    kr = []
    for song in charts['kr']['items']:
        key = _key(song['title'], song['artist'])
        if song['track'] not in reserved and key not in recordings:
            kr.append(song)
            recordings.add(key)
    items = []
    for i, song in enumerate(hot):
        if i < len(kr):
            items.append(kr[i])
        items.append(song)
    return dict(items=items, dates={k: v['date'] for k, v in charts.items()})


def _key(title, artist):
    # Reject covers and near matches. Accommodate credits, punctuation and accents.
    def normalize(value):
        return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if c.isalnum())
    title = re.split(r'\s*[\[(](?:feat\.?|featuring|with)\s', title, flags=re.I)[0]
    artist = re.split(r'\s+(?:featuring|feat\.?|with|&|x)\s+|,\s+', artist, flags=re.I)[0]
    return normalize(title), normalize(artist)


def _feed_day(updated):
    # Apple sends an email-style stamp ("Tue, 29 Dec 2026 23:32:56 +0000"); accept ISO dates too.
    try:
        return date.fromisoformat(updated[:10])
    except ValueError:
        return parsedate_to_datetime(updated).astimezone(_KST).date()


def _billboard(previous, today, catalog):
    chart = fetch_json(_HOT_100)
    week = date.fromisoformat(chart['date'])
    # Saturday issue dates can be ahead of the Tuesday release.
    if week > today + timedelta(days=7) or week.weekday() != 5 or week < today - timedelta(days=14):
        raise ValueError('Bad chart week')
    if week <= date.fromisoformat(previous['date']):
        return previous
    known = {_key(s['title'], s['artist']): s for s in previous['items']}
    matched = {}
    for rank, row in enumerate(chart['data'][:15], 1):
        title, artist = row['song'], row['artist']
        if row['this_week'] != rank or not (0 < len(title) <= 180 and 0 < len(artist) <= 150):
            raise ValueError('Bad Hot 100 row')
        key = _key(title, artist)
        song = known.get(key)
        if not song:
            search = urlencode(dict(term=(title+' '+artist)[:100], entity='song', country='us', limit=10))
            songs = catalog('https://itunes.apple.com/search?'+search)
            if songs is None:
                raise ValueError('Search budget exhausted')
            song = next((s for s in songs if _key(s['title'], s['artist']) == key), None)
        if song:
            matched[song['track']] = song
        if len(matched) == 10:
            break
    return dict(date=week.isoformat(), items=list(matched.values()))


def refresh(path, now, catalog, parse_songs):
    """One writer across Render workers. Each source commits and retries independently."""
    import fcntl  # The production service runs on Linux.
    with path.with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        state = _read(path)
        local = now.astimezone(_KST)
        today = local.date()
        for source, old in state.items():
            if old.get('checked') == today.isoformat() or old.get('retry', 0) > now.timestamp():
                continue
            # First boot and outages catch up immediately. Normal daily checks start at 09:00 KST.
            if local.hour < 9 and old.get('checked') == (today-timedelta(days=1)).isoformat():
                continue
            try:
                if source == 'kr':
                    payload = fetch_json(_KR)
                    updated = payload['feed'].get('updated')
                    day = _feed_day(updated) if updated else today
                    if not today-timedelta(days=1) <= day <= today:
                        raise ValueError('Stale Korean feed')
                    new = dict(date=day.isoformat(), items=list(parse_songs(payload))[:25])
                else:
                    new = _billboard(old, today, catalog)
                if not _valid(new) or new['date'] < old['date']:
                    raise ValueError('Incomplete chart')
                # Allow for a delayed feed on the day a new chart is expected.
                late = (source == 'kr' and new['date'] < today.isoformat() or
                        source == 'billboard' and today.weekday() == 2 and new['date'] < today.isoformat())
                if late:
                    state[source] = dict(new, checked=None, retry=now.timestamp()+3*3600)
                else:
                    state[source] = dict(new, checked=today.isoformat(), retry=0)
                _LOG.info('Journal chart %s available for %s', source, new['date'])
            except Exception as exc:
                # A provider outage must not empty either list or stop the other provider.
                old['retry'] = now.timestamp()+3*3600
                _LOG.warning('Journal chart %s retained for %s (%s)', source, old['date'], type(exc).__name__)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
            os.replace(tmp, path)


def start(catalog, parse_songs):
    if os.environ.get('RENDER') != 'true':
        return None
    import studio_settings as settings
    if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE:
        return None
    path = Path(str(settings.DB)+'.journal-charts.json')

    def run():
        while True:
            try:
                refresh(path, datetime.now(_KST), catalog, parse_songs)
            except Exception as exc:
                _LOG.warning('Journal chart refresh unavailable (%s)', type(exc).__name__)
            sleep(900)

    Thread(target=run, name='journal-charts', daemon=True).start()
    return path
