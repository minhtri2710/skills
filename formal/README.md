# Formal checks

Checks that explore every case of a repository behavior within stated bounds. They are
repository tooling, not part of any skill, and are kept honest by
`tests/test_formal_mailbox_check.py`.

## Mailbox append and recovery

`formal/mailbox_check.py` drives the real functions of
`skills/agent-delivery-workflow/scripts/mailbox.py` (`append_entry`, `select_entries`,
`_entries`) on scratch files under a temporary state root. Git and the clock are stubbed;
it touches nothing outside that directory.

```sh
python3 formal/mailbox_check.py                         # 3 appends, bodies of up to 2 lines
python3 formal/mailbox_check.py --appends 5 --lines 0   # deeper recovery search
```

Exit 0 means every property holds and every negative control is violated. Exit 1 prints
the shortest counterexample (search is breadth-first).

| Check | Property, and the harm when it breaks |
| --- | --- |
| roundtrip | A successful append adds one entry whose body reads back as written; earlier entries are unchanged; a refused append leaves the file byte-identical. Otherwise the Supervisor acts on text the Lead did not write. |
| recovery, cursor `after` | Sweeping with `--headers --after N`, handling entries in order, stopping after any of them and recording the last number handled (`skills/agent-delivery-workflow/references/supervisor.md`, "What the Supervisor sees"), handles every entry exactly once once the mailbox is drained, however appends sharing a second interleave. Otherwise an ATTENTION event is lost or acted on twice. |
| recovery, cursors `since` and `count` | Negative controls: the two cursors that doctrine forbids. Each must yield a counterexample, or the check cannot fail. |

Bounds and assumptions: up to `--appends` entries; appends at the same second as the
previous one or the next; header-only entries in the recovery search; body lines from
`mailbox_check.LINES`. Not modelled: concurrent appenders, a mailbox edited by hand,
the wake, and `O_APPEND` atomicity, which the operating system provides.

Correspondence: append, parse and select are the production code itself, so an edit
to them is seen by the next run. The Supervisor's sweep loop is a model of
the doctrine cited above. The tests replace `select_entries` with one that skips an
entry and confirm the recovery check rejects it.

### Open finding

Last confirmed against commit `1e1ba2b` plus the working tree of 2026-12-17, the
roundtrip check is violated: a body whose last line is `---` reads back without
that line while its entry is the last one. Once a later entry is appended, it reads
back with it. `_entries` drops a trailing `---` line as the next entry's separator, and only
the next append writes that separator. The same entry therefore reads differently over
time. It is reported, not fixed: changing the delivery runtime needs its own request.
`tests/test_formal_mailbox_check.py` pins the counterexample, so a fix must update the
test and this note.
