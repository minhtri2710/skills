---
name: diagnosis
description: "Find what a running system is doing wrong. Use when something is broken, throwing, flaky, or misbehaving and the error does not show the cause; to triage a new bug report as a duplicate by cause, already fixed, or a regression of a closed issue; for latency, load-time, throughput, query, bundle, or Core Web Vitals problems or a suspected performance regression; to measure a speedup, compare performance under load, or hillclimb one metric toward a target; to read a CPU profile, heap snapshot, trace, or thread dump, live or captured; or when adding logging, metrics, or tracing to an endpoint, worker, job, or external call, or after an incident existing signals could not explain. Do not use when the fix is evident from the message, for speculative optimization, or for alert routing and dashboards."
---

# Diagnosis

Five branches, each a complete contract. Match the work to a row (more than one can
match), read that branch's file in full before acting, and follow it. When no row
matches, this skill does not apply. After a context compaction, read the branch file
again before continuing: compaction can keep this file and drop the branch file.

In a branch file, "this skill" means that branch, a branch named there is a row of this
table, and `<this-skill>` in a command is this skill's directory.

| Branch | Use it when | Read |
| --- | --- | --- |
| `bug-diagnosis` | Diagnose a hard bug by building a red-capable feedback loop before forming any theory. Use when something is broken, throwing, flaky, or misbehaving and the cause is not already obvious from the error. Do not use for a failure whose fix is evident from the message, for a slow path that already has a measurement (performance-verification), or to check whether an existing fix works (existing-fix-verification, `verification` skill). | `references/bug-diagnosis.md`; it uses `scripts/hitl-loop.sh` |
| `issue-intake` | Classify a newly reported problem before fixing it: duplicate by cause, related but unverified, already fixed, fixed in a later version, confirmed or possible regression of a closed issue, new bug, ambiguous, or not a bug, each with evidence, taking no tracker action. Use for triaging a bug report or issue, "is this a duplicate", "wasn't this fixed already", or "did this come back". Do not use to find the cause of a confirmed new bug (bug-diagnosis), or to prove a specific fix works (existing-fix-verification, `verification` skill). | `references/issue-intake.md` |
| `performance-verification` | Measure a speedup or compare alternatives under load, or improve a measured problem through a measure, fix, re-measure, keep-or-revert loop, once or as a hillclimb toward a target. Use when a latency, load-time, throughput, query, bundle, or Core Web Vitals problem is reported or budgeted, or a change is suspected of a performance regression. Do not use for speculative optimization without evidence of a problem, or for a fault with no measurement yet whose cause is unknown; that is bug-diagnosis. | `references/performance-verification.md`; it uses `scripts/perf_compare.py` |
| `telemetry-questions-first` | Instrument a code path starting from the questions on-call will ask, map each log, metric, and span to one of them, and prove the telemetry works by diagnosing an induced failure from it alone. Use when adding logging, metrics, or tracing to a new endpoint, worker, job, or external call, or when an incident showed the existing signals could not answer what happened. Do not use for alert routing, paging policy, or dashboards without a question behind them. | `references/telemetry-questions-first.md` |
| `runtime-forensics` | Explain what a process is doing from a CPU profile, heap snapshot, trace, or thread dump, either captured now from a named live process with permission or read from an existing artifact, and map the cause to source. Use for a spinning, leaking, hanging, or stalling process, or "what does this profile or heap dump show". Do not use to fix the cause (bug-diagnosis or performance-verification), or for a fault with no process or artifact to examine. | `references/runtime-forensics.md` |
