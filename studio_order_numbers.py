"""Generate a human-readable reference alongside the immutable payment provider order ID."""
import re
import secrets
from datetime import datetime

import studio_settings as settings


def new_order_display_number(c,first,last,created):
    # Human-friendly reference, separate from the payment provider's immutable order ID.
    initials=''.join(name[0].upper() for name in (str(first or '').strip(),str(last or '').strip()) if name and re.match(r'^[A-Za-z]',name))
    day=datetime.fromtimestamp(created,settings.KST).strftime('%y%m%d') if created and created>0 else '000000'
    prefix=(initials or 'BS')+'-'+day+'-'
    while True:
        number=prefix+secrets.token_hex(2).upper()
        if not c.execute('SELECT 1 FROM pass_orders WHERE display_number=?',(number,)).fetchone(): return number
