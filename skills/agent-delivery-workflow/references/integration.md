# Integration

Split from `lead.md`; read when its pointer there says. A quoted heading without a file name is in this file or, if absent here, in `lead.md`.

## Integration boundary

Apply the landing limits in `lead.md`, "Landing authority". When integration applies, land the reviewed exact head onto the target line, recompute the integrated head, and rerun the light acceptance checks there; keep the reviewed head and integrated head distinct in the record.

A delivery with a breaking change to a stored-data format (a persisted key or file shape included) names in its plan, before the merge, every live store that holds it and the migration or install step that rewrites it, asked together with the merge.

### Taking the target tip

On a `ci` trigger `pr` project, a merge needs the PR's CI green on the exact head being merged.

The PR branch first takes the target line's current tip only when either holds, read after a fetch right before the merge: the PR changes a file the target line has changed since the PR's merge base (`git diff --no-renames --name-only <merge-base> <target tip>` against the PR's own `git diff --no-renames --name-only <merge-base> <head>`, so a renamed file counts under its old and its new path), or `git merge-tree --write-tree <target tip> <head>` reports a conflict; otherwise the reviewed head merges as it is.

One exception: a PR next in a chain that changes a file the PR merged just before it changed always takes the tip, even when `merge-tree` is clean.

Updating the branch makes a new head, which needs its own CI green, the light acceptance checks rerun on it, and a fresh review before the merge: a verdict covers only the head it names. This section alone decides whether a head must first take the target line: a Reviewer judges the head it is given and never fails it only for lacking the target line's tip.

### Retargeting dependent PRs

Before a merge that deletes its head branch, retarget every open PR based on that branch to the target line (`gh pr list --base <branch>`, then `gh pr edit <n> --base <target line>`), each retarget a PR mutation that the merge's own gate names, so one answer covers the merge and its retargets: the forge closes a PR whose base branch is deleted, which ends its open review, and reopening it needs the deleted base restored first. After a squash, a retarget leaves the old commits outside the target line, so that PR's branch then takes the target line's tip under the rule above.

### Squash and stacked merges

For stacked heads, when the product line's current tree equals the tree of an ancestor of the next head, merge the product line into that head resolving every conflict to the head's side, prove an empty diff against the tested head, and squash pinned to the new SHA; the fresh verdict confirms the equal tree and the unchanged own diff. Without that equality, inspect every difference and never discard product-line changes.

A multi-commit branch gets an explicit subject and body on its squash merge; where the project requires a commit trailer, the squash message carries it, and the Lead reads the landed squash commit's message on the product line: a required trailer missing there is an incident, never a fix-up push.

### After a merge

Right after any merge the Lead verifies the landed tree against the pinned reviewed head (or the `git merge-tree --write-tree` result); a mismatch is an incident. After a squash of a head that did not take the product line, the Lead also runs the light checks on the product line's new head, since a change there can break the PR's code in a file the PR did not touch.

A check that passed on the reviewed head but fails after integration is an integration finding: classify its cause, route the bounded fix to the owning Engineer in partitioned mode or repair the declared scope in solo-Lead mode, and require fresh evidence and a fresh review of the resulting head.

### CI run reconciliation

When a push or merge triggers CI, record the run ID in the relevant ledger line and as an `OWED` check, taking the run ID from the check runs on the head's full 40-character SHA (`git rev-parse <ref>`, then `gh api --paginate repos/<owner>/<repo>/commits/<sha>/check-runs`, the run ID inside the `details_url` of each check run whose `app.slug` is `github-actions`, since another app's check run links elsewhere): an abbreviated SHA matches nothing, and `gh run list --commit <sha>` or the runs API's `head_sha` filter can lag and list no run for a while after one exists on that SHA (seen during a GitHub Actions incident), so an empty answer there never means CI did not start.

Reconcile that run exactly once by ID with one command, either one blocking `gh run watch <id> --exit-status` in the merging turn or one check at the next intake or wake, and before the final handoff/closeout at the latest; never poll it.

A `RED` result is a red-CI attention event and a finding on the product line, resolved before final handoff/closeout and before staffing new work; no `OWED` check may remain unreconciled.

## Local operations

After a merge has landed, the Lead MAY run a named local operation on the Human's checkout — for example, a dev DB migrate/seed, or a preview-server restart that targets the dedicated preview checkout following the landed line rather than the canonical work tree ("Ownership and topology") — only when the project's `local-ops` config key lists that exact command. If the key is absent, the operation remains Human-owned.

Each run appends one `kind=local-ops` ledger row using the pinned row grammar. The operation is confined to dev/disposable data and named commands only; it NEVER performs or substitutes for an external write, and never delegates the execution of push, PR mutation, merge, or deploy ("Gates and ledger").
