"""Song references shared by the public catalog and private journal storage.

Validation runs offline so loading saved entries never contacts Apple.
"""

import csv
from pathlib import Path
import re

SONG_ID = re.compile(r'[1-9][0-9]{3,11}')
OPEN_ID = re.compile(r'open:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


def open_song(track):
    return isinstance(track, str) and bool(OPEN_ID.fullmatch(track))

# Playable duration in whole seconds, excluding MP3 padding.
TRACKS = {'spring': 45, 'winter': 45, 'variation1': 45, 'variation25': 45,
          'rain': 21, 'acoustic': 17, 'grace': 25, 'morning': 15, 'breeze': 18, 'moonlight': 24,
          'lasttram': 20, 'blueink': 24, 'palmlane': 18, 'tangerine': 21,
          'nightbus': 26, 'postcards': 24, 'smallhours': 25, 'glassriver': 22,
          'lilac': 19, 'starlit': 23, 'footpath': 20, 'paperboat': 21,
          'cornerseat': 22, 'oatmilk': 24}


# Only reviewed recordings are eligible for Studio playback.
with (Path(__file__).parent / 'static/journal/credits.csv').open(encoding='utf-8', newline='') as _credits:
    TRACKS.update({row['id']: int(row['seconds']) for row in csv.DictReader(_credits)})


def apple_song(track):
    return isinstance(track, str) and track.startswith('apple:') and bool(SONG_ID.fullmatch(track[6:]))


def valid_music(value):
    """Apple references are untrimmed; open clips require a verified catalog row at save."""
    # Older journals may specify just the Studio track ID for full playback.
    # Treat booleans as invalid offsets even though bool subclasses int.
    if not isinstance(value, dict) or not isinstance(value.get('track'), str):
        return False
    if value.keys() == {'track'}:
        return value['track'] in TRACKS or apple_song(value['track'])
    if open_song(value['track']):
        return (value.keys() == {'track', 'start', 'length'} and type(value['start']) is int
                and type(value['length']) is int and value['length'] in (5, 10, 15)
                and 0 <= value['start'] <= 1800 - value['length'])
    if value['track'] not in TRACKS:
        return False
    if value.keys() != {'track', 'start', 'length'}:
        return False
    start, length = value['start'], value['length']
    return (type(start) is int and type(length) is int and length > 0
            and 0 <= start <= TRACKS[value['track']] - length)


def music_clip(track, start, length):
    clip = {'track': track}
    if start is not None or length is not None:
        clip.update(start=start, length=length)
    return clip if valid_music(clip) else None
