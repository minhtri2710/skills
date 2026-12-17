---
name: design
description: "Design decisions, new or existing. Use for HTTP or RPC endpoints and request/response types between frontend, backend, or services, including error format, pagination, or idempotent retried writes; a domain model, data structure, invariants, state transitions, ownership or competing writes; a module's interface, seams, or deepening opportunities; an explicit audit of whether a project is the right kind of system; whether one named mechanism (a queue, cache, service split, or layer), existing or proposed, is really necessary from first principles; a throwaway prototype or probe answering one design question (state machine, data shape, API surface, screen, or how an installed library or runtime behaves); naming the established problem and vocabulary behind a description; or building and judging competing solutions against a fixed rubric. Do not use to build the real feature or for an ordinary architecture review."
---

# Design

Eight branches, each a complete contract. Match the work to a row (more than one can
match), read that branch's file in full before acting, and follow it. When no row
matches, this skill does not apply. After a context compaction, read the branch file
again before continuing: compaction can keep this file and drop the branch file.

When asked to reshape a design, read the affected contracts, callers and
examples. Sketch the smallest design that would fit if the requirement had been
there from the start. Compare extending today's design against that target.
Name what stays and why, what disappears, and the smallest verifiable cuts to
bring types, callers, tests, docs, examples and rationale into agreement.

For a mixed request, answer dependent questions in order. For "do we need this
layer, and what should its interface be?", run decision-premise-check first and
use deep-module-design only if the layer is warranted.

In a branch file, "this skill" means that branch, a branch named there is a row of this
table, and `<this-skill>` in a command is this skill's directory.

| Branch | Use it when | Read |
| --- | --- | --- |
| `domain-model-design` | Choose how to represent domain facts and enforce invariants. Use for data structures, legal states and transitions, authoritative owners, concurrent updates or recovery of interrupted work. For the wire contract use api-contract-design; for a module's callable surface use deep-module-design; for a runnable exploration use throwaway-prototype. | `references/domain-model-design.md` |
| `api-contract-design` | Design the contract of an HTTP or RPC API before implementing it: resource shape, one error format, boundary validation, pagination, naming, and correct idempotency for state-changing calls. Use when creating or reshaping endpoints, defining the request and response types between a frontend and a backend or between services, or when retries, duplicates, or timeouts on an API write need a deliberate answer. Do not use for an in-process module interface; that is a seam question. | `references/api-contract-design.md` |
| `deep-module-design` | Design or deepen a module's interface and seam placement using the deep-module vocabulary. Use when the user wants to design a module interface, decide where a seam goes, find deepening opportunities in a named area, or compare alternative interfaces. For whether the module should exist at all, use decision-premise-check. Do not use for a whole-project archetype audit. | `references/deep-module-design.md` |
| `architecture-premise-audit` | Audit a whole project for a possibly wrong system archetype by deriving expected product capabilities before trusting repository vocabulary. Use only for an explicitly requested broad premise audit, not ordinary architecture review or a question about one mechanism. | `references/architecture-premise-audit.md`; it uses `references/architecture-premise-audit-structural-antipatterns.md` and, for serious candidates, `references/decision-premise-check.md` |
| `decision-premise-check` | Judge, read-only, whether one named design mechanism, existing or proposed, is necessary from first principles. Recommend a decision with its reversal condition or identify the missing fact that would settle it. Use for questions like "do we really need a queue for exports?" or "why keep this cache?". Do not use for a module interface or seam placement, a whole-project audit, an interactive requirements interview (design-grilling, `planning` skill), or an ordinary architecture review. | `references/decision-premise-check.md` |
| `throwaway-prototype` | Build throwaway code that answers one design question: a single-file HTML demo that drives a state model, several structurally different UI variants on one route, or an isolated probe of how an installed library, runtime, or service behaves. Use when the user wants to feel out whether a state machine, data shape, or API surface holds up, to see a few options for what a screen should look like, or to test a design's assumption about a dependency before committing to an implementation. Do not use to build the real feature, to test production code, or to design or polish the real UI of an existing screen. | `references/throwaway-prototype.md` |
| `problem-reframing` | Name the established problem behind the user's description, with its vocabulary, neighbouring fields that solved the same shape of problem, and a rewritten description. Use for "what is this problem called", "what should I be asking for", or a request whose description could name more than one problem. Do not use to decide whether one mechanism is needed (decision-premise-check), for a whole-project audit, or for a requirements interview (design-grilling, `planning` skill). | `references/problem-reframing.md` |
| `solution-comparison` | Build two or more independent solutions to one task in isolation, judge them against a rubric frozen beforehand (optionally by a blinded judge), pick a base, port only what the others did measurably better, and reverify. Use when the user asks to compare competing implementations or designs built for real, or when one attempt would lock in an expensive shape that paper cannot judge, and only with consent to the candidate count and budget. Do not use for ordinary option sketches, which any design row gives in prose, or as a default fan-out. | `references/solution-comparison.md` |
