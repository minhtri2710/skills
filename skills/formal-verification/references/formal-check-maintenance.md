# Formal Check Maintenance

A check that passes while it describes code that no longer exists looks like a proof
and is not one. A model written beside the code cannot notice that the code changed;
only reading the changes can. This branch brings each existing check back in line
with the code.

Editing needs the user's request. When the user asked whether checks are still true,
or for an audit, stay read-only: run, read, and report what would change. When asked
to update, edit only the verification (models, harnesses, properties, proofs, and
their record), never product code.

Each check gets one sync outcome:

- **in sync**: the existing check describes the current code;
- **updated**: an authorized edit restored that correspondence;
- **stale**: a known mismatch remains;
- **unconfirmed**: evidence is insufficient to establish correspondence.

Report execution separately: pass, counterexample, proof gap, or blocked
(including tool errors, limits and unknown results). A stale check can pass;
a faithful one can expose a bug. Report a product finding only when a
counterexample from a faithful check replays against the implementation.

## Pass

1. **Find the checks.** Read the record of each check (property, covered code, tool,
   version, command, bounds, assumptions, negative control, last confirmed commit).
   Find unrecorded checks by what they are: model, harness, or proof files and the
   commands that run them. When no record names a confirmed commit, use the last
   verification edit as a search hint, not proof of prior agreement. Reconstruct
   the mapping from current sources or report it unconfirmed. When no check exists, stop
   and point to the `formal-property-check` row. Complete when every check has a
   record or a stated gap.
2. **Run each as it is.** Run before changing anything and record the result. A pass
   only says the old description still holds; do not judge a failure yet.
3. **Read every change to covered code** from the confirmed commit to now, including
   code that moved or was renamed, and new code that writes the guarded state. Put each
   change in one class:
   - **no effect**: it changes nothing the verification describes; check this against
     the model, not the commit message;
   - **shape changed**: an atomic step split, a branch added or removed, a guard moved,
     a new path to the guarded state, a new value range; the model must change;
   - **promise changed on purpose**: the code now promises something else, and the
     change says so in a doc comment, test, changelog, or commit message; the property
     must change, citing that evidence;
   - **promise may be broken**: the code changed and nothing says the promise did; a
     failure that follows is a bug candidate.
   Include uncommitted changes in scope. Complete when every relevant change
   is accounted for or the history gap is explicit.
4. **Update from the code, not from the result.** If a mismatch needs an edit
   during an audit, describe it and mark the check stale. When authorized, write the model
   change from the code before rerunning. Change a property only for a promise
   changed on purpose, and record the old wording, the new wording, and the evidence.
   Keep the bounds unless the change makes them wrong; report any bound you reduce.
5. **Rerun and judge.** After updates, rerun the check. Apply the sensitivity
   and correspondence checks in [formal-property-check.md](formal-property-check.md),
   step 4, including the separate treatment of proof audits. Replay a solver or
   model checker counterexample against the code. An impossible step indicates
   a modeling error; an unavailable replay leaves the risk unconfirmed. A replay
   counts only with the command run on the implementation and its output; a rerun
   of the model, or a replay someone reports without them, is unconfirmed.
   Cite the introducing commit only if established. A proof
   that no longer checks is not a counterexample: the proof needs repair, or the
   statement no longer holds, and only a disproof or a concrete failing input decides
   which.
6. **Update the record**, when edits are allowed: covered code, commands, version,
   bounds and assumptions. Advance the confirmed commit only for a faithful
   check run to a verdict on that exact committed code, never on a blocked
   run or a dirty snapshot. Follow the record once as the next agent would.

## Report

For each check give both outcomes, sources reviewed, changes needed or made
and why, evidence from runs and controls, and remaining gaps. Distinguish
model drift from confirmed product failures. Describe each failure in the
code's terms with its impact. Keep product fixes out of this change.
