# Decision Premise Check

Judge whether one named design mechanism, existing or proposed, is necessary, for
example a queue, cache, service split, abstraction layer, or dependency. Work
read-only unless the user separately asks for changes. For the shape of a module or
seam, use deep-module-design. For an interview to settle requirements, use
design-grilling (`planning` skill).

For a whole-project audit, architecture-premise-audit runs the procedure below
on each serious candidate and uses the result in its own report instead of
producing a standalone reply.

## Procedure

1. **Name the mechanism and the need.** State the mechanism and the outcome an
   observer needs from the system, in words that do not mention the mechanism
   ("an export finishes without the request timing out", not "exports are
   queued"). When the need cannot be stated without the mechanism, that is the
   first finding.
2. **Split evidence from assumption.** List the facts that bear on the need, each
   with its source (code, config, load or incident data, a stated requirement).
   Mark each fact observed or assumed, then name the pivotal assumptions: those
   that, if false, make the mechanism unnecessary or insufficient.
3. **Test the simplest credible alternative.** If all current requirements
   had been known from the start, what is the simplest design that could meet
   them without this mechanism? Use what the system already has and
   test that design under the same constraints. If it fails, name the requirement,
   load, or limit that rules it out. Only if the mechanism is warranted but
   misplaced, compare keeping it where it is with moving it to the owner that
   has the information and controls the lifecycle.
4. **Compare what fails, moves, and costs.** For both designs, state what fails
   and how under the realistic stress, what responsibility moves to another
   owner (retries, ordering, state, monitoring, deployment), and the cost to
   build, to run, and to change later. For an existing mechanism, count the cost
   of removing it against the cost of keeping it; for a proposed one, the cost of
   adding it now against adding it when the pivotal assumption becomes true.
5. **Decide.** Recommend what the evidence supports for this mechanism, proposed
   or existing, for example adopt, add, keep, remove, replace, move to another
   owner, or use the alternative, with the evidence that carries it and the
   reversal condition: the observable change that would flip the recommendation.
   When one missing fact decides the verdict, name that fact and the cheapest
   check that would settle it instead of forcing a verdict.

## Standalone Output

Lead with one recommendation and its reversal condition, or one decisive
unknown and the cheapest check that would settle it. Support it with the need,
the pivotal assumptions and their evidence, and the alternative compared.
Judge the mechanism; do not plan or carry out the change.
