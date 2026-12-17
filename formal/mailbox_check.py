#!/usr/bin/env python3
"""Bounded exhaustive check of the Supervisor mailbox: appends read back exactly, and the --after cursor loses nothing.

Repository-specific; not part of any skill. It drives the real functions of
skills/agent-delivery-workflow/scripts/mailbox.py on scratch files under a temporary
state root, with git and the clock stubbed, and writes nothing else.

roundtrip  Over every sequence of appends within the bounds: an append that succeeds adds
           exactly one entry whose body reads back as written ("" for header-only), earlier
           entries read back unchanged, and a refused append leaves the file byte-identical.
recovery   Over every interleaving of appends (in the same second or the next) with
           Supervisor sweeps that handle entries in order and may stop after any of them:
           once the mailbox is drained, every entry was handled exactly once.

The recovery cursor the doctrine prescribes (supervisor.md: record the last consecutive
entry number handled, sweep with --headers --after N) is the property. Two cursors it
forbids are negative controls and must be violated: "since" resumes from the last
handled timestamp, "count" records how many entries the sweep returned.
"""
from __future__ import annotations

import argparse
import itertools
import sys
import tempfile
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "agent-delivery-workflow" / "scripts"))

import gitops  # noqa: E402
import mailbox  # noqa: E402
import state_root  # noqa: E402

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
LINES = ("", "x", "---", "## x", " ---")
CURSORS = ("after", "since", "count")


class Scratch:
    """One project mailbox under a temporary state root, with git and the clock stubbed."""

    def __init__(self, base: Path) -> None:
        self.root = base / "projects"
        (self.root / "p").mkdir(parents=True)
        self.path = self.root / "p" / "supervisor-mailbox.md"
        self.cache: Dict[Tuple[int, ...], str] = {}

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()

    def append(self, body: Optional[str], second: int) -> None:
        with mock.patch.object(state_root, "STATE_ROOT", self.root), \
                mock.patch.object(gitops, "git", return_value="a" * 40), \
                mock.patch.object(mailbox, "_now", return_value=START + timedelta(seconds=second)):
            mailbox.append_entry(str(self.path), sender="lead", recipient="supervisor", repo=".",
                                 event="e", attention=None, body=body)

    def text(self) -> str:
        return self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    def written(self, seconds: Tuple[int, ...]) -> str:
        """The mailbox after header-only appends at these seconds, built by the real append_entry."""
        if seconds not in self.cache:
            self.clear()
            for second in seconds:
                self.append(None, second)
            self.cache[seconds] = self.text()
        return self.cache[seconds]


def bodies(max_lines: int) -> List[Optional[str]]:
    found: List[Optional[str]] = [None]
    for n in range(1, max_lines + 1):
        found += ["\n".join(lines) for lines in itertools.product(LINES, repeat=n)]
    return found


def check_roundtrip(scratch: Scratch, appends: int, max_lines: int) -> Tuple[int, Optional[List[str]]]:
    """Shortest sequences first, so a counterexample is a shortest one."""
    choices = bodies(max_lines)
    cases = 0
    sequences = (seq for length in range(1, appends + 1) for seq in itertools.product(choices, repeat=length))
    for sequence in sequences:
        cases += 1
        scratch.clear()
        expected: List[str] = []
        trace: List[str] = []
        for second, body in enumerate(sequence):
            before = scratch.text()
            try:
                scratch.append(body, second)
            except ValueError as error:
                trace.append(f"append body {body!r}: refused ({error})")
                if scratch.text() != before:
                    return cases, trace + ["the refused append changed the file"]
                continue
            trace.append(f"append body {body!r}")
            expected.append("" if body is None else body.rstrip("\n"))
            read = [entry.body for entry in mailbox._entries(scratch.text())]
            if read != expected:
                return cases, trace + [f"bodies read back {read!r}, written {expected!r}"]
    return cases, None


def sweep(text: str, cursor: str, mark: object) -> List[Tuple[int, str]]:
    """(entry number, timestamp) of each entry one sweep returns, from the real select_entries."""
    total = len(mailbox._entries(text))
    if cursor == "since":
        lines = mailbox.select_entries(text, since=mark, headers=True) if mark else \
            mailbox.select_entries(text, headers=True)
        first = total - len(lines) + 1
        return [(first + i, mailbox.parse_header(line).timestamp) for i, line in enumerate(lines)]
    found = []
    for line in mailbox.select_entries(text, after=mark, headers=True):
        number, header = line.split("\t", 1)
        found.append((int(number), mailbox.parse_header(header).timestamp))
    return found


def check_recovery(scratch: Scratch, cursor: str, appends: int) -> Tuple[int, Optional[List[str]]]:
    """Breadth-first, so a counterexample is a shortest one. State: append seconds, cursor mark, handled."""
    start: Tuple[Tuple[int, ...], object, Tuple[int, ...]] = ((), None if cursor == "since" else 0, ())
    seen = {start}
    queue = deque([(start, [])])
    while queue:
        (seconds, mark, handled), trace = queue.popleft()
        offered = sweep(scratch.written(seconds), cursor, mark) if seconds else []
        twice = sorted({n for n in handled if handled.count(n) > 1})
        if twice:
            return len(seen), trace + [f"entry {twice} handled twice"]
        if len(seconds) == appends and not offered:
            missing = sorted(set(range(1, appends + 1)) - set(handled))
            if missing:
                return len(seen), trace + [f"drained: entry {missing} never handled"]
        moves = []
        if len(seconds) < appends:
            now = seconds[-1] if seconds else 0
            for second in sorted({now, now + 1}):
                moves.append((f"Lead appends entry {len(seconds) + 1} at second {second}",
                              (seconds + (second,), mark, handled)))
        for stop in range(1, len(offered) + 1):
            done = offered[:stop]
            if cursor == "after":
                new_mark: object = done[-1][0]
            elif cursor == "since":
                new_mark = done[-1][1]
            else:
                new_mark = mark + len(offered)
            moves.append((f"Supervisor sweeps, is offered {[n for n, _ in offered]}, handles {[n for n, _ in done]}, "
                          f"records {new_mark!r}", (seconds, new_mark, handled + tuple(n for n, _ in done))))
        for label, state in moves:
            if state not in seen:
                seen.add(state)
                queue.append((state, trace + [label]))
    return len(seen), None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exhaustive bounded check of mailbox.py append read-back and --after recovery.",
        epilog="Exit 0 when the properties hold and every negative control is violated; 1 otherwise.")
    parser.add_argument("--appends", type=int, default=3, help="appends per case (default 3)")
    parser.add_argument("--lines", type=int, default=2, help="body lines per append in roundtrip (default 2)")
    args = parser.parse_args(argv)
    if args.appends < 1 or args.lines < 0:
        parser.error("--appends is at least 1 and --lines at least 0")
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Scratch(Path(tmp))
        print(f"checking {Path(mailbox.__file__).resolve().relative_to(ROOT)}; bounds: {args.appends} appends, "
              f"bodies of up to {args.lines} lines from {LINES!r}")
        cases, trace = check_roundtrip(scratch, args.appends, args.lines)
        print(f"roundtrip: {cases} append sequences: " + ("holds" if trace is None else "VIOLATED"))
        for line in trace or []:
            print(f"  {line}")
        ok = trace is None
        for cursor in CURSORS:
            states, trace = check_recovery(scratch, cursor, args.appends)
            expected = cursor == "after"
            role = "property" if expected else "negative control, must be violated"
            print(f"recovery with cursor {cursor} ({role}): {states} states: "
                  + ("holds" if trace is None else "VIOLATED"))
            for line in trace or []:
                print(f"  {line}")
            ok = ok and (trace is None) == expected
    print("result: " + ("every property holds and every control is violated" if ok else "FAILED: see above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
