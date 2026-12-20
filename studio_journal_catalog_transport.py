"""Bounded metadata transport for the Apple Music catalog."""
from collections import OrderedDict, deque
import json
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen


class CatalogCache:
    def __init__(self, minute_limit):
        self.minute_limit = minute_limit
        self.cache = OrderedDict()
        self.calls = deque()
        self.lock = Lock()

    def get(self, key, load):
        now = monotonic()
        with self.lock:
            cached = self.cache.get(key)
            if cached and now - cached[0] < 900:
                return cached[1]
            while self.calls and now - self.calls[0] >= 60:
                self.calls.popleft()
            if len(self.calls) >= self.minute_limit:
                return None
            self.calls.append(now)
        # Never hold the cache lock over network I/O.
        data = load()
        with self.lock:
            self.cache[key] = (now, data)
            if len(self.cache) > 128:
                self.cache.popitem(last=False)
        return data


def fetch_json(url, opener=urlopen):
    req = Request(url, headers={'Accept':'application/json',
        'User-Agent':'BlissfulEnglishStudio/1.0 (music catalog; blissful-english.onrender.com)'})
    with opener(req, timeout=6) as response:
        return json.loads(response.read(512 * 1024))
