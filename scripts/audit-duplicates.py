#!/usr/bin/env python3
"""Inventory exact duplicate tracked files and source-token runs, not semantic equivalence.

Optional developer dependency: Pygments. Run from a Git checkout. Reports do not
modify source or fail CI on intentional markup, tests or compatibility contracts.
"""
import argparse
import collections
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tokenize

from pygments import lex
from pygments.lexers import CssLexer, HtmlLexer, JavascriptLexer, get_lexer_for_filename, RubyLexer, JsonLexer
from pygments.token import Comment

ROOT = Path(__file__).resolve().parents[1]
CODE_SUFFIXES = {
    'py': {'.py'},
    'js': {'.js', '.mjs', '.cjs', '.gs', '.html'},
    'css': {'.css', '.html'},
    'html': {'.html'},
    'other': {'.kt', '.swift', '.sh', '.gradle', '.podspec', '.xml', '.json', '.yml', '.yaml', '.webmanifest'},
}


def tracked_files():
    raw = subprocess.check_output(['git', '-C', str(ROOT), 'ls-files', '-z'])
    return [ROOT / p for p in raw.decode().split('\0') if p and (ROOT / p).is_file()]


def is_test(path):
    return 'tests' in path.relative_to(ROOT).parts or path.name.startswith('test_') or '.test.' in path.name


def tokens(path, kind):
    source = path.read_text(encoding='utf-8')
    if kind == 'py':
        ignored = {tokenize.COMMENT, tokenize.ENCODING, tokenize.ENDMARKER,
                   tokenize.INDENT, tokenize.DEDENT, tokenize.NL, tokenize.NEWLINE}
        yield from ((t.string, t.start[0]) for t in tokenize.generate_tokens(io.StringIO(source).readline)
                    if t.type not in ignored)
        return
    spans = [(0, source)]
    if path.suffix == '.html' and kind in ('js', 'css'):
        tag = 'script' if kind == 'js' else 'style'
        spans = [(m.start(1), m.group(1)) for m in re.finditer(
            rf'<{tag}(?:\s[^>]*)?>(.*?)</{tag}>', source, re.S | re.I)]
    elif kind == 'html':
        # Script/style runs are reported by their respective language scans.
        source = re.sub(r'<(script|style)(?:\s[^>]*)?>.*?</\1>',
                        lambda m: '\n' * m.group().count('\n'), source, flags=re.S | re.I)
        spans = [(0, source)]
    lexer = {'js': JavascriptLexer, 'css': CssLexer, 'html': HtmlLexer}.get(kind)
    lexer = (lexer() if lexer else RubyLexer() if path.suffix == ".podspec"
             else JsonLexer() if path.suffix == ".webmanifest" else get_lexer_for_filename(path.name))
    for offset, span in spans:
        line = source.count('\n', 0, offset) + 1
        for typ, value in lex(span, lexer):
            if value.strip() and typ not in Comment:
                yield value, line
            line += value.count('\n')


def byte_duplicates(files):
    groups = collections.defaultdict(list)
    for path in files:
        groups[hashlib.sha256(path.read_bytes()).hexdigest()].append(str(path.relative_to(ROOT)))
    return [group for group in groups.values() if len(group) > 1]


def token_duplicates(files, kind, minimum, fanout):
    vocabulary, sources, skipped = {}, [], []
    for path in files:
        if path.suffix not in CODE_SUFFIXES[kind]:
            continue
        # Generated dependency metadata is still included in the file-hash scan.
        if kind == 'other' and path.name.endswith('-lock.json'):
            skipped.append(str(path.relative_to(ROOT)) + ' (generated lockfile)')
            continue
        try:
            stream = list(tokens(path, kind))
        except Exception as exc:
            skipped.append(f'{path.relative_to(ROOT)}: {exc}')
            continue
        if len(stream) >= minimum:
            vals, lines = zip(*stream)
            sources.append((str(path.relative_to(ROOT)), [vocabulary.setdefault(v, len(vocabulary)+1) for v in vals], lines))
    seen = collections.defaultdict(list)
    active, matches = {}, set()
    mask, multiplier = (1 << 64) - 1, 1000003
    power = pow(multiplier, minimum-1, 1 << 64)
    capped = 0
    for fi, (_, current, _) in enumerate(sources):
        digest = 0
        for token in current[:minimum]:
            digest = (digest * multiplier + token) & mask
        for pos in range(len(current)-minimum+1):
            previous = seen[digest]
            for fj, j in previous:
                if fi == fj and pos-j < minimum:
                    continue
                key = (fj, fi, pos-j)
                if active.get(key, -1) > pos:
                    continue
                other = sources[fj][1]
                if other[j:j+minimum] != current[pos:pos+minimum]:
                    continue  # Verify rolling-hash matches.
                left, right = 0, minimum
                while j-left > 0 and pos-left > 0 and other[j-left-1] == current[pos-left-1]:
                    left += 1
                while (j+right < len(other) and pos+right < len(current)
                       and other[j+right] == current[pos+right] and (fi != fj or j+right < pos-left)):
                    right += 1
                matches.add((fj, j-left, fi, pos-left, left+right))
                active[key] = pos+right-minimum+1
            if len(previous) < fanout:
                previous.append((fi, pos))
            else:
                capped += 1
            if pos+minimum < len(current):
                digest = ((digest-current[pos]*power)*multiplier+current[pos+minimum]) & mask

    def location(file, start, length):
        path, _, lines = sources[file]
        return dict(file=path, start=lines[start], end=lines[start+length-1])

    pairs = [dict(tokens=n, a=location(fj,j,n), b=location(fi,pos,n))
             for fj,j,fi,pos,n in sorted(matches, key=lambda m: (-m[-1], *m[:-1]))]
    return dict(files=len(sources), tokens=sum(len(s[1]) for s in sources),
                minimum=minimum, capped_seeds=capped, skipped=skipped, pairs=pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=['bytes', *CODE_SUFFIXES], required=True)
    parser.add_argument('--scope', choices=['all', 'source', 'tests'], default='all')
    parser.add_argument('--min-tokens', type=int, default=60)
    parser.add_argument('--fanout', type=int, default=32, help='maximum retained positions per repeated token seed')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.min_tokens < 2 or args.fanout < 2:
        parser.error('token minimum and fanout must be >= 2')
    files = [p for p in tracked_files() if args.scope == 'all' or is_test(p) == (args.scope == 'tests')]
    result = (dict(files=len(files), groups=byte_duplicates(files)) if args.kind == 'bytes'
              else token_duplicates(files, args.kind, args.min_tokens, args.fanout))
    if args.output:
        args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k not in ('pairs', 'groups')}))
    if args.kind == 'bytes':
        print('Duplicate file groups:', len(result['groups']))
        for group in result['groups']: print(' | '.join(group))
    else:
        print('Token-run pairs:', len(result['pairs']))
        for pair in result['pairs'][:50]:
            print(pair['tokens'], *(f"{p['file']}:{p['start']}-{p['end']}" for p in (pair['a'], pair['b'])))


if __name__ == '__main__':
    main()
