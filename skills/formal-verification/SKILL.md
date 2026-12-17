---
name: formal-verification
description: "Check a stated property over every case in a scope with a model checker, SMT solver, code-level verifier, or proof assistant: model-check a race, retry, or state machine (TLA+ and TLC), prove an invariant or a theorem (Lean), verify code for all inputs up to a bound, or judge what a proof actually trusts. Also bring an existing model, harness, or proof back in line after the code it covers changed. Do not use for ordinary tests, test-first work, or auditing what a test proves."
---

# Formal Verification

Two branches, each a complete contract. Match the work to a row, read that branch's
file in full before acting, and follow it. When no row matches, this skill does not
apply. After a context compaction, read the branch file again before continuing:
compaction can keep this file and drop the branch file.

Both branches use `references/formal-tools.md` for tool choice, how to run each tool,
and how to read its result. In a branch file, "this skill" means that branch, and a
branch named there is a row of this table.

These rules hold in both branches:

- A result counts only when its tool ran here. Record the tool, its version, the exact
  command, and its exit status. A tool that is not installed is a blocked check, not a
  pass; installing one needs the user's permission, because it uses the network and
  changes the machine.
- Test a model or harness with a broken variant. For a proof, audit the
  statement and its assumptions instead. Check correspondence separately:
  a hand-written model does not see edits to the code.
- A tool error, `unknown`, a timeout, or a limit is no result; a failed proof is not
  a counterexample.
- A pass covers the model, the bound, and the assumptions, not the system. Say which.
- When the current code breaks the property, report the counterexample. Never weaken
  the property, the model, or the bound until it passes, and change product code only
  when the user asks.
- Use isolated, authorized scratch space for builds, controls and replays.
  Inspect commands first; do not assume a build may download dependencies,
  use credentials or affect shared state. Keep checks in the repository only
  when requested.

| Branch | Use it when | Read |
| --- | --- | --- |
| `formal-property-check` | Check one stated property of named code or a design with the tool that answers it at the lowest cost, show the check can fail, report the result in the code's words, and, when the user wants a lasting check, leave it with a coverage record. Use for "model-check this race", "prove this invariant", "can these steps interleave badly", "is this true for every input", or "what does this Lean proof really prove". Do not use when a check already exists and the code it covers has changed. | `references/formal-property-check.md`; it uses `references/formal-tools.md` |
| `formal-check-maintenance` | Bring an existing model, harness, property, or proof back in line with the code after changes that did not recheck it, and say for each check whether it is in sync, updated, stale, or unconfirmed. Report its run result and any verified bug separately. Read-only unless the user asks for updates. Use for "is the model still true to the code" or after merges and refactors of verified code. Do not use to add a first check. | `references/formal-check-maintenance.md`; it uses `references/formal-tools.md` and `references/formal-property-check.md` |
