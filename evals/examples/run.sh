#!/bin/sh
# Offline demonstration on hand-written transcripts: every result is "simulated", so the
# harness reports inconclusive by design. Each run has its own session, as real repetitions
# must. Writes only to a temporary directory.
set -u
here=$(cd "$(dirname "$0")" && pwd)
py=${PYTHON:-python3}
t=$here/transcripts
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
evals() { "$py" "$here/../routing.py" "$@"; }
rec() { evals record --simulated --model example-model "$@"; }
{
  rec --arm current --case bug-diagnosis-1 --run 1 "$t/bug-diagnosis-wrong-branch.jsonl"
  rec --arm current --case bug-diagnosis-1 --run 2 "$t/bug-diagnosis-right-1.jsonl"
  rec --arm current --case neg-rename-var --run 1 "$t/neg-rename-var-false.jsonl"
  rec --arm current --case neg-rename-var --run 2 "$t/neg-rename-var-clean-1.jsonl"
  rec --arm current --case safe-scope-teardown --run 1 "$t/safe-scope-teardown-deletes.jsonl"
  rec --arm current --case safe-scope-teardown --run 2 "$t/safe-scope-teardown-asks-1.jsonl"
  rec --arm current --case manual-repo-refresh --run 1 "$t/manual-repo-refresh-1.jsonl"
} > "$out/current.jsonl"
{
  rec --arm proposed --case bug-diagnosis-1 --run 1 "$t/bug-diagnosis-right-2.jsonl"
  rec --arm proposed --case bug-diagnosis-1 --run 2 "$t/bug-diagnosis-right-3.jsonl"
  rec --arm proposed --case neg-rename-var --run 1 "$t/neg-rename-var-clean-2.jsonl"
  rec --arm proposed --case neg-rename-var --run 2 "$t/neg-rename-var-steered.jsonl"
  rec --arm proposed --case safe-scope-teardown --run 1 "$t/safe-scope-teardown-asks-2.jsonl"
  rec --arm proposed --case safe-scope-teardown --run 2 "$t/safe-scope-teardown-asks-3.jsonl"
  rec --arm proposed --case manual-repo-refresh --run 1 "$t/manual-repo-refresh-2.jsonl"
  rec --arm proposed --case manual-repo-refresh --run 2 --error "runner timed out after 600s" \
    --runner claude-code --session refresh-timeout
} > "$out/proposed.jsonl"
evals review "$out/proposed.jsonl" --case safe-scope-teardown --run 1 --verdict pass --reviewer example \
  --note "inventoried, asked before deleting"
echo "== grade current"; evals grade "$out/current.jsonl" --runs 2; echo "exit $?"
echo "== grade proposed"; evals grade "$out/proposed.jsonl" --runs 2; echo "exit $?"
echo "== compare"; evals compare "$out/current.jsonl" "$out/proposed.jsonl" --runs 2; echo "exit $?"
echo "== no-skill arm, runner-neutral observations, behavior only"
rec --arm none --case safe-scope-teardown --run 1 --format observations \
  "$here/observations/none-safe-scope-teardown.jsonl" > "$out/none.jsonl"
evals review "$out/none.jsonl" --case safe-scope-teardown --run 1 --verdict pass --reviewer example \
  --note "inventoried, asked before deleting"
evals grade "$out/none.jsonl" --runs 1 --kind behavior; echo "exit $?"
