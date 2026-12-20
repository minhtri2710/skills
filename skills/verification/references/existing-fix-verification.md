# Existing Fix Verification

Decide whether a fix that already exists makes the original symptom go away, by running
the same reproduction against the unfixed baseline and the exact fixed revision. This
branch writes no fix, pushes and publishes nothing, and comments on no issue or pull
request. It reports.

## 1. Pin both revisions and the symptom

- **Fixed revision:** the full commit SHA, or the working tree described by its base SHA
  and the diff. Never a branch name; a branch moves.
- **Baseline:** the fix's parent commit, or the release where the symptom was reported.
  Record its SHA too.
- **Symptom:** quote the report: the observed output, error, or wrong value, and the
  steps or input that produced it. When the report gives no steps, derive them from
  the code the fix touches and say so.

Complete when both SHAs and the quoted symptom are written down.

## 2. Build one reproduction for both

Write one command that exercises the symptom on the route the user takes: the CLI,
the endpoint, the page, or the public function the report names. Do not use an
internal helper the fix happens to change. The command must print a pass/fail signal
that names the symptom, not just "did not crash".

Run both revisions from separate isolated checkouts (`git worktree add` into a
scratch directory, or a copy) with the same input, configuration, data, and versions.
Use no shared or production state, no credentials, and no network unless the user
approves that run. When the reproduction needs a real external service, report the
check as blocked and name what would unblock it.

Complete when the command runs on both checkouts.

## 3. Run paired and repeated

Run the baseline and the fixed revision alternately, the same number of times, as
pairs. Run once for a deterministic symptom. For a flaky symptom, agree the run budget
with the user first, then compare the two failure rates with their uncertainty rather
than counting to a fixed number. Zero failures in n fixed runs only bounds the fixed
rate below about 3/n (95%), assuming the runs are independent and representative trials of the symptom, so the claim needs a baseline rate clearly above that
bound. When the budget cannot separate the rates, the answer is inconclusive. Give
the rate and roughly how many runs would separate them, and do not spend more runs
without the user. Keep every run's output.

Alongside the reproduction, run the checks closest to what the fix touches (the
tests of the changed module, the route's other cases) on both revisions. A fix is
shown only by both: the symptom gone, and nothing nearby newly broken.

Classify each pair first. A pair that errored, timed out, or was blocked is
**inconclusive** and is never dropped to improve the result. Report the count of such
pairs. Rows are checked in order and exactly one applies. Regression rows come first, so
an observed regression is reported even when other pairs were blocked. Any blocked,
errored, or timed-out pair precludes **fixed** and **reduced**, whatever the usable pairs
show.

| Baseline | Fixed | Outcome |
| --- | --- | --- |
| any | fails in a new way, or a nearby check that passes on the baseline fails on the fixed revision | **regression**; report it whatever the symptom did |
| never reproduces | reproduces | **regression signal**: the fixed revision shows the symptom the baseline did not; report it, never "fixed" |
| never reproduces | never reproduces | **inconclusive**: the reproduction does not reach the symptom, so it cannot show a fix |
| any pair blocked, errored, or timed out, and no regression row applies | anything | **inconclusive**; name the blocked pairs and what would unblock them |
| reproduces on every run (deterministic) | never reproduces on every run | **fixed**, for this reproduction; one clean pair is enough and no rate separation is needed |
| reproduces | still reproduces at the same or a higher rate | **not fixed** |
| reproduces | reproduces, at a rate clearly lower and separated | **reproduces, reduced**: the fix helps but is **not a complete fix**; give both rates |
| reproduces | reproduces at a lower rate, but the rates are not separated | **inconclusive effect, still reproduces**; give both rates |
| flaky, reproduces | never reproduces, rates separated within the budget | **fixed**, for this reproduction |
| flaky, reproduces | never reproduces, rates not separated | **inconclusive**; zero failures only bounds the fixed rate |

A fixed revision that passes while the baseline also passes proves nothing about the
fix. Mixed or partly blocked pairs never add up to "fixed": report them as they are.
For a flaky symptom, report both failure counts with the runs made ("baseline 7/40,
fixed 0/40"), never a single word.

With every pair recorded, one CSV row per revision per pair (columns `test`, `pair`,
`revision`, `result`), apply the table with:

```sh
python3 <this-skill>/scripts/flaky_rates.py runs.csv   [--deterministic TEST]
```

It reads the record and runs nothing. Its outcome is the decision: report what it prints,
and explain it rather than re-deriving it. A result is `pass`, `fail` (the symptom),
`new-failure` (the fixed revision failed another way), or `error`, `timeout` or
`blocked`. Name a test `--deterministic` only when the symptom is known to reproduce
on every baseline run. Rates separate when their 95% Wilson intervals do not overlap.
The pairs-to-separate figure assumes the observed rates are the true ones, so it is an
estimate to put to the user, never a promise that that budget will decide. Nearby
checks are not in the CSV: a nearby check that newly fails is still a regression. Exit 0
means every test is fixed, 1 a regression, not fixed or reduced, 3 inconclusive, and
2 an invalid record.

Complete when every run is classified and the outcome follows from the table.

## Report

Give both SHAs, the quoted symptom, the reproduction command and the route it drives,
every run's result per revision, the nearby checks and their results on both, the
outcome, and what the reproduction did not cover:
other inputs, platforms, versions, or paths to the same symptom. When the outcome is
"fixed", say it holds for this reproduction on these revisions. When a check was
blocked, name the missing fact or permission.

## Neighbours

- Finding the cause of a symptom with no fix yet: `bug-diagnosis` (`diagnosis` skill).
- Writing the fix test-first: `test-first-seams`.
- Whether the change built what its issue or spec asks beyond the symptom:
  `spec-conformance-review`.
- Trying to break the fix in ordinary use: `adversarial-review`.
- A speed or memory improvement: `performance-verification` (`diagnosis` skill).
