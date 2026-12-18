# Agent Skills

Each skill is a set of instructions a coding agent can load for one task or for a few related ones. Use the catalog to choose one. A skill with one task gives its steps, prerequisites, and limits in its linked `SKILL.md`; a skill with branches uses `SKILL.md` to choose the branch, and the branch file gives them.

## Use a skill

The installation unit is the **whole skill directory**, not just `SKILL.md`. For example, `diagnosis` includes a [script for reproductions that need a human](skills/diagnosis/scripts/hitl-loop.sh). A skill may also carry references, templates, or agent metadata.

In Claude Code, a personal copy of that skill lives at `~/.claude/skills/diagnosis/`; a project copy lives at `.claude/skills/diagnosis/`. Either directory can be a symlink to `skills/diagnosis/` in this checkout. See the [Claude Code skills guide](https://code.claude.com/docs/en/skills) for installation and invocation.

Try `/diagnosis Export sometimes returns an empty CSV`. Claude can also select most skills from the request. A leading `/` in the catalog marks a skill **you must invoke by name** (`disable-model-invocation: true`).

[`repo-refresh` defaults to a read-only audit](skills/repo-refresh/SKILL.md#invocation-and-mode). Use `/repo-refresh apply <repo> <scope>` to request cleanup; the scope can be in any language. A [Paseo delivery or review](skills/paseo-delivery-workflow/references/supervisor-and-lead.md#delivery-and-review-preflight) requires a connected daemon; a status request does not start a Watcher.

## Standalone skills

A skill with branches covers a few related tasks; [Branches](#branches) lists them.

### Plan and design

| Skill | Use it to |
| --- | --- |
| [`design`](skills/design/SKILL.md) | Reframe a problem, design a domain model, API or module, question a mechanism or system premise, build a disposable prototype or probe, or compare competing solutions. |
| [`planning`](skills/planning/SKILL.md) | Plan work before it starts: resolve open questions with the user, split a requirement into modules, plan one change risk-first, chart a large effort, and record terms and decisions. |

### Implement and diagnose

| Skill | Use it to |
| --- | --- |
| [`diagnosis`](skills/diagnosis/SKILL.md) | Triage or reproduce a bug, analyze a trace or live process, improve measured performance, or add telemetry for on-call questions. |
| [`frontend`](skills/frontend/SKILL.md) | Build or review a web UI and its motion, stress it with real-world data, or compare renderings for visual parity. |
| [`human-step-wizard`](skills/human-step-wizard/SKILL.md) | Generate a resumable Bash wizard for steps only a person can perform. |
| [`understanding`](skills/understanding/SKILL.md) | Explain how code works from the code and why it is built that way from its history, at the reader's level. |
| [`migration`](skills/migration/SKILL.md) | Port code to another language, runtime, or framework while preserving what callers can observe, or check a framework or library API against official sources for the installed version. |
| [`/untangle-codebase`](skills/untangle-codebase/SKILL.md) | Restructure code so a requirement change lands in one place without changing behavior. |

### Review and verify

| Skill | Use it to |
| --- | --- |
| [`/change-impact-review`](skills/change-impact-review/SKILL.md) | Trace a concrete change past direct callers and check its critical assumptions on the real code path. |
| [`formal-verification`](skills/formal-verification/SKILL.md) | Check a stated property over every case in a scope with a model checker, solver, or proof assistant, and keep such checks in line with changed code. |
| [`verification`](skills/verification/SKILL.md) | Work test-first, audit proof, maintain project verification, challenge a change, compare it with its spec, check that a fix fixes its symptom, or check PR readiness. |

### Safety and quality checks

| Skill | Use it to |
| --- | --- |
| [`destructive-guard`](skills/destructive-guard/SKILL.md) | Prove what a delete, move, overwrite, or provider-side removal will hit before it runs. |
| [`quality-floor`](skills/quality-floor/SKILL.md) | Record enforceable quality constraints, flag diffs that weaken them, and decide which checks belong in pre-commit, pre-push, or CI. |
| [`security`](skills/security/SKILL.md) | Harden a project: a local security baseline, dependency intake and advisory triage, and limits on what model output and model-accessible tools can do. |

### Agent work and documentation

| Skill | Use it to |
| --- | --- |
| [`agent-delivery-workflow`](skills/agent-delivery-workflow/SKILL.md) | Coordinate a bounded delivery or review in Herdr, Rex, or herdr core (`hc`). |
| [`context-boundary-routing`](skills/context-boundary-routing/SKILL.md) | Decide at a phase boundary whether to continue, clear context, hand off, delegate, or compact; pause work for later, then pick it up and catch the user up. |
| [`docs`](skills/docs/SKILL.md) | Write what a project keeps: agent instructions, human-facing Markdown reconciled with its sources, pull request descriptions, and prompts. |
| [`jev`](skills/jev/SKILL.md) | Get an optional advisory judgment on a finding or decision; it never grants approval. |
| [`paseo-delivery-workflow`](skills/paseo-delivery-workflow/SKILL.md) | Coordinate a delivery or an exact-commit review by agents running in Paseo. |
| [`/instruction-audit`](skills/instruction-audit/SKILL.md) | Audit individual instructions for enforcement, redundancy and judgement. Measure their effect in blinded trials only when authorized. |
| [`/repo-refresh`](skills/repo-refresh/SKILL.md) | Audit stale repository material, apply explicitly requested cleanup, or verify an earlier pass. |
| [`/session-retro`](skills/session-retro/SKILL.md) | Trace problems in named sessions, or repeated corrections in a repository's history, to lasting causes and propose one change per cause. |

## Branches

Each branch has its own file; its skill's `SKILL.md` chooses among them.

| Skill | Branch | Use it to |
| --- | --- | --- |
| `design` | [`domain-model-design`](skills/design/references/domain-model-design.md) | Model facts, owners, legal transitions and invariants under competing writes and retries. |
| `design` | [`api-contract-design`](skills/design/references/api-contract-design.md) | Define an HTTP or RPC contract, including validation, errors, pagination, and safe retries. |
| `design` | [`deep-module-design`](skills/design/references/deep-module-design.md) | Design an in-process interface or seam that hides complexity from its callers. |
| `design` | [`architecture-premise-audit`](skills/design/references/architecture-premise-audit.md) | Check whether a whole project is built around the right kind of system. |
| `design` | [`decision-premise-check`](skills/design/references/decision-premise-check.md) | Judge whether one named design mechanism is necessary, with the simplest alternative and a reversal condition; the premise audit reuses it per candidate. |
| `design` | [`throwaway-prototype`](skills/design/references/throwaway-prototype.md) | Answer one design question with a disposable logic demo, alternative UI layouts, or an isolated probe of an installed dependency's behavior. |
| `design` | [`problem-reframing`](skills/design/references/problem-reframing.md) | Name the established problem behind a description, its vocabulary and neighbouring fields, and rewrite the description. |
| `design` | [`solution-comparison`](skills/design/references/solution-comparison.md) | With consent and a budget, build competing solutions in isolation, judge them on a frozen rubric, and integrate selectively. |
| `planning` | [`design-grilling`](skills/planning/references/design-grilling.md) | Interview the user to resolve open design questions before writing a spec or code. |
| `planning` | [`capability-map`](skills/planning/references/capability-map.md) | Split one requirement into independently testable modules and order their dependencies. |
| `planning` | [`effort-charting`](skills/planning/references/effort-charting.md) | Map open decisions in a large effort, then split the agreed spec into deliverable slices. |
| `planning` | [`change-plan`](skills/planning/references/change-plan.md) | Plan one change from its consumer-visible target, riskiest unknowns first, in verifiable steps that delete what they obsolete. |
| `planning` | [`decision-record-discipline`](skills/planning/references/decision-record-discipline.md) | Record project terms, consequential decisions, and durable reasons for rejecting a proposal. |
| `diagnosis` | [`bug-diagnosis`](skills/diagnosis/references/bug-diagnosis.md) | Reproduce a hard bug with a repeatable pass/fail signal before testing causes. |
| `diagnosis` | [`issue-intake`](skills/diagnosis/references/issue-intake.md) | Classify a new bug report as a duplicate by cause, related, already fixed, a confirmed or possible regression, new, or ambiguous, with evidence and no tracker action. |
| `diagnosis` | [`performance-verification`](skills/diagnosis/references/performance-verification.md) | Compare performance on equivalent work and keep a fix only if its gain beats the noise, once or as a hillclimb toward a target. |
| `diagnosis` | [`telemetry-questions-first`](skills/diagnosis/references/telemetry-questions-first.md) | Add logs, metrics, and traces that answer specific on-call questions. |
| `diagnosis` | [`runtime-forensics`](skills/diagnosis/references/runtime-forensics.md) | Explain a spinning, leaking, or hanging process from a live capture taken with permission or an existing artifact, mapped to source. |
| `frontend` | [`frontend-design`](skills/frontend/references/frontend-design.md) | Build a UI change and verify its layout, states, and interactions in the rendered result. |
| `frontend` | [`motion-design`](skills/frontend/references/motion-design.md) | Build web motion and gestures that pass a frequency and purpose gate, with shared timing values. |
| `frontend` | [`motion-review`](skills/frontend/references/motion-review.md) | Report motion that is built wrong, missing, or unneeded, and remove motion on request. |
| `frontend` | [`worst-case-data-review`](skills/frontend/references/worst-case-data-review.md) | Review an existing UI with extreme but admissible data and report what breaks. |
| `frontend` | [`visual-parity`](skills/frontend/references/visual-parity.md) | Compare web renderings or verify a migration by image diff against a frozen baseline. |
| `migration` | [`behavior-preserving-port`](skills/migration/references/behavior-preserving-port.md) | Move code to another language, runtime, or framework while preserving what callers can observe. |
| `migration` | [`source-grounded-implementation`](skills/migration/references/source-grounded-implementation.md) | Check a framework or library API against official sources for the installed version. |
| `verification` | [`test-first-seams`](skills/verification/references/test-first-seams.md) | Build behavior in red-green slices through agreed public interfaces. |
| `verification` | [`test-proof-debt-audit`](skills/verification/references/test-proof-debt-audit.md) | Check what a named test or gate actually proves, or identify redundant tests in a named set. |
| `verification` | [`verification-skill-lifecycle`](skills/verification/references/verification-skill-lifecycle.md) | Create or maintain a project-local verification skill that maps features to real user routes and evidence. |
| `verification` | [`spec-conformance-review`](skills/verification/references/spec-conformance-review.md) | Compare a change with its named spec and cite the requirement behind each finding. |
| `verification` | [`adversarial-review`](skills/verification/references/adversarial-review.md) | Try to break a change in ordinary use and separate reproducible failures from unverified risks. |
| `verification` | [`pr-readiness`](skills/verification/references/pr-readiness.md) | Snapshot, read-only, whether a PR or stack can merge at its current head, and triage each unresolved review or bot thread with the proof its action needs. |
| `verification` | [`existing-fix-verification`](skills/verification/references/existing-fix-verification.md) | Run one reproduction on the unfixed baseline and the exact fixed revision, repeated when flaky, and report fixed, not fixed, regression, or inconclusive. |
| `formal-verification` | [`formal-property-check`](skills/formal-verification/references/formal-property-check.md) | Check one property with the cheapest fitting tool, show the check can fail, and report the result in the code's words. |
| `formal-verification` | [`formal-check-maintenance`](skills/formal-verification/references/formal-check-maintenance.md) | Bring an existing model, harness, or proof back in line with changed code and classify each check. |
| `destructive-guard` | [`destructive-path-guard`](skills/destructive-guard/references/destructive-path-guard.md) | Prove containment and ownership before deleting, moving, or overwriting a computed path. |
| `destructive-guard` | [`destructive-scope-guard`](skills/destructive-guard/references/destructive-scope-guard.md) | Verify tenancy, identity, inventory, and consent before removing provider-held resources. |
| `quality-floor` | [`quality-floor`](skills/quality-floor/references/quality-floor.md) | Record enforceable quality constraints and flag diffs that weaken them. |
| `quality-floor` | [`devops-pipeline`](skills/quality-floor/references/devops-pipeline.md) | Decide which existing checks belong in pre-commit, pre-push, or CI. |
| `security` | [`security-setup`](skills/security/references/security-setup.md) | Design an offline-capable local security baseline; gate implementation and any CI mirror separately. |
| `security` | [`dependency-intake-audit`](skills/security/references/dependency-intake-audit.md) | Evaluate a package, control install scripts, and triage advisories by reachability. |
| `security` | [`llm-trust-boundary`](skills/security/references/llm-trust-boundary.md) | Constrain what retrieved text, model output, and model-accessible tools can do. |
| `docs` | [`agent-doc-writing`](skills/docs/references/agent-doc-writing.md) | Write or prune instructions an agent reads: skills, agent rules, and their references. |
| `docs` | [`doc-manager`](skills/docs/references/doc-manager.md) | Reconcile human-facing Markdown with its sources and validate operational steps without performing them. |
| `docs` | [`pr-body`](skills/docs/references/pr-body.md) | Write a pull request description covering the change, merge risk, and observed evidence. |
| `docs` | [`prompt-leverage`](skills/docs/references/prompt-leverage.md) | Turn a raw prompt into instructions with an explicit output and stopping condition. |

## Repository checks and hooks

The [repository checks](AGENTS.md#checks) are the CI of record. The [Claude Code hooks](hooks/README.md) are separate from the skills and are installed manually.

[Skill evals](evals/README.md) are opt-in: versioned routing cases and behavior cases graded by forbidden actions, answer keys and blind human review, and a grader that scores recorded agent runs, from Claude Code or any runner using its observation format, and describes the difference between two arms. They call no model, so producing the runs is up to you. [Formal checks](formal/README.md) explore real repository behavior exhaustively within stated bounds, with negative controls.

See the [license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) for reuse and attribution.
