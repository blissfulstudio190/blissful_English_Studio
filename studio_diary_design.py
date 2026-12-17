"""Owner-only card preferences. Card pixels and export choices stay on device."""

TRACKS = ('morning', 'breeze', 'moonlight')

OPTIONS = {
    'layout': ('plain', 'auto', 'signature', 'paper', 'botanical', 'letter'),
    'font': ('serif', 'sans-serif', 'monospace'),
    'ratio': ('square', 'portrait'),
    'photo': ('fit', 'fill'),
}


def valid_design(value):
    return (isinstance(value, dict) and value.keys() - {'track'} == OPTIONS.keys()
            and ('track' not in value or value['track'] in TRACKS)
            and all(value[key] in choices for key, choices in OPTIONS.items()))


def store_design(c, owner, key, design):
    c.execute("""INSERT INTO diary_designs(owner,day,layout,font,ratio,photo,track)
                 VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                 layout=excluded.layout,font=excluded.font,ratio=excluded.ratio,
                 photo=excluded.photo,track=excluded.track""",
              (owner, key, *(design[k] for k in OPTIONS), design.get('track')))


def unpack_design(item):
    values = {key: item.pop(key) for key in OPTIONS}
    track = item.pop('track')
    if track in TRACKS:
        values['track'] = track
    if valid_design(values):
        item['design'] = values
