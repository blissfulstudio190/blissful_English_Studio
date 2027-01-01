"""What joins the journal, reading, review and the Greenhouse: saved words used in an entry, the entries
behind a grown plant, and one week looked back on. Everything here is the member's own."""
from datetime import timedelta
import json
from pathlib import Path
import re

from studio_garden_progress import growth_steps, growth_timeline
from studio_learning_rules import GARDEN_PLANT_STEPS
from studio_vocab_review import REVIEW_INTERVALS, init_vocab_review, review_vocab

_FAMILIES = [family.split() for family in json.loads(
    (Path(__file__).resolve().parent / 'frontend/shared/irregular-verbs.json').read_text(encoding='utf-8'))]
_FAMILY = {form: family for family in _FAMILIES for form in family}
# Words that only hold a place in a dictionary entry: give someone a hand, make up one's mind.
_PLACES = frozenset("""one's ones someone somebody someone's somebody's something something's sth sb smth smb oneself
    a an the my your his her our their its""".split())
_GAP = 3
WORD_LIMIT = 12
MEMORY_LIMIT = 100


def _forms(word):
    family = _FAMILY.get(word)
    base = family[0] if family else word
    forms = {word, *(family or ())}
    if len(base) > 1 and base.isalpha():
        forms |= {base + 's', base + 'es', base + 'ing', base + base[-1] + 'ing'}
        if base.endswith('e'):
            forms.add(base[:-1] + 'ing')
        if not family:
            forms |= {base + 'ed', base + base[-1] + 'ed'}
            if base.endswith('e'):
                forms.add(base + 'd')
        if base.endswith('y'):
            forms |= {base[:-1] + 'ies', base[:-1] + 'ied'}
    return sorted(forms)


def _words(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", str(text or '').lower().replace('’', "'"))


def expression_forms(expression):
    """Each word that must appear, with the forms it may take. Empty when the entry is no short English phrase."""
    if '/' in str(expression or ''):
        return []
    words = _words(re.sub(r'\([^)]*\)', ' ', str(expression or '')))
    if len(words) > 1 and words[0] == 'to':
        words = words[1:]
    words = [word for word in words if word not in _PLACES]
    return [_forms(word) for word in words] if 0 < len(words) <= 6 else []


def uses(text, forms):
    """The browser marks a word with the same rule: in order, with at most three words between."""
    words = _words(text)
    for start, word in enumerate(words):
        if not forms or word not in forms[0]:
            continue
        at = start
        for wanted in forms[1:]:
            at = next((i for i in range(at + 1, min(len(words), at + 2 + _GAP)) if words[i] in wanted), None)
            if at is None:
                break
        else:
            return True
    return False


def words_for_journal(c, owner, day):
    """Saved words to try in today's writing: the ones due for review first, then the least practised."""
    init_vocab_review(c)
    found = []
    for row in c.execute("""SELECT i.id,json_extract(i.payload,'$.expression') expression,json_extract(i.payload,'$.meaning') meaning,
            COALESCE(v.next_review,'')<=? AS due FROM studio_items i LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
            WHERE i.owner=? AND i.kind='vocab' AND COALESCE(v.stage,0)<? ORDER BY due DESC,COALESCE(v.stage,0),i.created DESC LIMIT 60""",
                         (day, owner, len(REVIEW_INTERVALS))):
        forms = expression_forms(row['expression'])
        if forms:
            found.append(dict(id=row['id'], expression=str(row['expression'])[:200], meaning=str(row['meaning'] or '')[:300], forms=forms))
        if len(found) == WORD_LIMIT:
            break
    return found


def credit_used_words(c, owner, ids, text, today):
    """Writing with a word counts as remembering it. Only words due today move on, each once."""
    if not isinstance(ids, list):
        return 0
    init_vocab_review(c)
    credited = 0
    for ident in dict.fromkeys(i for i in ids[:WORD_LIMIT] if isinstance(i, str)):
        row = c.execute("""SELECT json_extract(i.payload,'$.expression') expression,COALESCE(v.stage,0) stage
            FROM studio_items i LEFT JOIN vocab_review_schedule v ON v.item_id=i.id
            WHERE i.id=? AND i.owner=? AND i.kind='vocab' AND COALESCE(v.stage,0)<? AND COALESCE(v.next_review,'')<=?""",
                        (ident, owner, len(REVIEW_INTERVALS), today.isoformat())).fetchone()
        if row and uses(text, expression_forms(row['expression'])):
            review_vocab(c, owner, dict(id=ident, remembered=True, stage=row['stage']), today)
            credited += 1
    return credited


def _journals(c, owner, after, through, limit):
    return [dict(entry_id=row['day'], day=row['day'][:10], title=row['title'], line=' '.join(row['line'].split())[:90]) for row in c.execute(
        """SELECT d.day,COALESCE(NULLIF(t.title,''),'') title,substr(TRIM(d.original),1,200) line FROM private_diary d
           LEFT JOIN diary_titles t ON t.owner=d.owner AND t.day=d.day
           WHERE d.owner=? AND substr(d.day,1,10)>? AND substr(d.day,1,10)<=? AND TRIM(d.original)<>'' ORDER BY d.day LIMIT ?""",
        (owner, after, through, limit))]


def plant_memory(c, owner, cycle):
    """The days one finished plant took, and the writer's own entries from them."""
    if type(cycle) is not int or cycle < 0:
        return None
    start = first = end = ''
    for day, steps in growth_timeline(c, owner):
        if steps < cycle * GARDEN_PLANT_STEPS:
            continue
        # The day that finished the plant before this one belongs to that plant.
        if cycle and not start:
            start = day
            if steps < (cycle + 1) * GARDEN_PLANT_STEPS:
                continue
        first = first or day
        if steps >= (cycle + 1) * GARDEN_PLANT_STEPS:
            end = day
            break
    if not end:
        return None
    return {'from': first, 'to': end, 'journals': _journals(c, owner, start, end, MEMORY_LIMIT)}


def week_review(c, owner, now):
    """Monday to Sunday. On Monday it is still the week that just ended."""
    today = now.date()
    end = today if today.weekday() == 6 else today - timedelta(days=today.weekday() + 1)
    start = end - timedelta(days=6)
    before, through = (start - timedelta(days=1)).isoformat(), end.isoformat()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since = (midnight - timedelta(days=(today - start).days)).timestamp()
    until = (midnight - timedelta(days=(today - end).days - 1)).timestamp()
    words = [row[0] for row in c.execute("""SELECT json_extract(payload,'$.expression') FROM studio_items
        WHERE owner=? AND kind='vocab' AND created>=? AND created<? ORDER BY created DESC""", (owner, since, until)) if row[0]]
    days = c.execute('SELECT COUNT(DISTINCT day) FROM learning_garden WHERE owner=? AND day>? AND day<=?', (owner, before, through)).fetchone()[0]
    return dict(start=start.isoformat(), end=through, journals=len(_journals(c, owner, before, through, 100)),
                words=len(words), expressions=[str(word)[:80] for word in words[:3]], days=days,
                grown=growth_steps(c, owner, through) - growth_steps(c, owner, before), shown=today.weekday() in (6, 0))
