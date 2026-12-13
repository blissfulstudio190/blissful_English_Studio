"""Offline SQLite restore for Blissful English Studio. Use only your own trusted backups.
Stop ALL web workers, cron jobs and other DB users before restore. Never use against a live service.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys
import time

REQUIRED = {'students': {'id','email','password_hash'}, 'bookings': {'id','status','date'},
            'pass_orders': {'id','student_id','remaining'}, 'board_posts': {'id','content'}}

def read_only(path):
    if not path.is_file(): raise ValueError(f'File not found: {path}')
    c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    c.execute('PRAGMA trusted_schema=OFF')
    return c

def validate(c):
    if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
        raise ValueError('SQLite integrity_check failed.')
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table,columns in REQUIRED.items():
        if table not in tables or not columns.issubset({r[1] for r in c.execute(f'PRAGMA table_info({table})')}):
            raise ValueError(f'Not a recognized Blissful database: {table}')
    return tables

def snapshot(c,path):
    # Reserve a new file; never overwrite a previously saved safety backup.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    try:
        with closing(sqlite3.connect(path,timeout=5)) as dest:
            c.backup(dest,pages=256,sleep=.05)
            validate(dest)
    except BaseException:
        path.unlink(missing_ok=True)
        raise

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('check','restore'))
    parser.add_argument('backup',type=Path)
    parser.add_argument('--database',type=Path,default=os.environ.get('BOOKING_DB'),help='Exact live BOOKING_DB path (required for restore)')
    parser.add_argument('--offline',action='store_true',help='Confirm all services using this DB have been stopped')
    parser.add_argument('--confirm',help='For restore, type RESTORE')
    args=parser.parse_args()
    source_path=args.backup.resolve()
    with closing(read_only(source_path)) as source:
        tables=validate(source)
        if args.action=='check':
            print('Backup integrity OK. Tables:',len(tables));return
        if not args.offline or args.confirm!='RESTORE' or not args.database:
            raise ValueError('Restore requires --database (or BOOKING_DB), --offline and --confirm RESTORE.')
        target=Path(args.database).resolve()
        if source_path==target or (target.exists() and os.path.samefile(source_path,target)):
            raise ValueError('Backup and destination must be different files.')
        if not target.parent.is_dir():raise ValueError('Destination parent does not exist.')
        if target.exists():
            # Abort on an invalid current DB; preserve it and restore into a new path instead.
            with closing(read_only(target)) as live:
                current_tables=validate(live)
                missing=current_tables-tables
                if missing: raise ValueError('Backup is missing current database tables; restore to a separate path and review first.')
                stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                safety=target.with_name(target.name+'.before-restore-'+stamp+'.sqlite3')
                snapshot(live,safety)
                print('Safety backup:',safety,flush=True)
        else:
            if any(Path(str(target)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
                raise ValueError('Destination has orphaned journal files; preserve them and use a new database path.')
        # SQLite backup writes the destination transactionally. No file replacement or WAL deletion.
        with closing(sqlite3.connect(target,timeout=5)) as dest:
            deadline=time.monotonic()+60
            def progress(status,remaining,total):
                if time.monotonic()>deadline: raise sqlite3.OperationalError('Restore timed out; check that all services are stopped.')
            source.backup(dest,pages=256,sleep=.05,progress=progress)
            validate(dest)
        print('Restore integrity OK:',target)
        print('Before reopening bookings, reconcile payments/refunds/reservations made after the backup.')

if __name__=='__main__':
    try:main()
    except (OSError,sqlite3.Error,ValueError) as exc:
        print('Stopped:',exc,file=sys.stderr);sys.exit(1)
