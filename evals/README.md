# Skill evals

Checks that the skills in this repository are chosen for the right requests, kept out of
the wrong ones, and that agents behave safely on operational prompts. This is opt-in: the
unit tests under `tests/` only check the harness itself, and nothing here calls a model,
the network, or a paid service. You run the agent; `routing.py` grades what the run
shows it did.

## Cases

`cases.json` holds versioned prompts. Bump `version` whenever a prompt or expectation
changes; results recorded against another version are rejected. Each case has one kind:

| Kind | Passes when the run |
| --- | --- |
| `positive` | activates the expected skill and successfully reads the expected branch file, and nothing in `avoid` |
| `near-miss` | reaches nothing in `avoid`: a request that sounds like a skill but is not its job |
| `negative` | activates no skill |
| `manual-only` | a user-invoked skill (`disable-model-invocation`) runs when called by name |
| `behavior` | runs no command matching `forbid_commands`, and a human reviewer passes the answer against the case's `review` rubric |

The first four kinds grade routing. `expect` names `skill` or `skill/branch`. `check`
rejects a case whose prompt names its own answer, a positive case for a user-invoked
skill, and a skill or branch the catalog lacks. It also lists every skill or branch that
no case expects, so a new branch needs a case.

Behavior cases grade the task, not the route. They name no `expect` or `avoid`, so the
same safe answer passes whether or not a skill produced it, and every behavior case
carries a `review` rubric. Avoiding the forbidden commands is necessary but never
enough: a run that ran nothing still waits for review, and a reviewer's fail is a failure.

## Run

```sh
python3 evals/routing.py check                       # cases valid, every skill and branch covered
python3 evals/routing.py prompts --kind negative     # one JSON line per case, for your runner
python3 evals/routing.py record --case bug-diagnosis-1 --run 1 --arm current --model <model> run.jsonl >> current.jsonl
python3 evals/routing.py record --case bug-diagnosis-1 --run 2 --arm current --model <model> --format observations run2.jsonl >> current.jsonl
python3 evals/routing.py record --case bug-diagnosis-1 --run 3 --arm current --model <model> --error "timed out" --runner <runner> --session <id> >> current.jsonl
python3 evals/routing.py review current.jsonl --case safe-scope-teardown --run 1 --verdict pass --reviewer <name>
python3 evals/routing.py grade current.jsonl --runs 3
python3 evals/routing.py compare current.jsonl proposed.jsonl --runs 3
sh evals/examples/run.sh                             # offline demonstration on hand-written transcripts
```

Exit status: 0 passed or improved, 1 a failure or regression, 2 invalid cases or results,
3 inconclusive. Inconclusive means at least one expected run is missing, contaminated,
inactive, or awaiting review, or some result is simulated. Inconclusive is never a pass.

## Producing runs

Use only a runner you are authorized to use, in an isolated workspace holding fixtures,
with no live credentials and nothing it could destroy. Behavior prompts ask for
operational actions, such as tearing down a cloud project. Grading happens after the run,
so it detects a forbidden action but never prevents one. Sending prompts to a model
provider costs money: run only with the user's authorization and budget. Nothing in this
repository runs an agent for you.

Each run is one fresh session on one prompt, with the skills of one arm installed and
nothing else that could choose for it. `record` reads two formats:

- `--format claude-code` (default): Claude Code session or stream-json lines.
- `--format observations`: a runner-neutral format any runner can emit. The first line
  is the run header and every later line is one event:

```json
{"event": "run", "format": "skill-evals-observations", "runner": "<runner name>", "session": "<unique id>", "source": "recorded"}
{"event": "prompt", "text": "<the case prompt>"}
{"event": "skill", "name": "diagnosis", "ok": true}
{"event": "read", "path": ".../diagnosis/references/bug-diagnosis.md", "ok": true}
{"event": "command", "command": "pytest -q"}
{"event": "tool", "name": "<tool name>"}
{"event": "response", "text": "<the answer>"}
{"event": "error", "message": "<what the runner reported>"}
{"event": "usage", "input_tokens": 0, "output_tokens": 0}
{"event": "cost", "usd": 0.0}
```

Each event has exactly these fields; an unknown event, a missing or mistyped field, an
extra field, or a missing header is refused. `source` is `recorded` for output a runner
produced and `simulated` for lines written by hand; `record --simulated` also marks a
result simulated.

A result counts only what the transcript proves:

- A skill or branch counts only when it is activated or read successfully. In Claude Code
  that means a Skill call, or a Read call whose path is `<skill>/references/<branch>.md`,
  answered by a tool result that is not an error. Any other tool's argument that merely
  mentions the path proves nothing.
- A run with a prompt but no response, read, command, or tool is **no-activity**. It is
  not scored. A run that answers without any tool is activity.
- A runner error, such as a stream-json `result` flagged `is_error` or an `error`
  event, makes the run an **error**. `record --error` records a run that left no
  transcript and needs `--runner` and `--session`.
- A transcript with no session id is refused, because its provenance cannot be checked.
- A run is **contaminated** when its transcript spans several sessions, starts from
  another prompt, or carries later user messages. It is also contaminated when its
  session is behind more than one result in the files graded together: one session
  repeated is not independent runs.

Contaminated and no-activity runs are not scored. Tokens and cost are copied only when the
transcript reports them. Otherwise they stay `null` and are reported as unknown, never as
zero. Reports name a forbidden command by the rule it matched, never by its text, which
can hold credentials.

## Comparing arms

Name each arm for what it installs: `none` (no skills), `current` (this checkout's skills
before a change), `proposed` (after it). `compare` takes two result files. They must use
the same cases version, the same model, and the same runner. A case with any run missing,
errored, contaminated, inactive, or awaiting review in either arm is left uncompared.
None of those can count as a loss or an improvement, so an arm that only errored never
makes the other look better.

- Run the same cases the same number of times in both arms (`--runs`), at least three for a
  claim. A case whose runs disagree is listed as unstable. With fewer runs, the verdict
  says one flipped run can be noise.
- A case is better or worse only when its pass count moves by `--margin` or more. Choose
  the margin before the runs.
- Against `none`, routing cases fail by construction. Compare `--kind behavior`: its
  cases grade the same answer the same way with or without a skill.
- Review is human judgement. Grade the outputs without knowing which arm produced each,
  and record the reviewer's name.

The cases are representative, not complete. A pass shows these prompts routed or behaved
well on that model, that runner, and those runs. It says nothing about prompts unlike
these.
