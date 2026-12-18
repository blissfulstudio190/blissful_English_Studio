"""Shared bounded metadata transport, with independent provider rate budgets."""
from collections import OrderedDict, deque
import json
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen


class CatalogCache:
    def __init__(self, minute_limit, daily_limit=None):
        self.minute_limit = minute_limit
        self.daily_limit = daily_limit
        self.cache = OrderedDict()
        self.calls = deque()
        self.daily = deque()
        self.lock = Lock()

    @staticmethod
    def _prune(queue, now, span):
        while queue and now - queue[0] >= span:
            queue.popleft()

    def get(self, key, load):
        now = monotonic()
        with self.lock:
            cached = self.cache.get(key)
            if cached and now - cached[0] < 900:
                return cached[1]
            self._prune(self.calls, now, 60)
            if self.daily_limit is not None:
                self._prune(self.daily, now, 86400)
                if len(self.daily) >= self.daily_limit:
                    return None
            if len(self.calls) >= self.minute_limit:
                return None
            self.calls.append(now)
            if self.daily_limit is not None:
                self.daily.append(now)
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
