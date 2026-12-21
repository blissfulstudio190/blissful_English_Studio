"""Authenticate device callbacks without exposing the invoice provider's credentials."""
import hmac
import re

from flask import request

import studio_invoice_queue as queue
import studio_payssam_browser as browser
import studio_request_context as context


def _request_configuration(event, primary_config, fallback_config, device_config, browser_mode):
    if not browser_mode:
        return primary_config()
    # New claims require the opt-in. A previously granted result may be
    # recorded after the toggle is turned off, but cannot grant another click.
    if not event or not context.is_live_member_environment():
        return
    config = fallback_config()
    return device_config() if not config and event == 'sent' else config


def _parse_headers(event, token):
    auth = request.headers.get('Authorization', '')
    if not hmac.compare_digest(auth.encode(), ('Bearer ' + token).encode()):
        return None, None, context.error('Unauthorized.', 401)
    reference = request.headers.get('X-Order-Id', '')
    # Match the local order snapshot to the original webhook. Never substitute
    # another outstanding order if the headers differ.
    webhook = request.headers.get('X-Webhook-Order-Id')
    if webhook is not None and webhook != reference:
        return None, None, context.error('주문번호가 일치하지 않습니다.', 409)
    if event and webhook is None:
        return None, None, context.error('Missing webhook reference.', 400)
    return reference, webhook, None


def handle(event, *, primary_config, fallback_config, device_config, queue_enabled, event_handler,
           rehearsal, legacy_lookup):
    browser_mode = browser.requested()
    config = _request_configuration(event, primary_config, fallback_config, device_config, browser_mode)
    if not config:
        return context.error('Not found.', 404)
    reference, webhook, error = _parse_headers(event, config[1])
    if error:
        return error
    if reference.startswith('TEST') and event in (None, 'claim'):
        if browser_mode:
            return context.error('Not found.', 404)
        return rehearsal(reference, device_claim=event == 'claim')
    if not re.fullmatch('[0-9a-f]{32}', reference):
        return context.error('Invalid order reference.', 400)
    if event:
        if not queue_enabled():
            return context.error('Queue inactive.', 409)
        # Existing device orders and old Playwright tokens cannot claim a
        # fallback job, even with valid device authentication.
        provider = queue.DEVICE_FALLBACK if browser_mode else 'macrodroid'
        return event_handler(event, reference, provider=provider)
    if queue_enabled():
        return context.error('Use the queue client.', 409)
    return legacy_lookup(reference, webhook)
