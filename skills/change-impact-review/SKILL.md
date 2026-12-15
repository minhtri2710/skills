---
name: change-impact-review
description: "Trace what a concrete code change could break beyond direct callers, then test one or two safety-critical assumptions on the real code path. Use for change impact, blast radius, or a bounded cross-boundary safety review. Do not use for whole-repository audits or API/module design."
disable-model-invocation: true
---

# Change Impact Review

Review one concrete change, not the repository in general. The goal is to find the downstream consumer or boundary a symbol search misses and challenge the small number of facts the safety conclusion depends on.

## Review

1. **Bound the change.** Read the diff and the owning implementation. State what behavior, input, ordering, or representation changed. Follow direct callers only far enough to identify downstream consumers; do not turn the review into a whole-repository audit.
2. **Choose one or two facts.** Name the safety-critical assumptions whose failure would change the outcome. Trace each through the relevant source: pinned dependency/version and local patches; scheduling or lifecycle ordering; API or wire representation; persisted storage and readers; and multi-hop or other-language consumers. Follow only applicable paths, cite source locations, and distinguish a consumer you found from one you did not find.
3. **Write the falsifier before the check.** For each fact, describe the concrete input, state, ordering, or boundary that would make the claim false. A generic concern such as “bad input” is not a falsifier. When the change spawns processes or touches the filesystem, test the candidate facts against these first: an exhausted resource (file descriptors, disk space), a file removed between two steps, a spawn that fails, a read-only or permission-denied directory, and, where the project supports Windows, its semantics (`EPERM` on a file pending deletion, a rename onto an existing directory). A change of this kind that was already approved still had three such faults, then a temporary-file cleaner fault, then file-descriptor exhaustion, each found by a later review round.
4. **Execute the real seam.** Run the smallest check that calls the production function/library at its installed version or drives the actual application route. Capture the exact command and result. For stateful checks, verify destinations first and use isolated, resettable fixtures. Start comparisons from equivalent independent state. Never write to shared state or send externally without explicit authorization for the exact target and effect. If isolation or permission is missing, stop and mark the claim unproven. A fixture, mock, static scan, or helper-only call is not proof of application integration. If the application route cannot be run, mark that claim unproven rather than substituting a synthetic equivalent.
5. **Report the boundary.** State the change and scope. For each selected fact, give its source, falsifier, exact command, function/version or route exercised, observed result, and what remains unproven. Separate confirmed risks from checked-and-cleared cases and unchecked paths. Name the cheapest relevant pre-merge check.

Keep scheduling, wire, storage, and dependency tracing proportional to the change: explain why an area applies, or why it does not. A search with no result is not proof that no consumer exists. Do not add a generic runner or invoke an automatic multi-model panel.

## Keep neighboring owners distinct

- `test-proof-debt-audit` (`verification` skill) evaluates a named claim's existing proof, including what a test observes and whether it should remain. This skill starts from a concrete change and follows its impact to consumers; it does not audit a test suite for proof debt.
- `source-grounded-implementation` (`migration` skill) owns official documentation and exact installed-version guidance for framework/library APIs. Use it for API-specific implementation choices; this skill checks version/source only when that dependency matters to the change's impact.
- `api-contract-design` (`design` skill) designs HTTP/RPC request, response, validation, error, pagination, and retry contracts. `deep-module-design` (`design` skill) designs in-process interfaces and seams. This skill traces a change across those contracts without taking over their design.
- Use `bug-diagnosis` (`diagnosis` skill) when the reported behavior is a hard-to-explain failure; use `test-first-seams` (`verification` skill) when the user asks for test-first implementation. This review does not replace either workflow.
