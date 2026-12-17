# Formal Property Check

Check one property over every case in a stated scope, and hand over a result that the
user can trust without reading the verification language.

## 1. State the property

Write the property and the harm of breaking it in one plain sentence each, in the
code's nouns: "a lease is never held by two workers at once; if it is, both write the
same row". Cite the code that makes the promise: the function, the lock, the state
field, the doc comment, or the test. When the user named no property, choose the
promise whose break harms users most and that tests reach least, not the easiest one,
and say why. Ask the user only for what the code cannot show, such as which outcome
is intended.

For a design without code, cite the specification instead throughout. Check
its internal consistency; implementation replay and product findings do not
apply. The step ends with the property, harm and source.

## 2. Choose the tool

Pick the tool from the question, with `formal-tools.md`, "Choose the tool". Prefer
one that is installed, or that the project's developers can install and run. Check
that it runs here (`--version`) before writing anything for it. When the right tool
is not installed, say so, name the install, and ask; meanwhile check what an installed
tool can check, and label the result with that narrower scope. When no verifier runs
on the code's language, test the real code with generated inputs instead of checking
a hand model of a function.

The step is complete when the tool, its version, and the reason for it are recorded,
or the check is reported as blocked.

## 3. Model or harness

Build the smallest model or harness that keeps what the property depends on:

- Every part points to code a reviewer can open; names come from the repository.
- What the check treats as one indivisible step is one indivisible step in the code: a
  read and a write that a lock does not cover are two steps.
- Every bound is written down with the reason it is enough (`formal-tools.md`,
  "Bounds"), and every assumption, such as a fair scheduler or a trusted library, is
  listed.

The step is complete when each action, variable, and assumption of the model has a
code citation or a stated reason.

## 4. Run it, and show it can fail

A check can fail to protect the code in two separate ways, and each needs its own
evidence.

- **Sensitivity.** Run the check and record the command, version, exit status, and
  result line. Then break the model or harness itself, in an isolated copy, the way
  the property guards against: remove the guard, split the atomic step, reorder two
  steps, widen a range. Run the same command; it must reject the broken copy with a
  counterexample for the guarded reason. A check that still passes is vacuous: fix the
  model or the property, never the broken copy. Keep the original untouched.
- **Correspondence.** A model written by hand beside the code does not read the code,
  so no edit to the code can make it fail. Check correspondence separately: walk each
  action and variable to its code citation, and replay one passing trace and, when one
  exists, the counterexample against the real code, in a test or a reproduction. Only
  a verifier that runs on the code itself (CBMC, Kani, Dafny, an SMT encoding generated
  from the code) sees code edits directly; for it, the sensitivity check can break a
  scratch copy of the code.

A proof audit is not a pair of runs. Its evidence is the axiom list, the absence of
`sorry`, the statement read against what the code promises, and a wrong
implementation that the statement rejects (`formal-tools.md`, "Lean").

A tool error, `unknown`, a timeout, or a run stopped at a limit is no result: report
it as blocked or incomplete, never as a pass or a finding.

The step is complete when sensitivity and correspondence each have recorded evidence,
or the gap is named in the report.

## 5. Read the result

- **Counterexample:** report the trace or input and harm. An impossible step
  indicates a model mismatch; an unavailable replay leaves a product claim
  unconfirmed. Only report a product bug if the whole sequence reproduces
  the violation. Cite each step in the code. A failed proof is not a trace.
- **Pass:** state exactly what passed: the property, the bounds, the assumptions, and
  what the model leaves out.
- When a picture helps, draw it from the checker's output, not from the spec text
  (`formal-tools.md`, "Charts from checker output").

## 6. Leave a lasting check, when asked

When the user wants the check kept, put it where the project keeps its checks, with
one command that runs it, a pinned tool version, and a short record beside it:

- the property and the harm, in plain words;
- the files and functions it covers;
- the tool, version, command, bounds, and assumptions;
- the negative control and how to repeat it;
- the commit at which the check was last confirmed to describe the code.

When the project has a verification skill, add the check to it; otherwise ask whether
to create a project-local skill for it. Follow the record once as the next agent
would, including the applicable checks in step 4. An untried record is a draft.

## Report

Give the property and harm, the tool, version, and why it was chosen, the exact
commands and results, the sensitivity and correspondence evidence, any finding as
code steps, the bounds and assumptions, what is not covered, and every tool path that
could not run here. Never report a check of a tool that did not run as passed.
