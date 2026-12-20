# Deep Module Design

A deep module puts a lot of behavior behind a small interface at a clean seam,
testable through that interface. Depth gives callers leverage and maintainers
locality. Use the terms below exactly in every proposal.

## Vocabulary

- **Module**: anything with an interface and an implementation — function, class,
  package, or a slice spanning tiers.
- **Interface**: everything a caller must know to use the module correctly: types,
  invariants, ordering constraints, error modes, required configuration, and
  performance characteristics.
- **Depth**: behavior a caller or test can exercise per unit of interface learned.
  Shallow means the interface is nearly as complex as the implementation.
- **Seam**: the place where behavior can change without editing that place; where
  the interface lives. Choosing it is its own decision.
- **Adapter**: a concrete thing that fills an interface at a seam; a role, not a
  size.
- **Leverage**: capability callers gain per unit of interface.
- **Locality**: change, bugs, and verification concentrated in one place.

## Principles

- Depth belongs to the interface. A deep module may be built from small internal
  parts with internal seams its own tests use; those stay out of the interface.
- Deletion test: imagine deleting the module. If complexity vanishes, it was a
  pass-through; if it reappears across callers, it earns its keep. This is a
  locality heuristic for the shape of code that exists. Whether the mechanism
  should exist at all, against the need and the simplest alternative, is
  decision-premise-check.
- The interface is the test surface. Needing to test past it means the module is
  the wrong shape.
- At each system boundary (CLI, config, network), parse and validate external
  input once and handle input errors there. Pass the resulting domain types
  inward. Internal functions trust those guarantees, not facts that can change
  after parsing.
- One adapter is a hypothetical seam; two adapters make it real. Add a port only
  when at least two adapters exist now, typically production and test.
- Trace a common call and a failure from the caller's side. Count the setup,
  ordering and recovery rules a caller must remember, not just the methods.
  Accept dependencies, return results rather than mutating arguments, and
  keep state as local as its lifetime permits.

## Deepening a cluster

Classify each dependency; the category decides how the deepened module is tested:

1. In-process (pure computation, in-memory state): merge and test through the new
   interface directly.
2. Local-substitutable (a local stand-in exists, such as PGLite or an in-memory
   filesystem): test with the stand-in running; the seam stays internal.
3. Remote but owned (your own services over a network): define a port at the seam,
   with a transport adapter for production and an in-memory adapter for tests.
4. True external (third-party services): inject the dependency as a port and give
   tests a mock adapter.

Remove redundant tests only once their replacements catch the same regressions.
Keep unique boundary checks: a mock behind the new interface cannot prove the
production adapter's serialization, transactions, or failure behavior.

When scanning a named area for candidates, weight files that recur in recent
`git log`, apply the deletion test to each suspect, read `CONTEXT.md` and ADRs
first, and surface a candidate that contradicts an ADR only when the friction
justifies reopening it. Also flag a cluster whose interface fails the code around
it: a caller relying on what the seam should hide, a helper split out for a test
while failures occur at its call sites, or a concept that must be assembled from
several shallow modules (low locality). For each candidate report the files, the
friction, the proposed change, the leverage and locality gained, how tests
change, and a strength of `strong`, `worth exploring`, or `speculative`. Propose
interfaces only after the user picks a candidate; settle its open decisions with
design-grilling (`planning` skill). When the user turns a candidate down, offer a decision record
under decision-record-discipline (`planning` skill) only if the reason passes its three-part gate, so
a later scan does not raise the same candidate.

## Design it twice

To compare interfaces for a chosen candidate, first write the constraints, the
dependency categories and a representative call in the project's domain terms.
Sketch two or three genuinely different interfaces against the same call, each
under a different constraint:

- minimize the interface to 1-3 entry points;
- maximize flexibility across use cases;
- make the most common caller trivial;
- design around ports and adapters for cross-seam dependencies, when relevant.

For each show invariants and error modes, the call, what hides behind the seam,
the dependency strategy and where leverage is thin. Compare depth, locality
and seam placement. If a novel design turns on a fact a sketch cannot settle,
name the smallest experiment that distinguishes the options. Recommend one
design and say which caller or constraint decided it.
