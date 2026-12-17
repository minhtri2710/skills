# Adversarial Review

Try to break a named change or design in its ordinary behavior, and report only what a
run proved as a finding. Separate plausible risks and blocked checks from
confirmed failures. This branch changes no product code and fixes nothing.

## 1. Frame

The scope is what the user names; otherwise the branch diff from its merge base,
through the working tree. State the intent in a few sentences, from the user's
words, the commits, the issue or plan, and the tests; ask when two readings would
lead to different findings. The intent is what a finding must contradict: behavior
the intent does not promise is not a finding.

Complete when the scope and the intent are written down.

## 2. Attack

List the ways the change could break its intent, then run the cheapest check that
would show each. Look first where ordinary use differs from the author's test cases:

- inputs at and past their bounds: empty, one, many, the largest allowed, duplicates,
  wrong order, Unicode, time zones and clock edges;
- state: a repeat, a retry after a partial failure, an interrupted run, a stale cache,
  two callers at once;
- the environment: a missing file, a slow or failing dependency, a full disk, a
  read-only directory, another platform the project supports;
- callers and data the diff did not touch but that reach the changed code.

Run each against the real code: a failing test, a reproduction script, or a command
on the built program. Use an isolated copy of the exact change, including
in-scope local edits. Inspect test setup first. Contain writes and resource
use in disposable fixtures. Never fill a real disk, exercise shared state or
assume tests have permission to use credentials or the network. If isolation
is unavailable, report the blocked check. A prototype can refute a design
assumption, not establish a production failure.

When the user asks for several reviewers, give each the scope, the intent, and this
section; findings from one reviewer survive only by step 3.

Complete when each listed way has a run, or a stated reason it could not be run.

## 3. Verify

Rerun each candidate's command from fresh fixtures on the same revision. Keep
it as confirmed only when the failure repeats and violates the intent. Merge
findings with one root cause. Exclude style opinions and speculative changes.

## Report

For each verified finding give intent, command, observed and expected result,
and cause location when known. Redact sensitive inputs and outputs. Separately
list checks that passed, blocked coverage and concrete risks that did not
reproduce, with the observation that would settle each. "No verified findings"
is a valid result, not a guarantee.

## Neighbours

- Downstream consumers of a change and one or two critical assumptions:
  `/change-impact-review`.
- Whether the change built what its spec asks: `spec-conformance-review`.
- Security boundaries and attacker-controlled input: the `security` skill or a
  security audit; this branch does not probe for exploits.
- A failure already seen whose cause is unknown: `bug-diagnosis` (`diagnosis`
  skill).
