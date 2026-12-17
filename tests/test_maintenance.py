"""Offline maintenance tests. No production environment, credentials or providers."""
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from backup import create_backup
from studio_page import compose_studio_page


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dest = self.root / 'backups'
        self.dest.mkdir(mode=0o700)
        self.source = self.dest / 'studio-live.sqlite3'
        with closing(sqlite3.connect(self.source)) as db:
            db.execute('CREATE TABLE sample (value TEXT)')
            db.execute("INSERT INTO sample VALUES ('fictional')")
            db.commit()

    def test_backup_restore_and_safe_rotation(self):
        expired = self.dest / 'studio-expired.sqlite3'
        expired.write_bytes(b'old backup')
        unrelated = self.dest / 'keep.txt'
        unrelated.write_text('keep')
        linked = self.dest / 'studio-link.sqlite3'
        os.link(self.source, linked)
        symlink = self.dest / 'studio-symlink.sqlite3'
        symlink.symlink_to(expired)
        old = time.time() - 40 * 86400
        for path in (expired, self.source, unrelated):
            os.utime(path, (old, old))
        result = create_backup(self.source, self.dest, 30)
        with closing(sqlite3.connect(result)) as db:
            self.assertEqual(db.execute('SELECT value FROM sample').fetchall(), [('fictional',)])
        self.assertFalse(expired.exists())
        self.assertTrue(self.source.exists() and linked.exists() and unrelated.exists())
        self.assertTrue(symlink.is_symlink())
        self.assertEqual(result.stat().st_mode & 0o077, 0)
        self.assertEqual(list(self.dest.glob('.backup-*')), [])

    def test_rejects_missing_source_and_invalid_retention(self):
        with self.assertRaisesRegex(ValueError, 'not found'):
            create_backup(self.root / 'missing.sqlite3', self.dest)
        with self.assertRaisesRegex(ValueError, 'Retention'):
            create_backup(self.source, self.dest, 0)

    def test_rejects_nonprivate_destination(self):
        self.dest.chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'private'):
            create_backup(self.source, self.dest)

    def test_corrupt_source_never_publishes_backup(self):
        self.source.write_bytes(b'not a SQLite database')
        with self.assertRaises(sqlite3.DatabaseError):
            create_backup(self.source, self.dest)
        self.assertEqual(list(self.dest.glob('.backup-*')), [])
        self.assertEqual(list(self.dest.glob('studio-*.sqlite3')), [self.source])


class PageCompositionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'static').mkdir()
        (self.root / 'frontend').mkdir()

    def template(self, body):
        (self.root / 'static' / 'index.html').write_text(body, encoding='utf-8')

    def test_order_and_unicode_preserved(self):
        (self.root / 'frontend' / 'a.html').write_text('안녕하세요', encoding='utf-8')
        (self.root / 'frontend' / 'b.js').write_text('const n = 1;', encoding='utf-8')
        self.template('start<!-- STUDIO_INCLUDE:frontend/a.html -->mid<!-- STUDIO_INCLUDE:frontend/b.js -->end')
        self.assertEqual(compose_studio_page(self.root), 'start안녕하세요midconst n = 1;end')

    def test_missing_fragment_names_its_path(self):
        self.template('<!-- STUDIO_INCLUDE:frontend/missing.js -->')
        with self.assertRaisesRegex(ValueError, 'frontend/missing.js'):
            compose_studio_page(self.root)

    def test_outside_and_invalid_fragment_rejected(self):
        for path in ('frontend/../static/index.html', 'frontend/invalid.py'):
            with self.subTest(path=path):
                self.template('<!-- STUDIO_INCLUDE:' + path + ' -->')
                with self.assertRaisesRegex(ValueError, 'Invalid studio fragment'):
                    compose_studio_page(self.root)

    def test_unresolved_fragment_rejected(self):
        self.template('<!-- STUDIO_INCLUDE:BAD -->')
        with self.assertRaisesRegex(ValueError, 'Unresolved'):
            compose_studio_page(self.root)


if __name__ == '__main__':
    unittest.main()
