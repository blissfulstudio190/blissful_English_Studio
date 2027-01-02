"""Report the original maintenance goal's production Python metrics and enforce its MI floor."""
import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path
from statistics import mean

import radon
from radon.complexity import cc_visit_ast
from radon.metrics import mi_visit

ROOT = Path(__file__).resolve().parents[1]


def functions(node, prefix=''):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + child.name
            if not isinstance(child, ast.ClassDef):
                yield name, (cc_visit_ast(child)[0].complexity, child.lineno, ast.dump(child))
            yield from functions(child, name + '.')
        else:
            yield from functions(child, prefix)


def previous_sources(ref):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True)
    rev = git('rev-parse','--verify','--end-of-options',ref+'^{commit}').strip()
    names = git('ls-tree','--name-only',rev).splitlines()
    return {name:git('show',rev+':'+name) for name in names
            if name.endswith('.py') and not name.startswith('test_')}


def measure_modules(prior):
    current = {}
    hotspots = []
    changes = []
    for path in sorted(ROOT.glob('*.py')):
        if path.name.startswith('test_'):
            continue
        source = path.read_text(encoding='utf-8')
        current[path.name] = mi_visit(source, True)
        blocks = dict(functions(ast.parse(source)))
        hotspots.extend((cc, path.name, line, name) for name,(cc,line,_) in blocks.items())
        if prior is not None and source != prior.get(path.name):
            old = dict(functions(ast.parse(prior.get(path.name,''))))
            for name, (cc, _, signature) in blocks.items():
                previous = old.get(name)
                if previous is None or previous[2] != signature:
                    changes.append((f'{path.name} / {name}', previous[0] if previous else None, cc))
    return current, hotspots, changes


def report_module_scores(baseline, current):
    floor, score = mean(baseline.values()), mean(current.values())
    print('| Production module | Reference MI | Current MI | Change |')
    print('| --- | ---: | ---: | ---: |')
    for name in sorted(baseline.keys() | current.keys()):
        before, after = baseline.get(name), current.get(name)
        delta = f'{after - before:+.2f}' if before is not None and after is not None else 'added' if after is not None else 'removed'
        old = '—' if before is None else f'{before:.2f}'
        new = '—' if after is None else f'{after:.2f}'
        print(f'| `{name}` | {old} | {new} | {delta} |')
    print(f'| **Mean** | **{floor:.6f}** | **{score:.6f}** | **{score - floor:+.6f}** |')


def report_frontend_inventory():
    """Report source sizes, not compressed network transfer or runtime CSS usage."""
    js = [(path.name, path.stat().st_size) for path in (*(ROOT / 'frontend/js').glob('*.js'), *(ROOT / 'frontend/modules').rglob('*.mjs'))]
    css = [(path.name, len(data), data.count(b'!important'))
           for path in sorted((ROOT / 'frontend/styles').glob('*.html'))
           for data in [path.read_bytes()]]
    print('\nFrontend source inventory (literal counts; not network measurements)\n')
    print(f'- JS: {len(js)} files, {sum(size for _, size in js):,} bytes')
    print(f'- CSS: {len(css)} fragments, {sum(size for _, size, _ in css):,} bytes, '
          f'{sum(count for _, _, count in css):,} literal `!important` matches')
    print('\n| Largest JS source | Bytes |\n| --- | ---: |')
    for name, size in sorted(js, key=lambda row: (-row[1], row[0]))[:10]:
        print(f'| `{name}` | {size:,} |')
    print('\n| CSS fragment | Bytes | Literal !important |\n| --- | ---: | ---: |')
    for name, size, count in css:
        print(f'| `{name}` | {size:,} | {count:,} |')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-ref', help='also report module MI and new or edited function CC against this Git revision')
    args = parser.parse_args()
    prior = previous_sources(args.compare_ref) if args.compare_ref else None
    reference = json.loads((ROOT / 'docs/quality/mi-baseline.json').read_text())
    if sys.version_info[:2] != (3, 12) or radon.__version__ != reference['radon']:
        raise SystemExit('Use Python 3.12 and radon==6.0.1 to reproduce the maintenance baseline.')
    baseline = reference['modules']
    # Keep the recorded starting mean fixed even if a later edit changes the manifest.
    floor = 46.20173653377776
    if mean(baseline.values()) != floor:
        raise SystemExit('The baseline manifest no longer matches the original mean at 085d2f1.')
    current, hotspots, changes = measure_modules(prior)
    print(f"Reference `{reference['revision']}`\n")
    report_module_scores(baseline, current)
    print('\nHighest cyclomatic complexities, including methods and nested functions\n')
    for cc, module, line, name in sorted(hotspots, reverse=True)[:10]:
        print(f'- `{module}:{line}` {name} ({cc})')
    if args.compare_ref:
        print(f'\nModule MI since `{args.compare_ref}`\n')
        report_module_scores({name: mi_visit(text, True) for name, text in prior.items()}, current)
        print(f'\nFunction changes since `{args.compare_ref}`\n')
        print('| Function | Before CC | Current CC | Target |')
        print('| --- | ---: | ---: | ---: |')
        for name, old, cc in changes:
            print(f"| `{name}` | {old if old is not None else 'new'} | {cc} | {20 if old is not None else 15} |")
    report_frontend_inventory()
    # Preserve the original floor and the higher unrounded PR 313 follow-up baseline.
    follow_up = 46.55359515794252  # e3cbda3937d9fabf15dca2c4dbf614a8db169cd5
    if mean(current.values()) < floor:
        raise SystemExit('The repository mean MI fell below the original unrounded mean.')
    if mean(current.values()) < follow_up:
        raise SystemExit('The repository mean MI fell below the e3cbda3 unrounded mean.')
    # PR 326 merge is the latest observed pre-refactor main, not an estimated score.
    starting_main = 47.866346651076036  # 48dd032c71620647cfbda237721aef58a9c95b5f
    if mean(current.values()) < starting_main:
        raise SystemExit('The repository mean MI fell below the 48dd032 unrounded mean.')
    phase_one = 47.87253848296732  # PR 328 first refactor checkpoint
    if mean(current.values()) < phase_one:
        raise SystemExit('The repository mean MI fell below the phase-one refactor.')
    if mean(current.values()) <= 48.283579:
        raise SystemExit('The production module mean MI must exceed the PR 328 checkpoint (48.283579).')
    production_baseline = 48.431176828314065  # 12b7e1a, verified on 2026-12-18
    if mean(current.values()) < production_baseline:
        raise SystemExit('The production module mean MI fell below the December 18 production baseline.')
    if current['app.py'] < 1.0:
        raise SystemExit('app.py MI must be at least 1.00.')
    # Keep the existing MI 20 floor for all other production modules.
    low_modules = sorted(name for name, score in current.items() if name != 'app.py' and score < 20)
    if low_modules:
        raise SystemExit('Production modules below MI 20: ' + ', '.join(low_modules))


if __name__ == '__main__':
    main()
