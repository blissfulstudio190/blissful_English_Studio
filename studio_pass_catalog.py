"""Public prices and validity for the Studio, in won and weeks."""
import json
import re

PRICES = {25: 25000, 50: 47500, 100: 90000}
BUNDLE_PRICES = {
    (25, 4): 100000, (25, 8): 192000,
    (50, 4): 190000, (50, 8): 370000,
    (100, 4): 360000, (100, 8): 700000,
    (50, 1): 24000,
}
GRANT_EXPIRY_WEEKS = {25: 6, 50: 6, 100: 10}
BUNDLE_EXPIRY_WEEKS = {4: 6, 8: 10}
TRIAL_WEEKS = 3
TRIAL_PRICE = BUNDLE_PRICES[50, 1]


def browser_catalog():
    """Only numeric, public fields. Never include deployment settings."""
    return {
        'prices': PRICES,
        'bundlePrices': {
            n: {q: BUNDLE_PRICES[n, q] for q in BUNDLE_EXPIRY_WEEKS} for n in PRICES
        },
        'grantExpiryWeeks': GRANT_EXPIRY_WEEKS,
        'bundleExpiryWeeks': {1: TRIAL_WEEKS, **BUNDLE_EXPIRY_WEEKS},
        'trialPrice': TRIAL_PRICE,
    }


_TOKEN = re.compile(r'\{\{pass:([^{}]+)\}\}')


def render_pass_values(fragment):
    """Resolve display numbers before serving the page, even without JS."""
    catalog = browser_catalog()

    def value(match):
        key = match[1]
        if key == 'catalog':
            return json.dumps(catalog, separators=(',', ':')).replace('<', r'\u003c')
        if key.startswith('weeks:'):
            return str(catalog['bundleExpiryWeeks'][int(key.split(':')[1])])
        if key.startswith('price:'):
            _, duration, count = key.split(':')
            return format(BUNDLE_PRICES[int(duration), int(count)], ',')
        raise ValueError(f'Unknown pass field: {key}')

    return _TOKEN.sub(value, fragment)
