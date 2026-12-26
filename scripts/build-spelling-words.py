#!/usr/bin/env python3
"""Rebuild the word list behind the red typo lines from Hunspell dictionaries (SCOWL).

    python3 scripts/build-spelling-words.py en_US.dic en_GB.dic

Source: https://github.com/wooorm/dictionaries (en and en-GB, `index.dic` beside `index.aff`).
American and British spellings are both accepted. The list is front coded: each line is
the number of letters shared with the previous word (base 36) and the rest of the word.
"""
from hashlib import sha256
from pathlib import Path
import re
import sys

OUTPUT = Path(__file__).resolve().parents[1] / 'static/spelling'
# Everyday words of an online English studio that the dictionaries do not have.
EXTRA = '''app apps blog blogs blogger blogging café emoji emojis favbread toofish webtoon webtoons kimchi bibimbap tteokbokki
bulgogi soju hanbok hanok hallyu hangul chuseok seollal online offline selfie selfies hashtag hashtags podcast podcasts
youtube youtuber youtubers instagram tiktok netflix google googled googling kakao naver wifi smartphone smartphones
opic toeic toefl ielts zoom homestay carpool brunch latte lattes americano airbnb covid okay ok yay haha hahaha hmm wow
gonna wanna gotta kinda lemme dunno vlog vlogs vlogger staycation binge workout workouts vs etc'''.split()


def affixes(path):
    rules, lines = {}, path.read_text(encoding='utf-8').splitlines()
    for line in lines:
        part = line.split()
        if len(part) >= 5 and part[0] in ('PFX', 'SFX'):
            kind, flag, strip, add, condition = part[:5]
            rules.setdefault(flag, []).append((kind, '' if strip == '0' else strip,
                                               '' if add == '0' else add.split('/')[0], condition))
        elif len(part) == 4 and part[0] in ('PFX', 'SFX'):
            rules.setdefault(part[1], [])
    return rules


def forms(word, flags, rules):
    def apply(base, wanted):
        for flag in flags:
            for kind, strip, add, condition in rules.get(flag, ()):
                if kind != wanted:
                    continue
                if kind == 'SFX' and base.endswith(strip) and re.search(f'(?:{condition})$', base):
                    yield base[:len(base) - len(strip)] + add
                elif kind == 'PFX' and base.startswith(strip) and re.match(condition, base):
                    yield add + base[len(strip):]
    suffixed = [word, *apply(word, 'SFX')]
    yield from suffixed
    for base in suffixed:
        yield from apply(base, 'PFX')


def words(path):
    rules = affixes(path.with_suffix('.aff'))
    for line in path.read_text(encoding='utf-8').splitlines()[1:]:
        word, _, flags = line.split('\t')[0].strip().partition('/')
        yield from forms(word, flags, rules)


def build(paths):
    found = set(EXTRA)
    for path in paths:
        found.update(words(Path(path)))
    # The checker drops a possessive ending by itself.
    found = sorted(w for w in found if re.fullmatch(r"[^\W\d_]+(?:'[^\W\d_]+)*", w) and not w.endswith("'s"))
    lines, previous = [], ''
    for word in found:
        shared = 0
        while shared < min(35, len(word), len(previous)) and word[shared] == previous[shared]:
            shared += 1
        lines.append('0123456789abcdefghijklmnopqrstuvwxyz'[shared] + word[shared:])
        previous = word
    body = '\n'.join(lines).encode('utf-8')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for old in OUTPUT.glob('en-*.txt'):
        old.unlink()
    name = f'en-{sha256(body).hexdigest()[:12]}.txt'
    (OUTPUT / name).write_bytes(body)
    print(f'{name}: {len(found):,} words, {len(body):,} bytes. Use this name in frontend/js/typo-marks.js.')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    build(sys.argv[1:])
