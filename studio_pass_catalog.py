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
# Passes bought one by one: {duration: (one, each added to a bundle of four or eight)}.
SINGLE_WON = {25: (30000, 25000), 50: (50000, 48000), 100: (95000, 90000)}
SINGLE_LIMIT = 12


def _single_price(n, q):
    one, more = SINGLE_WON[n]
    if q < 4:
        return q * one
    bundle = 8 if q >= 8 else 4
    return BUNDLE_PRICES[n, bundle] + (q - bundle) * more


SINGLE_PRICES = {(n, q): _single_price(n, q) for n in SINGLE_WON for q in range(1, SINGLE_LIMIT + 1)}
# (duration, won) of every single pass ever sold. One 50-minute pass is told
# from a trial by its price, so add a new price here and never remove one.
ONE_PASS_SALES = ((25, 30000), (50, 50000), (100, 95000))
GRANT_EXPIRY_WEEKS = {25: 6, 50: 6, 100: 10}
BUNDLE_EXPIRY_WEEKS = {4: 6, 8: 10}
TRIAL_WEEKS = 3
TRIAL_PRICE = BUNDLE_PRICES[50, 1]


def regular_weeks(quantity):
    """Four weeks for every four passes begun, and two to spare: 6, 10, 14."""
    return 2 + 4 * -(-quantity // 4)


def is_single_sale(duration, quantity, amount):
    return quantity == 1 and (duration, amount) in ONE_PASS_SALES


def is_trial(duration, quantity, amount):
    return duration == 50 and quantity == 1 and amount > 1 and not is_single_sale(duration, quantity, amount)


def is_listed_price(duration, quantity, amount):
    return amount in (BUNDLE_PRICES.get((duration, quantity)), SINGLE_PRICES.get((duration, quantity)))


def browser_catalog():
    """Only numeric, public fields. Never include deployment settings."""
    return {
        'prices': PRICES,
        'bundlePrices': {
            n: {q: BUNDLE_PRICES[n, q] for q in BUNDLE_EXPIRY_WEEKS} for n in PRICES
        },
        'singlePrices': {
            n: {q: SINGLE_PRICES[n, q] for q in range(1, SINGLE_LIMIT + 1)} for n in SINGLE_WON
        },
        'onePassSales': ONE_PASS_SALES,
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
        if key.startswith('regular:'):
            return str(regular_weeks(int(key.split(':')[1])))
        if key.startswith('single:'):
            _, duration, count = key.split(':')
            return format(SINGLE_WON[int(duration)][('one', 'more').index(count)], ',')
        if key.startswith('price:'):
            _, duration, count = key.split(':')
            return format(BUNDLE_PRICES[int(duration), int(count)], ',')
        raise ValueError(f'Unknown pass field: {key}')

    return _TOKEN.sub(value, fragment)
