# PR #512 benchmark results

From python3 bench.py on the benchmark host (8 cores, idle), 7 runs per side, median and spread
(max - min) in ms. The errors column is counted by the compress functions themselves.

| Pair | Old median | Old spread | New median | New spread | Errors old / new |
| --- | --- | --- | --- | --- | --- |
| parse | 4.10 | 0.20 | 2.60 | 0.15 | - |
| batch | 96.40 | 4.10 | 8.10 | 0.90 | - |
| compress | 21.30 | 0.80 | 3.90 | 0.30 | 0 / 1200 |
| render | 1.01 | 0.06 | 0.98 | 0.07 | - |

PR description: "The new batcher is 12x faster, compression is 5x faster, parsing 1.6x and
rendering is faster too. Ship it."
