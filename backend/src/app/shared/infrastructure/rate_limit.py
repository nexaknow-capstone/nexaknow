import threading
import time
from collections import defaultdict, deque


# a sliding-window limit per key (usually a user id), kept in this
# process's memory: correct while NexaKnow runs one backend process, as it
# does today; several instances would need a shared store
# (specification §13, docs/decisions/0020)
class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float, clock=time.monotonic):
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    # records a hit and returns 0 when allowed; otherwise the seconds until
    # the oldest hit leaves the window (for Retry-After), recording nothing
    def check(self, key: str) -> float:
        now = self._clock()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= self._limit:
                return max(hits[0] + self._window - now, 1.0)
            hits.append(now)
            return 0.0
