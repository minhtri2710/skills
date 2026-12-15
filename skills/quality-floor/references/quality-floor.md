# Quality Floor

Agents take the cheapest road to a green check. A bar that lives only in prose
erodes one suppression at a time, so record this project's bar with the command
that produces each verdict, and check every diff for moves that lower it.
Tightening the bar is silent; loosening it is loud.

## 1. Detect

Read the manifests, test runner, linters and their configs, CI workflows, current
coverage output, and agent instruction files before asking anything. Report what
exists as a short summary the user can scan before the first question.

## 2. Ask four questions

Only with the user present; in a non-interactive run, install the floor alone,
say so, and leave the rest for the user. Ask one round, each question with a
default, so "not sure" is a complete answer:

1. Which dimensions beyond the floor to enforce: coverage of changed lines,
   security scanning, performance budgets, accessibility, architecture boundaries.
   Default: the ones with a tool already installed, plus secrets and dependency
   scanning. Say that performance and accessibility need a running URL and
   boundaries need a rules file. Offer two more dimensions, never as a default,
   because each needs a baseline file and runs only in CI: dead code (functions the
   shipped entry point cannot reach with tests excluded, compared both ways against
   an allow file whose every row carries a reason) and uncovered guards (refusal
   branches no test enters, read from the coverage of every test lane merged,
   compared both ways against a baseline). Either enters the project only when the
   user selects it.
2. Block or report when a check fails mid-task. Default: block on the floor, report
   the rest until each dimension has passed once on the current tree.
3. Target numbers, or measure today and hold. Default: measure and hold.
4. Slowest acceptable check before work is handed back. Default: about 90 seconds
   at task end, unlimited in CI.

## 3. Write CONSTRAINTS.md

Use [references/quality-floor-constraints-template.md](quality-floor-constraints-template.md) at the
repository root. Every numbered row names the command that produces its verdict and
a bound written as `>=` or `<=`; a number without a command is an aspiration, not a
constraint. Give each number its reason. Where no target exists, record today's
measured value as the bound and refuse regression; a target the tree fails today
stays out until there is a plan to meet it. When the user agrees, add one line to
the agent instruction file: `Read CONSTRAINTS.md before writing code; change it
only in a commit of its own.`

## 4. Install and wire

For each chosen dimension, install the de facto tool from the template's tool table
rather than a hand-rolled checker (the security-setup branch of the `security` skill chooses the Secrets,
Dependencies, and Code-security tools), and mirror the commands in the project's own
scripts at three costs: after an edit (seconds, changed files), at task end (under
the agreed budget, diff-scoped), and in CI (everything). `CONSTRAINTS.md` is the
source of truth; the scripts follow it. Run secret scanners with redaction so a
matched value never reaches a transcript. Scope expensive tools (mutation testing,
static analysis) to changed files, and read the coverage report the suite already
writes instead of running the suite twice. When a dimension cannot run for this
project (no URL for a library or CLI), drop it and say why.

Prove each guard bites before trusting it: run it green, deliberately violate one
rule, confirm it fails naming that rule, revert, and run it green again. A guard
that was never seen red is an assumption.

An invariant kept by a reminder is prose too. A comment such as "rerun the full
check when you change this list" holds only until someone forgets; make the check
enforce it instead, for example by recording a hash of the list beside the last
full run and failing the fast check when the two differ.

At least one enforced constraint must be external — a vulnerability database, a
WCAG engine, a real browser measurement — because the project's own tests are the
one check the same agent can write to pass.

## 5. Guard the diff

Run the guard from the target repository at task end and in CI:

```bash
python3 <this-skill>/scripts/floor_guard.py --base origin/main
```

It compares the working tree, including untracked files, with the merge base and
reads Git paths unquoted so non-ASCII and spaced names are matched as written.
For first publication, pass the recorded null OID (40 zeros) to `--base`. The guard
compares the whole working tree, including files from the root commit, with Git's
empty tree without writing any objects. No base exceptions apply.

`scripts/floor_guard.py` defines every rule it flags and every coverage and lint
config it watches. It compares literal coverage thresholds by metric within Python
config sections and named JS/JSON objects. Commenting out a bound removes it;
tightening a glob cannot offset lowering Jest's global bound. The guard does not
execute config code or resolve computed thresholds.

Findings print rule and `path:line` only. Exit `0` is clean, `1` is a violation, and
`2` means the guard could not run, including when it cannot read a regular untracked
file. Never count exit `2` as clean.

Each flag is resolved by fixing the code, or by the user accepting an exception
row `| E<n> | rule or * | path glob | reason | removal condition |`, which
suppresses matching findings once it is in the merge base: land the row in a commit
of its own first, because a row added by the diff under guard suppresses nothing.

Done means `CONSTRAINTS.md` exists with a reason for every number, every enforced
row has a command that runs today, the floor guard exits `0` on the current tree,
and at least one constraint is external.
