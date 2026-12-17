"""Owner-only card preferences. Card pixels and export choices stay on device."""

# Playable duration in whole seconds, excluding MP3 padding.
TRACKS = {'morning': 15, 'breeze': 18, 'moonlight': 24}

OPTIONS = {
    'layout': ('plain', 'auto', 'signature', 'paper', 'botanical', 'letter'),
    'font': ('serif', 'sans-serif', 'monospace'),
    'ratio': ('square', 'portrait'),
    'photo': ('fit', 'fill'),
}


def valid_design(value):
    if not isinstance(value, dict) or value.keys() - {'track','start','length'} != OPTIONS.keys():
        return False
    if any(value[key] not in choices for key, choices in OPTIONS.items()):
        return False
    if 'track' in value and (not isinstance(value['track'], str) or value['track'] not in TRACKS):
        return False
    if 'start' not in value and 'length' not in value:
        return True
    start, length = value.get('start'), value.get('length')
    return (type(start) is int and type(length) is int and length in (5, 10, 15)
            and 0 <= start <= TRACKS.get(value.get('track'), 0) - length)


def store_design(c, owner, key, design):
    c.execute("""INSERT INTO diary_designs(owner,day,layout,font,ratio,photo,track,clip_start,clip_length)
                 VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                 layout=excluded.layout,font=excluded.font,ratio=excluded.ratio,
                 photo=excluded.photo,track=excluded.track,
                 clip_start=excluded.clip_start,clip_length=excluded.clip_length""",
              (owner, key, *(design[k] for k in OPTIONS), design.get('track'),
               design.get('start'), design.get('length')))


def unpack_design(item):
    values = {key: item.pop(key) for key in OPTIONS}
    track = item.pop('track')
    start, length = item.pop('clip_start'), item.pop('clip_length')
    if track in TRACKS:
        values['track'] = track
        if length is not None and valid_design(dict(values, start=start, length=length)):
            values.update(start=start, length=length)
    if valid_design(values):
        item['design'] = values
