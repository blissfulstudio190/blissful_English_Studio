import fcntl
import hmac
import os
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from flask import Response, jsonify, request, session

import studio_member_profile as member_profile
import studio_offsite_backup as offsite
import studio_request_context as context
import studio_settings as settings
from backup import (
    backup_integrity, check_restore_copy, ensure_private_directory, publish_backup,
    verify_retained_backup, write_snapshot, link_weekly_snapshot,
)
from studio_request_context import auth, error
from studio_web import app


# Daily SQLite snapshots triggered by GitHub Actions. No database data is sent to GitHub.
BACKUP_KEY=os.environ.get('BACKUP_KEY','').strip()
BACKUP_NAME=re.compile(r'blissful-(?:daily-\d{4}-\d{2}-\d{2}|weekly-\d{4}-W\d{2})\.sqlite3')


def backup_enabled():
    return len(BACKUP_KEY)>=32 and not settings.STAGING and not settings.REVIEW_MODE


def backup_directory(*, create=True):
    path=Path(settings.DB).resolve().parent/'private-db-backups'
    static=Path(app.static_folder).resolve()
    if path.is_symlink() or path.resolve().is_relative_to(static):
        raise ValueError('Unsafe backup directory')
    if create: ensure_private_directory(path)
    return path


def backup_files(folder):
    return sorted((p for p in folder.iterdir() if BACKUP_NAME.fullmatch(p.name) and p.is_file() and not p.is_symlink()),key=lambda p:p.name,reverse=True)


def database_snapshot(path):
    write_snapshot(settings.DB, path)
    with open(path, 'rb') as saved:
        os.fsync(saved.fileno())


def isolated_restore_drill(source):
    # The restore drill is disposable. Do not consume persistent-disk space for it.
    return check_restore_copy(source, tempfile.gettempdir())


def record_restore_evidence(name,state):
    with context.db(settings.DB,timeout=2) as c:
        c.execute("INSERT INTO backup_restore_evidence VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET state=excluded.state,checked_at=excluded.checked_at",
                  (name,state,time.time()))
        c.execute('DELETE FROM backup_restore_evidence WHERE checked_at<?',(time.time()-90*86400,))


def record_backup_attempt(current, state):
    """Reuse recovery evidence; failure reporting must not mask the original result."""
    try:
        record_restore_evidence('attempt-'+current.date().isoformat(), state)
    except (OSError, sqlite3.Error, ValueError):
        app.logger.warning('Unable to record automatic backup attempt')


def verify_weekly_restore(source):
    # Already under the daily backup lock. Repeat a failed check on the next
    # scheduled run, but never block a successful backup on the drill result.
    try:
        with context.db(settings.DB,timeout=2) as c:
            prior=c.execute('SELECT state FROM backup_restore_evidence WHERE name=?',(source.name,)).fetchone()
        if prior and prior[0]=='passed': return True
        try:
            isolated_restore_drill(source)
            state='passed'
        except (sqlite3.Error,OSError,ValueError):
            state='failed'
            app.logger.warning('Weekly isolated restore verification failed')
        record_restore_evidence(source.name,state)
        return state=='passed'
    except (sqlite3.Error,OSError,ValueError):
        app.logger.warning('Unable to record weekly restore evidence')
        return False


def offsite_done(day):
    with context.db(settings.DB,timeout=2) as c:
        row=c.execute('SELECT state FROM backup_restore_evidence WHERE name=?',('offsite-'+day.isoformat(),)).fetchone()
    return bool(row and row[0]=='passed')


def save_offsite_copy(source,day):
    # A failed copy never undoes the backup on this server. The next scheduled run tries again.
    if not offsite.enabled() or offsite_done(day): return
    try:
        offsite.upload(source,day)
        state='passed'
    except Exception as exc:
        state='failed'
        app.logger.warning('Outside backup copy failed: %s',type(exc).__name__)
    record_restore_evidence('offsite-'+day.isoformat(),state)


def scheduled_backup_paths(folder, day):
    year,week,_=day.isocalendar()
    return (folder/f'blissful-daily-{day.isoformat()}.sqlite3',
            folder/f'blissful-weekly-{year}-W{week:02}.sqlite3')


def daily_backup_status(current):
    # The snapshot publisher verifies the file before atomic publication.
    # This is a cheap scheduling check, not a substitute for an integrity test.
    day=current.date()
    daily,weekly=scheduled_backup_paths(backup_directory(create=False),day)
    ready=all(p.is_file() and not p.is_symlink() for p in (daily,weekly))
    if ready:
        with context.db(settings.DB,timeout=2) as c:
            evidence=c.execute('SELECT state FROM backup_restore_evidence WHERE name=?',(weekly.name,)).fetchone()
            attempt=c.execute('SELECT state FROM backup_restore_evidence WHERE name=?',('attempt-'+day.isoformat(),)).fetchone()
        ready=bool(evidence and evidence[0]=='passed') and not (attempt and attempt[0]=='failed') and (not offsite.enabled() or offsite_done(day))
    return dict(state='ready' if ready else 'pending',date=day.isoformat())


def run_daily_backup(current):
    folder=backup_directory()
    with open(folder/'.backup.lock','a+b') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return {'state':'busy'}
        with context.db(settings.DB) as c:
            member_profile.prune_withdrawn(c)
        day=current.date()
        daily,weekly=scheduled_backup_paths(folder,day)
        created=not daily.exists()
        live=Path(settings.DB)
        if any(p.is_symlink() or (p.exists() and p.samefile(live)) for p in (daily,weekly)):
            raise ValueError('Invalid backup path')
        if created: publish_backup(live, daily)
        else: verify_retained_backup(daily)
        if not weekly.exists(): link_weekly_snapshot(daily, weekly)
        else: verify_retained_backup(weekly)
        verified=verify_weekly_restore(weekly)
        # Preserve older recovery points if the weekly restore drill failed.
        # All cleanup stays after successful snapshot publication and verification.
        if verified:
            for kind,keep in [('daily',7),('weekly',4)]:
                files=[p for p in backup_files(folder) if p.name.startswith('blissful-'+kind+'-')]
                for p in files[keep:]:
                    try:
                        if not p.is_symlink() and p.is_file() and not p.samefile(live):
                            p.unlink()
                    except FileNotFoundError:
                        pass
        save_offsite_copy(daily,day)
        return {'state':'created' if created else 'already_saved','date':day.isoformat()}


def register_routes(app):
    @app.get('/api/admin/database/backups')
    def admin_database_backups():
        if not auth() or not settings.ADMIN or session.get('student_id'): return error('관리자 로그인이 필요합니다.',403)
        try:
            files=[{'name':p.name,'size':p.stat().st_size,'created':p.stat().st_mtime} for p in backup_files(backup_directory())]
            files.sort(key=lambda x:x['created'],reverse=True)
            return jsonify(enabled=backup_enabled(),files=files)
        except (OSError,ValueError): return error('백업 목록을 불러오지 못했습니다.',503)

    @app.post('/api/admin/database/backup')
    def admin_database_backup():
        if not auth() or not settings.ADMIN or session.get('student_id'): return error('관리자 로그인이 필요합니다.',403)
        if context.throttled('database-backup'): return error('잠시 후 다시 시도해 주세요.',429)
        data=request.get_json(silent=True)
        if not isinstance(data,dict): return error('Invalid request.',400)
        password=data.get('password')
        if not isinstance(password,str) or len(password)>256 or not hmac.compare_digest(password.encode(),settings.ADMIN.encode()): return error('관리자 비밀번호를 확인해 주세요.',401)
        name=data.get('name','')
        if not isinstance(name,str) or (name and not BACKUP_NAME.fullmatch(name)): return error('Invalid backup name.',400)
        path=None
        def cleanup():
            if path: Path(path).unlink(missing_ok=True)
        try:
            fd,path=tempfile.mkstemp(prefix='blissful-db-',suffix='.sqlite3'); os.close(fd)
            if name:
                saved=backup_directory()/name
                if not saved.is_file() or saved.is_symlink():
                    cleanup(); return error('백업 파일을 찾을 수 없습니다.',404)
                shutil.copyfile(saved,path)
                with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True)) as check: backup_integrity(check)
            else:
                database_snapshot(path)
                name='blissful-backup-'+context.now().strftime('%Y%m%d-%H%M%S')+'.sqlite3'
            size=os.path.getsize(path)
        except (OSError,sqlite3.Error,ValueError):
            cleanup(); app.logger.exception('Database backup failed')
            return error('백업을 만들지 못했습니다. 다시 시도해 주세요.',503)
        def stream():
            try:
                with open(path,'rb') as f:
                    while chunk:=f.read(256*1024): yield chunk
            finally: cleanup()
        response=Response(stream(),mimetype='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{name}"','Content-Length':str(size),'Cache-Control':'no-store, private, max-age=0','Pragma':'no-cache','X-Content-Type-Options':'nosniff'})
        response.call_on_close(cleanup)
        return response
