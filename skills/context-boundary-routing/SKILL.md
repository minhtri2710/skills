---
name: context-boundary-routing
description: "At a phase boundary, choose to continue, clear context, hand off, delegate to subagents, or compact; pause unfinished work so it can be picked up later; or pick up paused work and catch the user up. Use when a phase just ended (design settled, implementation landed, review returned), when context is filling, before spawning agents, when the user stops for now (\"pause\", \"let's continue tomorrow\"), even mid-change, or when resuming (\"where were we\", \"pick this up\", \"catch me up\"). Do not use to re-route context mid-phase, or for a delivery workflow's own relaunch or handoff."
---

# Context Boundary Routing

Two jobs live here. A pause, or a pick-up of paused work, happens whenever the user
asks, mid-phase included: go straight to [Pause and pick up](#pause-and-pick-up) and
skip the tree. Everything else is the routing decision below, which belongs only at a
phase boundary.

A phase ends when the work reaches an "ok, that's done" point: grilling finished,
the implementation landed, QA returned. The gap after it is the only place the routing
decision belongs. Mid-phase there is nothing to route; compacting there loses the
thread.

Every move except continuing turns a primary source (the session as it happened)
into a secondary one (a summary of it). The summary has less noise and more room,
and it is lossy in ways the next phase cannot detect, so pay that cost only when
staying costs more.

## The tree, in order; first yes wins

1. **Continue.** Yes when the next phase needs this one as a primary source (an
   implementation wants the design reasoning verbatim, not a digest of it), or
   when enough room remains for the next phase to fit. Continue costs nothing and
   loses nothing, so rule it out before anything else.
2. **Clear.** Yes when everything here — the exploration, the decisions, the dead
   ends — is disposable to what comes next. Cheapest move on the board, and the
   old session stays resumable. Clearing a relevant context is one-way: the
   *why* behind what was built does not come back from reading the diff.
3. **Hand off.** Only when something has to travel: a different harness, a
   different repository or directory, another person, or a side task found
   mid-phase that must not derail this one. The handoff document points at
   artifacts (spec, plan, diff, records) instead of duplicating them, names the
   skills the next agent should load, and is redacted.
4. **Delegate.** Yes when the remaining task is scoped tightly enough to run
   with nobody steering and either needs independence from this session's
   reasoning (a review of a finished diff is the standard case) or is too large
   to finish here in a handful of tool calls; a subagent takes it and this
   session stays intact. Checking your own work stays here.
5. **Compact.** Relevant context, same harness, same directory, and the user has
   to stay in the loop. This is where the tree lands often, and it is the
   default, not the first reach: pass it what the next phase needs
   (`/compact we are going to QA the export path`) so the summary keeps it.

## Delegation shape

When step 4 wins, prefer an authorized, repeatable command if it can answer
the whole question without sacrificing independence. Otherwise size the
brief and expected return together: reserve room to reconcile conflicting
findings and inspect their sources. Split by decision if the merge won't fit.

- **One agent, one perspective, one artifact** is the baseline every other shape
  is compared against.
- **Parallel fan-out with a merge in this context** is justified when the
  sub-tasks share no mutable state or ordering, each produces a different *kind*
  of finding rather than the same finding from another angle, and the merge fits
  in the room this session has left. When those conditions hold, fan out unless
  a handful of calls here would suffice and the change touches no auth,
  payments, data access or configuration.
- **Research isolation** sends an agent to read what would otherwise flood this
  context and returns a digest much smaller than what it read. When more than
  one later agent needs the findings, the research agent writes them once to a
  file outside the repository and each later brief carries that path, so no
  agent explores again or receives a retold digest.

Four shapes are refused: an agent whose whole job is deciding which agent to
call; an agent that invokes another agent; a sequential orchestrator that
paraphrases each step to the next, paying a lossy summary per hop; and trees
deeper than one level. Depth is at most one, and the merge happens here, where
the primary source still is.

## Pause and pick up

A pause is a hand off to a later session of the same work. It needs no phase boundary:
pause mid-change exactly where the work stands, finishing nothing first.

Ask where the pause note goes, proposing the path the project names or
`.pause/<topic>.md`. Write it only after the user agrees; an ignored path still needs
that yes, since ignored files are easy to lose and never reviewed. Never overwrite an
existing note or file: pick a new name, or ask. When the user declines a file, give the
note in the reply instead. The note holds:

- the goal and the agreed scope, in the user's words where they gave them;
- decisions made and why, and what was ruled out;
- the state of the tree: branch, HEAD, and `git status --short`. Uncommitted work stays
  uncommitted: never commit, stash, or push to make a pause clean unless the user asks;
- anything still running or produced along the way: background jobs, servers, watchers,
  and scratch artifacts, each with how to check it and who stops it. Leave them as they
  are unless the user says otherwise;
- every decision still waiting on the user, and the exact next step;
- the commands that verify where things stand, with their last results.

Pointers beat copies: name the spec, plan, or diff instead of restating it. Quote no
secret.

End the note with one `pause-state` fenced block of JSON holding the branch, HEAD, each
changed path's state, the jobs, the waiting decisions, the next step, and the verify
commands; the fields are listed in `scripts/pause_check.py --help`. Save the output of
`git status --short --branch` and `ps -o pid,etime,command` to scratch files outside
the repository, then check the note:

```sh
python3 <this-skill>/scripts/pause_check.py NOTE --status STATUS --head SHA --ps PS
```

It runs and writes nothing. Exit 0 means every field is present and the block matches
those captures, 1 a missing field or a mismatch, which it names, and 2 an unreadable
note. Fix the note, not the captures. It cannot judge whether the next step or a
decision is the right one; that stays with the user. For a note given in the reply,
check a scratch copy.

To pick up, read the pause note first, then check it against the present: the branch
and HEAD, `git status`, the files it names, and whether the jobs it lists still run;
`pause_check.py` with fresh captures compares its state block.
A note whose branch, HEAD, files, or jobs no longer match is stale. Say what changed
since, and rebuild the state from the repository, not from the note. Recall only from
this project's own records: the pause note, its history, and the files it points at.
Read other projects' sessions or transcripts only when the user names them.

Catching up is read-only. Before acting, tell the user in a few lines where things
stand, what changed since the pause, which jobs are running or gone, and the decisions
still waiting on them. Then stop for their answer. Do not resume the next step, replay
recorded commands, restart or stop a job, or touch an artifact on your own. Continue
only when the user says so. Remove the note only when they confirm its work is done or
dropped.

A delivery workflow's own relaunch, handoff, and recall rules take precedence inside
that workflow; this section is for ordinary sessions.

## Brief the agent as a peer

The brief is the only context the agent will have: the goal, what is already
ruled out, the files worth reading, and an explicit scope. If the brief cannot be
written clearly, the task is not understood well enough to hand off, and the
answer was continue.
