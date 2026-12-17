---
name: design
description: "Design decisions, new or existing. Use for HTTP or RPC endpoints and request/response types between frontend, backend, or services, including error format, pagination, or idempotent retried writes; a module's interface, seams, or deepening opportunities; an explicit audit of whether a project is the right kind of system; whether one named mechanism (a queue, cache, service split, or layer), existing or proposed, is really necessary from first principles; or a throwaway prototype answering one design question (state machine, data shape, API surface, screen). Do not use to build the real feature or for an ordinary architecture review."
---

# Design

Five branches, each a complete contract. Match the work to a row (more than one can
match), read that branch's file in full before acting, and follow it. When no row
matches, this skill does not apply. After a context compaction, read the branch file
again before continuing: compaction can keep this file and drop the branch file.

In a branch file, "this skill" means that branch, a branch named there is a row of this
table, and `<this-skill>` in a command is this skill's directory.

| Branch | Use it when | Read |
| --- | --- | --- |
| `api-contract-design` | Design the contract of an HTTP or RPC API before implementing it: resource shape, one error format, boundary validation, pagination, naming, and correct idempotency for state-changing calls. Use when creating or reshaping endpoints, defining the request and response types between a frontend and a backend or between services, or when retries, duplicates, or timeouts on a write need a deliberate answer. Do not use for an in-process module interface; that is a seam question. | `references/api-contract-design.md` |
| `deep-module-design` | Design or deepen a module's interface and seam placement using the deep-module vocabulary. Use when the user wants to design a module interface, decide where a seam goes, find deepening opportunities in a named area, or compare alternative interfaces. Do not use for a whole-project archetype audit. | `references/deep-module-design.md` |
| `architecture-premise-audit` | Audit a whole project for a possibly wrong system archetype by deriving expected product capabilities before trusting repository vocabulary. Use only for an explicitly requested broad premise audit, not ordinary architecture review or one named mechanism; that is decision-premise-check. | `references/architecture-premise-audit.md`; it uses `references/architecture-premise-audit-structural-antipatterns.md` |
| `decision-premise-check` | Judge, read-only, whether one named design mechanism, existing or proposed, is necessary from first principles: the need stated without the mechanism, evidence versus assumption, the simplest alternative without it, and a recommendation with its reversal condition. Use for questions like "do we really need a queue for exports?" or "why keep this cache?". Do not use for a module interface or seam placement, a whole-project audit, an interview to settle requirements, or an ordinary architecture review. | `references/decision-premise-check.md` |
| `throwaway-prototype` | Build throwaway code that answers one design question, either a single-file HTML demo that drives a state model or several structurally different UI variants on one route. Use when the user wants to feel out whether a state machine, data shape, or API surface holds up, or to see a few options for what a screen should look like, before committing to an implementation. Do not use to build the real feature, to test production code, or to design or polish the real UI of an existing screen. | `references/throwaway-prototype.md` |
