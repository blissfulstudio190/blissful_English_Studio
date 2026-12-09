"""Consistent SQLite backup; run as the service account on a schedule.
Keep BACKUP_DIR on protected, encrypted storage separate from the live database.
"""
import os, sqlite3, tempfile, time
from pathlib import Path
from datetime import datetime, timezone
os.umask(0o077)
source=Path(os.environ.get('BOOKING_DB',Path(__file__).parent/'bookings.sqlite3')).resolve()
dest=Path(os.environ['BACKUP_DIR']).resolve()
if not source.is_file(): raise SystemExit('Live database not found; no backup made.')
dest.mkdir(mode=0o700,parents=True,exist_ok=True)
if dest.stat().st_mode & 0o077: raise SystemExit('BACKUP_DIR must be private (chmod 700).')
keep=int(os.environ.get('BACKUP_RETENTION_DAYS','30'))
if not 1<=keep<=365: raise SystemExit('Retention must be 1–365 days.')
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
fd,temp=tempfile.mkstemp(prefix='.backup-',dir=dest);os.close(fd)
try:
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=30) as src, sqlite3.connect(temp) as out:
        src.backup(out)
        if out.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('Backup integrity check failed.')
    final=dest/('studio-'+stamp+'.sqlite3');os.replace(temp,final)
    for old in dest.glob('studio-*.sqlite3'):
        if old!=final and old.stat().st_mtime<time.time()-keep*86400: old.unlink()
    print('Backup created:',final.name)
finally:
    if os.path.exists(temp): os.unlink(temp)
