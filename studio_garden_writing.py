"""A Greenhouse and the journal behind it: a sky that suits the writing, and a few lines that stop at a verb.

Only the journal this viewer may already read is used, so a private entry never colours a garden others see.
The rules read the scene in the words (night, rain, a dinner together). They never name or judge the writer.
"""
import hashlib
import re

from studio_diary_community import latest_shared
from studio_http import private_json
import studio_request_context as context

# Every word here is a plain scene. Feelings such as sad or lonely are left out on purpose.
SCENES = (
    (('rainbow-1', 'rain-1', 'cloudy-3'), r"rain(?:ing|ed|y)?|umbrella|storm|puddles?|비가|비를|우산|장마"),
    (('night-1', 'night-2', 'night-3'), r"night|midnight|moon|stars?|sleep|slept|asleep|dream(?:s|ed|t)?|bed|밤|새벽|달빛|꿈"),
    (('dawn-1', 'dawn-2'), r"morning|breakfast|woke|sunrise|early|began|started|아침|일찍|시작"),
    (('sunset-1', 'sunset-2', 'sunset-3', 'sunset-4', 'sunset-5', 'sunset-6'),
     r"evening|sunset|dinner|together|friends?|family|mom|mother|dad|father|sister|brother|저녁|노을|함께|친구|가족|엄마|아빠"),
    (('cloudy-1', 'cloudy-2'), r"snow(?:ing|ed|y)?|winter|cold|fog(?:gy)?|cloud(?:s|y)?|겨울|추운|추웠|안개|구름"),
)
CALM = ('day-1', 'day-2', 'day-3', 'day-4')
NOT = r"(?:not|never|no|without|\w+n't)\s+(?:\w+\s+)?"
BE = frozenset("am is are was were i'm it's he's she's we're they're you're".split())
HELPERS = frozenset("""do does did don't doesn't didn't have has had haven't hasn't hadn't can can't could couldn't
    will won't would wouldn't should shouldn't must might may""".split())
VERBS = frozenset("""said told went came knew thought felt found left lost made met saw took gave got kept let put ran sat slept
    spoke stood wrote read ate drank bought brought broke began became chose cut drew drove fell forgot forgave grew heard held
    hid hurt led meant paid sang sent spent taught threw understood woke won wore gone come go know think feel find leave lose
    make meet see take give get keep run sit sleep speak stand write eat drink buy bring break begin choose forget hear hold
    mean pay send spend teach understand wake win wear like likes love loves hate want wants need needs hope miss move stop
    start try call ask answer wait walk talk work live die cry laugh smile remember believe wonder change open close turn help
    play watch look listen learn study finish cook clean stay say tell makes seen done been written taken given eaten
    swam flew rode sold shook built caught fought bit blew froze hung laid lay lit rang rose sank shut slid stole
    struck stuck swept tore wept""".split())
WEAK_END = frozenset('a an the my your his her our their at in on to for about with of and but so or from by'.split())
HOOK_LIMIT = 90
# About three lines under a garden on a phone.
PREVIEW_LIMIT = 110


def spans(text):
    """Where each sentence starts and ends. The text itself is never rewritten."""
    start, found = 0, []
    for gap in [*re.finditer(r'(?<=[.!?。])["”’)]*(\s+)|(\n+)', text), None]:
        end = (gap.start(1) if gap[1] else gap.start()) if gap else len(text)
        if re.search(r'\w', text[start:end]):
            found.append((start, end))
        start = gap.end() if gap else end
    return found


def sentences(text):
    text = text or ''
    return [text[start:end].strip() for start, end in spans(text)]


def stops(words):
    """Word counts after which this sentence can stop: its verbs, the first of them with enough said to make sense."""
    keys = [re.sub(r"[^a-z']", '', word.lower().replace('’', "'")) for word in words]
    verb = lambda key: key in BE or key in VERBS or len(key) > 4 and key.endswith('ed')
    ends, i = [], 0
    while i < len(words):
        if keys[i] in HELPERS:
            i = next((j for j in range(i + 1, min(len(words), i + 5)) if verb(keys[j])), i)
            ends.append(i)
        elif verb(keys[i]):
            ends.append(i)
        i += 1
    first = ends[0] if ends else 0
    later = [e for e in ends if 2 <= e < len(words) - 1]
    if later:
        return [e + 1 for e in later]
    # An early verb alone says too little (I turned…), so up to two more words follow it. Korean ends in its verb.
    end = max(first, min(len(words) - 2, first + 2 if ends else len(words)))
    while end > first and keys[end] in WEAK_END:
        end -= 1
    return [end + 1]


def shorten(words, count):
    shown = ' '.join(words[:count])
    if len(shown) > HOOK_LIMIT:
        shown = shown[:HOOK_LIMIT].rsplit(' ', 1)[0]
    return shown.rstrip('.,!?;:。') + '…'


def hook(sentence):
    """One sentence up to its verb, then …; the choice its writer sees."""
    words = sentence.split()
    return shorten(words, stops(words)[0]) if len(words) > 1 else ''


def preview(text, saved=''):
    """A few lines of the journal that stop at a verb, and where they sit in it.

    The writer's own choice of last sentence comes first. Otherwise the lines run on as far as about three lines allow.
    Places are counted in letters without spaces, so the decorated page can be cut at the same letter.
    """
    text = text or ''
    parts = [(start, end) for start, end in spans(text) if len(text[start:end].split()) > 1]
    if not parts:
        return None
    letters = lambda value: len(re.sub(r'\s', '', value))
    cut = lambda start, end, count: start + list(re.finditer(r'\S+', text[start:end]))[count - 1].end()
    picked = next((i for i, (start, end) in enumerate(parts) if saved and text[start:end].strip() == saved), None)
    if picked is not None:
        begin, end = parts[picked]
        words = text[begin:end].split()
        stop = cut(begin, end, len(shorten(words, stops(words)[0]).split()))
        begin = next((start for start, _ in parts[:picked + 1] if stop - start <= PREVIEW_LIMIT), begin)
    else:
        begin = parts[0][0]
        places = [cut(start, end, count) for start, end in parts for count in stops(text[start:end].split())]
        words = text[slice(*parts[0])].split()
        stop = max([place for place in places if place - begin <= PREVIEW_LIMIT],
                   default=cut(*parts[0], len(shorten(words, stops(words)[0]).split())))
    shown = text[begin:stop].rstrip('.,!?;:。 ')
    return dict(text=' '.join(shown.split()) + '…', start=letters(text[:begin]), end=letters(text[:begin] + shown), size=letters(text))


def matching_sky(text, post):
    """One of the painted skies. The post picks among them, so two evenings do not look the same."""
    words = re.sub(NOT + r"\w+", ' ', (text or '').lower().replace('’', "'"))
    best, skies = max(((len(re.findall(r'(?<![a-z])(?:' + scene + r')(?![a-z])', words)), skies) for skies, scene in SCENES),
                      key=lambda entry: entry[0])
    skies = skies if best else CALM
    return skies[int(hashlib.sha256(post.encode()).hexdigest(), 16) % len(skies)]


def writing_schema(c):
    # The line a writer picked for one of their journals. A new journal starts without a choice.
    c.execute('CREATE TABLE IF NOT EXISTS garden_lines(owner TEXT PRIMARY KEY, post TEXT NOT NULL, line TEXT NOT NULL)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_garden_lines AFTER DELETE ON students BEGIN
        DELETE FROM garden_lines WHERE owner=OLD.id;
    END""")


def saved_line(c, owner, post):
    row = c.execute('SELECT line FROM garden_lines WHERE owner=? AND post=?', (owner, post)).fetchone()
    return row[0] if row else ''


def dressed(c, owner, look, journal):
    """The look and the journal line for one garden. A background the member chose is never replaced."""
    if look.get('sky', 'writing') == 'writing':
        look = {**look, 'sky': matching_sky(journal['text'], journal['post']) if journal else 'soft'}
    if not journal:
        return dict(look=look)
    lines = preview(journal['text'], saved_line(c, owner, journal['post']))
    return dict(look=look, journal={**{key: journal[key] for key in ('post', 'day', 'title', 'decorated')}, 'preview': lines})


def own_sky(c, owner, today):
    """What members see on this garden when it follows the writing."""
    journal = latest_shared(c, [owner], owner, today).get(owner)
    return matching_sky(journal['text'], journal['post']) if journal else 'soft'


def open_writing(c, me, owner, today, action, data):
    """The journal under a garden, for a reader who may open it. Only its writer picks the line."""
    journal = latest_shared(c, [owner], me, today).get(owner)
    if not journal:
        return context.error('이 일기는 더 이상 공유되지 않아요.', 404)
    lines = sentences(journal['text'])
    if action == 'line':
        if me != owner or data.get('line') not in lines:
            return context.error('문장을 다시 골라 주세요.')
        c.execute('INSERT OR REPLACE INTO garden_lines VALUES(?,?,?)', (owner, journal['post'], data['line']))
    line = saved_line(c, owner, journal['post'])
    mine = dict(lines=[dict(text=x, hook=hook(x)) for x in lines[:40] if hook(x)], line=line) if me == owner else {}
    return private_json(**journal, preview=preview(journal['text'], line), **mine)
