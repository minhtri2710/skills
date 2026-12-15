# Stacked merges

Stacked merges: heads that each stack on the previous one, each with its lanes and a `PASS`
on itself, merge in stack order. After each squash, fetch the new product line and recheck
both tips. Each head after the first changes files the head merged just before it
changed, so it takes the product line before its own merge (step 6). When the product
line's current tree equals the tree of an ancestor of the head, merge the product line
into the head resolving every conflict to the head's side, prove the new head's tree
equals the tested head (empty diff), and squash pinned to the new head's SHA. Without
that tree equality, inspect every difference from the tested head and never resolve a
conflict by discarding product-line changes. No lane reruns, since the lanes carry by
step 5's carry rule; the new SHA still needs a fresh verdict (step 6), a review that
confirms the equal tree and the unchanged own diff. Verify the landed tree against the
pinned head; a mismatch is an incident.

Before a merge that deletes its head branch, list the open PRs based on that branch
(`gh pr list --base <branch>`) and, within the approved scope, retarget each to the
product line (`gh pr edit <n> --base <product line>`), then verify each new base. If
retargeting is not authorized or fails, keep the branch. The forge closes a PR whose base
branch is deleted, which ends its open review; reopening it needs the deleted base
restored first. A retargeted head then merges by the proof above while the product line's
tree still equals the tree of one of its ancestors, and otherwise takes the product line
under step 6.
