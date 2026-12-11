"""Run from a scheduler every 15 minutes; no secrets are stored in this file."""
import os, json
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

base = os.environ['PUBLIC_BASE_URL'].rstrip('/')
key = os.environ['NOTIFICATION_KEY']
u = urlsplit(base)
if u.scheme != 'https' or not u.netloc or u.path or u.query or u.fragment or len(key) < 32:
    raise SystemExit('Set PUBLIC_BASE_URL to the HTTPS site origin and NOTIFICATION_KEY to the matching server secret (32+ characters).')
request = Request(base + '/api/notifications/dispatch', data=b'{}', headers={'Content-Type':'application/json','X-Booking-Request':'1','Authorization':'Bearer ' + key}, method='POST')
with urlopen(request, timeout=120) as response:
    print(json.dumps(json.load(response), ensure_ascii=False))
