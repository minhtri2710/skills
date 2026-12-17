# Throwaway Prototype

A prototype is throwaway code that answers one question. The question decides
the shape; answering the wrong question wastes the whole prototype, so name it
first, in a visible line at the top of the artifact.

## Pick the branch

- **"Does this logic or state model feel right?"** builds a logic demo: one
  self-contained HTML file a non-developer can double-click.
- **"What should this look like?"** builds a UI prototype: several variants on
  one route, switched from a floating bar.
- **"Does this library, runtime, or service behave the way the design assumes?"**
  builds a probe: a script that answers the question against the installed
  versions.

When the question is ambiguous and the user is not reachable, choose by the
surrounding code (a backend module wants logic, a page or component wants UI, a
question about installed behavior wants a probe) and state the assumption at the top.

## Rules for every prototype

- Throwaway from the first line, and named so a casual reader sees it, with
  `prototype` (or `probe`) in the name.
- Trivial to run: one double-click, or one command.
- No tests, no error handling beyond what makes it run, no abstraction, no
  generalising for a later need. A prototype that needs tests is no longer one.

## Rules for the logic demo and the UI prototype

- Put it next to the module or page it is exploring.
- No persistence; state lives in memory. Persistence is what the prototype is
  checking, not something it depends on. When the question is about a database,
  use a scratch store with "PROTOTYPE, wipe me" in its name.
- Surface the full relevant state after every action or on every variant switch.

When there is no precedent and the choice depends on how alternatives behave,
run the same revealing scenario against two or three different designs. Name
what would favor each before comparing them. One demo suffices when only one
model is in question.

## Logic demo

Put the logic in one `<script>` block as a small pure module: a reducer
`(state, action) => state`, an explicit state machine, a set of pure functions, or
a class with a clear method surface — whichever fits the question, not whichever
is easiest to wire. It touches no DOM; the page calls in and nothing flows back.
That keeps the model under discussion separate from the controls driving it.

The page is plain HTML, CSS, and JS with everything inline, written in domain
language, laid out top to bottom: the question; the current state as labelled
fields, re-rendered after every click with what just changed; free-play buttons,
one per action, always available; and guided walkthroughs, one tab per scenario,
each a plain-language setup plus the ordered buttons to press, resetting to a
known state when started. Pick scenarios that are hard to reason about on paper:
the happy path, a tricky edge, an action that should be illegal.

## UI prototype

Default to three variants; more than five is noise. Prefer mounting them on the
existing route, gated by a `?variant=` search param, with the real header, data,
and density around them; an empty new route hides the design problems a
populated one exposes. Create a throwaway route only when nothing can host the
variants, following the project's routing convention.

Variants are structurally different: different layout, information hierarchy,
and primary affordance, not different colours. Two drafts that come out alike
mean one is redone under an explicit constraint ("no card grid"). Each is a
clearly named export; a shared switcher component reads the param, cycles with
arrows and the arrow keys (not while an input is focused), updates the URL so a
variant is shareable, looks unlike the design under judgment, and is hidden in
production builds so a stray merge cannot ship it. Use fixtures or authorized read-only data. Stub writes and external sends.

## Probe

For a question about behavior outside the code being designed: a library's retry
or ordering rules, a database's isolation level, a filesystem's rename semantics, a
CLI's exit codes, a parser's edge cases. A probe is a script, not a page: it lives in
a scratch directory rather than beside the module, and it prints what it observed.

1. **Predict.** Before running anything, write down what each design option needs
   to be true and what outcome would refute it. A probe that makes no prediction can
   only confirm what you expected.
2. **Pin the subject.** Record the exact versions in use, read from the lockfile,
   the manifest, or the binary's `--version`, and the platform. When the
   installed version differs from the one production runs, say so. The probe
   answers only for the version it ran.
3. **Isolate.** Run against a scratch directory, a throwaway database or container,
   or a local fake that you can show behaves like the real service on the question.
   Never use shared or production state. Use no credentials, no network, and no
   install unless the user approves that probe.
4. **Run the smallest script** that reaches the behavior, enough times to see
   variation when timing or concurrency is involved. Keep its output.
5. **Decide.** State which prediction held, the design choice that follows, and
   what the probe did not cover: other versions, load, platforms, failure modes it
   never triggered. A probe that was blocked or inconclusive decides nothing. Say so
   and name the missing fact.

## Hand over and capture

For a logic demo or UI prototype, give the user the file or the URL and the variant
keys. The useful feedback is "that should not be possible" or "the header from B with
the sidebar from C"; add actions and scenarios as they ask. For a probe, give the
script, the pinned versions, its kept output, and which prediction held. When the
question is answered, report the verdict, what the prototype demonstrated, what
remains untested, and where it lives. Stop there. Choosing a variant does not authorize production integration or
deletion. Clean up only agreed throwaway artifacts. If separately asked to
implement, build to production standards rather than shipping a variant.
