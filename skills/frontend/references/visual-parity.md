# Visual Parity

Compare a candidate web UI to a fixed reference by image diff, not by eye.
For comparison only, change neither side. For a migration, the pre-change
rendering is the reference. If either side is unavailable, report blocked.

## 1. Baseline first

Use supplied baseline images for the states and settings they document.
Otherwise, before changing anything, capture the reference for each component or
page in every state that matters (default, hover and focus, loading, empty, error,
long text) at the viewports the product supports. Use the project's existing visual
test harness when it has one; otherwise use an installed browser automation tool, and
ask before installing one. Make the rendering deterministic: fixed data, fonts loaded,
animations and carets off, a fixed clock, the same browser version, viewport, and
device scale factor. For a runnable baseline, capture twice: two captures of the same code must
diff to zero, or the harness is not ready. No baseline, no parity claim.

## 2. Hold the spec

The baseline images, the harness, and the threshold do not change during the work. A
diff is fixed in the new code, not by restructuring the component to dodge a state,
regenerating the baseline, or raising the threshold. The threshold is zero pixels
unless the user agrees to another value with a reason, such as antialiasing that
differs between renderers. If a baseline looks wrong, stop and ask.

## 3. One component at a time

For an authorized migration, start with shared primitives. For each component
capture matching states and compare under the frozen settings. Report the raw
delta even within tolerance; exceeding the agreed threshold fails the case.
For an authorized fix, inspect the diff, correct the candidate and rerun.
Check keyboard use and focus order separately where runnable; images cannot
prove them.

## Report

For each component: the states and viewports compared, the diff result, and the cause
of any accepted difference. Then the harness location and command, the browser and
version, and what is left. Commit, push, or update baselines only when the user asks.
