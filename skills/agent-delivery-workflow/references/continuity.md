# Seat identity and continuity

Split from `lead.md`; read when its pointer there says. A quoted heading without a file name is in this file or, if absent here, in `lead.md`.

## Relaunch and doctrine

Classify a redeploy with `git diff --stat <installed-head>..<new-head> -- skills/agent-delivery-workflow`: docs the seat never loads need no relaunch; changes to `SKILL.md`, `references/`, `templates/`, or `scripts/` take effect at the next slice or delivery boundary, not immediately, so per-commit relaunch is unnecessary; changes to global allow rules or a kind's start args require relaunch before that seat's next Peer start. Relaunch only at a slice or delivery boundary, never mid-flight with Peers outstanding; follow `relaunch.md`.

Batch doctrine edits so standby Leads relaunch once per batch rather than once per finding, but batching never holds a correctness fix ("Correctness and relaunch").

A compaction reprime prompt carrying `relaunch-recommended` means that at the next slice or delivery boundary, never mid-flight with Peers outstanding, the Lead writes the context pack and asks for the relaunch by opening a Human gate, whose attention event goes through the Supervisor mailbox; the Human, or Supervisor as the Human's hands, performs it.

### Context pack

Relaunch is a fresh start pointed at a context pack, not a resume, and the replacement applies the backend rule in `relaunch.md` to the recorded `backend:` line before any seat command: before exit, the outgoing seat writes `~/.agent-delivery/projects/<project-slug>/context-pack.md`; the Human, or Supervisor as the Human's hands, clears the old seat and starts the replacement where `supervisor.md`, "Authority" directs, with the replacement kind's `dialog=` posture set as at Lead start and a prompt naming that fixed path.

The replacement has none of the outgoing context; the pack and prompt are its whole account. It verifies installed doctrine before acting. If rules moved between files, affected packs must REWRITE, not append, their citations at next relaunch.

A relaunch-instruction version and the pack are not confirmation. The pack carries every load-bearing item and nothing else. Preserve exactly: role, outcome, acceptance boundary, recorded intake lane/mode/plan/partition (including active high-risk plan rollback, recovery, and stop conditions); Lead and Supervisor handles; every Peer handle, name, kind, disposition, owned paths, and Reviewer exact head; verification ledger, every open Human gate; decisions, routed findings, and next concrete action.

Where the pack refers to a mailbox entry or ledger row, cite its shape by path — `templates/mailbox-entry.txt` or `scripts/gate_row.py` — and do not paraphrase or restate its fields; the cited artifact is the sole authority for that shape. Over-compression guard: never drop the ledger, pending gate, active conditions, or any load-bearing context.

## Recovery

After compaction or relaunch, follow `relaunch.md`'s ordered recovery checklist before acting. A missing recovery pointer or `ENOENT` is reportable and non-blocking: report the defect and continue without treating it as a blocking precondition or repeatedly rereading large documents.

The Supervisor-side compaction reprime observer may supply pointer-only paths; it does not replace recovery or authorize an external write.
