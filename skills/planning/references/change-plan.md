# Change Plan

Plan one feature or requirement change before building it, so that the riskiest
assumption is tested first, what the change makes obsolete is removed with it, and
every step ends in evidence. The plan is the user's to approve; it authorizes nothing
by itself.

## 1. Start from the consumer

Name who notices the change (a user, a caller, an operator, another service) and
describe what they do and see once it is done, in their words: the screen, the
response, the command output, the error. That description is the target. When two
readings of the request lead to different targets, ask.

Complete when the target is written from the consumer's side and the user recognises
it.

## 2. Read what it touches

Read the code, contracts, data, tests, and documents the target touches, and name the
owner of each fact it changes: the module, table, or service that is the source of
truth. Get the data shape right before the logic: when the target needs a fact that no
owner holds, or that two owners hold, the plan starts there.

List what the change makes obsolete: code paths, flags, fields, tests, docs, and
callers of a replaced interface. Each is deleted in the step that obsoletes it, not
left for later. Removing before adding often makes the change smaller.

Complete when each changed fact has one owner and the obsolete list is written.

## 3. Rank the unknowns

List what the plan assumes but has not seen: a library behavior, a data volume, a
performance budget, a consumer's tolerance for a change, a migration's duration.
Rank them by how much of the plan collapses if each is wrong. The first steps answer
the highest-ranked unknowns as cheaply as possible: a probe, a prototype, a query, or
a question to the user.

Complete when every unknown is ranked and the top ones have a step that answers them.

## 4. Cut verifiable steps

Order the steps: unknowns first, then the shared groundwork later steps need, then
vertical cuts, each ending in an observation that proves it (a test going green, a
measured number, the target behavior on the real route). A contract and all its
callers change in one step; no step leaves a second path behind. When a step
repeats the same edit across many places, make building a script or codemod for it a
step of its own, and prove it on the first place before running it on the rest.

For each step give: what it delivers, the evidence that proves it, what it deletes,
and what it depends on.

Complete when every step has its evidence and the obsolete list is fully assigned.

## 5. Adapt as evidence arrives

After each step, compare what it showed with what the plan assumed. When an unknown
resolves against the plan, stop and revise the remaining steps before continuing; tell
the user what changed and why. Approvals, permissions, and gates already set keep
applying; a revised plan needs approval again for anything it adds beyond what was
approved.

## Report

The target, the owners, the ranked unknowns and how each was or will be answered, the
steps with their evidence and deletions, and, as work proceeds, each revision with the
evidence that forced it.
