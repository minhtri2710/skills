# Formal Tools

How to choose a tool for a property, run it, and read what it says. Check every
command against the installed version's `--help` or documentation before relying on
it: flags change between releases.

## Choose the tool

| Question | Tool kind | Common choices |
| --- | --- | --- |
| Can steps of a design interleave, retry, or crash into a bad state? | Model checker over a small model of the design | TLA+ with TLC (default for any language), Apalache, Alloy |
| Does this code behave for every input up to a bound: overflow, memory safety, a data-structure invariant? | Verifier that runs on the code | CBMC (C), Kani (Rust), Dafny, Frama-C, SMT encoding with Z3 or cvc5 for a pure function |
| Is a small formula, constraint, or bit-level computation always true? | SMT solver | Z3, cvc5 |
| Must it hold at every size, where a bound is not enough? | Proof assistant | Lean 4, Coq/Rocq, Isabelle |
| No verifier runs on the language | Generated inputs against the real code | the project's property-based testing library (Hypothesis, fast-check, QuickCheck) |
| Small state space, no verifier, and the interleaving is the question | Exhaustive search that drives the real code | a short script in the project's language ("Exhaustive search over real code") |

Prefer the cheapest tool that answers the exact question. A model checker answers for
the model, not the code; a code-level verifier answers for the code within its bound;
a proof answers for every case, but only for the statement proved and with what it
trusts.

## Bounds

A bounded check covers only the stated limits: the number of processes, the queue length, the
loop unwinding, the integer width. Two workers can exhibit a lease conflict;
that alone does not rule out failures requiring three. Justify any claim
beyond the bound with a separate argument. Otherwise report a bounded search
and, within budget, vary the bound to see whether the result changes. Report a state-space or time limit that cut a run short as
incomplete, not as a pass.

## Exhaustive search over real code

When the states within a useful bound number in the thousands, a breadth-first search
can call the real functions instead of a model of them. Each state is the data the
property depends on. Each step is one action a caller can take, run through the
production code on scratch files or in memory, with clocks, git, and services stubbed.
Visit every reachable state once. Breadth-first order makes the first violation a
shortest trace. Print it as the steps a person would take.

Code edits reach the check directly, because it runs the code. The parts it does not
run (a scheduler, a caller's loop, a protocol in prose) are still a model: cite each
to its source. Prove sensitivity twice. Run a variant the property forbids, such as a
cursor the documentation rules out, and require a trace. Then replace one production
function with a broken copy in a test, and require the check to catch it. Print the
explored state count. A count that does not grow with the bound means the search
cannot reach the interesting states.

## SMT (Z3, cvc5)

Assert the preconditions and run `(check-sat)` once: it must print `sat`. An
`unsat` there means the preconditions contradict each other, and every later
`unsat` is vacuous. Then assert the negation of the property and run `(check-sat)`
again: `unsat` means no counterexample exists within the encoding; `sat` means one
exists; `unknown` or a timeout is no result, not a bug and not a pass. Ask for the
counterexample with `(get-model)` only after a `sat`, in a second run: after
`unsat` it is an error and Z3 exits 1. Read verdicts from the output lines; an error
line is a broken check, not a finding. Encode machine integers as bit-vectors
(`QF_BV`), not as mathematical integers, or overflow disappears from the check.

This check (run with Z3 5.5.0 as `z3 -in < FILE`) proves that a 32-bit unsigned
midpoint stays between `lo` and `hi`:

```smt2
(set-logic QF_BV)
(declare-const lo (_ BitVec 32))
(declare-const hi (_ BitVec 32))
(define-fun mid () (_ BitVec 32) (bvadd lo (bvudiv (bvsub hi lo) #x00000002)))
(assert (bvule lo hi))
(check-sat)
(assert (not (and (bvule lo mid) (bvule mid hi))))
(check-sat)
```

It prints `sat` then `unsat` and exits 0. The negative control defines `mid` as
`(bvudiv (bvadd lo hi) #x00000002)`: it prints `sat` then `sat`, and the same input
with `(get-model)` appended shows values where `lo + hi` wraps and `mid` falls
below `lo`.

## TLA+ and TLC

TLC needs a Java runtime and `tla2tools.jar`; run it as
`java -cp tla2tools.jar tlc2.TLC -config SPEC.cfg SPEC.tla` from the spec's directory.
Check `java -version` first: a `java` launcher can exist with no runtime behind it.

- Write `Next` as a disjunction of named actions, such as
  `Acquire(w) \/ Release(w) \/ Expire`, so that a trace names each step.
- Write state predicates as `INVARIANT` in the config, and liveness as a `PROPERTY`
  with the fairness it needs stated in the spec.
- A state with no next step is a deadlock to TLC, even when it is a valid end state.
  Add an explicit end action (`Done == phase = "closed" /\ UNCHANGED vars`) rather
  than switching deadlock checking off, which would also hide real deadlocks.
- Keep constants small and finite in the config (`CONSTANT Workers = {w1, w2}`).
  Use symmetry only for interchangeable processes in safety checks, not liveness.

Read the result: "Model checking completed. No error has been found." with the
distinct-state count is a pass within the constants. "Invariant X is violated" is
followed by a trace to the bad state; in the default breadth-first mode it is a
shortest one. "Temporal properties were violated" is followed by a lasso, a prefix and
a cycle that repeats forever, which need not be the shortest. Either trace is the
counterexample to replay against the code. A parse, semantic, or Java error, or a run
stopped by a state or time limit, is no result. A run with very few distinct states
often means the model cannot reach the interesting states: check that before trusting
a pass, for example with an invariant that should fail, such as "no worker ever holds
the lease".

## Lean

Check the project's `lean-toolchain` pin and run `lake build` (or
`lake env lean FILE.lean`) with that version. A clean build means each theorem is
proved from what it trusts, so read what it trusts before claiming anything:

- `#print axioms NAME` lists the axioms the theorem uses. `propext`,
  `Classical.choice`, and `Quot.sound` are standard. `sorryAx` means a gap: the
  theorem is not proved. `Lean.ofReduceBool` means it trusts compiled code through
  `native_decide`. Any project-declared `axiom` is an assumption to report.
- The build also warns "declaration uses 'sorry'"; a build with that warning is not a
  proof. A proof that fails to check is not a counterexample: the theorem may be true
  and the proof incomplete. Only a disproof, or a concrete input that a decision
  procedure such as `decide` evaluates to false, shows the statement is false.
- Read the statement, not the name. Exhibit an input on which the statement
  excludes a deliberately wrong implementation, or prove the negation for that
  variant. A failed tactic does not suffice. If a plainly wrong implementation
  satisfies it, the statement is too weak (a sort proven only to return a sorted list
  is satisfied by returning the empty list).
- Code-level trust: a theorem about a Lean model of a function says nothing about the
  production function unless the production code is that Lean code, or a stated
  refinement links them.

## Charts from checker output

Draw a requested state or proof diagram (for example, Mermaid) only from
what the checker produced: a TLC trace, or the state graph
that TLC can write as a DOT file (`-dump dot` in versions that support it; check
`-help`), or the proof structure the prover reports. A chart drawn from the spec text
shows what the writer believes, not what the checker explored.

- Label states and arrows with what the user sees or the code does ("lease held, write
  pending", "the renew call times out"), not variable or action names.
- Keep every state on a counterexample path and every state that breaks a rule; never
  merge states that break different rules.
- Aim for about 20 arrows: merge states that behave alike first, then hide steps that
  do not matter. Keep every shown state reachable from a start state, keep an exit
  from every state that can step, and list each hidden step in the report.
- For a proof, show the lemmas the theorem uses and mark each `sorry`, custom axiom,
  and native-code step.
