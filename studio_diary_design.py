"""Private journal designs and the visual fields approved for publication."""

import json

from studio_journal_tracks import music_clip, valid_music

OPTIONS = {
    'layout': ('plain', 'lined', 'grid', 'dotted', 'ringnote', 'wildflower',
               'eucalyptus', 'sunset', 'night', 'airmail', 'news', 'craft',
               'pool', 'sea', 'aurora', 'snow', 'cherry', 'track'),
    'font': ('serif', 'sans-serif', 'monospace'),
    'ratio': ('square', 'portrait', 'post'),
    'photo': ('fit', 'fill'),
}

# Papers removed in December 2026. A saved row that names one opens on plain paper,
# with its mood, music and photo settings intact.
RETIRED_LAYOUTS = frozenset((
    'auto', 'signature', 'paper', 'botanical', 'letter', 'handwritten', 'editorial', 'minimal',
    'scrapbook', 'cafe', 'lavender', 'daydream', 'kraft'))


def current_design(design):
    if isinstance(design, dict) and isinstance(design.get('layout'), str) and design['layout'] in RETIRED_LAYOUTS:
        return dict(design, layout='plain')
    return design


EXTRAS = {
    'mood': (
        'happy', 'excited', 'proud', 'worship', 'hopeful', 'inspired',
        'calm', 'acoustic', 'relaxed', 'curious', 'thoughtful', 'nostalgic',
        'tired', 'anxious', 'stressed', 'sad', 'lonely', 'angry',
        'rainy',
    ),
    'align': ('left', 'center', 'right'),
    'zoom': range(100, 201), 'x': range(101), 'y': range(101),
}

CARD_FIELDS = (*OPTIONS, 'align', 'zoom', 'x', 'y')


def public_card(design, *, include_mood=False):
    """Whitelist reviewed presentation fields. Never infer a mood from a private draft."""
    if not isinstance(design, dict):
        return None
    design = current_design(design)
    card = {key: design[key] for key in CARD_FIELDS if key in design and design[key] is not None}
    if include_mood and design.get('mood') is not None:
        card['mood'] = design['mood']
    return card if valid_design(card) else None


def read_published_card(snapshot):
    if not snapshot:
        return None
    try:
        design = json.loads(snapshot)
    except (TypeError, ValueError):
        return None
    return public_card(design, include_mood=True)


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
    values = current_design(values)
    if valid_design(values):
        item['design'] = values
