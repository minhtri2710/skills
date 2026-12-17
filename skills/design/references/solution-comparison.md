# Solution Comparison

Build two or more independent solutions to the same task, choose one against criteria
fixed in advance, and carry over only what the others did better. Use it when a single
attempt would lock in a shape that is expensive to change, and the alternatives cannot
be judged on paper. It is not a default: one careful attempt is the baseline, and this
branch must beat it on the stakes.

## 1. Ask first

Several candidates cost several times the tokens, time, and review. Before starting,
tell the user the number of candidates, who builds them (this session in sequence, or
subagents), the budget, and what each may touch. Wait for consent. Without it, sketch
two or three options in prose with the deciding criterion instead (the design rows of
this skill), which costs nothing extra.

Complete when the user agreed to a candidate count and budget, or chose the sketch.

## 2. Freeze the task and the rubric

Write the one task text every candidate receives. Then write three to six criteria the
choice will use, each checkable on the artifact: a test that must pass, a measured
number, an interface property ("callers need no ordering knowledge"), a size bound.
Mark which criteria are gates, things every acceptable solution must meet, such as
the required tests passing or a hard limit. Weight the rest, and write the rule for a tie. Candidates see the task, not the rubric.
Do not change either once the first candidate starts; a criterion discovered later
is noted and applied in a new comparison, never to rescore this one.

Complete when the task, the rubric, and the tie rule are written down.

## 3. Build in isolation

Give each candidate its own worktree or scratch directory, and the same inputs, tools,
and versions. No candidate reads another's work. Each returns its artifact, the
commands it ran with their results, and the alternatives it rejected. A candidate
that fails or produces nothing is recorded as a dropout, never rerun without the
user's approval; a rerun spends budget they did not grant. Candidates write nothing
outside their directory: no commits on shared branches, no pushes, no external calls
the user did not approve.

Candidates built one after another in this session are not independent: each sees the
reasoning of the ones before it. Say so in the report, and do not present their
agreement as independent confirmation. Independence needs fresh subagents or sessions
given only the task text.

Complete when every candidate has returned an artifact or is recorded as a dropout.

## 4. Judge against the rubric

Score each candidate on each criterion from evidence: run the tests and measurements
yourself on each artifact; do not take a candidate's claims. A candidate that fails a
gate is disqualified, however well it scores on the rest. A gate whose evidence is
missing or blocked counts as failed. When the user wants an
independent judge, give it the artifacts under neutral labels (A, B, C), the rubric,
and nothing about who or what produced them; compare its scores with yours, and when
the choice differs, find the criterion that split you before deciding.

Pick the base among the candidates that pass every gate, by the weighted score and the
tie rule. Between near-equals, take the one with the smaller interface and fewer moving
parts. When no candidate passes every gate, there is no winner: report each
candidate's failing gates and stop. Do not pick the least bad, relax a gate, or start
new candidates without the user.

Complete when each candidate has a score per criterion with its evidence, and a base is
chosen or none qualified.

## 5. Integrate selectively, then reverify

Walk each other candidate for the one or two things it did measurably better on a
criterion. Port each into the base by hand so the result has one design, not a
collage. When the candidates converge, say so and port nothing. When they diverge
wildly, the task text was ambiguous: report that and propose a fixed task text for a
new comparison, rather than averaging; rerun only with the user's approval.

Run the full rubric again on the integrated result; it must pass every gate and score
at least as well as the base on every criterion. Keep every candidate directory and
its outputs; remove them only when the user says to. Integrating into the real branch
follows the project's normal review and approval, which this comparison does not
replace.

## Report

The task and the frozen rubric with its gates, the budget spent, how the candidates
were built (independent or sequential in one session), each candidate's gate results
and scores with evidence, dropouts, the base and why or that none qualified, each port
with its source and criterion, what was rejected, and the final rubric run.
