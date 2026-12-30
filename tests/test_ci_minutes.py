"""The time-saving CI helpers must never hide a failing, missing or untested suite."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
runner = import_module('run-tests-parallel')
WORKFLOWS = ROOT / '.github/workflows'


class ParallelRunner(unittest.TestCase):
    def run_files(self, *options, **files):
        with tempfile.TemporaryDirectory() as folder:
            for name, body in files.items():
                Path(folder, name + '.py').write_text('import os,unittest\nclass T(unittest.TestCase):\n' + body)
            code = ("import sys;sys.path.insert(0,%r);from importlib import import_module;from pathlib import Path;"
                    "m=import_module('run-tests-parallel');m.TESTS=Path(%r);sys.exit(m.main())"
                    % (str(ROOT / 'scripts'), folder))
            return subprocess.run([sys.executable, '-c', code, '--workers', '2', '--batch', '2', *options,
                                   *(name + '.py' for name in files)], capture_output=True, text=True)

    def test_every_test_runs_once(self):
        done = self.run_files(test_zz_one=''.join(f' def test_{i}(self): pass\n' for i in range(5)),
                              test_zz_two=' def test_a(self): pass\n')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('6 of 6 tests ran', done.stdout)

    def test_a_test_set_apart_still_runs_and_must_exist(self):
        body = ' def test_a(self): pass\n def test_b(self): self.fail("broken")\n'
        done = self.run_files('--alone', 'test_b', test_zz_one=body)
        self.assertEqual(done.returncode, 1)
        self.assertIn('2 of 2 tests ran', done.stdout)
        self.assertNotEqual(self.run_files('--alone', 'test_gone', test_zz_one=' def test_a(self): pass\n').returncode, 0)

    def test_a_failure_fails_the_run(self):
        done = self.run_files(test_zz_one=' def test_a(self): pass\n def test_b(self): self.fail("broken")\n')
        self.assertEqual(done.returncode, 1)
        self.assertIn('broken', done.stdout)

    def test_a_process_that_stops_early_fails_the_run(self):
        done = self.run_files(test_zz_one=' def test_a(self): os._exit(0)\n')
        self.assertEqual(done.returncode, 1, done.stdout)

    def test_an_unimportable_or_empty_file_fails_the_run(self):
        self.assertNotEqual(self.run_files(test_zz_one=' import missing_module_zz\n').returncode, 0)
        self.assertNotEqual(self.run_files(test_zz_one=' pass\n').returncode, 0)


class AlreadyTested(unittest.TestCase):
    def skip(self, **change):
        reply = dict(parents='base1 head1', tree='t1', head_tree='t1', status='ahead', conclusion='success', jobs='none')
        reply.update(change)
        with tempfile.TemporaryDirectory() as folder:
            gh = Path(folder, 'gh')
            gh.write_text('#!/bin/bash\n[[ -n "$BROKEN" ]] && exit 1\ncase "$*" in\n'
                          f' *commits/merge1*parents*) echo "{reply["parents"]}";;\n'
                          f' *commits/merge1*) echo "{reply["tree"]}";;\n'
                          f' *commits/head1*) echo "{reply["head_tree"]}";;\n'
                          f' *compare/base1...head1*) echo "{reply["status"]}";;\n'
                          f' *workflows/w.yml/runs*pull_request*head1*) echo "77 {reply["conclusion"]}";;\n'
                          f' *actions/runs/77/jobs*) echo "{reply["jobs"]}";;\n'
                          ' *) exit 1;; esac\n')
            gh.chmod(0o755)
            output = Path(folder, 'output')
            env = dict(os.environ, PATH=folder + os.pathsep + os.environ['PATH'], REPO='o/r', SHA='merge1',
                       WORKFLOW_REF='o/r/.github/workflows/w.yml@refs/heads/main', GITHUB_OUTPUT=str(output),
                       BROKEN=reply.get('broken', ''))
            subprocess.run(['bash', str(ROOT / '.github/actions/already-tested/compare.sh')],
                           env=env, check=True, capture_output=True)
            return output.read_text().strip()

    def test_only_an_identical_passed_merge_is_skipped(self):
        self.assertEqual(self.skip(), 'skip=true')
        for change in (dict(parents='base1'), dict(parents='base1 head1 other'), dict(head_tree='t2'),
                       dict(status='diverged'), dict(conclusion='failure'), dict(conclusion='cancelled'),
                       dict(conclusion='null'), dict(jobs='browser-signup'), dict(jobs=''), dict(broken='1')):
            with self.subTest(change):
                self.assertEqual(self.skip(**change), 'skip=false')

    def test_gated_jobs_are_listed_at_once_and_only_drafts_skip_them(self):
        """A job that waits for another is invisible to Render until then, so none may use needs."""
        for name in ('diary-verification.yml', 'launch-readiness.yml'):
            text = (WORKFLOWS / name).read_text()
            triggers, jobs = text.split('\njobs:\n')
            self.assertIn('types: [opened, synchronize, reopened, ready_for_review]', triggers)
            self.assertNotIn('needs:', jobs)
            for job in re.split(r'^  (?=[\w-]+:\n)', jobs, flags=re.M)[1:]:
                with self.subTest(name + ' ' + job.split(':')[0]):
                    self.assertEqual(re.findall(r'^    if: (.*)', job, re.M), ['github.event.pull_request.draft != true'])
                    steps = re.split(r'^      - ', job, flags=re.M)[1:]
                    self.assertTrue(steps[0].startswith('uses: actions/checkout'))
                    self.assertIn("if: github.event_name == 'push'", steps[1])
                    for step in steps[2:]:
                        self.assertIn("steps.same.outputs.skip != 'true'", step.splitlines()[0])


if __name__ == '__main__':
    unittest.main()
