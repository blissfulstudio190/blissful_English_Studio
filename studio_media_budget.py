"""Process-local admission control for memory-heavy work on small instances."""
from contextlib import contextmanager
from functools import wraps
from threading import BoundedSemaphore


class WorkBudget:
    def __init__(self, slots):
        self._slots = BoundedSemaphore(slots)

    @contextmanager
    def lease(self, timeout=0):
        acquired = self._slots.acquire(timeout=timeout)
        try:
            yield acquired
        finally:
            if acquired:
                self._slots.release()

    def limit(self, busy):
        def decorate(view):
            @wraps(view)
            def bounded(*args, **kwargs):
                with self.lease(timeout=0.15) as acquired:
                    return view(*args, **kwargs) if acquired else busy()
            return bounded
        return decorate


media_worker = WorkBudget(1)
reader_payload = WorkBudget(2)
