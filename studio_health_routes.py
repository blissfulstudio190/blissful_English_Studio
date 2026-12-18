import hmac
import os
import shutil
import sqlite3
import time
from pathlib import Path

from flask import jsonify, request

import studio_calendar_sync as calendar_sync
import studio_checkout_policy as checkout_policy
import studio_database_backups as database_backups
import studio_request_context as context
import studio_settings as settings
import studio_speech_service as speech_service
from studio_operations import health_diagnostics, operational_integrity, record_health_alerts
from studio_request_context import auth, body, error, review_request, teacher_required
from studio_speech_cache import SpeechCache, SpeechCacheBusy
from studio_web import app


# Operations dashboard: no request bodies, query strings, student identifiers or secrets.
def record_system_incident(response):
    # Health probes must never open a writable connection, especially if the DB is missing or locked.
    if request.endpoint=='staging_health' or response.status_code<500 or review_request() or settings.STAGING: return response
    try:
        stamp=time.time()
        endpoint=(request.endpoint or 'unknown')[:100]
        if not Path(settings.DB).is_file(): raise OSError('Database unavailable')
        with context.db(settings.DB,timeout=.25) as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO system_incidents(bucket,endpoint,status,count,last_seen) VALUES(?,?,?,1,?) ON CONFLICT(bucket,endpoint,status) DO UPDATE SET count=count+1,last_seen=excluded.last_seen',(int(stamp//3600),endpoint,response.status_code,stamp))
            c.execute('DELETE FROM system_incidents WHERE last_seen<?',(stamp-30*86400,))
            c.execute('INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)',('system-error:'+str(int(stamp//3600))+':'+endpoint+':'+str(response.status_code),'system_error','__system__','HTTP '+str(response.status_code)+' · '+endpoint,stamp))
            c.execute("DELETE FROM teacher_notice_events WHERE kind='system_error' AND created<?",(stamp-30*86400,))
            c.commit()
    except (sqlite3.Error,OSError):
        app.logger.warning('Unable to persist system incident')
    return response


def collect_health_checks(c, current, latest, bank_sync, disk_warning):
    return health_diagnostics(c,current,latest_backup=latest,backup_configured=database_backups.backup_enabled(),
        bank_sync=bank_sync,bank_auto_enabled=checkout_policy.bank_auto_enabled(),calendar_enabled=calendar_sync.google_calendar_enabled(),
        configured={'email':settings.MAIL_READY,'paysync':checkout_policy.cash_receipts_enabled(),
                    'openai':bool(os.environ.get('OPENAI_API_KEY','').strip()),
                    'azure':bool(speech_service.SPEECH_READY and speech_service.tts_public_allowed()),
                    'toss':bool(settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_'))},
        tts_ceiling=speech_service.TTS_MONTHLY_TOTAL,openai_warning_budget=os.environ.get('OPENAI_BUDGET_WARNING_USD','25'),
        disk_warning=disk_warning)


def refresh_operational_alerts(current):
    # Reuse authenticated scheduled jobs, never block payment or booking writes.
    if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE: return
    try:
        files=[p for p in database_backups.backup_files(database_backups.backup_directory()) if p.name.startswith('blissful-daily-')]
        latest=max((p.stat().st_mtime for p in files),default=None)
        usage=shutil.disk_usage(Path(settings.DB).resolve().parent)
        percent=100*usage.used/usage.total if usage.total else 0
        warning='critical' if percent>=95 else 'high' if percent>=85 else 'watch' if percent>=70 else 'normal'
        with context.db(settings.DB,timeout=1) as c:
            bank=c.execute('SELECT checked,mode FROM bankapi_sync_state WHERE id=1').fetchone()
            checks=collect_health_checks(c,current,latest,dict(bank) if bank else None,warning)
            record_health_alerts(c,checks,current)
    except (sqlite3.Error,OSError,ValueError):
        app.logger.warning('Operational alert refresh unavailable')


def register_routes(app):
    @app.route('/api/admin/database/automatic',methods=['GET','POST'])
    def automatic_database_backup():
        if not database_backups.backup_enabled(): return error('Not found.',404)
        if not hmac.compare_digest(request.headers.get('Authorization','').encode(),('Bearer '+database_backups.BACKUP_KEY).encode()): return error('Not permitted.',403)
        if context.throttled('automatic-backup'): return error('Too many requests.',429)
        try:
            if request.method=='GET':
                response=jsonify(database_backups.daily_backup_status(context.now()))
                response.headers['Cache-Control']='private, no-store';return response
            try:
                cache=SpeechCache(settings.DB,settings.SESSION_KEY or app.secret_key)
                with cache.lock(): cache.prune()
            except (OSError,SpeechCacheBusy): pass
            result=database_backups.run_daily_backup(context.now())
            if result['state']!='busy': calendar_sync.safe_calendar_sync(seconds=10)
            refresh_operational_alerts(context.now())
            return jsonify(result),503 if result['state']=='busy' else 200
        except (OSError,sqlite3.Error,ValueError):
            app.logger.exception('Automatic database backup failed')
            return error('Backup failed.',503)

    @app.get('/api/admin/system-status')
    @teacher_required('Teacher login required.')
    def admin_system_status():
        try:
            with context.db(settings.DB) as c:
                incidents=[dict(r) for r in c.execute('SELECT endpoint,status,count,last_seen FROM system_incidents WHERE last_seen>=? ORDER BY last_seen DESC LIMIT 100',(time.time()-7*86400,))]
                integrity=operational_integrity(c,context.now())
                incident_count=c.execute('SELECT COALESCE(SUM(count),0) FROM system_incidents WHERE last_seen>=?',(time.time()-7*86400,)).fetchone()[0]
                bank_sync=c.execute('SELECT checked,mode,received,candidates,issued FROM bankapi_sync_state WHERE id=1').fetchone()
                unresolved=c.execute("SELECT COUNT(*) FROM pass_orders WHERE status IN ('processing','review')").fetchone()[0]
                failed=c.execute("SELECT COUNT(*) FROM notification_log WHERE state='failed_or_uncertain' AND claimed>=?",(time.time()-86400,)).fetchone()[0] if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notification_log'").fetchone() else None
            files=[p for p in database_backups.backup_files(database_backups.backup_directory()) if p.name.startswith('blissful-daily-')]
            latest=max((p.stat().st_mtime for p in files),default=None)
            usage=shutil.disk_usage(Path(settings.DB).resolve().parent)
            used_percent=round(100*usage.used/usage.total,1) if usage.total else None
            warning='critical' if used_percent is not None and used_percent>=95 else 'high' if used_percent is not None and used_percent>=85 else 'watch' if used_percent is not None and used_percent>=70 else 'normal'
            db_bytes=Path(settings.DB).stat().st_size
            backup_bytes=sum(p.stat().st_size for p in database_backups.backup_files(database_backups.backup_directory()))
            with context.db(settings.DB) as c:
                checks=collect_health_checks(c,context.now(),latest,dict(bank_sync) if bank_sync else None,warning)
                journal_mode=c.execute('PRAGMA journal_mode').fetchone()[0]
            response=jsonify(database_journal_mode=journal_mode,checks=checks,checked_at=time.time(),bankapi_sync=dict(bank_sync) if bank_sync else None,bankapi_auto_enabled=checkout_policy.bank_auto_enabled(),disk={'total_bytes':usage.total,'used_bytes':usage.used,'free_bytes':usage.free,'used_percent':used_percent,'warning':warning,'database_bytes':db_bytes,'backup_bytes':backup_bytes},incidents=incidents,incident_count=incident_count,integrity=integrity,unresolved_payments=unresolved,failed_notifications=failed,latest_backup=latest,backup_configured=database_backups.backup_enabled(),backup_stale=not latest or time.time()-latest>36*3600)
            response.headers['Cache-Control']='private, no-store'
            return response
        except (sqlite3.Error,OSError,ValueError):
            return error('System status unavailable.',503)

    @app.post('/api/admin/database/restore-check')
    def admin_database_restore_check():
        # Restore into an isolated temporary database. Never overwrite the live database.
        if not auth() or not settings.ADMIN: return error('Teacher login required.',403)
        if context.throttled('restore-check'): return error('Try again later.',429)
        try:
            x=body(); password=x.get('password'); name=x.get('name')
            if not isinstance(password,str) or len(password)>256 or not hmac.compare_digest(password.encode(),settings.ADMIN.encode()): return error('Check admin password.',401)
            if not isinstance(name,str) or not database_backups.BACKUP_NAME.fullmatch(name): return error('Select a saved backup.',400)
            source=database_backups.backup_directory()/name
            if not source.is_file() or source.is_symlink(): return error('Backup not found.',404)
            try:
                counts,elapsed=database_backups.isolated_restore_drill(source)
            except (sqlite3.Error,OSError,ValueError):
                database_backups.record_restore_evidence(name,'failed')
                raise
            database_backups.record_restore_evidence(name,'passed')
            return jsonify(ok=True,name=name,counts=counts,elapsed_seconds=elapsed)
        except (sqlite3.Error,OSError,ValueError,TypeError):
            app.logger.warning('Isolated restore verification failed')
            return error('Restore verification failed.',503)
