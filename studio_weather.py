"""Is it overcast or raining at the studio? One shared answer for the greenhouse sky.

Source: MET Norway Locationforecast 2.0 (CC BY 4.0, https://api.met.no/doc/TermsOfService).
Only the studio's own area is asked about; nothing about a student is sent.
"""
import json
import os
import threading
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.request import Request, urlopen

import studio_request_context as context
import studio_settings as settings
from studio_http import private_json

URL = 'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=37.53&lon=126.90'
OVERCAST = 80
RAINBOW_SECONDS = 90 * 60
_lock = threading.Lock()
_state = dict(weather='clear', until=0.0, rainbow=0.0)


def describe(forecast, now):
    """'rain', 'cloudy' or 'clear' from the forecast hour nearest to now."""
    hours = [(abs(datetime.fromisoformat(hour['time'].replace('Z', '+00:00')).timestamp() - now), hour['data'])
             for hour in forecast['properties']['timeseries']]
    distance, data = min(hours, key=lambda hour: hour[0])
    if distance > 3 * 3600:
        return 'clear'
    symbol = data.get('next_1_hours', {}).get('summary', {}).get('symbol_code', '')
    if 'rain' in symbol or 'sleet' in symbol:
        return 'rain'
    return 'cloudy' if data['instant']['details']['cloud_area_fraction'] >= OVERCAST else 'clear'


def _fetch(now):
    request = Request(URL, headers={'User-Agent': f'BlissfulEnglishStudio/1.0 {settings.CONTACT}', 'Accept': 'application/json'})
    with urlopen(request, timeout=4) as response:
        forecast = json.loads(response.read(1024 * 1024))
        expires = response.headers.get('Expires')
    try:
        until = parsedate_to_datetime(expires).timestamp()
    except (TypeError, ValueError):
        until = 0
    return describe(forecast, now), min(max(until, now + 1800), now + 7200)


def _shown(now):
    return 'rainbow' if now < _state['rainbow'] else _state['weather']


def weather_now():
    now = time.time()
    # One request at a time; everyone else gets the last answer without waiting.
    if now < _state['until'] or os.environ.get('RENDER') != 'true' or not _lock.acquire(blocking=False):
        return _shown(now)
    try:
        weather, until = _fetch(now)
    except Exception:
        # The sky simply stays clear. Try again later without disturbing the page.
        weather, until = 'clear', now + 900
        _state['rainbow'] = 0.0
    else:
        # The rain has just passed: a rainbow stays for a while.
        if weather == 'rain':
            _state['rainbow'] = 0.0
        elif _state['weather'] == 'rain':
            _state['rainbow'] = now + RAINBOW_SECONDS
    finally:
        _lock.release()
    _state.update(weather=weather, until=until)
    return _shown(now)


def register_routes(app):
    @app.route('/api/studio/sky')
    def greenhouse_sky():
        with context.db() as c:
            if not context.learning_member_id(c):
                return context.error('Member sign-in required.', 403)
        return private_json(weather=weather_now())
