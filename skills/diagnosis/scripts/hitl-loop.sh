#!/usr/bin/env bash
# Human-in-the-loop reproduction loop. Copy, edit the steps between the markers,
# and run it; the user follows the prompts and the agent parses KEY=VALUE output.
# Capture observations only: a captured value is echoed where the agent reads it,
# so signing in stays a `step`, never a `capture`.
set -euo pipefail

if [[ ! -t 0 ]]; then
  printf '%s\n' 'hitl-loop: needs an interactive terminal' >&2
  exit 2
fi

captured=()

step() {
  printf '\n>>> %s\n' "$1"
  read -r -p "    [Enter when done] " _
}

capture() {
  local var="$1" question="$2" answer="" line
  printf '\n>>> %s\n' "$question"
  printf '%s\n' 'Answers are echoed. Redact before typing; omit secrets, personal data and raw logs.'
  while :; do
    if ! IFS= read -r -p "    > " line; then break; fi
    [[ -z "$line" ]] && break
    if [[ -n "$answer" ]]; then answer+='\n'; fi
    answer+="$line"
    if (( ${#answer} > 256 )); then
      printf '%s\n' 'hitl-loop: observation exceeds 256 characters; use a short code or category' >&2
      exit 2
    fi
  done
  printf -v "$var" '%s' "$answer"
  captured+=("$var")
}

# --- edit below ---
step "Open the app at http://localhost:3000 and sign in."
capture ERRORED "Click 'Export'. Did it throw an error? (y/n)"
capture ERROR_MSG "Give only the error category or short public code (or 'none'):"
# --- edit above ---

printf '\n--- Captured ---\n'
for var in ${captured[@]+"${captured[@]}"}; do
  printf '%s=%s\n' "$var" "${!var}"
done
