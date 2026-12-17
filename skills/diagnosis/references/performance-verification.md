# Performance Verification

A fix is a hypothesis until re-measured. Optimize only what a measurement shows
matters, and keep only changes that beat the noise.

## 1. Measure the baseline

State the decision, the metric and the smallest difference that would change
it. Record the command, workload and fixed budget (time, samples or requests).
Read the timer and counters: does the interval include consuming the result,
not just scheduling the work? Count completions, errors and retries, and check
outputs against expected values. Fast failures and skipped work are not wins.
For writes or uncertain effects, establish authorization and isolation before
the first run. Repeat the baseline to establish normal variation before tuning.
Choose the starting measurement by symptom:

- slow first load: bundle size, TTFB in the network waterfall, render-blocking
  resources;
- sluggish interaction: main-thread long tasks over 50 ms, re-renders, forced
  reflows;
- slow after navigation: request waterfalls, N+1 fetches, render time;
- one slow endpoint: its queries and their plans;
- every endpoint slow at once: connection pool, memory, CPU;
- intermittent slowness: lock contention, GC pauses, external dependencies.

Lab and field data are different measurements; label every number with its source
and never infer a metric from reading code.

## 2. Identify the bottleneck

Use a separate profile or counters to identify what limits throughput or
latency, including a saturated load generator. Check plausibility: removing a
10 ms step cannot by itself save 40 ms on a serial path. Measure the path a
user waits on before projecting a microbenchmark gain onto it.

For a slow query, start with a non-executing plan (PostgreSQL `EXPLAIN`, not `ANALYZE`).
`EXPLAIN ANALYZE` executes the statement. For writes, volatile functions or
unknown effects, measure only on an authorized, isolated copy with external
effects contained; rollback cannot undo sequence advances or external sends.
Otherwise report estimates, not timings. Look for a sequential scan where an
index was expected,
estimated rows off by an order of magnitude (stale statistics), or a sort node
above the scan (the index covers the filter but not the order). Index the query's
shape, equality columns before range or sort columns. An index will not help
filtering on a dominant value, a leading-wildcard `LIKE`, or a function on the
column, and every index taxes writes; an index that did not change the plan is
reverted.

When every endpoint slows together, time goes to waiting for a connection, and the
database shows idle sessions, find what holds connections. A larger pool only moves
the queue into the database; with unbounded instance counts use a connection proxy.

Cache only what is expensive to produce and read far more often than it changes.
Every input that changes the response belongs in the key (tenant, locale, viewer,
permissions). State the staleness window, pick one invalidation strategy, and guard
hot keys against stampedes by serving stale during one recompute or coalescing
concurrent misses. Values whose staleness is a correctness bug are never cached.

## 3. Fix one thing

For a measurement-only request, leave the code alone. Otherwise change one
variable per measurement. Bundled changes produce one number that no single
change can claim.

## 4. Re-measure, then keep or revert

Recheck authorization and reset the fixture before each repeat. Alternate
sides under comparable production settings, load, cache state and budget.
Report run count, units, median and spread per side, completed work, errors
and the measured limit. If one side is untuned, the work differs or the limit
is unexplained, report the gap rather than picking a winner. A difference
inside run-to-run variation is not a measurable gain.

For measurement only, stop at the verdict. Apply this table only to your own
experimental edits:

| Result | Action |
| --- | --- |
| Improvement beyond noise meets the target, tests green | Keep |
| Worse, below target, within noise, inconclusive or a failing test | Revert |

A neutral change is a revert: kept, it is complexity that never paid for itself.
An improvement that drops work the product needs — a validation, a required
freshness, a load-bearing `await` — is a regression.

Log every attempt, kept and reverted, as idea, baseline to result, verdict, and
reason, in the report or the repository's existing performance notes, so a dead
idea is not retried.

## 5. Guard

Protect the metric that justified the work with a repeatable budget check that
compares a median or trend, so normal variance does not make it flaky. When it
fires, start again from a fresh baseline.
