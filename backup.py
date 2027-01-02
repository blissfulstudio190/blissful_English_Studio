"""Consistent SQLite backup; run as the service account on a schedule.

Keep BACKUP_DIR on protected, encrypted storage separate from the live database.
"""
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path


def ensure_private_directory(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.stat().st_mode & 0o077:
        raise ValueError('Backup directory must be private (chmod 700).')


def backup_integrity(connection):
    if connection.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise sqlite3.DatabaseError('Backup integrity check failed')


def required_copy_space(size):
    return max(32 * 1024 * 1024, 2 * size)


def require_copy_space(folder, size):
    if shutil.disk_usage(folder).free < required_copy_space(size):
        raise OSError('Insufficient free disk space for backup')


def write_snapshot(source, target, timeout=20):
    """Copy a live SQLite database, including committed WAL pages, to a private scratch file."""
    source, target = Path(source).resolve(), Path(target)
    if not source.is_file():
        raise FileNotFoundError('Database missing')
    if target.exists() and source.samefile(target):
        raise ValueError('Backup source and destination must be different files.')
    deadline = time.monotonic() + timeout

    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise sqlite3.OperationalError('Backup timed out')

    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=5)) as live:
        size = live.execute('PRAGMA page_count').fetchone()[0] * live.execute('PRAGMA page_size').fetchone()[0]
        require_copy_space(target.parent, size)
        with closing(sqlite3.connect(target, timeout=5)) as out:
            live.backup(out, pages=256, sleep=0.05, progress=progress)
            out.execute('PRAGMA journal_mode=DELETE')
            out.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            backup_integrity(out)


@contextmanager
def new_snapshot_file(target):
    """Publish a private file only after its writer finishes and closes SQLite."""
    fd, name = tempfile.mkstemp(prefix='.backup-', dir=target.parent)
    os.close(fd)
    temp = Path(name)
    try:
        yield temp
        with temp.open('rb') as saved:
            os.fsync(saved.fileno())
        try:
            os.link(temp, target)
        except FileExistsError as exc:
            raise FileExistsError('Backup filename collision; existing file preserved.') from exc
        directory = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


def publish_backup(source, target, *, retained=False, timeout=20):
    with new_snapshot_file(target) as temp:
        if retained:
            # Weekly copies come from a verified, immutable daily snapshot.
            require_copy_space(target.parent, source.stat().st_size)
            shutil.copyfile(source, temp)
        else:
            write_snapshot(source, temp, timeout)


def link_weekly_snapshot(source, target):
    """Retain the already verified immutable daily snapshot without a second data copy.

    Daily and weekly names on the same disk are recovery points, not independent
    media. Removing either name leaves the other intact. Never overwrite a file.
    """
    source, target = Path(source), Path(target)
    if source.is_symlink() or not source.is_file() or source.parent != target.parent:
        raise ValueError('Invalid weekly backup source')
    os.link(source, target, follow_symlinks=False)
    directory = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def retained_backup_bytes(files):
    """Count shared inodes once; ignore entries that disappeared during rotation."""
    seen = set()
    total = 0
    for path in files:
        try:
            stat = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        key = (stat.st_dev, stat.st_ino)
        if key not in seen:
            seen.add(key)
            total += stat.st_size
    return total


def verify_retained_backup(path):
    """Check retained files read-only, with a bounded verification budget."""
    if path.is_symlink() or not path.is_file(): raise ValueError('Invalid backup file')
    deadline=time.monotonic()+20
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
        c.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
        if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
            raise sqlite3.DatabaseError('Retained backup integrity check failed')
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='students'").fetchone():
            raise sqlite3.DatabaseError('Retained backup missing required schema')


def check_restore_copy(source, folder):
    """Copy and exercise a retained backup, never writing into the live DB."""
    if not source.is_file() or source.is_symlink(): raise ValueError('Invalid backup file')
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='restore-check-',dir=folder) as temp:
        dest=Path(temp)/'restored.sqlite3'
        require_copy_space(temp, source.stat().st_size)
        shutil.copyfile(source,dest)
        with closing(sqlite3.connect(dest,timeout=5)) as check:
            check.set_progress_handler(lambda: int(time.monotonic()-started>20),10000)
            backup_integrity(check)
            required=('students','bookings','pass_orders','studio_items','accounting_payments','bank_cash_receipts')
            tables={r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not set(required)<=tables: raise sqlite3.DatabaseError('Backup schema incomplete')
            counts={table:check.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in required+tuple(name for name in ('reader_library','reader_library_policy','manual_payment_receipts','accounting_entries','private_diary','learning_garden') if name in tables)}
            check.execute('BEGIN')
            check.execute('CREATE TABLE restore_drill_probe(value TEXT)')
            check.execute("INSERT INTO restore_drill_probe VALUES('ok')")
            if check.execute('SELECT value FROM restore_drill_probe').fetchone()!=('ok',):
                raise sqlite3.DatabaseError('Restore write check failed')
            check.rollback()
    return counts,round(time.monotonic()-started,2)


def create_backup(source: Path, dest: Path, retention_days: int = 30) -> Path:
    """Create and verify an atomic backup, then rotate expired backup files."""
    source, dest = source.resolve(), dest.resolve()
    if not source.is_file():
        raise ValueError('Live database not found; no backup made.')
    if not 1 <= retention_days <= 365:
        raise ValueError('Retention must be 1–365 days.')
    ensure_private_directory(dest)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    final = dest / ('studio-' + stamp + '.sqlite3')
    publish_backup(source, final, timeout=60)

    cutoff = time.time() - retention_days * 86400
    for old in dest.glob('studio-*.sqlite3'):
        # Another backup process may already have rotated this entry.
        try:
            if old == final or old.is_symlink() or not old.is_file() or old.samefile(source):
                continue
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except FileNotFoundError:
            continue
    return final


def main():
    """CLI entry point; importing this module has no side effects."""
    os.umask(0o077)
    source = Path(os.environ.get('BOOKING_DB', Path(__file__).parent / 'bookings.sqlite3'))
    if not os.environ.get('BACKUP_DIR'):
        raise SystemExit('BACKUP_DIR must be configured.')
    try:
        keep = int(os.environ.get('BACKUP_RETENTION_DAYS', '30'))
    except ValueError:
        raise SystemExit('Retention must be 1–365 days.') from None
    try:
        final = create_backup(source, Path(os.environ['BACKUP_DIR']), keep)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print('Backup created:', final.name)


if __name__ == '__main__':
    main()
