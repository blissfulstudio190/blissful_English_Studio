"""Run every test of the named test files in several processes on one machine.

Runner minutes are billed by the clock, and browser tests mostly wait. Each batch is
its own process, so no batch shares module state or a temporary database with another.
Nothing is retried or left out: a failure, or a count that differs from discovery,
fails the run. Tests named with --alone measure real pointer timing, so they run last
with nothing beside them.

    python scripts/run-tests-parallel.py [--workers N] [--alone TEST] test_browser_diary.py ...
"""
import argparse
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / 'tests'


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item.id()


def discover(names):
    """List test ids in a separate process, because importing the app opens a database."""
    code = ("import sys,unittest;sys.path[:0]=[%r,%r,%r];"
            "from importlib import import_module;m=import_module('run-tests-parallel');"
            "[print('TEST '+i) for n in sys.argv[1:] for i in m.flatten("
            "unittest.defaultTestLoader.discover(%r,pattern=n))]"
            % (str(ROOT / 'scripts'), str(TESTS), str(ROOT), str(TESTS)))
    done = subprocess.run([sys.executable, '-c', code, *names], cwd=ROOT, capture_output=True, text=True)
    ids = [line[5:] for line in done.stdout.splitlines() if line.startswith('TEST ')]
    if done.returncode or any('_FailedTest' in i for i in ids):
        raise SystemExit('Test discovery failed\n' + done.stdout + done.stderr)
    for name in names:
        if not any(i.startswith(Path(name).stem + '.') for i in ids):
            raise SystemExit('No tests found in ' + name)
    return ids


def batches(ids, size):
    """Keep one test class together per batch; a process never mixes two test files."""
    result = []
    for test in ids:
        owner = test.rsplit('.', 1)[0]
        if result and result[-1][0] == owner and len(result[-1][1]) < size:
            result[-1][1].append(test)
        else:
            result.append((owner, [test]))
    return [tests for _, tests in result]


def run(tests):
    start = time.monotonic()
    code = 'import sys;sys.path[:0]=[%r,%r];import unittest;unittest.main(module=None,argv=["tests","-v"]+sys.argv[1:])' % (
        str(TESTS), str(ROOT))
    done = subprocess.run([sys.executable, '-c', code, *tests], cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace')
    ran = re.findall(r'^Ran (\d+) tests? in', done.stdout, re.M)
    return tests, done.returncode, int(ran[-1]) if ran else 0, time.monotonic() - start, done.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--batch', type=int, default=4)
    parser.add_argument('--alone', action='append', default=[], metavar='TEST')
    parser.add_argument('files', nargs='+')
    options = parser.parse_args()
    ids = discover(options.files)
    alone = [i for i in ids if i.rsplit('.', 1)[1] in options.alone]
    if len(alone) != len(set(options.alone)):
        raise SystemExit('An --alone test was not found exactly once: ' + ', '.join(options.alone))
    together = batches([i for i in ids if i not in alone], options.batch)
    total = failed = 0
    start = time.monotonic()

    def record(result):
        nonlocal total, failed
        tests, code, ran, seconds, output = result
        total += ran
        bad = code != 0 or ran != len(tests)
        failed += bad
        print(f"{'FAILED' if bad else 'ok':6} {seconds:5.0f}s {ran}/{len(tests)} {tests[0]}", flush=True)
        print(output, flush=True)

    with ThreadPoolExecutor(options.workers) as pool:
        for result in pool.map(run, together):
            record(result)
    for test in alone:
        record(run([test]))
    print(f'{total} of {len(ids)} tests ran in {time.monotonic() - start:.0f}s; {failed} batches failed')
    return 1 if failed or total != len(ids) else 0


if __name__ == '__main__':
    sys.exit(main())
