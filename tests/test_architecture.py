"""Architecture fitness rules. Offline: source files only, no application, credentials or browser.

Each rule guards a boundary that was broken before. Known exceptions are listed by name, and a
listed exception that no longer exists fails too, so the lists can only become shorter.
"""
import ast
import re
import shutil
import subprocess
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = {path.stem: path for path in ROOT.glob('*.py') if not path.name.startswith('test_')}

# Imports inside functions that still close a circle. They load, but the features cannot change separately.
DEFERRED_CYCLES = {
    ('studio_card_invoices', 'studio_notice_feed', 'studio_notification_dispatch', 'studio_order_requests'),
    ('studio_content_writing', 'studio_diary', 'studio_mistake_review', 'studio_vocab_practice'),
    ('studio_journal_stories', 'studio_stories'),
    ('studio_question_bank', 'studio_speaking_results'),
}
# Shared foundations serve every feature, so they may use only one another.
FOUNDATIONS = {'studio_settings', 'studio_http', 'studio_security', 'studio_web', 'studio_request_context',
               'studio_items', 'studio_support', 'studio_sessions', 'studio_schedule', 'studio_pass_catalog',
               'studio_upload_limits', 'studio_markup'}
FOUNDATION_EXCEPTIONS = {'studio_request_context': {'studio_mock_guests', 'studio_notification_state'}}
# The provider's own prefixes, so a match is a credential and not a variable name.
CREDENTIALS = re.compile(
    r'sk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}|AIza[0-9A-Za-z_-]{35}|gh[opsu]_[0-9A-Za-z]{36}|github_pat_\w{50,}'
    r'|xox[abp]-[0-9A-Za-z-]{20,}|AKIA[0-9A-Z]{16}|rnd_[0-9A-Za-z]{24,}|GOCSPX-[\w-]{20,}|xkeysib-[0-9a-f]{40,}'
    r'|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s+[A-Za-z0-9+/=]{40,}')


def imports(source, known):
    """Studio modules imported on load, and those imported later inside a function."""
    on_load, deferred = set(), set()

    def visit(node, inside):
        for child in ast.iter_child_nodes(node):
            names = []
            if isinstance(child, ast.Import):
                names = [alias.name for alias in child.names]
            elif isinstance(child, ast.ImportFrom) and child.module:
                names = [child.module]
            (deferred if inside else on_load).update(set(names) & known)
            visit(child, inside or isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)))
    visit(ast.parse(source), False)
    return on_load, deferred


def cycles(graph):
    """Groups of modules that reach one another."""
    def reach(start):
        seen, queue = set(), [start]
        while queue:
            for name in graph.get(queue.pop(), ()):
                if name not in seen:
                    seen.add(name)
                    queue.append(name)
        return seen
    reached = {name: reach(name) for name in graph}
    return {tuple(sorted({name} | {other for other in reached[name] if name in reached.get(other, ())}))
            for name in graph if name in reached[name]}


def tests_in_workflows():
    """Test files that some workflow or the script it calls names, including `for suite in ...` loops."""
    named = set()
    sources = [*(ROOT / '.github/workflows').glob('*.yml'), *(ROOT / 'scripts').glob('verify-*.sh')]
    for path in sources:
        for line in path.read_text(encoding='utf-8').splitlines():
            # A path filter decides when a workflow starts. It does not run anything.
            if re.match(r"\s*- '[^']*'\s*$", line) or re.match(r'\s*(?:paths: )?\[', line) or 'paths:' in line:
                continue
            named.update(re.findall(r'\b(test_\w+)(?:\.py)?\b', line))
            loop = re.search(r'for suite in ([\w ]+);', line)
            if loop:
                named.update('test_' + name for name in loop[1].split())
    return named


class ServerModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        known = set(MODULES)
        found = {name: imports(path.read_text(encoding='utf-8'), known - {name}) for name, path in MODULES.items()}
        cls.on_load = {name: pair[0] for name, pair in found.items()}
        cls.all = {name: pair[0] | pair[1] for name, pair in found.items()}

    def test_modules_do_not_import_one_another_in_a_circle(self):
        self.assertEqual(cycles(self.on_load), set())
        self.assertEqual(cycles(self.all), DEFERRED_CYCLES)

    def test_only_the_server_starts_from_the_composition_root(self):
        self.assertEqual([name for name, used in self.all.items() if 'app' in used], [])

    def test_shared_foundations_never_depend_on_a_feature(self):
        self.assertLessEqual(FOUNDATIONS, set(MODULES))
        outside = {name: self.all[name] - FOUNDATIONS for name in FOUNDATIONS}
        self.assertEqual({name: used for name, used in outside.items() if used}, FOUNDATION_EXCEPTIONS)

    def test_the_cycle_check_finds_cycles(self):
        graph = defaultdict(set, a={'b'}, b={'c'}, c={'a', 'd'}, d=set(), e={'d'})
        self.assertEqual(cycles(graph), {('a', 'b', 'c')})
        self.assertEqual(imports('import b\ndef f():\n from c import x', {'b', 'c'}), ({'b'}, {'c'}))


class BrowserScripts(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node reads the scripts')
    def check(self, source):
        # In a module a name can be declared once. The page's scripts share one global scope in which
        # a second function with the same name silently replaces the first one.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, 'scripts.mjs')
            path.write_text(source, encoding='utf-8')
            return subprocess.run(['node', '--check', str(path)], capture_output=True, text=True)

    def test_no_script_silently_replaces_a_name_of_another(self):
        from studio_assets import public_scripts
        scripts = public_scripts()
        joined = '\n;\n'.join(scripts[name][1].decode('utf-8') for name in sorted(scripts))
        self.assertGreater(len(joined), 1_000_000)
        done = self.check(joined)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])

    def test_the_check_finds_a_replaced_function(self):
        self.assertIn('has already been declared', self.check('function load(){}\n;\nfunction load(){}').stderr)


class Repository(unittest.TestCase):
    def test_every_test_file_runs_in_a_workflow(self):
        files = {path.stem for path in [*ROOT.glob('test_*.py'), *(ROOT / 'tests').glob('test_*.py')]}
        self.assertEqual(sorted(files - tests_in_workflows()), [])

    def test_no_credential_or_database_is_committed(self):
        """Read the files git keeps. The repository may be public, and its history stays readable."""
        listed = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout
        names = [name for name in listed.decode('utf-8').split('\0') if name]
        self.assertGreater(len(names), 500)
        private = re.compile(r'(?:^|/)\.env(?!\.example$)|\.(?:sqlite3?|db|pem|p12|keystore|jks)(?:-wal|-shm)?$')
        self.assertEqual([name for name in names if private.search(name)], [])
        found = []
        for name in names:
            path = ROOT / name
            if path.is_file() and path.stat().st_size < 2_000_000:
                match = CREDENTIALS.search(path.read_bytes().decode('utf-8', 'ignore'))
                if match:
                    found.append(name)  # Never print the value itself.
        self.assertEqual(found, [])

    def test_the_credential_check_knows_the_providers_forms(self):
        for sample in ('sk-' + 'ant-' + 'a1' * 20, 'AI' + 'za' + 'B' * 35, 'gh' + 'p_' + 'c' * 36, 'AK' + 'IA' + 'D' * 16):
            self.assertTrue(CREDENTIALS.search(sample))
        self.assertIsNone(CREDENTIALS.search('sk-button-with-a-short-name OPENAI_API_KEY'))


if __name__ == '__main__':
    unittest.main()
