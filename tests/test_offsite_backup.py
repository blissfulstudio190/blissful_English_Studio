"""The encrypted outside copy of a backup. The storage service is a stand-in."""
from datetime import date, datetime, timezone
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import studio_offsite_backup as offsite

ENV = {'OFFSITE_BACKUP_URL': 'https://storage.invalid/bucket', 'OFFSITE_BACKUP_KEY_ID': 'id',
       'OFFSITE_BACKUP_SECRET': 'secret', 'OFFSITE_BACKUP_PASSPHRASE': 'synthetic passphrase for tests'}
PASSPHRASE = ENV['OFFSITE_BACKUP_PASSPHRASE']


class Storage:
    """Keeps uploads in memory, like a bucket."""
    def __init__(self, refuse=False, short=False):
        self.files, self.calls, self.refuse, self.short = {}, [], refuse, short

    def __call__(self, host, timeout):
        self.host = host
        return self

    def request(self, method, path, body=None, headers=None):
        self.calls.append((method, path, headers))
        if self.refuse:
            self.answer = (403, None)
        elif method == 'PUT':
            self.files[path] = b''.join(body)
            self.answer = (200, None)
        else:
            self.answer = (200, len(self.files[path]) - self.short) if path in self.files else (404, None)

    def getresponse(self): return self
    def read(self, _): return b''
    def close(self): pass
    def getheader(self, _): return str(self.answer[1])
    status = property(lambda self: self.answer[0])


class OffsiteBackupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'day.sqlite3'
        env = patch.dict(os.environ, ENV)
        env.start()
        self.addCleanup(env.stop)

    def sealed(self, data):
        return b''.join(offsite.encrypt(io.BytesIO(data), PASSPHRASE))

    def test_every_size_comes_back_unchanged(self):
        for size in (0, 1, offsite.CHUNK - 1, offsite.CHUNK, offsite.CHUNK + 1, 2 * offsite.CHUNK):
            data = os.urandom(size)
            sealed = self.sealed(data)
            self.assertEqual(len(sealed), offsite.encrypted_size(size))
            self.assertEqual(b''.join(offsite.decrypt(io.BytesIO(sealed), PASSPHRASE)), data)

    def test_wrong_passphrase_change_or_shortened_copy_is_refused(self):
        from cryptography.exceptions import InvalidTag
        data = b'student records ' * 100000
        sealed = self.sealed(data)
        self.assertNotIn(b'student records', sealed)
        piece = len(offsite.MAGIC) + 16 + offsite.CHUNK + offsite.TAG
        for copy, phrase in ((sealed, 'another synthetic passphrase'), (sealed[:-1] + bytes([sealed[-1] ^ 1]), PASSPHRASE),
                             (sealed[:piece], PASSPHRASE)):
            with self.assertRaises(InvalidTag):
                list(offsite.decrypt(io.BytesIO(copy), phrase))

    def test_failed_restore_leaves_no_file_and_never_overwrites(self):
        copy, target = self.path.with_suffix('.enc'), self.path.with_suffix('.out')
        copy.write_bytes(self.sealed(b'data'))
        offsite.restore(copy, target)
        self.assertEqual(target.read_bytes(), b'data')
        with self.assertRaises(FileExistsError):
            offsite.restore(copy, target)
        target.unlink()
        copy.write_bytes(b'damaged')
        with self.assertRaises(ValueError):
            offsite.restore(copy, target)
        self.assertFalse(target.exists())

    def test_daily_and_monthly_copies_are_sent_and_checked(self):
        self.path.write_bytes(b'x' * 100)
        storage = Storage()
        offsite.upload(self.path, date(2026, 12, 25), connect=storage)
        self.assertEqual(set(storage.files), {'/bucket/daily-5.sqlite3.enc', '/bucket/month-2026-12.sqlite3.enc'})
        month = storage.files['/bucket/month-2026-12.sqlite3.enc']
        offsite.upload(self.path, date(2026, 12, 26), connect=storage)
        self.assertIs(storage.files['/bucket/month-2026-12.sqlite3.enc'], month)
        self.assertIn('/bucket/daily-6.sqlite3.enc', storage.files)
        sent = str(storage.calls)
        self.assertNotIn(PASSPHRASE, sent)
        self.assertNotIn("'secret'", sent)

    def test_compressed_upload_restores_and_retains_v1_compatibility(self):
        data = b'SQLite synthetic page ' * 300000
        self.path.write_bytes(data)
        storage = Storage()
        offsite.upload(self.path, date(2026, 12, 25), connect=storage)
        sealed = storage.files['/bucket/daily-5.sqlite3.enc']
        self.assertTrue(sealed.startswith(offsite.COMPRESSED_MAGIC))
        self.assertLess(len(sealed), len(data) // 10)
        self.assertEqual(b''.join(offsite.decrypt(io.BytesIO(sealed), PASSPHRASE)), data)
        self.assertEqual(b''.join(offsite.decrypt(io.BytesIO(self.sealed(data)), PASSPHRASE)), data)
        self.assertEqual(self.path.read_bytes(), data)
        copy, target = self.path.with_suffix('.enc'), self.path.with_suffix('.out')
        copy.write_bytes(sealed[:-1])
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            offsite.restore(copy, target)
        self.assertFalse(target.exists())

    def test_refused_or_incomplete_upload_is_an_error(self):
        self.path.write_bytes(b'x')
        for storage in (Storage(refuse=True), Storage(short=True)):
            with self.assertRaises(OSError):
                offsite.upload(self.path, date(2026, 12, 25), connect=storage)
        for url in ('http://storage.invalid/bucket', 'https://storage.invalid'):
            with patch.dict(os.environ, {'OFFSITE_BACKUP_URL': url}), self.assertRaises(ValueError):
                offsite.upload(self.path, date(2026, 12, 25), connect=Storage())

    def test_signature_is_stable_and_covers_method_path_and_date(self):
        def sign(method='PUT', path='/bucket/a', day=25):
            return offsite.signed_headers(method, urlsplit('https://storage.invalid' + path), 'auto', 'id', 'secret',
                                          datetime(2026, 12, day, tzinfo=timezone.utc))['Authorization']
        self.assertEqual(sign(), sign())
        self.assertEqual(len({sign(), sign('HEAD'), sign(path='/bucket/b'), sign(day=26)}), 4)
        self.assertIn('Credential=id/20261225/auto/s3/aws4_request, SignedHeaders=host;x-amz-content-sha256;x-amz-date', sign())


if __name__ == '__main__':
    unittest.main()
