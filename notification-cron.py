"""Existing notification scheduler + optional daily database backups.
Run as before (every 15 minutes), or use --backup-only in a separate cron job.
No secrets belong in this file. All times for backups are Asia/Seoul.
"""
import os, json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

base=os.environ['PUBLIC_BASE_URL'].rstrip('/')
u=urlsplit(base)
if u.scheme!='https' or not u.netloc or u.path or u.query or u.fragment or u.username or u.password:
    raise SystemExit('Set PUBLIC_BASE_URL to the HTTPS site origin.')

def call(path,key):
    if len(key)<32: raise ValueError('Set the matching server secret (32+ characters).')
    req=Request(base+path,data=b'{}',headers={'Content-Type':'application/json','X-Booking-Request':'1','Authorization':'Bearer '+key},method='POST')
    with urlopen(req,timeout=120) as response:
        print(json.dumps(json.load(response),ensure_ascii=False))

failed=False
backup_only='--backup-only' in sys.argv[1:]
key=os.environ.get('BACKUP_KEY','')
if backup_only and not key: raise SystemExit('Set BACKUP_KEY.')
if key and datetime.now(ZoneInfo('Asia/Seoul')).hour>=3:
    try: call('/api/admin/database/automatic',key)
    except Exception as exc:
        print('Backup request failed:',type(exc).__name__,file=sys.stderr);failed=True
if not backup_only:
    try: call('/api/notifications/dispatch',os.environ['NOTIFICATION_KEY'])
    except Exception as exc:
        print('Notification request failed:',type(exc).__name__,file=sys.stderr);failed=True
if failed: sys.exit(1)
