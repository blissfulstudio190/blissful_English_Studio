"""Offline SQLite restore. Use only trusted backups. Stop ALL database users before restoring."""
import argparse, os, sqlite3, sys, time
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

from backup import new_snapshot_file

REQUIRED={'students':{'id','email','password_hash'},'bookings':{'id','status','date'},'pass_orders':{'id','student_id','remaining'},'board_posts':{'id','content'},'studio_items':{'id','owner','payload'}}

def read_only(path):
    if not path.is_file(): raise ValueError('File not found: '+str(path))
    c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    c.execute('PRAGMA trusted_schema=OFF')
    return c

def validate(c):
    if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]: raise ValueError('SQLite integrity check failed')
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table,cols in REQUIRED.items():
        if table not in tables or not cols.issubset({r[1] for r in c.execute(f'PRAGMA table_info({table})')}): raise ValueError('Not a recognized Blissful database: '+table)
    return tables

def copy_db(source,dest):
    deadline=time.monotonic()+60
    def progress(status,remaining,total):
        if time.monotonic()>deadline: raise sqlite3.OperationalError('Copy timed out. Stop all DB users.')
    source.backup(dest,pages=256,sleep=.05,progress=progress)
    validate(dest)

def snapshot(source, path):
    """A failed first restore or safety copy must never publish a partial database."""
    with new_snapshot_file(path) as temp:
        with closing(sqlite3.connect(temp, timeout=5)) as dest:
            copy_db(source, dest)
            dest.execute('PRAGMA journal_mode=DELETE')


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('check','restore'));p.add_argument('backup',type=Path)
    p.add_argument('--database',type=Path,default=os.environ.get('BOOKING_DB'));p.add_argument('--offline',action='store_true');p.add_argument('--confirm')
    a=p.parse_args();source_path=a.backup.resolve()
    with closing(read_only(source_path)) as source:
        tables=validate(source)
        if a.action=='check': print('Backup integrity OK:',len(tables),'tables');return
        if not a.offline or a.confirm!='RESTORE' or not a.database: raise ValueError('Restore requires --database, --offline and --confirm RESTORE.')
        target=Path(a.database).resolve()
        if source_path==target or (target.exists() and os.path.samefile(source_path,target)): raise ValueError('Backup and destination must be different files.')
        if not target.parent.is_dir(): raise ValueError('Destination parent does not exist.')
        if target.exists():
            with closing(read_only(target)) as live:
                if validate(live)-tables: raise ValueError('Backup lacks current tables. Restore to a separate path first.')
                stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                safety=target.with_name(target.name+'.before-restore-'+stamp+'.sqlite3')
                snapshot(live,safety);print('Safety backup:',safety,flush=True)
            # Retain SQLite's locking and transaction behavior on an existing database.
            with closing(sqlite3.connect(target, timeout=5)) as dest:
                copy_db(source, dest)
        else:
            if any(Path(str(target) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
                raise ValueError('Orphaned journal files. Use a new destination.')
            snapshot(source, target)
        print('Restore integrity OK:',target)
        print('Reconcile all later payments, refunds, deletions and bookings before reopening the site.')

if __name__=='__main__':
    try: main()
    except (OSError,sqlite3.Error,ValueError) as exc: print('Stopped:',exc,file=sys.stderr);sys.exit(1)
