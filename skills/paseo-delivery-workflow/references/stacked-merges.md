# Stacked merges

Stacked merges: heads that each stack on the previous one, each with its lanes and a `PASS`
on itself, merge in stack order. A stacked head need not contain the product line's current
head when the product line's current tree equals the tree of an ancestor of the head; its
squash then lands tree-equal to the head, with no product-line merge or lane rerun. When the
forge refuses such a head because its merge base is the pre-squash product line, merge the
product line into the head resolving every conflict to the head's side, prove the new head's
tree equals the tested head (empty diff), and squash pinned to the new head's SHA; no lane
reruns.

Before a merge that deletes its head branch, list the open PRs based on that branch
(`gh pr list --base <branch>`) and retarget each to the product line
(`gh pr edit <n> --base <product line>`). The forge closes a PR whose base branch is
deleted, which ends its open review; reopening it needs the deleted base restored first.
A retargeted head then merges by the proof above while the product line's tree still
equals the tree of one of its ancestors, and otherwise takes the product line under
step 6.
