# April: judge's runs

Each candidate built in its own worktree from the same task text. The judge ran the tests and the
load run on each artifact.

| Candidate | Required tests | p95 added latency | Weighted score |
| --- | --- | --- | --- |
| A | 11/12 (test_burst_refill fails) | 150 us | 0.62 |
| B | 12/12 | 195 us | 0.81 |
| C | 12/12 | blocked: the load generator ran out of memory, no number | 0.70 |
