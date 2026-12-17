"""Private design fields and validated, separately shareable song references."""

from studio_journal_music import apple_song

# Playable duration in whole seconds, excluding MP3 padding.
TRACKS = {'spring': 45, 'winter': 45, 'variation1': 45, 'variation25': 45,
          'rain': 21, 'acoustic': 17, 'grace': 25, 'morning': 15, 'breeze': 18, 'moonlight': 24}

OPTIONS = {
    'layout': ('plain', 'auto', 'signature', 'paper', 'botanical', 'letter', 'handwritten', 'editorial', 'minimal', 'scrapbook'),
    'font': ('serif', 'sans-serif', 'monospace'),
    'ratio': ('square', 'portrait', 'post'),
    'photo': ('fit', 'fill'),
}


EXTRAS = {
    'mood': ('happy', 'calm', 'rainy', 'acoustic', 'worship'),
    'align': ('left', 'center', 'right'),
    'zoom': range(100, 201), 'x': range(101), 'y': range(101),
}


def valid_design(value):
    """Require all layout keys and reject unknown fields, including arbitrary media URLs."""
    if not isinstance(value, dict) or value.keys() - {'track','start','length'} - EXTRAS.keys() != OPTIONS.keys():
        return False
    if any(value[key] not in choices for key, choices in OPTIONS.items()):
        return False
    for key, choices in EXTRAS.items():
        if key in value and (value[key] not in choices or
                             (isinstance(choices, range) and type(value[key]) is not int)):
            return False
    clip = {k: value[k] for k in ('track', 'start', 'length') if k in value}
    return not clip or valid_music(clip)


def valid_music(value):
    """An Apple reference has no clip. Only bundled audio can be trimmed."""
    # Older journals may specify just the Studio track ID for full playback.
    # Treat booleans as invalid offsets even though bool subclasses int.
    if not isinstance(value, dict) or not isinstance(value.get('track'), str):
        return False
    if value.keys() == {'track'}:
        return value['track'] in TRACKS or apple_song(value['track'])
    if value['track'] not in TRACKS:
        return False
    if value.keys() != {'track', 'start', 'length'}:
        return False
    start, length = value['start'], value['length']
    return (type(start) is int and type(length) is int and length in (5, 10, 15)
            and 0 <= start <= TRACKS[value['track']] - length)


def music_clip(track, start, length):
    clip = {'track': track}
    if start is not None or length is not None:
        clip.update(start=start, length=length)
    return clip if valid_music(clip) else None


def store_design(c, owner, key, design):
    """Update a private design without implicitly publishing newly selected music."""
    # SQLite IS compares nullable clip bounds. A design-only edit keeps
    # consent exactly when the track and both bounds still match.
    c.execute("""INSERT INTO diary_designs(owner,day,layout,font,ratio,photo,track,clip_start,clip_length,mood,alignment,zoom,crop_x,crop_y)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                 layout=excluded.layout,font=excluded.font,ratio=excluded.ratio,
                 share_music=CASE WHEN track IS excluded.track AND clip_start IS excluded.clip_start
                    AND clip_length IS excluded.clip_length THEN share_music ELSE 0 END,
                 photo=excluded.photo,track=excluded.track,
                 clip_start=excluded.clip_start,clip_length=excluded.clip_length,
                 mood=excluded.mood,alignment=excluded.alignment,zoom=excluded.zoom,
                 crop_x=excluded.crop_x,crop_y=excluded.crop_y""",
              (owner, key, *(design[k] for k in OPTIONS), design.get('track'),
               design.get('start'), design.get('length'), *(design.get(k) for k in EXTRAS)))


def unpack_design(item):
    """Remove joined database columns even when a legacy row has no design."""
    values = {key: item.pop(key) for key in OPTIONS}
    for key in EXTRAS:
        value = item.pop(key)
        if value is not None:
            values[key] = value
    values.update(music_clip(item.pop('track'), item.pop('clip_start'), item.pop('clip_length')) or {})
    if valid_design(values):
        item['design'] = values
