"""Owner-only card preferences. Card pixels and export choices stay on device."""

OPTIONS = {
    'layout': ('plain', 'auto', 'signature', 'paper', 'botanical', 'letter'),
    'font': ('serif', 'sans-serif', 'monospace'),
    'ratio': ('square', 'portrait'),
    'photo': ('fit', 'fill'),
}


def valid_design(value):
    return (isinstance(value, dict) and value.keys() == OPTIONS.keys()
            and all(value[key] in choices for key, choices in OPTIONS.items()))


def store_design(c, owner, key, design):
    c.execute("""INSERT INTO diary_designs(owner,day,layout,font,ratio,photo)
                 VALUES(?,?,?,?,?,?) ON CONFLICT(owner,day) DO UPDATE SET
                 layout=excluded.layout,font=excluded.font,ratio=excluded.ratio,
                 photo=excluded.photo""", (owner, key, *(design[k] for k in OPTIONS)))


def unpack_design(item):
    values = {key: item.pop(key) for key in OPTIONS}
    if valid_design(values):
        item['design'] = values
