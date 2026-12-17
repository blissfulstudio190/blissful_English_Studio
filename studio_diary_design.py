"""Owner-only card preferences. Card pixels and export choices stay on device."""

# Playable duration in whole seconds, excluding MP3 padding.
TRACKS = {'rain': 21, 'acoustic': 17, 'grace': 25, 'morning': 15, 'breeze': 18, 'moonlight': 24}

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
    if not isinstance(value, dict) or value.keys() - {'track','start','length'} - EXTRAS.keys() != OPTIONS.keys():
        return False
    if any(value[key] not in choices for key, choices in OPTIONS.items()):
        return False
    for key, choices in EXTRAS.items():
        if key in value and (value[key] not in choices or
                             (isinstance(choices, range) and type(value[key]) is not int)):
            return False
    if 'track' in value and (not isinstance(value['track'], str) or value['track'] not in TRACKS):
        return False
    if 'start' not in value and 'length' not in value:
        return True
    start, length = value.get('start'), value.get('length')
    return (type(start) is int and type(length) is int and length in (5, 10, 15)
            and 0 <= start <= TRACKS.get(value.get('track'), 0) - length)


def store_design(c, owner, key, design):
    c.execute("""INSERT INTO diary_designs(owner,day,layout,font,ratio,photo,track,clip_start,clip_length,mood,alignment,zoom,crop_x,crop_y)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                 layout=excluded.layout,font=excluded.font,ratio=excluded.ratio,
                 photo=excluded.photo,track=excluded.track,
                 clip_start=excluded.clip_start,clip_length=excluded.clip_length,
                 mood=excluded.mood,alignment=excluded.alignment,zoom=excluded.zoom,
                 crop_x=excluded.crop_x,crop_y=excluded.crop_y""",
              (owner, key, *(design[k] for k in OPTIONS), design.get('track'),
               design.get('start'), design.get('length'), *(design.get(k) for k in EXTRAS)))


def unpack_design(item):
    values = {key: item.pop(key) for key in OPTIONS}
    for key in EXTRAS:
        value = item.pop(key)
        if value is not None:
            values[key] = value
    track = item.pop('track')
    start, length = item.pop('clip_start'), item.pop('clip_length')
    if track in TRACKS:
        values['track'] = track
        if length is not None and valid_design(dict(values, start=start, length=length)):
            values.update(start=start, length=length)
    if valid_design(values):
        item['design'] = values
