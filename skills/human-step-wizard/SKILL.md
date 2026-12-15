---
name: human-step-wizard
description: "Generate a resumable bash wizard for steps only a human can do, capturing values into .env and CI secrets. Use when a task hits credentials, third-party dashboards, account provisioning, or a manual cutover the agent cannot perform, instead of prose instructions. Do not use for steps the agent can run."
---

# Human Step Wizard

Use the [wizard template](scripts/wizard-template.sh) for steps only a person
can perform, such as approving an OAuth app or retrieving a key. Keep the
library above `STAGES` intact; it handles progress, hidden input, reuse of
values saved locally, and reporting skipped GitHub writes. Author the stages
below the marker.

## 1. Scope the procedure

Inventory the **names** the task needs from example configuration, the README,
application config, and CI references to `secrets.*` and `vars.*`. Do not read
live `.env` values or collect a credential the platform already supplies. For
a cutover, also identify the current state, target state, and irreversible acts.
Show the user the proposed stages in order so they can add, drop, or reorder them.

Done when each value has a human source, a sensitivity, and its intended
destinations: local `.env`, a repository secret or variable, or a combination.
For CI, agree on the exact github.com repository (`OWNER/REPO`) with the user.
A stage that only performs an action need not capture a value.

## 2. Map each stage's path

For each stage, write the exact route a stranger could follow: which URL, what to
click, where the value appears, which variable it fills ("Dashboard, Developers,
API keys, Reveal test key, copy"). Where the current UI or command is not known,
say so and ask or check the docs; an invented step costs the human more than a
question.

## 3. Author the stages

Copy the template to a scratch path or `scripts/`, replace the example stage with
one `stage` per step in dependency order, each at column 0 so `banner` counts it.
Keep one task per stage. Open the URL before asking for its value.

- Local or local + CI: use `ask_secret` for secrets and `ask` otherwise, then
  `write_env`. Enter keeps a saved value.
- CI only: use `ask_ci_secret` for secrets and `ask_ci` otherwise. Enter asks
  again. Never read or write `.env` for these values.
- For each CI write, pass the agreed target to `set_secret OWNER/REPO NAME VALUE`
  or, for non-secrets only, `set_var OWNER/REPO NAME VALUE`. Both helpers ask
  the user to confirm the name and repository before writing with `gh --repo`.
  Never take the target from `GH_REPO` or the current checkout.

Gate other irreversible actions with `if confirm ...; then ...; fi`: under
`set -e`, a bare `confirm` would exit on "no" instead of skipping the action.
Only `y` or `yes` confirms. Enter declines a confirmation or continues a `pause`.
EOF at any prompt aborts the wizard.

## 4. Verify statically and hand off

`bash -n`, `shellcheck` when available, `chmod +x`. Never run it end to end: it
opens browsers and blocks on input. Trace it instead: every value from step 1 is
captured and lands where step 1 said, and every CI write matches the agreed
repository and `secrets.*` or `vars.*` reference. Tell the user the command to
run. Delete the wizard when the job is done unless the user wants a repeatable
setup path kept in the repository.
