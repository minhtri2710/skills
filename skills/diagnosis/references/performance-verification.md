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
latency, including a saturated load generator. Name the limiter for every number
you report: why is it not twice as good? An answer guessed from reading code is not
a limiter; one read from a profile or counters taken during the run is. List what
else the number could be measuring (errors, cached or skipped work, code that never
ran, an untuned side) and rule each out with evidence. Check plausibility: removing a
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

Record each side's samples (or median and spread) with the work the harness counted
after the timed interval consumed every result: expected, completed, errors, retries,
and a digest of the checked output. Then decide each comparison with:

```sh
python3 <this-skill>/scripts/perf_compare.py record.json
```

It runs nothing. A side that completed less than asked, errored, retried, or produced
different output makes the pair not comparable; a side with a missing count leaves the
work unverified. Only then is a gap faster or slower when it exceeds both spreads, or
within noise. Its verdict is the decision; the record shows only what the harness
counted, so first read the timer and counters as step 1 says. Exit 0 means every pair
is faster, 1 a slower, not comparable or unverified pair, 3 within noise, and 2 an
invalid record.

For measurement only, stop at the verdict. Apply this table only to your own
experimental edits:

| Result | Action |
| --- | --- |
| Improvement exceeds noise and meets the per-change threshold, tests green | Keep |
| Worse, below that threshold, within noise, inconclusive or a failing test | Revert |

A neutral change is a revert: kept, it is complexity that never paid for itself.
An improvement that drops work the product needs — a validation, a required
freshness, a load-bearing `await` — is a regression.

Log every attempt, kept and reverted, as idea, baseline to result, verdict, and
reason, in the report. When a dead idea could plausibly be retried later, also add
one line to the repository's existing performance notes, never a second log beside
them, so it is not retried blind.

## Hillclimb: repeat the loop toward a target

When the user wants sustained improvement of one metric rather than one fix, repeat
steps 3 and 4 as a hillclimb, under these extra rules:

- Before starting, agree on the metric, direction of improvement, cumulative
  target, minimum worthwhile gain per attempt and attempt budget. Choose a
  workload that reproduces the complaint; otherwise fix the reproduction first.
- Freeze the harness: one command that prints the metric as a median of enough runs,
  the count of work done, and the error count. Show it separates a case that should be
  slow from one that should be fast, then do not change it, the workload, or the target
  during the run. Record the baseline and a green run of the tests that must keep
  passing.
- Each attempt names one mechanism ("move the config parse off the startup path"),
  not "try caching". Try the cheapest kind first: stop doing work nothing uses, then do
  it once, less, later, concurrently, and only then cheaper.
- Apply step 4 against the last accepted result, not the original baseline.
  Keep a qualifying step even if the cumulative target is still out of reach.
  Revert only that attempt's edits on rejection. Log the result either way.
- Commit an accepted attempt only when the user asked for commits; otherwise keep each
  as a separate, reviewable change in the working tree or report it.
- On a run of rejections, re-read the profile and try another kind of change before
  stopping. Stop on a confirmed target against the original baseline, exhausted
  budget or no credible next hypothesis. Say which; never relax the target.

Report the metric and target, baseline to final with the change in percent, attempts
kept and reverted, each kept change in one line, and the next idea worth trying.

## 5. Guard

Protect the metric that justified the work with a repeatable budget check that
compares a median or trend, so normal variance does not make it flaky. When it
fires, start again from a fresh baseline.
