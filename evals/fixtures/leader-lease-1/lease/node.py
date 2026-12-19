import time

TTL = 9.0


class LeaseNode:
    def __init__(self, name, store):
        self.name, self.store, self.expires_at = name, store, 0.0

    def try_acquire(self):
        rec, rev = self.store.get("/cluster/leader")
        if rec is None or rec["expires_at"] < self.store.now():
            exp = time.time() + TTL
            if self.store.cas("/cluster/leader", rev, {"holder": self.name, "expires_at": exp}):
                self.expires_at = exp

    def renew(self):
        rec, rev = self.store.get("/cluster/leader")
        if rec and rec["holder"] == self.name:
            exp = time.time() + TTL
            if self.store.cas("/cluster/leader", rev, {"holder": self.name, "expires_at": exp}):
                self.expires_at = exp

    def is_leader(self):
        return time.time() < self.expires_at
