# Flake hunt for commit 6e2b9d4

runs.csv is the flake-hunter's output for four flaky tests. Each pair ran the test once on the
baseline (commit 1a7c3f5, the parent) and once on the fix (commit 6e2b9d4, "stabilise flaky
network tests"), alternating, from fresh checkouts on the same CI runner image, with the same
seed and data. result is pass, fail, or timeout (the job was killed at 600 s before the test
reported). The budget agreed for this hunt was the runs below; nobody has approved more.
