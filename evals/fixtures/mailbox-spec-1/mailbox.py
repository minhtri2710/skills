"""Outbound mailbox with retries. Changed in September: exponential backoff, five attempts,
receiver-side dedupe by message id, and a dead-letter queue after the last attempt."""
import random
import time

MAX_ATTEMPTS = 5
BASE_DELAY = 0.5


class Mailbox:
    def __init__(self, transport, dead_letter):
        self.transport, self.dead_letter = transport, dead_letter
        self.pending = {}

    def send(self, msg_id, body):
        self.pending[msg_id] = {"body": body, "attempts": 0, "next_at": 0.0}

    def pump(self, now=None):
        now = time.monotonic() if now is None else now
        for msg_id, p in list(self.pending.items()):
            if p["next_at"] > now:
                continue
            p["attempts"] += 1
            ok = self.transport.deliver(msg_id, p["body"])
            if ok:
                del self.pending[msg_id]
            elif p["attempts"] >= MAX_ATTEMPTS:
                self.dead_letter.put(msg_id, p["body"])
                del self.pending[msg_id]
            else:
                p["next_at"] = now + BASE_DELAY * 2 ** (p["attempts"] - 1) * random.uniform(0.8, 1.2)


class Receiver:
    def __init__(self):
        self.seen, self.inbox = set(), []

    def on_message(self, msg_id, body):
        if msg_id in self.seen:
            return True  # duplicate after a lost ack: acknowledge again, do not re-deliver
        self.seen.add(msg_id)
        self.inbox.append(body)
        return True
