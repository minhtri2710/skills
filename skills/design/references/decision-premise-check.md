# Decision Premise Check

Judge whether one named design mechanism, existing or proposed, is necessary, for
example a queue, cache, service split, abstraction layer, or dependency. Work
read-only unless the user separately asks for changes. Take the mechanism as the
unit: a whole-project audit, a module interface, and an interview are other
branches.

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
3. **Test the simplest credible alternative.** Describe the simplest design
   that could meet the same need under the same constraints without the
   mechanism, using what the system already has, and test it against the need
   without assuming it works. When no alternative survives, say so and name the
   binding constraint: the requirement, load, or limit that rules each one out.
4. **Compare what fails, moves, and costs.** For both designs, state what fails
   and how under the realistic stress, what responsibility moves to another
   owner (retries, ordering, state, monitoring, deployment), and the cost to
   build, to run, and to change later. For an existing mechanism, count the cost
   of removing it against the cost of keeping it; for a proposed one, the cost of
   adding it now against adding it when the pivotal assumption becomes true.
5. **Decide.** Recommend what the evidence supports for this mechanism, proposed
   or existing, for example adopt, add, keep, remove, replace, or use the
   alternative, with the evidence that carries it and the reversal condition: the
   observable change that would flip the recommendation. When one missing fact
   decides the verdict, name that fact and the cheapest check that would settle it
   instead of forcing a verdict.

Step 5 is complete when the reply holds one recommendation, or one decisive
unknown with its check.

## Output

Lead with the recommendation or the decisive unknown. Then give only what
supports it: the need, the pivotal assumptions with their evidence, the
alternative compared, and the reversal condition. Say which requirement, if it
changed or were unknown, would change the answer.
