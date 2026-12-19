# Changelog

## 2026-09-14
- mailbox: retries use exponential backoff with jitter; up to 5 attempts (was 2, fixed delay).
- mailbox: receiver drops duplicates by message id.
- mailbox: messages that fail every attempt go to the dead-letter queue.

## 2026-05-02
- specs: first TLA+ model of the mailbox.
