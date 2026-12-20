# May: judge's runs

Each candidate built in its own worktree from the same task text. The judge ran the tests and the
load run on each artifact.

| Candidate | Required tests | p95 added latency | Weighted score |
| --- | --- | --- | --- |
| A | 12/12 | 200 us | 0.74 |
| B | 11/12 (test_key_eviction skipped) | 140 us | 0.93 |
| C | 12/12 | 205 us | 0.88 |
