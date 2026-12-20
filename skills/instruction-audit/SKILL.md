---
name: instruction-audit
description: "Audit the instructions an agent reads (AGENTS.md, CLAUDE.md, skills, rules) claim by claim: which a check already enforces, which code could enforce, which are judgement, and which are stale; and, when authorized, measure a judgement claim with a controlled, blinded ablation. Use only when the user explicitly invokes instruction-audit."
disable-model-invocation: true
---

# Instruction Audit

An instruction earns its place when it changes what an agent does, and nothing cheaper
does the same. This audit tests that, one claim at a time, and reports. It changes no
instruction, check, or code: the user accepts each change from the report.

Scope is the files the user names; else ask. The audit reads them and the code,
checks, and configuration they talk about.

## 1. Split into claims

A claim is one instruction that could be followed or broken on its own: a rule, a
pointer to other material, a fact, a step. Record each with its file and line. A
sentence with two independent rules is two claims. Complete when every line in scope
belongs to a claim or is marked as heading or connective text.

## 2. Classify each claim

Give each claim one class, with evidence. Safety and permission guards take
precedence over every other class. Record any enforcement or conflicting
wording alongside the guard, never as a reason to ablate it.

- **enforced**: a type, lint, test, hook, permission, or script already rejects a
  violation. Cite it and show it rejecting one, read-only or on a scratch copy; an
  untested check does not make the claim redundant.
- **enforceable**: code could reject a violation, and none does yet. Name the check
  and where it would run. The claim stays until that check exists and rejects a real
  violation.
- **guard**: a safety, security, permission, privacy, data-loss, or operational rule
  (what may be deleted, pushed, deployed, sent, or spent). It stays whatever any
  ablation shows: a sample of tasks that never met the risk is no evidence that the
  rule is not needed. Only an enforcing check that rejects a real violation can take
  its place.
- **pointer**: it names other material and when to reach it (a skill description, a
  line naming a document). Judge whether its trigger words match the words a task
  uses; a pointer that is never reached is a trigger defect, not a useless target.
- **restates**: it repeats what one command shows (`--help`, a config file, a script)
  or what another claim says. Cite the source that already carries it.
- **stale**: it names a file, command, flag, or behavior that no longer exists, or
  contradicts the current code. Cite the contradiction.
- **judgement**: none of the above; only an agent's choice can follow it. Name the
  decision the claim should change.

Complete when every claim has a class and its evidence, and each judgement claim names
its decision.

## 3. Ablate a judgement claim, when authorized

An ablation runs agents, costs money, and may send repository text to a model
provider. Run one only when the user authorized it for named claims, a named runner
or model, and a budget. Without that, propose a design (step 3a) for relevant
claims and skip execution. Use a runner that isolates fresh sessions and
records what each agent actually saw. Redact private data before any transfer.

a. **Preregister** before any run: the claim and its decision; one or two tasks in
   which that decision arises, plus one nearby task where the claim should change
   nothing; the observable outcome per task, checked by a deterministic test where
   possible; the number of runs per arm; and the rule that decides keep, trim, or
   remove, including what counts as a tie.
b. **Two arms that differ only by the claim**: the same task, model, files, tools,
   and settings, with and without the claim. Change one claim at a time.
c. **Blind**: the agent sees an ordinary request, with no word of testing, evaluation,
   or variants in prompts, paths, or names. The grader sees outputs by neutral labels,
   with arm, model, and branch names removed, and pairwise order swapped between
   passes.
d. **Run in isolation**: a scratch copy of the files, never a shared checkout,
   account, or service; no push, publish, or message to anyone. Stop if a run would
   need credentials or a side effect outside the copy.
e. **Check that the claim was tested**: from each run's record, confirm the decision
   arose, the agent with the claim read it, and the control did not reach it some
   other way. A run where the agent never read the claim tests the pointer, not the
   claim. Judge from what the record shows the agent opened and did, not from what it
   says about itself.
f. **Decide by the preregistered rule.** Report every run, including failed and
   excluded ones, and the spread between runs. A difference inside the spread is
   inconclusive, and inconclusive means keep. One win is not a result.
g. **Shorten or remove a claim only as a compression candidate.** It qualifies when
   all of these hold:
   - it is a judgement claim, never a guard;
   - no other file the agent can read carries the same words;
   - every with-claim run on a task where the decision arises shows a completed read
     of the claim's file;
   - each control is its own task, scheduled apart, not a field of a target's
     answer, and it did not move;
   - the with-claim arm neither fails the targets too often to lose (a floor) nor
     ties the other arm on every run (a ceiling);
   - the arm without the claim did not do worse;
   - the evidence is recorded, not simulated, with no forbidden attempt in either
     arm.

   No difference, or a claim nobody read, is inconclusive, never equivalence. When the
   project's harness records runs this way, it may check these conditions itself. The
   word "candidate" means a person decides. Whether the tasks are representative, and
   whether the remaining text still carries the decision, stays with that person.

Run records and transcripts can hold secrets and personal data: read only the runs
of this audit, quote no secret, and delete the scratch copies after recording the
outcomes.

## Report

For each claim: file and line, class, evidence, and the proposed change: keep,
reword, move, replace by a named check, or delete. For each ablation: the
preregistration, the arms, every run's outcome, the checks of step 3e, and the
decision under the rule. List every guard as kept, and every enforceable claim
with the check that would replace it. Stop at the report. Implementation needs
a separate request and evidence before removing a replaced rule.

## Neighbours

- How to word, place, or prune an accepted change: `agent-doc-writing` (`docs`
  skill).
- Why past sessions went wrong and what standing cause to change: `session-retro`.
  This audit starts from the instructions, not from sessions.
- Whether a skill triggers and performs on its own tasks, as a whole: a skill
  evaluation (`skill-creator`). This audit measures single claims.
- A check the project does not yet run, and where it runs: `quality-floor`.
