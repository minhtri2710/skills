# Light-coordination path

Split from `lead.md`; read when its pointer there says. A quoted heading without a file name is in this file or, if absent here, in `lead.md`.

## Eligibility

A Delivery run MAY use the light-coordination path — a trim of coordination bookkeeping only, never of any safety gate — when ALL of these hold, tested against the code and the request rather than a label:

1. **Single owner** — solo-Lead, or exactly one Engineer; no partition.
2. **Localized, low blast radius** — the change is confined to one owned scope as concrete paths (a single file or a tightly localized set) and changes NO contract surface (the list in "Partitioning scopes").
3. **Objectively settled** — EITHER the Human specified the exact diff, OR correctness is decided by a repository check with no design judgment left open.
4. **No hard gate** — the work triggers no class in "Hard-gate classes". Any hard-gate trigger disqualifies the run from this path, and it takes full coordination.

## Reduced bookkeeping

On this path, and ONLY the coordination overhead is trimmed:

- The intake record, the quiet-head evidence, and the final handoff are kept as ONE combined record in the shape of `templates/light-coordination-record.txt`, instead of separate per-step artifacts; every acceptance fact still appears in it — lane, mode, owner, the exact SHA, each acceptance command and its real exit code, the review verdict, one line per ledger row, and the handoff prediction. No evidence is lost, only fewer files.
- The attention-event set collapses to the mandatory floor — any Human gate opening — so no separate per-step relay is sent.
- Checkpoint (a) design-approval MAY be skipped ONLY when condition 3 is met by a Human-specified diff, because there is no design to approve; when correctness rests on the trivially-verifiable branch WITHOUT a Human-specified diff, the design is the Lead's and checkpoint (a) stands.

On the light-coordination path the record is the combined one, which carries every intake field except mode reason, dependencies and Human gates, which `Qualifies` fixes, with `Owners` and `Partition` carried as `Owner`.

## Mandatory gates

**Still mandatory on this path, unchanged and non-negotiable.** The path never removes, defers, or shortens any of these; a run that would need to is not eligible and takes full coordination:

- the frozen anchors ("Frozen anchors"), among them the review in "Delivery steps" step 8 — checkpoint (b) — never skipped, and one ledger row per external write;
- the R1 evidence requirement: changed behavior has a repository check and/or independent source-grounded review as set out in "R1 evidence boundaries";
- every Human gate ("Human-owned gates", and the Scope-OUT list in `delegation.md`, "Authority mode": production deploy, version tags, secrets, force-push) unchanged, resolved only by a Human decision or an in-force standing delegation covering it.
