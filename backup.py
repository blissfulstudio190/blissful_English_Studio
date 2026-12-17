"""Consistent SQLite backup; run as the service account on a schedule.

Keep BACKUP_DIR on protected, encrypted storage separate from the live database.
"""
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def create_backup(source: Path, dest: Path, retention_days: int = 30) -> Path:
    """Create and verify an atomic backup, then rotate expired backup files."""
    source, dest = source.resolve(), dest.resolve()
    if not source.is_file():
        raise ValueError('Live database not found; no backup made.')
    if not 1 <= retention_days <= 365:
        raise ValueError('Retention must be 1–365 days.')
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    if dest.stat().st_mode & 0o077:
        raise ValueError('BACKUP_DIR must be private (chmod 700).')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    fd, temp_name = tempfile.mkstemp(prefix='.backup-', dir=dest)
    os.close(fd)
    temp = Path(temp_name)
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=30)) as src, \
                closing(sqlite3.connect(temp)) as out:
            src.backup(out)
            if out.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                raise RuntimeError('Backup integrity check failed.')
        final = dest / ('studio-' + stamp + '.sqlite3')
        if final.exists() or final.is_symlink():
            raise RuntimeError('Backup filename collision; existing file preserved.')
        os.replace(temp, final)

        cutoff = time.time() - retention_days * 86400
        for old in dest.glob('studio-*.sqlite3'):
            # Never rotate a source DB (including hard links), non-files, or symlinks.
            if old == final or old.is_symlink() or not old.is_file() or old.samefile(source):
                continue
            if old.stat().st_mtime < cutoff:
                old.unlink()
        return final
    finally:
        temp.unlink(missing_ok=True)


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
