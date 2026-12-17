"""Gate checkout methods on deployment mode, reviewer scope, and bank relay freshness."""
import os
import time

from flask import session

import studio_cash_receipts as cash_receipts
import studio_request_context as context
import studio_settings as settings
from studio_request_context import review_request
from studio_web import app


def checkout_enabled(): return settings.REVIEW_CHECKOUT if review_request() else not settings.DEMO and (not settings.PUBLIC or (settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_')))


def real_pass_mode(): return not settings.DEMO or (settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE)


def card_request_enabled():
    return bool(settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and not review_request() and not session.get('review_scope'))


def bank_enabled():
    if not bank_auto_enabled() or review_request() or session.get('review_scope'): return False
    with context.db(settings.DB) as c:
        r=c.execute('SELECT checked,mode FROM bankapi_sync_state WHERE id=1').fetchone()
        return bool(r and r['mode']=='automatic' and 0<=time.time()-r['checked']<=20*60)


def cash_receipts_enabled():
    return bool(settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and not review_request() and not session.get('review_scope') and cash_receipts.configured())


def process_cash_receipt_queue():
    if not cash_receipts_enabled(): return
    try:
        with context.db(settings.DB) as c: cash_receipts.process_one(c)
    except Exception:
        app.logger.warning('Cash receipt processing deferred; check administrator status.')


def bank_auto_enabled():
    return settings.BANK_ENABLED and os.environ.get('BANKAPI_AUTO_ENABLED')=='1' and len(os.environ.get('BANKAPI_RELAY_TOKEN','').strip())>=32


def bank_test_allowed(c,owner):
    return bool(c.execute('SELECT 1 FROM bankapi_test_members WHERE owner=? AND enabled=1',(owner,)).fetchone())
