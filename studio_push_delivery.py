"""Send eligible push notifications and discard subscriptions rejected as expired."""
import json
import logging
import os

import studio_settings as settings
from studio_notification_state import b64_size, discard_expired_subscription, push_endpoint_valid


# Optional production-only transactional email dispatcher. Call from a scheduler
# every 10–15 minutes; use the web service so it sees the persistent database.
# Do not enable until the privacy notice and real sender configuration are ready.
NOTIFICATION_KEY=os.environ.get('NOTIFICATION_KEY','')
NOTIFICATIONS_ENABLED=os.environ.get('STUDIO_NOTIFICATIONS_ENABLED')=='1'
VAPID_PUBLIC=os.environ.get('VAPID_PUBLIC_KEY','').strip()
VAPID_PRIVATE=os.environ.get('VAPID_PRIVATE_KEY','').strip()
VAPID_CONTACT=os.environ.get('VAPID_CONTACT','').strip()
try:
    from pywebpush import webpush, WebPushException
    import requests
except ImportError:
    webpush=None


def push_ready():
    return bool(notification_ready() and webpush and b64_size(VAPID_PUBLIC,65) and VAPID_PRIVATE and VAPID_CONTACT.startswith('mailto:'))


def send_push(c,sub,subject,content,url='/'):
    """True when accepted, None when the device had already unsubscribed, otherwise False."""
    if not push_ready() or not push_endpoint_valid(sub['endpoint']): return False
    class NoRedirect(requests.Session):
        def request(self,*args,**kwargs):
            kwargs['allow_redirects']=False
            return super().request(*args,**kwargs)
    try:
        with NoRedirect() as transport:
            response=webpush(subscription_info={'endpoint':sub['endpoint'],'keys':{'p256dh':sub['p256dh'],'auth':sub['auth_key']}},data=json.dumps({'title':subject,'body':content,'url':url},ensure_ascii=False),vapid_private_key=VAPID_PRIVATE,vapid_claims={'sub':VAPID_CONTACT},ttl=3600,timeout=8,requests_session=transport)
            return 200<=response.status_code<300
    except WebPushException as e:
        status = e.response.status_code if e.response is not None else None
        if status in (404,410):
            discard_expired_subscription(c, sub)
            return None
        # The code alone explains the failure; never log the endpoint or message.
        logging.getLogger(__name__).warning('Push delivery failed (HTTP %s).', status or 'no response')
        return False
    except Exception as e:
        logging.getLogger(__name__).warning('Push delivery failed (%s).', type(e).__name__)
        return False


def notification_ready():
    return bool(NOTIFICATIONS_ENABLED and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and settings.MAIL_READY and len(NOTIFICATION_KEY)>=32 and (settings.BANK_ENABLED or (settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_'))))
