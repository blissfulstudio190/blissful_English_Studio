"""Offline maintenance tests. No production environment, credentials or providers."""
import base64
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

import restore_db

from backup import create_backup, publish_backup, link_weekly_snapshot, retained_backup_bytes
from studio_page import compose_studio_page, public_page_shell
from studio_notification_state import (
    NOTIFICATION_CHANNEL_KEYS, MAX_PUSH_DEVICES, member_scope_keys,
    merge_member_preferences, valid_push_subscription, persist_push_subscription, discard_expired_subscription,
)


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

    def test_snapshot_includes_committed_wal_entries_only(self):
        with closing(sqlite3.connect(self.source)) as live:
            live.execute('PRAGMA journal_mode=WAL')
            live.execute("INSERT INTO sample VALUES ('committed')")
            live.commit()
            live.execute("INSERT INTO sample VALUES ('uncommitted')")
            result = create_backup(self.source, self.dest)
            with closing(sqlite3.connect(result)) as restored:
                self.assertEqual(restored.execute('PRAGMA journal_mode').fetchone(), ('delete',))
                self.assertEqual(restored.execute('SELECT value FROM sample ORDER BY rowid').fetchall(),
                                 [('fictional',), ('committed',)])

    def test_snapshot_collision_preserves_first_publication(self):
        target = self.dest / 'existing.sqlite3'
        target.write_bytes(b'first publication')
        with self.assertRaises(FileExistsError):
            publish_backup(self.source, target)
        self.assertEqual(target.read_bytes(), b'first publication')
        self.assertEqual(list(self.dest.glob('.backup-*')), [])

    def test_weekly_alias_uses_one_snapshot_and_preserves_other_name(self):
        daily = self.dest / 'blissful-daily-2027-01-02.sqlite3'
        weekly = self.dest / 'blissful-weekly-2026-W53.sqlite3'
        publish_backup(self.source, daily)
        link_weekly_snapshot(daily, weekly)
        self.assertTrue(daily.samefile(weekly))
        self.assertEqual(retained_backup_bytes([daily, weekly]), daily.stat().st_size)
        with self.assertRaises(FileExistsError):
            link_weekly_snapshot(daily, weekly)
        daily.unlink()
        with closing(sqlite3.connect(weekly)) as c:
            self.assertEqual(c.execute('SELECT value FROM sample').fetchall(), [('fictional',)])
        self.assertTrue(self.source.is_file())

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


class RestoreTests(unittest.TestCase):
    def test_offline_restore_keeps_private_safety_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, target = root / 'original.sqlite3', root / 'restored.sqlite3'
            with closing(sqlite3.connect(source)) as db:
                db.executescript("""
                    CREATE TABLE students(id,email,password_hash);
                    CREATE TABLE bookings(id,status,date);
                    CREATE TABLE pass_orders(id,student_id,remaining);
                    CREATE TABLE board_posts(id,content);
                    CREATE TABLE studio_items(id,owner,payload);
                    CREATE TABLE receipts(id,amount);
                    INSERT INTO receipts VALUES('fixture',120);
                """)
            command = [sys.executable, restore_db.__file__, 'restore', str(source), '--database', str(target)]
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertFalse(target.exists())
            command += ['--offline', '--confirm', 'RESTORE']
            subprocess.run(command, check=True, capture_output=True)
            with closing(sqlite3.connect(target)) as db:
                db.execute('UPDATE receipts SET amount=240')
                db.commit()
            subprocess.run(command, check=True, capture_output=True)
            safety, = root.glob('restored.sqlite3.before-restore-*.sqlite3')
            for path, amount in ((target,120), (source,120), (safety,240)):
                with closing(restore_db.read_only(path)) as db:
                    self.assertEqual(db.execute('SELECT amount FROM receipts').fetchone(), (amount,))
            self.assertEqual(safety.stat().st_mode & 0o077, 0)
            self.assertEqual(target.stat().st_mode & 0o077, 0)

    def test_failed_restore_never_publishes_new_database(self):
        with tempfile.TemporaryDirectory() as folder, closing(sqlite3.connect(':memory:')) as source:
            target = Path(folder) / 'restored.sqlite3'
            def interrupted(source, dest):
                self.assertFalse(target.exists())
                dest.execute('CREATE TABLE incomplete(value)')
                raise sqlite3.OperationalError('interrupted')
            with patch.object(restore_db, 'copy_db', interrupted), self.assertRaisesRegex(sqlite3.Error, 'interrupted'):
                restore_db.snapshot(source, target)
            self.assertEqual(list(Path(folder).iterdir()), [])


class NotificationPolicyTests(unittest.TestCase):
    def test_profile_scope_keeps_slot_and_required_web_notice(self):
        account = dict.fromkeys(NOTIFICATION_CHANNEL_KEYS, False)
        account['slot_notice_push'] = True
        account['payment_notice_web'] = True
        prefs = merge_member_preferences(account, {
            'slot_notice_push': False, 'booking_reminder_email': True,
            'review_gift_select_notice_web': False,
        }, member_scope_keys('profile'))
        self.assertTrue(prefs['slot_notice_push'])
        self.assertTrue(prefs['payment_notice_web'])
        self.assertTrue(prefs['review_gift_select_notice_web'])
        self.assertTrue(prefs['booking_reminder'])
        self.assertTrue(prefs['email_notifications'])
        self.assertTrue(prefs['push_notifications'])
        self.assertEqual(len(member_scope_keys('slot')), 3)
        with self.assertRaises(ValueError):
            member_scope_keys('unknown')

    def test_push_validation_and_owner_device_limit(self):
        keys = {k: base64.urlsafe_b64encode(b'x'*n).decode().rstrip('=')
                for k, n in [('p256dh',65), ('auth',16)]}
        endpoint = 'https://fcm.googleapis.com/fcm/send/test'
        self.assertTrue(valid_push_subscription(endpoint, keys))
        self.assertFalse(valid_push_subscription('https://fcm.googleapis.com.evil.invalid/test', keys))
        self.assertFalse(valid_push_subscription(endpoint, dict(keys, auth='bad')))
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE push_subscriptions(endpoint TEXT PRIMARY KEY, student_id TEXT, p256dh TEXT, auth_key TEXT, created REAL)')
            for i in range(MAX_PUSH_DEVICES):
                self.assertTrue(persist_push_subscription(db, 'member', endpoint+str(i), keys, 1))
            self.assertFalse(persist_push_subscription(db, 'member', endpoint+'extra', keys, 2))
            self.assertFalse(db.in_transaction)
            self.assertTrue(persist_push_subscription(db, 'member', endpoint+'0', keys, 3))
            self.assertTrue(persist_push_subscription(db, 'teacher', endpoint+'extra', keys, 3))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=?', ('member',)).fetchone()[0], MAX_PUSH_DEVICES)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM push_subscriptions WHERE student_id=?', ('teacher',)).fetchone()[0], 1)

    def test_shared_device_transfer_requires_existing_subscription_keys(self):
        keys = {key: base64.urlsafe_b64encode(bytes(n)).decode().rstrip('=') for key,n in [('p256dh',65),('auth',16)]}
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE push_subscriptions(endpoint TEXT PRIMARY KEY, student_id TEXT, p256dh TEXT, auth_key TEXT, created REAL)')
            self.assertTrue(persist_push_subscription(db, 'first', 'device', keys, 1))
            with self.assertRaises(ValueError):
                persist_push_subscription(db, 'second', 'device', dict(keys, auth='another-secret'), 2)
            self.assertFalse(db.in_transaction)
            self.assertEqual(db.execute('SELECT student_id,created FROM push_subscriptions').fetchone(), ('first', 1))
            self.assertTrue(persist_push_subscription(db, 'second', 'device', dict(keys, auth=keys['auth']+'=='), 3))
            self.assertEqual(db.execute('SELECT student_id,created FROM push_subscriptions').fetchall(), [('second', 3)])
            db.row_factory = sqlite3.Row
            attempted = dict(db.execute('SELECT * FROM push_subscriptions').fetchone())
            self.assertTrue(persist_push_subscription(db, 'second', 'device', keys, 4))
            discard_expired_subscription(db, attempted)
            refreshed = db.execute('SELECT * FROM push_subscriptions').fetchone()
            self.assertEqual(refreshed['created'], 4)
            discard_expired_subscription(db, refreshed)
            self.assertIsNone(db.execute('SELECT 1 FROM push_subscriptions').fetchone())


class PageCompositionTests(unittest.TestCase):
    def test_home_and_role_assets_keep_content_and_cached_versions_in_sync(self):
        import gzip
        import hashlib
        from studio_assets import public_scripts, public_styles
        from studio_public_home import home_assets
        _, css, script = home_assets()
        for digest, raw, compressed in (css, script, public_styles(), *public_scripts().values()):
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            self.assertEqual(gzip.decompress(compressed), raw)
            self.assertEqual(compressed[4:8], bytes(4))

    def test_startup_styles_keep_every_rule_in_order_and_reject_broken_blocks(self):
        import re
        from studio_assets import external_styles, public_styles, startup_template
        from studio_page import load_studio_page
        blocks = re.findall(r'<style\b[^>]*>(.*?)</style>', load_studio_page(), re.S)
        # Only the notes are left out; a quoted value that looks like one stays.
        kept = re.sub(r'/\*.*?\*/', ' ', '\n'.join(blocks), flags=re.S)
        self.assertEqual(public_styles()[1].decode(), kept)
        page, asset = external_styles('<head><style>a::before{content:"/* x */"}/* note */b{color:red}</style></head>')
        self.assertEqual(asset[1].decode(), 'a::before{content:"/* x */"} b{color:red}')
        head = startup_template().split('</head>', 1)[0]
        self.assertNotIn('<style', head)
        self.assertEqual(head.count('id="studioStyles"'), 1)
        for broken in ('a{color:red}}', '@media print{a{color:red}', '@import "x.css";'):
            with self.subTest(css=broken), self.assertRaisesRegex(ValueError, 'Unsafe studio style'):
                external_styles('<head><style>' + broken + '</style></head>')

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

    def test_public_shell_cache_separates_date_footer_and_review_link(self):
        today, tomorrow = date(2026, 12, 17), date(2026, 12, 18)
        fields = (('상호명', 'Blissful Studio <fixture>'),)
        public_page_shell.cache_clear()
        self.addCleanup(public_page_shell.cache_clear)
        page = public_page_shell(today, fields, True)
        self.assertIs(page, public_page_shell(today, fields, True))
        self.assertIn('aria-label="2026-12-17"', page)
        self.assertIn('aria-label="Blissful Studio · 관리자 로그인"', page)
        self.assertIn('&lt;fixture&gt;', page)
        self.assertNotIn('aria-label="Blissful Studio · 관리자 로그인"', public_page_shell(today, fields, False))
        self.assertNotIn('&lt;fixture&gt;', public_page_shell(today, (), True))
        next_page = public_page_shell(tomorrow, fields, True)
        self.assertIn('class="day today active" disabled aria-label="2026-12-18"', next_page)
        self.assertNotIn('<script type="application/json" id="studioBootstrap">', next_page)
        self.assertLessEqual(public_page_shell.cache_info().currsize, 2)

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
