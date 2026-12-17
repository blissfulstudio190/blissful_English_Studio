"""Authenticated, bounded requests between the Render scheduler and web service."""
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class RejectRedirect(HTTPRedirectHandler):
    """Never forward a scheduler secret to a different origin."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ScheduledClient:
    def __init__(self, base):
        self.base = base.rstrip('/')
        url = urlsplit(self.base)
        if (url.scheme != 'https' or not url.hostname or url.path or url.query
                or url.fragment or url.username or url.password):
            raise ValueError('Set PUBLIC_BASE_URL to the HTTPS site origin.')
        self.opener = build_opener(RejectRedirect())

    def request(self, path, *, key=None, method='GET'):
        headers = {'X-Booking-Request': '1'}
        if key is not None:
            if len(key) < 32:
                raise ValueError('Set the matching server secret (32+ characters).')
            headers['Authorization'] = 'Bearer ' + key
        data = None
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
            data = b'{}'
        req = Request(self.base + path, data=data, headers=headers, method=method)
        with self.opener.open(req, timeout=65) as response:
            result = json.loads(response.read(8192))
        if not isinstance(result, dict):
            raise ValueError('Unexpected scheduled request response.')
        return result


BACKUP_PATH = '/api/admin/database/automatic'


def run_backup(client, key):
    if len(key) < 32:
        raise ValueError('Set BACKUP_KEY to match the web service.')
    # GET only inspects today's and this week's completed backups on the
    # server; skip repeated snapshot/retention work after a successful check.
    supports_status = True
    try:
        result = client.request(BACKUP_PATH, key=key)
    except HTTPError as exc:
        if exc.code != 405:
            raise
        # Deployment order can briefly expose the old POST-only web service.
        supports_status = False
        result = {'state': 'pending'}
    if result.get('state') == 'ready':
        print('Database backup: already verified', result.get('date', ''))
        return
    if result.get('state') != 'pending':
        raise ValueError('Unexpected backup status.')
    saved = client.request(BACKUP_PATH, key=key, method='POST')
    if saved.get('state') not in ('created', 'already_saved'):
        raise ValueError('Unexpected backup response.')
    print('Database snapshot:', saved['state'], saved.get('date', ''))
    if supports_status:
        verified = client.request(BACKUP_PATH, key=key)
        if verified.get('state') != 'ready':
            raise RuntimeError('Daily snapshot or weekly restore verification remains pending.')
        print('Database backup and isolated restore verified:', verified.get('date', ''))
