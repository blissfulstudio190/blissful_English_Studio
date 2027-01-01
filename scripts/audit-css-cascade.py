#!/usr/bin/env python3
"""Find provably repeated CSS declarations in the ordered Studio stylesheet.

Only compare identical selectors and identical or enclosing conditional-rule ancestry. Keep
the *last* identical declaration; different values, custom properties, nested
selector rules, named layers, scopes, keyframes and comment-bearing declarations
are intentionally not inferred to be equivalent. No browser or new dependency
is needed. This is a conservative source audit, not unused-CSS detection.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STYLE = re.compile(r'<style\b([^>]*)>(.*?)</style>', re.S | re.I)
INCLUDE = re.compile(r'STUDIO_INCLUDE:frontend/styles/([^ ]+)')
# Strings, escapes and comments are atomic: punctuation inside them is not CSS
# structure. Parentheses and brackets also protect e.g. URLs and attributes.
TOKEN = re.compile(r'/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\\.|[{};()\[\]]', re.S)
CONDITIONAL = re.compile(r'^@(?:media|supports|container)\b', re.I)
PROPERTY = re.compile(r'^(-?[a-zA-Z][a-zA-Z0-9-]*)\s*:(.*)$', re.S)


@dataclass(frozen=True)
class Declaration:
    start: int
    end: int
    property: str
    value: str


@dataclass(frozen=True)
class Rule:
    file: str
    start: int
    end: int
    ancestry: tuple[str, ...]
    selector: str
    declarations: tuple[Declaration, ...]
    entire: bool


def structural_tokens(source, start, end):
    """Yield delimiters outside strings, comments, parens and brackets."""
    paren = square = 0
    for match in TOKEN.finditer(source, start, end):
        token = match[0]
        if token == '(':
            paren += 1
        elif token == ')':
            paren -= 1
        elif token == '[':
            square += 1
        elif token == ']':
            square -= 1
        elif token in ('{', '}', ';') and not paren and not square:
            yield match.start(), token
        if paren < 0 or square < 0:
            raise ValueError('Unbalanced CSS parentheses/brackets')
    if paren or square:
        raise ValueError('Unbalanced CSS parentheses/brackets')


def nontrivia(source, start, end):
    while start < end:
        if source[start].isspace():
            start += 1
        elif source.startswith('/*', start):
            close = source.find('*/', start + 2, end)
            if close < 0:
                raise ValueError('Unterminated CSS comment')
            start = close + 2
        else:
            break
    return start


def declarations(source, start, end):
    delimiters = list(structural_tokens(source, start, end))
    # Native CSS nesting has its own order and specificity. Do not touch it.
    if any(token in ('{', '}') for _, token in delimiters):
        return (), False
    parsed, entire = [], True
    for boundary in [*(pos for pos, _ in delimiters), end]:
        first = start
        while first < boundary and source[first].isspace():
            first += 1
        raw = source[first:boundary]
        if raw.strip():
            m = PROPERTY.fullmatch(raw)
            if not m or '/*' in raw or not m[2].strip():
                entire = False
            else:
                parsed.append(Declaration(first, boundary + (boundary < end), m[1], m[2].strip()))
        start = boundary + 1
    return tuple(parsed), entire


def rules(source, file, start, end, ancestry=()):
    """Walk only ordinary rules and identical unlayered conditional groups."""
    tokens = list(structural_tokens(source, start, end))
    cursor, index = start, 0
    while index < len(tokens):
        pos, token = tokens[index]
        if token == ';':
            cursor = pos + 1
            index += 1
            continue
        if token != '{':
            raise ValueError(f'Unexpected CSS close in {file}')
        first = nontrivia(source, cursor, pos)
        prelude = source[first:pos].strip()
        depth, closing = 1, index + 1
        while closing < len(tokens) and depth:
            depth += (tokens[closing][1] == '{') - (tokens[closing][1] == '}')
            closing += 1
        if depth:
            raise ValueError(f'Unclosed CSS rule in {file}')
        close = tokens[closing-1][0]
        if CONDITIONAL.match(prelude):
            yield from rules(source, file, pos+1, close, ancestry+(prelude,))
        elif prelude and not prelude.startswith('@') and '/*' not in prelude:
            ds, entire = declarations(source, pos+1, close)
            if ds:
                yield Rule(file, first, close+1, ancestry, prelude, ds, entire)
        cursor, index = close+1, closing


def stylesheet_rules(file, source):
    for match in STYLE.finditer(source):
        if re.fullmatch(r'\s*(?:id="[\w-]+"\s*)?', match[1]):
            yield from rules(source, file, match.start(2), match.end(2))


def inventory(root=ROOT):
    shell = (root/'static/index.html').read_text(encoding='utf-8').split('</head>', 1)[0]
    names = ['frontend/styles/'+name for name in INCLUDE.findall(shell)]
    sources = {name: (root/name).read_text(encoding='utf-8') for name in names}
    all_rules = [rule for name, source in sources.items() for rule in stylesheet_rules(name, source)]
    return sources, all_rules


# These are independent stylesheets or runtime template literals. Never infer
# cross-bundle redundancy: different pages and injection times may load them.
INDEPENDENT = (
    'static/instructor.css', 'static/mock-exam.css',
    'static/speaking-review.css', 'static/speaking-kit/style.css',
    'frontend/js/journal-styles.js', 'frontend/js/diary-topics.js',
    'frontend/js/journal-shared-feed.js',
)
LITERAL = re.compile(r"(?:node\(['\"]style['\"]\s*,\s*|\.textContent\s*=\s*|const studioJournalStyles\s*=\s*)`([^`]*?)`", re.S)


def independent_rules(name, source):
    if name.endswith('.css'):
        return list(rules(source, name, 0, len(source)))
    matches = list(LITERAL.finditer(source))
    plain = [m for m in matches if '${' not in m[1] and chr(92) not in m[1] and '{' in m[1]]
    if len(plain) != 1:
        raise ValueError(f'Expected one plain CSS literal in {name}')
    m = plain[0]
    return list(rules(source, name, m.start(1), m.end(1)))


def independent_inventory(root=ROOT):
    return {name: (root/name).read_text(encoding='utf-8') for name in INDEPENDENT}


def selector_members(selector):
    """Split comma lists without confusing :is(), attribute values or quotes."""
    paren = square = start = 0
    parts = []
    for match in re.finditer(TOKEN.pattern + r'|,', selector, re.S):
        t = match[0]
        if t == '(':
            paren += 1
        elif t == ')':
            paren -= 1
        elif t == '[':
            square += 1
        elif t == ']':
            square -= 1
        elif t == ',' and not paren and not square:
            parts.append(selector[start:match.start()].strip())
            start = match.end()
    parts.append(selector[start:].strip())
    return frozenset(parts)


def redundant(rules_, protected=()):
    """Return repeated earlier declarations and their final equivalent.

    Every earlier selector-list member must be covered by later declarations.
    A later list cannot introduce another selector (which could invalidate
    the entire list on a browser which understood the original selectors).
    Protected files cannot be either side of a removal.
    """
    protected = frozenset(protected)
    seen, found = defaultdict(list), []
    for rule in reversed(rules_):
        members = selector_members(rule.selector)
        for d in reversed(rule.declarations):
            witnesses = []
            for member in members:
                # A later enclosing rule applies whenever the earlier one
                # does. A narrower or differently conditioned rule does not.
                later = next((pair for n in range(len(rule.ancestry), -1, -1)
                              for pair in seen[(rule.ancestry[:n], member, d.property, d.value)]
                              if pair[2] <= members and pair[0].file not in protected), None)
                if later is None:
                    break
                witnesses.append(later)
            if len(witnesses) == len(members) and rule.file not in protected:
                found.append((rule, d, *witnesses[0][:2]))
            for member in members:
                seen[(rule.ancestry, member, d.property, d.value)].append((rule, d, members))
    return found


def cleaned(sources, duplicates):
    by_rule = defaultdict(set)
    for earlier, declaration, _, _ in duplicates:
        by_rule[earlier].add(declaration)
    edits = defaultdict(list)
    for rule, ds in by_rule.items():
        if rule.entire and len(ds) == len(rule.declarations):
            start, end = rule.start, rule.end
            # Remove an otherwise empty line, retaining neighboring comments.
            source = sources[rule.file]
            line = source.rfind('\n', 0, start)+1
            next_line = source.find('\n', end)
            if next_line >= 0 and not source[line:start].strip() and not source[end:next_line].strip():
                start, end = line, next_line+1
            edits[rule.file].append((start, end))
        else:
            edits[rule.file].extend((d.start, d.end) for d in ds)
    output = {}
    for name, spans in edits.items():
        source = sources[name]
        last = len(source)
        for start, end in sorted(spans, reverse=True):
            if end > last:
                raise ValueError(f'Overlapping CSS edits in {name}')
            source = source[:start]+source[end:]
            last = start
        output[name] = source
    return output


# List merging is safe only for basic, widely supported selectors. A modern
# unsupported pseudo selector could invalidate the joined list in older
# browsers, even though its neighbor previously worked.
IDENT = r'-?[a-zA-Z_][a-zA-Z0-9_-]*'
COMPOUND = rf'(?:{IDENT}|\*)?(?:[.#]{IDENT})*'
# Require a nonempty compound at every combinator and list separator.
NONEMPTY_COMPOUND = rf'(?=[a-zA-Z_.*#-]){COMPOUND}'
COMPLEX = rf'{NONEMPTY_COMPOUND}(?:\s*(?:[>+~]|\s)\s*{NONEMPTY_COMPOUND})*'
BASIC_SELECTOR = re.compile(rf'{COMPLEX}(?:\s*,\s*{COMPLEX})*')


def adjacent(sources, rules_, protected=()):
    """Coalesce adjacent identical selectors or basic equal rule bodies.

    Same-selector merging retains every declaration in its original order,
    including fallback declarations. Different selectors are joined only when
    their entire declaration sequences match and neither has a pseudo,
    attribute, escape or other potentially incompatible selector.
    """
    protected = frozenset(protected)
    edits = defaultdict(list)
    previous = None
    for rule in rules_:
        if previous is None:
            previous = rule
            continue
        a, b = previous, rule
        source = sources[a.file]
        if (a.file != b.file or a.file in protected or a.ancestry != b.ancestry
                or source[a.end:b.start].strip() or not a.entire or not b.entire):
            previous = b
            continue
        first, second = source[a.start:a.end], source[b.start:b.end]
        # Simple rules have no braces inside their selector except strings.
        # The declaration offsets locate the real opening brace regardless
        # of a quoted attribute containing a literal brace.
        split_a = first.rfind('{', 0, a.declarations[0].start-a.start)
        split_b = second.rfind('{', 0, b.declarations[0].start-b.start)
        if split_a < 0 or split_b < 0:
            previous = b
            continue
        if a.selector == b.selector:
            body_a = first[split_a+1:-1].rstrip()
            joined = first[:split_a+1]+body_a+('' if body_a.endswith(';') else ';')+second[split_b+1:]
        elif (BASIC_SELECTOR.fullmatch(a.selector) and BASIC_SELECTOR.fullmatch(b.selector)
              and [(d.property,d.value) for d in a.declarations] ==
                  [(d.property,d.value) for d in b.declarations]):
            joined = a.selector+','+b.selector+first[split_a:]
        else:
            previous = b
            continue
        edits[a.file].append((a.start, b.end, joined))
        previous = None  # No overlapping edit; another pass can join a third rule.
    out = {}
    for name, spans in edits.items():
        source = sources[name]
        for start, end, replacement in reversed(spans):
            source = source[:start]+replacement+source[end:]
        out[name] = source
    return out, sum(map(len, edits.values()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--protect', action='append', default=[], help='path to a file owned by an active PR')
    p.add_argument('--apply', action='store_true', help='remove only the proven repeats')
    args = p.parse_args()
    head, all_rules = inventory()
    separate = independent_inventory()
    sources = {**head, **separate}
    groups = [all_rules, *(independent_rules(name, source) for name, source in separate.items())]
    all_duplicates = [item for group in groups for item in redundant(group)]
    changes = [item for group in groups for item in redundant(group, args.protect)]
    files = cleaned(sources, changes)
    updated = {**sources, **files}
    combined = 0
    while True:
        groups_now = [[r for name in head for r in stylesheet_rules(name, updated[name])],
                      *(independent_rules(name, updated[name]) for name in separate)]
        count = 0
        for group in groups_now:
            merges, n = adjacent(updated, group, args.protect)
            count += n
            updated.update(merges)
        if not count:
            break
        combined += count
    files = {name: source for name, source in updated.items() if source != sources[name]}
    print(f'{len(head)} head style files, {len(separate)} independent stylesheets/literals, '
          f'{sum(map(len,groups))} simple rules; {len(all_duplicates)} repeated declarations; '
          f'{len(changes)} eligible with {len(args.protect)} protected files')
    print(f'{combined} adjacent rule pairs consolidated; {len(files)} changed files, '
          f'{sum(len(sources[n].encode())-len(s.encode()) for n,s in files.items())} bytes removable')
    for name in files:
        print(f'{len(sources[name].encode())-len(files[name].encode()):5} bytes {name}')
    for name, count in Counter(r.file for r, *_ in changes).most_common():
        print(f'{count:3} {name}')
    if args.apply:
        for name, source in files.items():
            (ROOT/name).write_text(source, encoding='utf-8')


if __name__ == '__main__':
    main()
