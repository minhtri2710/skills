# Stacked merges

Stacked merges: heads that each stack on the previous one, each with its lanes and a `PASS`
on itself, merge in stack order. Each head after the first changes files the head merged
just before it changed, so it takes the product line before its own merge (step 6). When
the product line's current tree equals the tree of an ancestor of the head, merge the
product line into the head resolving every conflict to the head's side, prove the new
head's tree equals the tested head (empty diff), and squash pinned to the new head's SHA.
No lane reruns, since the lanes carry by step 5's carry rule; the new head is still
reviewed again (step 6), a review that confirms the equal tree and the unchanged own diff.

Before a merge that deletes its head branch, list the open PRs based on that branch
(`gh pr list --base <branch>`) and retarget each to the product line
(`gh pr edit <n> --base <product line>`). The forge closes a PR whose base branch is
deleted; two stacked PRs closed that way could only be reopened as new PRs, without
their review history. After a squash, the commits under a retargeted head are no longer
ancestors of the product line, so that head takes the product line as above before its
own merge.
