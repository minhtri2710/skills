# Agent Doc Writing

An agent document makes the agent take the same process on every run. Its wording
decides when material is reached, what the agent does, and when it thinks it is
done.

## Pointers

A context pointer is an in-context line that names out-of-context material and the
condition for reaching it: a skill description, or an `AGENTS.md` line naming a doc.
The wording, not the target, decides how reliably the material is reached; sharpen
a weak pointer before inlining its target.

- Lead with the word that does the triggering: the word already in use for the
  thing, the user's and, where it differs, the repository's, not a synonym the
  writer prefers, since a pointer is matched against the words in play.
- Give one trigger per distinct branch; synonyms for one branch are one trigger.
- Leave out identity the body already carries.
- Every always-loaded word costs on every turn, so prune pointers harder than
  bodies.

## Placement

Order content by how immediately the agent needs it: in-file steps, then in-file
reference, then disclosed reference behind a pointer. Inline what every branch
needs; disclose what only some branches reach. Keep a concept's definition, rules,
and caveats under one heading. A document too long even when every line is live
thins attention; cure it by disclosing and by splitting per branch. Point one
level deep, from the skill straight to the file, never through an intermediate
document. A bundled script costs no context when it runs, only its output does,
so prefer a script to an inline code block that is paid for on every load.

A model-invoked skill pays permanent context load for its description; a
user-invoked skill (`disable-model-invocation: true`) pays none but relies on the
human remembering it. Choose model invocation only when the agent or another skill
must reach it unprompted.

## Steps end on completion criteria

Every step ends on a condition the agent can check. A vague bound ("once understood")
invites ending early, pulled by the steps still ahead. Sharpen the bound first;
hide later steps behind a real context boundary (a handoff or subagent) only when
the bound stays fuzzy and rushing is observed. Demanding criteria ("every modified
caller accounted for") drive thorough work; the strongest are checkable and
exhaustive.

## Leading words

A leading word is a compact concept the model already knows (tight loop, tracer
bullet, frontier) that anchors a whole behavior. Reuse it as a token throughout
instead of re-explaining the idea; collapse a repeated triad or a sentence
gesturing at one idea into one word. Prefer an existing word to a coined one, which
costs definition tokens.

State the target behavior positively. A prohibition makes the prohibited behavior
more available; keep one only as a hard guardrail, paired with the positive target.

## Pruning

- One meaning lives in one place; other places cite it.
- The environment is a source of truth. Leave one-command lookups (scripts,
  config, `--help`) to the environment and record only what looking cannot find:
  unwritten conventions, reasons, gotchas. Of what looking cannot find, record
  stable facts, not lists of instances that go stale (today's failing tests).
- When code can enforce a recurring rule, prefer one owner, a type or a check
  that names the remedy. Remove the instruction only after the replacement
  rejects a real violation. Never infer that a safety or permission rule is
  redundant because a sample of tasks didn't exercise it.
- For judgement calls, name the decision the sentence should change. Compare
  the same task and model with and without it, one change at a time. Check
  that the situation arose, the agent reached the text and the action changed;
  a missed pointer is not evidence against the rule. Include a nearby task
  where the instruction should do nothing. If the runs disagree, report the
  uncertainty rather than pruning on a single win. A claim-by-claim audit of a
  file, or an ablation actually run, is `instruction-audit`, which the user
  invokes by name.
- Remove lines that went stale or never bore on the task; stale layers settle
  because adding feels safe and removing feels risky.
