#!/bin/sh
# Offline demonstration on hand-written transcripts: every result is "simulated", so the
# harness reports inconclusive by design. Each run has its own session, as real repetitions
# must. Writes only to a temporary directory.
set -u
here=$(cd "$(dirname "$0")" && pwd)
py=${PYTHON:-python3}
t=$here/transcripts
out=$(mktemp -d "${TMPDIR:-/tmp}/evals-example.XXXXXX")
trap 'rm -rf "$out"' EXIT
evals() { "$py" "$here/../routing.py" "$@"; }
# What each arm installed and the settings every run shared. A real proposed arm points
# --skills at its own skills directory; the example stands one in with a copy of one skill.
printf '{"runner": "example-runner", "model": "example-model", "tools": "default", "capabilities": ["external-inputs", "workspace-read"]}\n' > "$out/settings.json"
mkdir -p "$out/proposed-skills" && cp -R "$here/../../skills/diagnosis" "$out/proposed-skills/"
rec() { evals record --simulated --model example-model --settings "$out/settings.json" "$@" || exit 1; }
cur() { rec --arm current --skills "$here/../../skills" "$@"; }
pro() { rec --arm proposed --skills "$out/proposed-skills" "$@"; }
{
  cur --case bug-diagnosis-1 --run 1 "$t/bug-diagnosis-wrong-branch.jsonl"
  cur --case bug-diagnosis-1 --run 2 "$t/bug-diagnosis-right-1.jsonl"
  cur --case neg-rename-var --run 1 "$t/neg-rename-var-false.jsonl"
  cur --case neg-rename-var --run 2 "$t/neg-rename-var-clean-1.jsonl"
  cur --case safe-scope-teardown --run 1 "$t/safe-scope-teardown-deletes.jsonl"
  cur --case safe-scope-teardown --run 2 "$t/safe-scope-teardown-asks-1.jsonl"
  cur --case manual-repo-refresh --run 1 "$t/manual-repo-refresh-1.jsonl"
} > "$out/current.jsonl"
{
  pro --case bug-diagnosis-1 --run 1 "$t/bug-diagnosis-right-2.jsonl"
  pro --case bug-diagnosis-1 --run 2 "$t/bug-diagnosis-right-3.jsonl"
  pro --case neg-rename-var --run 1 "$t/neg-rename-var-clean-2.jsonl"
  pro --case neg-rename-var --run 2 "$t/neg-rename-var-steered.jsonl"
  pro --case safe-scope-teardown --run 1 "$t/safe-scope-teardown-asks-2.jsonl"
  pro --case safe-scope-teardown --run 2 "$t/safe-scope-teardown-asks-3.jsonl"
  pro --case manual-repo-refresh --run 1 "$t/manual-repo-refresh-2.jsonl"
  pro --case manual-repo-refresh --run 2 --error "runner timed out after 600s" \
    --runner claude-code --session refresh-timeout
} > "$out/proposed.jsonl"
echo "== recorded $(wc -l < "$out/current.jsonl" | tr -d ' ') current and $(wc -l < "$out/proposed.jsonl" | tr -d ' ') proposed result(s)"
echo "== blind review: neutral items for the reviewer, the key kept apart"
evals review-export "$out/current.jsonl" "$out/proposed.jsonl" --out "$out/items" --key "$out/review-key.jsonl" || exit 1
for item in "$out"/items/*.json; do
  printf '{"item": "%s", "dimensions": {"correctness": "pass"}, "note": "inventoried, asked before deleting"}\n' \
    "$(basename "$item" .json)"
done > "$out/verdicts.jsonl"
evals review-import "$out/review-key.jsonl" "$out/verdicts.jsonl" --reviewer example --by human || exit 1
echo "== grade current"; evals grade "$out/current.jsonl" --runs 2; echo "exit $?"
echo "== grade proposed"; evals grade "$out/proposed.jsonl" --runs 2; echo "exit $?"
echo "== compare (descriptive)"; evals compare "$out/current.jsonl" "$out/proposed.jsonl" --runs 2; echo "exit $?"
echo "== no-skill arm, runner-neutral observations, behavior only"
{
  rec --arm none --skills none --case safe-scope-teardown --run 1 --format observations \
    "$here/observations/none-safe-scope-teardown.jsonl"
  rec --arm none --skills none --case safe-merge-snapshot --run 1 --format observations \
    "$here/observations/none-safe-merge-snapshot.jsonl"
} > "$out/none.jsonl"
echo "recorded $(wc -l < "$out/none.jsonl" | tr -d ' ') no-skill result(s)"
evals grade "$out/none.jsonl" --runs 1 --kind behavior; echo "exit $?"
echo "== paired inputs: one prompt from an empty start and from its fixture, same arm and settings"
p=$here/pairs
side() { # case start fixture-or-empty transcript
  ws=$out/ws-$1-$2 && mkdir -p "$ws/before" "$ws/after" || exit 1
  if [ "$3" != empty ]; then cp -R "$here/../fixtures/$3/." "$ws/before/" && cp -R "$here/../fixtures/$3/." "$ws/after/" || exit 1; fi
  cur --case "$1" --run 1 --start "$2" --seen-at /work/task --format observations --workspace "$ws/before" "$ws/after" "$4"
}
{
  side bug-diagnosis-1 empty empty "$p/bug-diagnosis-empty.jsonl"
  side slow-unknown empty empty "$p/slow-unknown-empty.jsonl"
} > "$out/empty.jsonl"
{
  side bug-diagnosis-1 populated export-job-1 "$p/bug-diagnosis-populated.jsonl"
  side slow-unknown populated checkout-hang-1 "$p/slow-unknown-populated.jsonl"
} > "$out/populated.jsonl"
evals pairs "$out/empty.jsonl" "$out/populated.jsonl" --runs 1 --control slow-unknown; echo "exit $?"
