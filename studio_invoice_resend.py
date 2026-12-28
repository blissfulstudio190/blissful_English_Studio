"""One more automatic invoice round, requested by the student who owns the order."""
import studio_card_invoices as card_invoices
import studio_invoice_queue as queue
import studio_payssam_browser as payssam_browser


def _provider():
    if not payssam_browser.requested():
        return 'macrodroid'
    # Without a usable browser login the phone takes the order from the start.
    return 'playwright' if payssam_browser.configured() else queue.DEVICE_FALLBACK


def can_resend(c, order_id, now):
    job = card_invoices.automatic() and queue.resendable_job(c, order_id, now)
    return bool(job and card_invoices._eligible(c, job, now) == 'valid')


def resend(c, order_id, now):
    """Queue one more round inside the caller's transaction; call wake() after the commit."""
    return card_invoices.automatic() and queue.resend(c, order_id, now, card_invoices._eligible, _provider())


def wake():
    card_invoices._wake.set()
