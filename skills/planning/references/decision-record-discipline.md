# Decision Record Discipline

Three kinds of knowledge evaporate at the end of a session: what a word means
here, why a surprising choice was made, and why a request was refused. Each gets
one home, written the moment it crystallises rather than batched.

## Glossary: CONTEXT.md

One `CONTEXT.md` at the repository root (a `CONTEXT-MAP.md` lists them when a
repository has several contexts), created when the first term is resolved. It is a
glossary and nothing else: no implementation detail, no scratch notes, no
decisions.

```markdown
**Invoice**:
A request for payment sent to a customer after delivery.
_Avoid_: bill, payment request
```

Be opinionated: pick one word per concept and list the others under `_Avoid_`.
Define what a term is in one or two sentences, not what it does. Include only
concepts specific to this project; a timeout or a retry is not a domain term.

During work, challenge usage against it: a term used to mean something the
glossary does not say, two words for one concept, or one word for two concepts is
surfaced at once and resolved before code is written; for the last, give each
concept its own name and ask which one the user means. To settle how two concepts
relate, ask about a case that sits on the line between them (one of three items
shipped, the rest cancelled: delivered or cancelled?). Cross-check claims against
the code and surface contradictions ("the glossary says partial cancellation
exists; the code cancels whole orders").

## Decision trail for long or unattended work

Keep a local `decisions.tsv` in the run directory so a reviewer can retrace
choices and reversals. This is not a permanent project record. Leave delivery
gates in their ledger. Use a tab-separated header `what`, `why`, `evidence`,
`result` and one single-line row per decision. Cite an artifact relative to the
log (`file:bench.txt`) or the actual command and exit status (`cmd:make test exit=1`).

Before handoff run `python3 <this-skill>/scripts/decision_check.py LOG`.
Exit 0 means every row has all four fields and a command citation or an existing
file other than the log inside the log's directory (`file:../x` is rejected).
Every invalid row is reported and the exit code is the highest one found. It
never runs the commands. Check each result against
the actual evidence; a well-formed citation alone cannot prove it.

## Decisions: where the project keeps them

Record a decision only when all three hold:

1. **Hard to reverse**: changing it later costs something real.
2. **Surprising without context**: a future reader would ask why it was done
   this way.
3. **A real trade-off**: genuine alternatives existed and one was chosen for
   reasons.

Easy to reverse means it will just be reversed; not surprising means nobody will
ask; no alternative means "we did the obvious thing", which needs no record. What
qualifies: architectural shape, integration patterns between contexts,
technology with lock-in, ownership and boundary decisions, deliberate deviations
from the obvious path, constraints invisible in the code, and rejected
alternatives whose rejection is non-obvious.

A decision lives where the project says: a comment at the code that enforces it,
a rule in `AGENTS.md`, or the project's ledger. Write a separate record only when
no code or rule can carry it, in the place the project names: one paragraph,
context, decision, why, with considered options or consequences only when they
carry weight. When a decision changes, rewrite it to say what is true now; there
is no status field or supersession chain, because a reader wants the current
answer, not the history of answers.

## Experiments: one line each, where the project already logs them

An experiment that was tried and judged (a performance attempt, a probe, a compared
alternative, a reverted approach) is worth one line when someone could plausibly try
it again. Write it in the one place the project already keeps such results: its
performance notes, the decision record it informed, or the ticket. Never start a
second log beside an existing one. When none exists, ask where it should live before
creating one.

Each line: the date, the idea in one phrase, the command or artifact that measured it,
baseline to result with the run count, the verdict (kept, reverted, inconclusive), and
the reason. A line whose evidence cannot be rerun or opened is a claim, not a result;
mark it so. A temporary result that will not outlive the change, such as one attempt
in a hillclimb already summarised in its report, needs no line. When an experiment
settles a decision that passes the three-part gate above, the decision record cites
the line instead of restating it.

## Rejections: .out-of-scope/<concept>.md

One file per rejected concept, not per request, named so the directory can be
read without opening files (`dark-mode.md`, `plugin-system.md`). Each states what
the project does not do, why, what accepting it would require, and the requests
it answered. Write one only for a requested enhancement refused for a reason that
will still hold later; a bug, a deferral ("not now"), and a request for what the
project already does get none; the last is answered by showing the code that
does it, since a record for something already built would match later requests
as rejected. Before engaging a new request, search the code for the concept first
and name the places searched, so built work is not scoped again, then check the
directory by concept, not by wording. A match is answered with the record instead
of a fresh debate, unless the user who owns the project, shown the record,
reopens the concept: that is the decision, so do not argue from the record. The
record is rewritten when the reasoning changes, and deleted when the concept is
accepted.
