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
# Passes bought one by one, up to the bundle of eight: {duration: (one, each past four)}.
# Four cost the same as the bundle of four.
SINGLE_WON = {25: (30000, 25000), 50: (50000, 48000)}
SINGLE_LIMIT = 7
SINGLE_PRICES = {
    (n, q): q * one if q < 4 else BUNDLE_PRICES[n, 4] + (q - 4) * more
    for n, (one, more) in SINGLE_WON.items() for q in range(1, SINGLE_LIMIT + 1)
}
# (duration, won) of every single pass ever sold. One 50-minute pass is told
# from a trial by its price, so add a new price here and never remove one.
ONE_PASS_SALES = ((25, 30000), (50, 50000))
GRANT_EXPIRY_WEEKS = {25: 6, 50: 6, 100: 10}
BUNDLE_EXPIRY_WEEKS = {4: 6, 8: 10}
TRIAL_WEEKS = 3
TRIAL_PRICE = BUNDLE_PRICES[50, 1]


def regular_weeks(quantity):
    return BUNDLE_EXPIRY_WEEKS[8 if quantity >= 8 else 4]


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
        if key.startswith('single:'):
            _, duration, count = key.split(':')
            return format(SINGLE_WON[int(duration)][count == 'more'], ',')
        if key.startswith('price:'):
            _, duration, count = key.split(':')
            return format(BUNDLE_PRICES[int(duration), int(count)], ',')
        raise ValueError(f'Unknown pass field: {key}')

    return _TOKEN.sub(value, fragment)
