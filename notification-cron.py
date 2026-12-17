"""One Render cron handles notification delivery and daily database backups.

Run every five minutes with python notification-cron.py. Backup attempts use
Seoul time and the server's private completion status. --backup-only permits
an on-demand check at any time without sending notifications.
"""
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from studio_scheduled_jobs import ScheduledClient, run_backup

KST = ZoneInfo('Asia/Seoul')
# Five-minute windows tolerate a delayed cron start. Later checks recover
# from a temporary outage at 03:00; an already verified backup is skipped.
BACKUP_WINDOWS = {(3, 0), (3, 3), (4, 0), (12, 0), (20, 0)}


def backup_due(current):
    local = current.astimezone(KST)
    return (local.hour, local.minute // 5) in BACKUP_WINDOWS


def run_notifications(client, key):
    config = client.request('/api/config')
    if not (config.get('notificationsEnabled') and config.get('pushEnabled')):
        print('Notification channels disabled; skipped.')
        return
    result = client.request('/api/notifications/dispatch', key=key, method='POST')
    print(json.dumps({name: result.get(name, 0) for name in
                      ('claimed', 'sent', 'failed_or_uncertain')}, ensure_ascii=False))


def main(argv=None, env=None, current=None, client=None):
    args = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    current = datetime.now(KST) if current is None else current
    backup_only = '--backup-only' in args
    client = client or ScheduledClient(env.get('PUBLIC_BASE_URL', ''))
    failed = False
    # Notification delivery is independent of the backup result.
    if not backup_only:
        try:
            run_notifications(client, env.get('NOTIFICATION_KEY', ''))
        except Exception as exc:
            print('Notification request failed:', type(exc).__name__, file=sys.stderr)
            failed = True
    if backup_only or backup_due(current):
        try:
            if len(env.get('BACKUP_KEY', ''))<32:
                print('Backup configuration missing: set BACKUP_KEY on this Cron Job.', file=sys.stderr)
            run_backup(client, env.get('BACKUP_KEY', ''))
        except Exception as exc:
            print('Backup request failed:', type(exc).__name__, file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
