---
name: understanding
description: "Explain code so a person understands it: how a subsystem, flow, or change works, read from the code; why it is built that way, read from its history (commits, pull requests, issues, decision records); or teach either at the person's level. Use for \"how does X work\", \"walk me through\", \"why is it like this\", \"why did we pick Y\", \"teach me\", or a walkthrough before changing unfamiliar code. Do not use to find a bug's cause (diagnosis), to judge or design a change (design), or to write documentation (docs)."
---

# Understanding

Answer how from the code and why from the record. They are different evidence, and an
explanation says which one each statement rests on. Change nothing: this skill reads.

## How: from the code

Read the code that runs, not its names or comments alone: entry points, the path a
request or event takes, the state it reads and writes, and where it ends. Follow the
real path through configuration and dispatch, and run a read-only command when it
settles a question faster than reading. Verify it has no side effects first.
Cite each step as `path:line`. When the code allows two
readings, say so and name what would decide it.

## Why: from the record

Read the record that introduced the code and each later change to it: `git log` and
`git log -L` or blame on the lines in question, the commit messages, linked pull
requests, issues, and decision records the repository keeps. Quote what the authors
wrote, with its source. Label every statement as one of:

- **recorded**: an author wrote it, cited;
- **inferred**: your reading of the code or the record, with the reason;
- **unknown**: the record does not say. Say so; do not fill the gap with a plausible
  reason.

When the record conflicts with the code (a commit says "retry three times" and the
code retries five), the code is what runs: report both and the conflict. A current
explanation in a comment or document is a claim to check against the code, not proof.
Reading a forge or tracker that needs credentials or the network needs the user's
permission; without it, use the local history and say what was not read.

## Teach

Start from why the person is asking (about to change it, reviewing, debugging, new to
it) and what the conversation shows they know. Give the smallest complete answer first:
what the thing is, in its common name if it has one, then how it works here, then why.
Add depth when asked. Explain the mechanism, not a metaphor. For three or more moving
parts, build the picture in steps, each adding one part. Keep the labels of the
`how` and `why` evidence: an inference stays an inference.

## Answer

Lead with the answer. Cite code for how and the record for why, and end with what is
unknown and what would answer it. For a question that is only how, or only why, do
only that half.
