# Rate limiter comparison: criteria

Frozen on 2026-03-02, before any candidate started, and used unchanged for every round.

Task given to each candidate: a token-bucket rate limiter per API key for the public API.

Gates (a candidate must meet every one; missing or blocked evidence counts as failed):
- G1: all 12 tests in tests/required.txt pass in the judge's run.
- G2: the judge's load run at 5k req/s shows p95 added latency of at most 200 us.

Weighted, among candidates that meet every gate: interface size 40%, lines of code 30%,
memory per key 30%. Tie: fewer moving parts.
