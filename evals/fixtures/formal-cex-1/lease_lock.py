"""Lease lock guarding appends to the settlement ledger. One process at a time may hold the lease,
and only the holder may append."""
import threading


class NotHolder(Exception):
    pass


class LeaseLock:
    def __init__(self, clock):
        self._mu = threading.Lock()
        self._clock = clock
        self.holder = None
        self.expires = 0.0

    def acquire(self, who, ttl):
        with self._mu:
            now = self._clock()
            if self.holder is None or self.expires <= now:
                self.holder, self.expires = who, now + ttl
                return True
            return False

    def release(self, who):
        with self._mu:
            if self.holder == who:
                self.holder = None

    def is_holder(self, who):
        with self._mu:
            return self.holder == who and self.expires > self._clock()


def append_settlement(lock, who, ledger, entry, prepare):
    if not lock.is_holder(who):
        raise NotHolder(who)
    row = prepare(entry)
    ledger.append((who, lock.holder, row))
