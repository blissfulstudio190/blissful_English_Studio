"""Use the same support wording for API errors and browser messages."""
import json
from pathlib import Path

_COPY = json.loads((Path(__file__).parent / 'frontend/shared/customer-support.json').read_text(encoding='utf-8'))
CUSTOMER_SUPPORT = _COPY['english']


def contact_support(reason):
    return f"{reason} {_COPY['contact']}"
