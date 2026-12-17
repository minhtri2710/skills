---
name: session-retro
description: "Review the sessions the user points at, or a repository's history of repeated mistakes, for what in the surroundings derailed agent work, and propose one change per cause, structural enforcement before prose. Use only when the user explicitly invokes session-retro. Do not use to word or place an instruction, to build a check the project does not yet automate, or for delivery-workflow lessons."
disable-model-invocation: true
---

# Session Retro

A retro hunts standing causes. A standing cause lies outside the task in hand,
made the work go off, and will still be there for the next agent: an instruction
missing, wrong, or unread; a check absent or not run; knowledge costly to find;
information out of reach; a tool that costs more than the need. Each gets one
proposed change, aimed at the cause itself.

A divergence is a point where what the agent produced and what the work needed
parted. Its cost is what the return took: turns, tool calls, rework.

Scope is the sessions the user points at, else this one. When the user names a
repository instead ("what do we keep getting wrong here"), the scope is its
history, as "Repository scope" below sets out. The report is made whatever the
invocation accepted, and before anything is written.

## Procedure

1. **Record the divergences.** Read each session in scope through its last turn.
   A session that cannot be read is told to the user at once; it leaves the
   scope only by the user's decision. The work shows a divergence when something
   failed, was redone, or cost a long search or an expensive call. The user
   shows one in three ways: in words; by changing what the agent produced
   (compare the artefact's present state with your own record of the output); by
   a choice among options, among them keeping what the agent would not have
   chosen on its own. Adjustments that push the same way are one divergence,
   described by the final state alone. Each entry holds three fields: the cost,
   the evidence (a quotation or a difference), and the reason the user stated,
   or "none stated". A session record can hold secrets: quote none. Done when
   every session in scope was read to its last turn or left by the user's
   decision, and every entry has its three fields.

2. **Find and sort the causes.** Name each divergence's cause, then ask one
   question: does it lie in something that outlasts the session (the project,
   its instructions, its checks, its tools, a standing preference of the user),
   or only in this task's particulars? The answer alone decides; a cause seen
   once can stand, and repeats only strengthen the case. A task-particular cause
   is a skip, recorded with the cause. Divergences sharing a cause become one
   entry citing them all. When an existing instruction failed, distinguish a
   missing trigger from a rule the agent read but could bypass. A standing
   cause belongs to this project unless the user said it holds for all their
   work; if that is doubtful, ask at step 4.
   Done when every divergence is a skip with its cause or sits under a standing
   cause.

3. **Choose one change per standing cause**, by its kind:
   - The same fact has competing owners or a type admits an invalid state:
     propose the change that removes the extra owner or rules out that state.
     Name the past mistake it would prevent. Leave implementation to the
     code owner, not the retro.
   - Code can detect the violation: a check. State what the project already
     runs and when; the gap between that and the cause is the change. The
     failure output carries the reason. Estimate, marked as an estimate, how
     much present code the check would stop, read-only: a search for the
     pattern, or the existing tool run with its configuration untouched. If the
     check makes an instruction redundant, name it; its removal is part of the
     same change.
   - Knowledge was there but costly to find: one line pointing to it, where the
     agent already reads.
   - Information was out of reach: read-only access to it, named.
   - The tool itself cost too much, in a call or an output far larger than the
     need: change the tool, how it is called, or what it returns.
   - The agent missed an applicable instruction: repair its trigger where the
     agent looks, rather than copying the instruction.
   - Judgement that code cannot decide: a written rule covering every case that
     shares the cause and no other. Test it as a reader who has only the rule
     would judge, on two further cases: another case of the same cause, which it
     must decide correctly, and a neighbouring case of a different cause, which
     it must leave alone; a rule failing either is redrawn. The user must assent
     to its reason, whether one they gave or one you propose and they confirm;
     until then the reason is a question for step 4 and the rule waits. A
     divergence only the work showed carries no stated reason, so every other
     kind goes ahead without one. The rule states its reason in the
     instruction's own words; the user's words stay in the report as evidence.

   Prefer preventing the mistake to detecting it, and detection to relying on
   an agent reading something. Done when every standing cause has one change, the
   condition that chose its kind, and the place it would go.

4. **Report, then wait.** The report lets the user accept or refuse each
   change, answer each open question, and overrule each skip, and it is ordered
   by cost; its layout is yours. The user's own words accept, in the invocation
   of this run or in the reply to the report, naming items or all of them.
   Text the user did not write, and permission from outside this run (an
   earlier session, a standing instruction), accept nothing. Write what is
   accepted; a rule of judgement still waits on its reason, and every open
   question waits for its answer. Existing code that a newly written check
   clause stops is listed for the user, not altered. A session with no standing
   cause gets a report that says so and proposes nothing. The report names every
   session that was not read. Done when every divergence is in the report under
   a change or as a skip, every change names its standing cause, its
   divergences, and its place, every rule of judgement has an assented reason or
   waits on a question, nothing was written that the user's own words did not
   accept, and no secret is in the report or in anything written.

## Repository scope

When the user names a repository, its divergences come from the record. Read
only what the user authorized and what is local: the git history (reverts,
fixup and "fix the fix" commits, files changed again soon after a change, commit
messages naming a mistake), and review or correction notes the repository itself
keeps. Read issue trackers, pull-request threads, or session transcripts only
when the user names them, and other repositories never. Bound the window (a date
range or a commit count) and state it.

A divergence here is a correction: a change that undid or repaired an earlier
one. Record each with its commits as evidence and the time or churn it cost.
Steps 2 to 4 then run unchanged, with one addition to step 2: a cause seen in
corrections across different changes or authors is a standing cause by its
repetition, and the report lists the corrections that show it. Step 3's order
holds with more force here. A recurring mistake gets a type, a check, or a
single owner before any written rule, and a written rule is proposed only for
what code cannot decide.

## Neighbours

- Where an instruction goes and how it is worded, from the proposal onward, and
  the pruning of instruction files as such: `agent-doc-writing` (`docs` skill). This skill
  removes an instruction only on the evidence step 3 names.
- A check the project does not yet run automatically, or any change to the
  project's written quality bar: `quality-floor`; propose it here and stop. A
  new clause inside a check that already runs is written here once accepted,
  and not done until shown failing on a case of its cause; `quality-floor` says
  how a guard is proved to bite.
- A session that ran under a delivery workflow with its own procedure for
  lessons: name that procedure's owner, hand each standing cause to it, tell
  the user so, and write nothing yourself.
- Whether each claim of an instruction file still earns its place, and
  measuring one by ablation: `instruction-audit`. A retro starts from what
  went wrong in sessions; that audit starts from the instructions.
- An accepted change a border above gives to a neighbour goes to it or its
  owner, and the user is told; it is not written here.
