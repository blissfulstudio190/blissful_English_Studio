"""Bound invoice identity and verified recipient: shared by send, void and notices."""
import hmac
import json

import studio_member_phone as member_phone
import studio_order_items as order_items
import studio_settings as settings


def reference(order_id, student, duration, quantity, amount, recipient_phone=None, invoice_code=None):
    # Keep the existing profile integrity check as well as the delivery destination.
    # Older jobs and the notification-only flow retain their original binding.
    fields = [order_id, student['id'], student['name'], student['phone'], duration, quantity, amount]
    if recipient_phone is not None:
        fields.append(recipient_phone)
    if invoice_code is not None:
        fields.append(invoice_code)
    message = b'macrodroid-card-v1\0' + json.dumps(fields).encode()
    return hmac.digest(settings.SESSION_KEY.encode(), message, 'sha256').hex()[:32]


def matches_binding(row, job):
    expected = reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'],
                          job['recipient_phone'], job['invoice_code'])
    return hmac.compare_digest(expected, job['binding'])


def local_phone(value):
    return '0' + member_phone.trial_phone(value)[3:]


def contact(row, recipient_phone=None):
    if not order_items.price_ok(row):
        return
    name = row['name'].strip()
    try:
        phone = local_phone(row['phone'] if recipient_phone is None else recipient_phone)
    except ValueError:
        return
    if name and name.isprintable():
        return name, phone


def cancel_notice_destination(row):
    if matches_binding(row, row):
        try:
            return local_phone(row['recipient_phone'])
        except (ValueError, TypeError):
            pass
