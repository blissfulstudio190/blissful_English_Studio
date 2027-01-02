"""The server side of frontend/modules: versions, allowed imports and retries."""
import re
import tempfile
import unittest
from pathlib import Path

import studio_modules as modules


class ModuleGraph(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, **files):
        for name, text in files.items():
            path = self.root / (name.replace('__', '/') + '.mjs')
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return modules.build_modules(self.root)

    def test_a_version_covers_everything_that_is_imported(self):
        files = dict(a__index="import {b} from './b.mjs';\nexport const a=b;\n",
                     a__b="import {c} from '../shared/c.mjs';\nexport const b=c;\n",
                     shared__c='export const c=1;\n', other__x='export const x=1;\n')
        before = self.write(**files)
        entry = before['a/index']
        self.assertEqual(entry.needs, (before['shared/c'].url, before['a/b'].url))
        self.assertIn(before['a/b'].url.encode(), entry.asset[1])
        after = self.write(shared__c='export const c=2;\n')
        for name in ('a/index', 'a/b', 'shared/c'):
            self.assertNotEqual(before[name].url, after[name].url)
        self.assertEqual(before['other/x'].url, after['other/x'].url)

    def test_unsafe_graphs_are_refused(self):
        cases = [
            (dict(a="import {b} from './b.mjs';\nexport const a=1;\n", b="import {a} from './a.mjs';\nexport const b=1;\n"), 'Cyclic'),
            (dict(a="import {b} from './missing.mjs';\n"), 'Unknown'),
            (dict(a="import {b} from '../../etc/passwd.mjs';\n"), 'Unknown'),
            (dict(a="import thing from 'https://example.invalid/x.js';\n"), 'Unsupported'),
            (dict(a='import {b} from "./b.mjs";\n', b='export const b=1;\n'), 'Unsupported'),
            (dict(a="export const later=()=>import('./b.mjs');\n", b='export const b=1;\n'), 'Unsupported'),
        ]
        for files, reason in cases:
            with self.subTest(files=files), self.assertRaisesRegex(ValueError, reason):
                for old in self.root.glob('*.mjs'):
                    old.unlink()
                self.write(**files)

    def test_shipped_features_resolve_and_retry_under_new_addresses(self):
        built = modules.modules()
        for entry, name in modules.ENTRIES.items():
            module = built[name]
            self.assertEqual(modules.module_url(entry), module.url)
            for url in (module.url, *module.needs):
                digest, path = re.fullmatch(r'/studio-modules/([a-f0-9]{16})/(.+)\.mjs', url).groups()
                self.assertEqual(modules.module_asset(path, digest), built[path].asset)
                self.assertIsNone(modules.module_asset(path, '0' * 16))
        digest = built['speaking/index'].asset[0][:modules.VERSION]
        again = modules.module_asset('speaking/index', digest, '2')[1].decode()
        links = re.findall(r"'(/studio-modules/[^']+)'", again)
        self.assertEqual(len(links), 2)
        self.assertTrue(all(link.endswith('.mjs?retry=2') for link in links))


if __name__ == '__main__':
    unittest.main()
