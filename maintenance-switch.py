"""Show the maintenance page while the site is updating or down, then remove it.

Run every minute as its own Render Cron Job: python maintenance-switch.py
It only reports what it would do until MAINTENANCE_SWITCH=on. A page that
someone switched on by hand is never touched. See docs/MAINTENANCE.md.
"""
import json
import os
import sys
import time
from urllib.request import Request
from studio_scheduled_jobs import build_opener, RejectRedirect

API = 'https://api.render.com/v1/services/'
# The query marks a page this job switched on. The static page ignores it.
MARK = '?auto=1'
BUILDING = {'created', 'queued', 'build_in_progress'}
SWAPPING = {'pre_deploy_in_progress', 'update_in_progress'}
PAUSE = 5
LIMIT = 600


class Site:
    def __init__(self, env):
        # Not RENDER_SERVICE_ID: Render sets that to this job's own ID.
        self.service = env['SITE_SERVICE_ID']
        self.key = env['RENDER_API_KEY']
        self.public = env['PUBLIC_BASE_URL'].rstrip('/')
        # Private address: the public one answers with the maintenance page while it is on.
        self.private = env['PRIVATE_BASE_URL'].rstrip('/')
        self.live = env.get('MAINTENANCE_SWITCH') == 'on'
        self.opener = build_opener(RejectRedirect())
        # Set once the private address has answered during this run.
        self.reached = False

    def api(self, path='', body=None):
        headers = {'Authorization': 'Bearer ' + self.key, 'Accept': 'application/json'}
        data = None
        if body is not None:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(body).encode()
        request = Request(API + self.service + path, data=data, headers=headers,
                          method='PATCH' if data else 'GET')
        with self.opener.open(request, timeout=15) as response:
            return json.loads(response.read())

    def page(self):
        return self.api()['serviceDetails']['maintenanceMode']

    def deploys(self):
        """Statuses of the newest deploys; one can be queued while another swaps."""
        return {row['deploy']['status'] for row in self.api('/deploys?limit=5')}

    def healthy(self, base):
        try:
            with self.opener.open(Request(base + '/healthz'), timeout=8) as response:
                return response.status == 200
        except OSError:
            return False

    def switch(self, enabled, page):
        uri = page['uri'].removesuffix(MARK)
        # Without a custom page there is nothing to mark, so Render's own page is left to people.
        if not uri:
            raise ValueError('Set a custom maintenance page on the service first.')
        print('Maintenance page', 'on' if enabled else 'off', '' if self.live else '(trial: nothing changed)')
        if self.live:
            mode = {'enabled': enabled, 'uri': uri + (MARK if enabled else '')}
            self.api(body={'serviceDetails': {'maintenanceMode': mode}})


def settled(check, wanted, sleep, times=3):
    """True when a check gives the same answer several times in a row."""
    for turn in range(times):
        if turn:
            sleep(PAUSE)
        if check() is not wanted:
            return False
    return True


def step(site, sleep):
    """Make at most one change. Returns True while there is something to wait for."""
    page = site.page()
    if page['enabled'] and not page['uri'].endswith(MARK):
        print('Switched on by hand; left alone.')
        return False
    deploys = site.deploys()
    if not site.live:
        print('Trial. Deploys:', *sorted(deploys), '| public', site.healthy(site.public),
              '| private', site.healthy(site.private))
    if deploys & SWAPPING:
        if not page['enabled']:
            # Without a working private check the page could never be removed again.
            # The server can stop between the two checks, so one mismatch proves nothing.
            if not site.reached and settled(
                    lambda: site.healthy(site.public) and not site.healthy(site.private), True, sleep):
                raise ValueError('PRIVATE_BASE_URL does not reach the site; page not switched on.')
            site.switch(True, page)
        return True
    if page['enabled']:
        if settled(lambda: site.healthy(site.private), True, sleep):
            site.switch(False, page)
            return bool(deploys & BUILDING)
        return True
    if deploys & BUILDING:
        # Learn this while the old version still answers, so the swap needs no checks.
        site.reached = site.reached or site.healthy(site.private)
        return True
    if settled(lambda: site.healthy(site.public) or site.healthy(site.private), False, sleep):
        site.switch(True, page)
        return True
    return False


def main(env=None, site=None, sleep=time.sleep, clock=time.monotonic):
    env = os.environ if env is None else env
    if not site and not env.get('RENDER_API_KEY') and env.get('MAINTENANCE_SWITCH') != 'on':
        # A new trial job must not send a failure notice every minute while it waits for its key.
        print('Trial: waiting for RENDER_API_KEY.')
        return 0
    try:
        site = site or Site(env)
        end = clock() + LIMIT
        while step(site, sleep):
            # A trial changes nothing, so waiting would repeat the same line.
            if not site.live or clock() > end:
                break
            sleep(PAUSE)
    except KeyError as exc:
        print('Missing setting or unexpected reply:', exc.args[0], file=sys.stderr)
        return 1
    except Exception as exc:
        # Never print the request: its headers hold the key.
        print('Maintenance switch failed:', type(exc).__name__, getattr(exc, 'code', ''),
              exc if type(exc) is ValueError else '', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
