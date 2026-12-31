"""A Greenhouse and the journal behind it: a sky that suits the writing, and its first two or three lines.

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
PREVIEW_ROOM = 72
# A title takes the first of the three lines.
TITLED_ROOM = 48


def sentences(text):
    return [part for part in re.split(r'(?<=[.!?。])["”’)]*\s+|\n+', (text or '').strip()) if re.search(r'\w', part)]


def hook(sentence):
    """The sentence up to its verb, then …; what follows waits inside the garden. Korean ends in its verb, so only that is held back."""
    words = sentence.split()
    if len(words) < 2:
        return ''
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
    end = next((e for e in ends if 2 <= e < len(words) - 1), None)
    if end is None:
        # An early verb alone says too little (I turned…), so up to two more words follow it.
        end = max(first, min(len(words) - 2, first + 2 if ends else len(words)))
        while end > first and keys[end] in WEAK_END:
            end -= 1
    shown = ' '.join(words[:end + 1])
    if len(shown) > HOOK_LIMIT:
        shown = shown[:HOOK_LIMIT].rsplit(' ', 1)[0]
    return shown.rstrip('.,!?;:。') + '…'


def preview(text, line, title=''):
    """The bubble above a garden: the chosen sentence and what follows it, as much as two or three phone lines hold."""
    if not hook(line):
        return ''
    lines = sentences(text)
    words, shown, room = ' '.join(lines[lines.index(line):]).split(), '', TITLED_ROOM if title else PREVIEW_ROOM
    for i, word in enumerate(words):
        # A Korean letter is about twice as wide as an English one.
        room -= sum(2 if ord(letter) > 0x1100 else 1 for letter in word) + 1
        if room < 0:
            if not i:
                return word[:TITLED_ROOM // 2] + '…'
            return shown.rstrip('.,!?;:。') + '…'
        shown = (shown + ' ' + word).strip()
    return shown


def chosen_line(text, saved=''):
    """The writer's own choice while it is still in the text. Otherwise the fullest sentence that is easy to take in."""
    lines = sentences(text)
    if saved in lines:
        return saved
    return max([line for line in lines if len(line.split()) <= 16] or lines, key=len, default='')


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
    line = chosen_line(journal['text'], saved_line(c, owner, journal['post']))
    return dict(look=look, journal=dict(post=journal['post'], day=journal['day'], title=journal['title'],
                                        hook=preview(journal['text'], line, journal['title'])))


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
    line = chosen_line(journal['text'], saved_line(c, owner, journal['post']))
    mine = dict(lines=[dict(text=x, hook=hook(x)) for x in lines[:40] if hook(x)], line=line) if me == owner else {}
    return private_json(**journal, hook=preview(journal['text'], line, journal['title']), **mine)
