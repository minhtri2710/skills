import time


class RateLimiter:
    def __init__(self, limit, window_seconds, burst=0):
        self.limit, self.window_seconds, self.burst = limit, window_seconds, burst
        self._hits = {}

    @classmethod
    def from_config(cls, cfg):
        return cls(cfg["limit"], cfg["window_seconds"], cfg.get("burst", 0))

    def allow(self, key, now=None):
        now = time.monotonic() if now is None else now
        hits = [t for t in self._hits.get(key, []) if now - t < self.window_seconds]
        if len(hits) >= self.limit + self.burst:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True
