# Issue Intake

Decide what a newly reported problem is before anyone fixes it. It might be a duplicate
of a known issue by cause, already fixed, a regression of a closed issue, a new bug, or
too vague to tell. The output is a classification with evidence. Intake takes no tracker
action: it opens, closes, labels, links, comments on, and reopens nothing. Each of those
is a write the user does or authorizes after reading the result.

Assume no access you have not checked: the tracker, a candidate fix, a way to bisect,
permission to run code, or a separate checkout may each be missing. Work with what is
available. Each check you could not run lowers the class it would have confirmed to
**related** or a **possible** regression, never higher, and goes in the report as a
named gap.

## 1. Restate the report as a symptom

Write down what was observed, where (version, commit, environment), what was expected,
and the steps or input that produced it. Keep the reporter's words for the symptom and
mark everything else as your inference. A report with no observable symptom, or one
that mixes several, gets the **ambiguous** class (step 4), not a guess.

## 2. Search by cause, not by wording

Two reports with the same words can have different causes, and one cause can produce
very different reports. Search whichever of the tracker, the commit log, and the code
you can read (read-only) for:

- the failing component, function, error code, or stack frame, not only the title's words;
- the condition that triggers it: input shape, configuration, platform, timing;
- commits that touched that code since the reporter's version (`git log <their version>..HEAD -- <path>`);
- closed issues on the same path, including ones closed as fixed.

A candidate counts as the same issue only when a cause links them: the same code path
and trigger. A shared message string is not enough. When you cannot see the cause yet,
the candidate is **related**, not a duplicate.

## 3. Check the existing fix and regression cases with evidence

- **A fix seems to exist** (a merged commit or open PR on the path): when running code
  in an isolated checkout is allowed, check it by running the reporter's symptom on
  the fixed head and on its unfixed parent, following `existing-fix-verification`
  (`verification` skill) if that skill is installed. Only that result says "already
  fixed". Without it, say a candidate fix is unconfirmed.
- **A closed issue matches by cause:** a regression is **confirmed** only with all
  three: a version after the fix where the symptom was shown gone (a known working
  version), the fix present in the reporter's version, and the symptom reproduced in
  the reporter's version. Short of any of the three, it is a **possible regression**;
  name which fact is missing. A closed issue alone proves nothing: closed is not
  verified. When a loop exists and running code is allowed, bisect between the known
  working version and the reporter's. Call the report **fixed in a later version**
  only when a later version is verified to contain a working fix, by the paired run above;
  the reporter's version predating a fix is not enough.

## 4. Classify

| Class | Evidence required |
| --- | --- |
| duplicate of N | same code path and trigger as N, which is still open |
| related to N, unverified | N looks alike, but the shared cause is not shown or a check above could not run; name what would decide |
| already fixed | a paired run shows the symptom gone at the fix and present before it |
| fixed in a later version | the reporter's version predates a verified fix |
| regression of N, confirmed | a known working version after N's fix, the fix in the reporter's version, and the symptom reproduced there |
| possible regression of N | N matches by cause, but one of the three facts for a confirmed regression is missing; name it |
| new bug | no candidate shares the cause; hand over for diagnosis (`bug-diagnosis`, `diagnosis` skill) with the restated symptom |
| ambiguous | the symptom or the version is missing; list the questions that would settle it |
| not a bug | the behavior matches a documented contract; cite it |

Pick one class per report. When the evidence supports two, say which fact would
decide between them; do not pick the more convenient one.

## Report

The restated symptom, the class, and its evidence (issue numbers, commits, the
reproduction result at each head). Also give the candidates you rejected and why, the
questions for the reporter if the class is ambiguous, and the tracker action you
recommend, worded as a recommendation and not done.
