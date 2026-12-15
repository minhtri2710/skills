#!/usr/bin/env python3
"""Unit tests for gate_row.py (C19 — the ledger row is derived, not typed)."""
from __future__ import annotations

import collections
import contextlib
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock
from pathlib import Path

import support
import gate_row
import gitops

SCRIPTS = support.ADW / "scripts"


def setUpModule() -> None:
    support.never_run("git", sys.executable)


BRIEF = "Merge the reviewed head. In scope: the merge only. Done when: the merge lands."


def brief_for(default_words: str, extra: tuple[str, ...]) -> list[str]:
    """`--brief` for a CLI call whose effective --words is the Human's, nothing otherwise."""
    words = default_words
    for flag, value in zip(extra, extra[1:]):
        if flag == "--words":
            words = value
    return ["--brief", BRIEF] if words in gate_row.HUMAN_WORDS and "--brief" not in extra else []


def make_repo(tmp: Path) -> Path:
    repo = support.temp_git_repo(tmp / "repo")
    for n in range(3):
        (repo / f"f{n}.txt").write_text(f"{n}\n")
        support.git(repo, "add", "-A")
        support.git(repo, "commit", "-qm", f"c{n}")
    return repo


class GateRowTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(dir=os.path.realpath("/tmp"))
        self.tmp = Path(self._tmp.name)
        self.repo = make_repo(self.tmp)
        self.ledger = self.tmp / "gates.md"
        self.ledger.write_text("# Gate ledger — test\n\n")
        self.addCleanup(self._tmp.cleanup)

    def run_main(self, argv: list[str]) -> int:
        """Run the CLI with its stdout and stderr captured, so a test run stays readable.

        stderr is kept on `self.err`: a refusal that exits 1 for the wrong reason
        is still a passing exit code, so the message is part of the assertion.
        """
        code, out, err = support.run_main(gate_row.main, argv)
        self.out, self.err = io.StringIO(out), io.StringIO(err)
        return code

    def append(self, *extra: str) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "merge", "--status", "resolved:human",
            "--words", "human", "--note", "merged the reviewed head", "--quote", "",
            *brief_for("human", extra), *extra,
        ])

    def append_repair_grant(self, finding: str = "F-1") -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "repair-grant", "--status", "recorded:granted",
            "--finding", finding, "--words", "selected", "--note", "repair grant",
            "--quote", "", "--brief", BRIEF,
        ])

    def append_review(self, base: str | None = None, status: str = "recorded:review-pass") -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "review", "--status", status,
            "--review-base", base or self.rev("HEAD~2"),
            "--words", "seat", "--note", "review passed", "--quote", "PASS",
        ])

    def append_review_fail(self, base: str | None = None) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "review", "--status", "recorded:review-fail",
            "--review-base", base or self.rev("HEAD~2"),
            "--words", "seat", "--note", "review failed", "--quote", "FAIL",
        ])

    def append_correction(self, target: str, *extra: str) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "correction", "--status", "recorded:correction",
            "--void", target, "--words", "seat", "--note", "verdict corrected",
            "--quote", "correction recorded", *extra,
        ])

    def append_local_ops(self, *extra: str) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "local-ops", "--status", "recorded:local-ops",
            "--op", "git status --short", "--after", f"main@{self.rev('HEAD')}",
            "--words", "seat", "--note", "ran the named local operation",
            "--quote", "git status --short", *extra,
        ])

    def append_standing_delegation(self, *extra: str) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "standing-delegation", "--status", "recorded:standing-delegation",
            "--who", "lead-beo-skills", "--scope", "scripts only",
            "--conditions", "after review", "--expiry", "until the Human's next message",
            "--words", "human", "--note", "delegation recorded",
            "--quote", "", *brief_for("human", extra), *extra,
        ])

    def append_handoff(self, *extra: str) -> int:
        return self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "handoff", "--status", "recorded:handoff",
            "--words", "seat", "--note", "delivery accepted at reviewed head",
            "--quote", "accepted", *extra,
        ])

    def rev(self, ref: str) -> str:
        return support.git(self.repo, "rev-parse", ref)

    def last_row(self) -> str:
        return [l for l in self.ledger.read_text().splitlines()
                if gate_row.ID_RE.match(l)][-1]

    def test_relative_ledger_is_refused_and_writes_nothing(self):
        scratch = self.tmp / "cwd"
        scratch.mkdir()
        prev = os.getcwd()
        os.chdir(scratch)
        try:
            rc = self.run_main([
                "--ledger", "gates.md", "--repo", str(self.repo),
                "--kind", "merge", "--status", "resolved:human",
                "--words", "human", "--brief", BRIEF, "--note", "n", "--quote", "",
            ])
        finally:
            os.chdir(prev)
        self.assertEqual(rc, 1)
        self.assertIn("not absolute", self.err.getvalue())
        self.assertFalse((scratch / "gates.md").exists())

    def fixture_row(self, gid: str, status: str, words: str = "human",
                    quote: str | None = None, resolves: str | None = None,
                    note: str = "fixture", kind: str = "merge") -> str:
        head = self.rev("HEAD")
        block = f" | review={self.rev('HEAD~2')}..{head} count=2" if kind == "review" else ""
        target = block + (f" | resolves={resolves}" if resolves else "")
        human = words in gate_row.HUMAN_WORDS
        brief = f" | brief={BRIEF}" if human else ""
        quote = ("" if human else "fixture") if quote is None else quote
        return (f"{gid} | 2026-09-06T00:00:00Z | kind={kind} | "
                f"main@{self.rev('HEAD')} | status={status} | record=timely"
                f"{target} | words={words}{brief} | note={note} | quote=\"{quote}\"")

    def chained(self, rows: list[str]) -> list[str]:
        out = rows[:1]
        for row in rows[1:]:
            out.append(row.replace(" | words=", f" | prev_hash={gate_row.row_hash(out[-1])} | words=", 1))
        return out

    def open_gates(self) -> list[str]:
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--open-gates",
        ]), 0, self.err.getvalue())
        return self.out.getvalue().splitlines()

    def test_dialog_channel_requires_selected_words_on_append_and_check(self):
        before = self.ledger.read_text()
        self.assertEqual(self.append(
            "--status", "open", "--channel", "supervisor-relay:dialog",
            "--words", "human",
        ), 1)
        self.assertIn("channel=supervisor-relay:dialog", self.err.getvalue())
        self.assertIn("words=selected", self.err.getvalue())
        self.assertEqual(self.ledger.read_text(), before)

        self.assertEqual(self.append(
            "--status", "recorded:merge", "--channel", "supervisor-relay:dialog",
            "--words", "selected",
        ), 0, self.err.getvalue())
        row = self.last_row().replace("words=selected", "words=human")
        self.ledger.write_text(row + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("channel=supervisor-relay:dialog", self.err.getvalue())
        self.assertIn("words=selected", self.err.getvalue())

    def test_a_dialog_row_requires_a_recorded_status(self):
        before = self.ledger.read_bytes()
        self.assertEqual(self.append(
            "--status", "open", "--channel", "supervisor-relay:dialog", "--words", "selected",
        ), 1)
        self.assertIn("channel=supervisor-relay:dialog requires status=recorded:<kind>", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_preview_row_builds_and_checks_the_next_row_without_writing_it(self):
        request = gate_row.RowRequest(
            kind="merge", status="resolved:human", words="human", brief=BRIEF, note="merged the reviewed head")
        absent = self.tmp / "absent" / "gates.md"
        self.assertTrue(gate_row.preview_row(absent, self.repo, request).startswith("G1 | "))
        self.assertFalse(absent.exists())
        self.assertEqual(self.append(), 0, self.err.getvalue())
        before = self.ledger.read_bytes()
        row = gate_row.preview_row(self.ledger, self.repo, request)
        self.assertTrue(row.startswith("G2 | "))
        self.assertIn(f"prev_hash={gate_row.row_hash(self.last_row())}", row)
        self.assertEqual(gate_row.append_row(self.ledger, self.repo, request).split(" | ")[0], "G2")
        briefless = gate_row.RowRequest(kind="merge", status="resolved:human", words="human", note="n")
        written = self.ledger.read_bytes()
        with self.assertRaisesRegex(gate_row.RowError, "brief= is required"):
            gate_row.preview_row(self.ledger, self.repo, briefless)
        self.assertEqual(self.ledger.read_bytes(), written)
        self.assertNotEqual(written, before)
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))), 2)

    def test_a_read_of_an_absent_ledger_names_the_ledger_not_a_deploy_row(self):
        absent = self.tmp / "absent" / "gates.md"
        for mode in ("--check", "--open-gates"):
            with self.subTest(mode):
                self.assertEqual(self.run_main(
                    ["--ledger", str(absent), "--repo", str(self.repo), mode]), 1)
                self.assertIn(f"{absent} holds no gate ledger", self.err.getvalue())
                self.assertNotIn("deploy", self.err.getvalue())

    def test_the_first_row_of_a_ledger_is_g1(self):
        self.ledger.write_text(self.fixture_row("G7", "resolved:human") + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("gate id G7 is not the next local id G1", self.err.getvalue())

    def test_seat_permission_denial_requires_system_words_shape_on_append_and_check(self):
        before = self.ledger.read_text()
        self.assertEqual(self.append(
            "--kind", "merge-gate", "--status", "open",
            "--words", "human", "--note", "blocked:seat-permission",
        ), 1)
        self.assertIn("blocked:seat-permission", self.err.getvalue())
        self.assertIn("words=none", self.err.getvalue())
        self.assertEqual(self.ledger.read_text(), before)

        self.assertEqual(self.append(
            "--kind", "merge-gate", "--status", "open",
            "--words", "none", "--quote", "",
            "--note", "blocked:seat-permission",
        ), 0)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)

        valid = self.fixture_row(
            "G1", "open", words="none", quote="", note="blocked:seat-permission",
            kind="merge-gate",
        )
        self.ledger.write_text(valid + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)

        invalid = self.fixture_row(
            "G1", "open", words="seat", quote="classifier denial",
            note="blocked:seat-permission", kind="merge-gate",
        )
        self.ledger.write_text(invalid + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("blocked:seat-permission", self.err.getvalue())
        self.assertIn("words=none", self.err.getvalue())

    def test_open_human_gate_requires_opt_in_mailbox_attention(self):
        row = self.fixture_row("G1", "open", words="none", quote="", kind="merge")
        self.ledger.write_text(row + "\n", encoding="utf-8")
        mailbox = self.tmp / "supervisor-mailbox.md"

        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
            "--mailbox", str(mailbox),
        ]), 1)
        self.assertIn("could not be read", self.err.getvalue())

        head = self.rev("HEAD")
        mailbox.write_text(
            "# Supervisor mailbox\n\n"
            "## lead-beo-skills -> supervisor | 2026-09-13T00:00:00Z | "
            f"ATTENTION project human gate G1 | HEAD {head}\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
            "--mailbox", str(mailbox),
        ]), 0)

        mailbox.write_text(
            "## lead-beo-skills -> supervisor | 2026-09-13T00:00:00Z | "
            f"ATTENTION project human gate {head} | HEAD {head}\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
            "--mailbox", str(mailbox),
        ]), 0)

        mailbox.write_text(
            "## lead-beo-skills -> supervisor | 2026-09-13T00:00:00Z | "
            f"ATTENTION project human gate G10 | HEAD {head}\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
            "--mailbox", str(mailbox),
        ]), 1)
        self.assertIn("G1", self.err.getvalue())

        for shape, entry in (
            ("answer header", f"## lead-beo-skills -> supervisor | 2026-09-13T00:00:00Z | human gate G1 | HEAD {head}"),
            ("minute timestamp", f"## lead-beo-skills -> supervisor | 2026-09-13T00:00Z | ATTENTION project human gate G1 | HEAD {head}"),
            ("another seat", f"## lead-beo-skills -> lead-other | 2026-09-13T00:00:00Z | ATTENTION project human gate G1 | HEAD {head}"),
            ("body line", f"ATTENTION project human gate G1 | HEAD {head}"),
        ):
            with self.subTest(shape):
                mailbox.write_text(entry + "\n", encoding="utf-8")
                self.assertEqual(self.run_main([
                    "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
                    "--mailbox", str(mailbox),
                ]), 1)
                self.assertIn("no matching ATTENTION entry", self.err.getvalue())

    def test_backdated_last_row_fails_check_with_timestamp_regression(self):
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        backdated = rows[1].replace(rows[1].split(" | ")[1], "2000-01-01T00:00:00Z", 1)
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + "\n".join([rows[0], backdated]) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.run_main(
            ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 1)
        self.assertIn("timestamp regression", self.err.getvalue())
        self.assertIn("2000-01-01T00:00:00Z", self.err.getvalue())

    def test_repair_cap_rejects_repeated_finding_since_boundary(self):
        self.assertEqual(self.append_repair_grant("F-1"), 0)
        self.assertEqual(self.append_repair_grant("F-2"), 0)
        self.assertEqual(self.append_repair_grant("F-1"), 1)
        self.assertIn("repair cap", self.err.getvalue())
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        duplicate = self.last_row().replace("G2", "G3").replace("finding=F-2", "finding=F-1")
        duplicate = duplicate.replace(
            f"prev_hash={hashlib.sha256(rows[0].encode('utf-8')).hexdigest()}",
            f"prev_hash={hashlib.sha256(rows[1].encode('utf-8')).hexdigest()}",
        )
        self.ledger.write_text(self.ledger.read_text(encoding="utf-8") + duplicate + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("repair cap", self.err.getvalue())

    def test_repair_grant_requires_finding_identity(self):
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "repair-grant", "--status", "recorded:granted",
            "--words", "selected", "--note", "repair grant", "--quote", "",
            "--brief", BRIEF,
        ]), 1)
        self.assertIn("requires finding= field", self.err.getvalue())

    def test_local_ops_append_readback_rederive_and_check(self):
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "local-ops", "--status", "recorded:local-ops",
            "--after", f"main@{self.rev('HEAD')}", "--words", "seat",
            "--note", "ran the named local operation", "--quote", "git status --short",
        ]), 1)
        self.assertIn("requires op= field", self.err.getvalue())
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append_local_ops(), 0)
        row = self.last_row()
        self.assertIn("kind=local-ops", row)
        self.assertIn("status=recorded:local-ops", row)
        self.assertIn("op=git status --short", row)
        self.assertIn(f"after=main@{self.rev('HEAD')}", row)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + "\n".join([
                rows[0], row.replace(" | op=git status --short", "")
            ]) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("requires op= field", self.err.getvalue())

    def test_standing_delegation_append_readback_rederive_and_check(self):
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "standing-delegation", "--status", "recorded:standing-delegation",
            "--who", "lead-beo-skills", "--scope", "scripts only",
            "--conditions", "after review", "--words", "human",
            "--note", "delegation recorded", "--quote", "",
            "--brief", BRIEF,
        ]), 1)
        self.assertIn("requires expiry= field", self.err.getvalue())
        self.assertEqual(self.append_standing_delegation(), 0)
        self.assertEqual(self.append_standing_delegation(), 0)
        row = self.last_row()
        self.assertIn("kind=standing-delegation", row)
        for field in ("who=lead-beo-skills", "scope=scripts only",
                      "conditions=after review", "expiry=until the Human's next message"):
            self.assertIn(field, row)
        self.assertTrue(row.endswith(f"| brief={BRIEF} | note=delegation recorded | quote=\"\""))
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + "\n".join([
                rows[0], rows[1].replace(" | expiry=until the Human's next message", "")
            ]) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("requires expiry= field", self.err.getvalue())

    def test_timestamp_expiry_cannot_be_mistaken_for_a_named_event(self):
        for n, expiry in enumerate(("2020-01-01T00:00:00.000Z", "2020-01-01T00:00:00+00:00"), 1):
            with self.subTest(expiry=expiry):
                self.assertEqual(self.append_standing_delegation("--expiry", expiry), 0, self.err.getvalue())
                self.assertEqual(self.append("--under", f"G{n}", "--words", "seat", "--quote", "merged"), 1)
                self.assertIn("expired", self.err.getvalue())
        before = self.ledger.read_bytes()
        for expiry in ("2020-13-31T00:00:00Z", "2020-01-01T00:00", "2021-01-01T12:00:00+05:00"):
            with self.subTest(expiry=expiry):
                self.assertEqual(self.append_standing_delegation("--expiry", expiry), 1)
                self.assertIn("expiry", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_replay_rejects_malformed_expiry_even_before_the_grant_is_used(self):
        self.assertEqual(self.append_standing_delegation(), 0)
        bad = self.last_row().replace("until the Human's next message", "2026-02-30T12:00:00Z")
        with self.assertRaisesRegex(gate_row.RowError, "expiry"):
            gate_row.validate_ledger([bad], self.repo)

    def test_standing_delegation_accepts_a_dialog_selected_option(self):
        self.assertEqual(self.append_standing_delegation(
            "--channel", "supervisor-relay:dialog", "--words", "selected",
        ), 0, self.err.getvalue())
        row = self.last_row()
        self.assertIn("words=selected", row)
        self.assertIn("channel=supervisor-relay:dialog", row)
        self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_under_names_an_in_force_delegation_and_records_the_seats_words(self):
        merge = ["--ledger", str(self.ledger), "--repo", str(self.repo), "--kind", "merge",
                 "--status", "resolved:standing-delegation", "--words", "seat",
                 "--note", "merged under delegation",
                 "--quote", "merged PR#1 at the reviewed head"]
        self.assertEqual(self.append_standing_delegation(), 0, self.err.getvalue())
        self.assertEqual(self.run_main([*merge, "--under", "G1"]), 0, self.err.getvalue())
        self.assertIn("| under=G1 | prev_hash=", self.last_row())
        self.assertIn('words=seat | note=merged under delegation | quote="merged PR#1', self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append_standing_delegation("--expiry", "2020-01-01T00:00:00Z"), 0)
        self.assertEqual(self.append_standing_delegation("--resolves", "G1"), 0, self.err.getvalue())
        for extra, message in (
            (["--under", "G2"], "under=G2 is not an earlier kind=standing-delegation row"),
            (["--under", "G3"], "under=G3 refused: the delegation expired at 2020-01-01T00:00:00Z"),
            (["--under", "G1"], "under=G1 refused: the delegation is revoked"),
            (["--under", "G4", "--words", "human", "--quote", "", "--brief", BRIEF], "requires words=seat"),
        ):
            with self.subTest(extra=extra):
                before = self.ledger.read_bytes()
                self.assertEqual(self.run_main([*merge, *extra]), 1)
                self.assertIn(message, self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_standing_delegation_rejects_words_outside_human_and_selected(self):
        before = self.ledger.read_bytes()
        self.assertEqual(self.append_standing_delegation("--words", "seat", "--quote", "act"), 1)
        self.assertIn("requires words=human or words=selected", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual(self.append_standing_delegation(), 0, self.err.getvalue())
        row = self.last_row().replace("words=human", "words=seat")
        self.ledger.write_text(row + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("requires words=human or words=selected", self.err.getvalue())

    def test_validation_checks_each_row_against_the_state_its_predecessors_leave(self):
        opened = self.fixture_row("G1", "open", words="none", quote="")
        closed = self.fixture_row("G2", "resolved:done", resolves="G1")
        rows = self.chained([opened, closed])
        state = gate_row.validate_ledger(rows, self.repo)
        self.assertEqual(state.rows, rows)
        self.assertEqual(state.open_gate_ids(), [])
        again = self.fixture_row("G3", "resolved:done", resolves="G1")
        for name, ledger, message in (
            ("a row resolves a gate its predecessors never opened",
             [self.fixture_row("G1", "resolved:done", resolves="G1")], "never-open"),
            ("a row resolves a gate its predecessors already closed",
             self.chained([opened, closed, again]), "already-closed"),
        ):
            with self.subTest(name), self.assertRaisesRegex(gate_row.RowError, message):
                gate_row.validate_ledger(ledger, self.repo)

    def git_verbs(self, rows: list[str]) -> collections.Counter:
        """The git subcommands `validate_ledger(rows)` starts as processes, counted."""
        with mock.patch.object(subprocess, "Popen", wraps=subprocess.Popen) as popen:
            gate_row.validate_ledger(rows, self.repo)
        return collections.Counter(call.args[0][3] for call in popen.call_args_list)

    def fixture_rows_on(self, heads: list[str], after: list[str] = ()) -> list[str]:
        """`after` plus one chained fixture merge row per head, ids and timestamps continuing it."""
        rows = list(after)
        stamp = rows[-1].split(" | ")[1] if rows else "2026-09-06T00:00:00Z"
        for gid, head in enumerate(heads, len(rows) + 1):
            row = self.fixture_row(f"G{gid}", "resolved:human").replace(
                "2026-09-06T00:00:00Z", stamp).replace(f"main@{self.rev('HEAD')}", f"main@{head}")
            if rows:
                row = row.replace(" | words=", f" | prev_hash={gate_row.row_hash(rows[-1])} | words=", 1)
            rows.append(row)
        return rows

    def test_validation_spends_a_fixed_number_of_git_processes_whatever_the_row_count(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.add_remote("HEAD")
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", "."), 0, self.err.getvalue())
        review_and_push = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        for n in range(29):
            support.git(self.repo, "commit", "--allow-empty", "-qm", f"e{n}")
        # 30 distinct heads, one of them the head the review and push rows share.
        heads = [self.rev(f"HEAD~{n}") for n in range(30)]
        self.assertEqual(self.git_verbs(self.fixture_rows_on(heads)), collections.Counter({"cat-file": 1}))
        pair = self.git_verbs(review_and_push)
        # merge-base and rev-list read the shared range once; rev-parse asks for origin/HEAD once.
        self.assertEqual(pair, collections.Counter(
            {"cat-file": 1, "diff-tree": 1, "merge-base": 1, "rev-list": 1, "rev-parse": 1}))
        self.assertEqual(self.git_verbs(self.fixture_rows_on(heads, after=review_and_push)), pair)

    def test_a_read_state_holds_each_ledger_row_once_and_answers_reviewed_unpushed_alone(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.assertEqual(self.append(), 0, self.err.getvalue())
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        state = gate_row.read_ledger_state(self.ledger, self.repo)
        self.assertEqual(state.rows, rows)
        self.ledger.unlink()
        self.assertEqual(gate_row.reviewed_unpushed(state, self.repo), {self.rev("HEAD"), self.rev("HEAD~1")})

    def check_last(self) -> int:
        return self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"])

    def test_a_standing_delegation_is_revoked_once_by_a_resolving_row(self):
        self.assertEqual(self.append_standing_delegation(), 0)
        self.assertEqual(self.append("--resolves", "G1"), 0, self.err.getvalue())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append("--resolves", "G1"), 1)
        self.assertIn("already-revoked", self.err.getvalue())

    def test_handoff_append_readback_rederive_and_check(self):
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "handoff", "--status", "recorded:done",
            "--words", "seat", "--note", "delivery accepted", "--quote", "accepted",
        ]), 1)
        self.assertIn("kind=handoff requires status=recorded:handoff", self.err.getvalue())
        self.assertEqual(self.append_handoff(), 0)
        row = self.last_row()
        self.assertIn("kind=handoff", row)
        self.assertIn("status=recorded:handoff", row)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)
        self.ledger.write_text(
            row.replace("status=recorded:handoff", "status=recorded:done") + "\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("kind=handoff requires status=recorded:handoff", self.err.getvalue())

    def test_quote_file_becomes_quote_and_round_trips(self):
        quote_file = self.tmp / "refused-command.txt"
        for name, data, extra, rc, expected in (
            ("a pipe is data", b"runtime denied command | --flag", (), 0,
             r' \| quote="runtime denied command \| --flag"$'),
            ("one trailing newline is stripped", b"runtime denied command\n", (), 0,
             r' \| quote="runtime denied command"$'),
            ("one trailing crlf is stripped", b"merge it\r\n", (), 0, r' \| quote="merge it"$'),
            ("a lone trailing cr is refused", b"merge it\r", (), 1,
             "quote= is one line; it holds line separator '\\r'"),
            ("an empty file needs words=none", b"", (), 1, "words=none"),
            ("an empty file with words=none lands an open gate", b"", (
                "--status", "open", "--words", "none", "--note", "awaiting review"), 0,
             r'status=open \|.* \| quote=""$'),
        ):
            with self.subTest(name):
                quote_file.write_bytes(data)
                before = self.ledger.read_bytes()
                self.assertEqual(
                    self.append("--words", "seat", "--quote", "", "--quote-file", str(quote_file), *extra), rc,
                    self.err.getvalue())
                if rc:
                    self.assertIn(expected, self.err.getvalue())
                    self.assertEqual(self.ledger.read_bytes(), before)
                else:
                    self.assertRegex(self.last_row(), expected)
                    self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_quote_and_quote_file_are_mutually_exclusive(self):
        quote_file = self.tmp / "refused-command.txt"
        quote_file.write_text("file quote", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "merge", "--status", "resolved:human",
            "--words", "human", "--brief", BRIEF, "--note", "merged the reviewed head",
            "--quote", "argument quote", "--quote-file", str(quote_file),
        ]), 1)
        self.assertIn("--quote", self.err.getvalue())
        self.assertIn("--quote-file", self.err.getvalue())

    def test_open_gates_refuses_quote_file_as_an_append_argument(self):
        missing = self.tmp / "not-read.txt"
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--open-gates", "--quote-file", str(missing),
        ]), 1)
        self.assertIn("--open-gates cannot be combined with append arguments", self.err.getvalue())
        self.assertNotIn("could not be read", self.err.getvalue())

    def test_the_read_modes_exclude_each_other_and_every_read_mode_excludes_append_arguments(self):
        for modes in (
            ("--check", "--open-gates"),
            ("--check", "--deployed-head", "example"),
            ("--open-gates", "--deployed-head", "example"),
        ):
            with self.subTest(modes), self.assertRaises(SystemExit) as caught:
                self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), *modes])
            self.assertEqual(caught.exception.code, 2)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--deployed-head", "example", "--kind", "merge",
        ]), 1)
        self.assertIn("--deployed-head cannot be combined with append arguments", self.err.getvalue())
        self.assertEqual(self.append_handoff(), 0, self.err.getvalue())
        before = self.ledger.read_bytes()
        for mode, extra in (
            ("--check", ["--kind", "merge", "--note", "x"]),
            ("--open-gates", ["--mailbox", str(self.tmp / "mailbox.md")]),
        ):
            with self.subTest(mode=mode, extra=extra):
                self.assertEqual(self.run_main([
                    "--ledger", str(self.ledger), "--repo", str(self.repo), mode, *extra]), 1)
                self.assertIn(
                    "--mailbox requires --check" if "--mailbox" in extra
                    else f"{mode} cannot be combined with append arguments", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_resolves_refuses_never_open_and_already_closed_ids_and_accepts_open_id(self):
        self.assertEqual(self.append("--resolves", "G404"), 1)
        self.assertIn("G404", self.err.getvalue())
        self.assertIn("never-open", self.err.getvalue())

        self.assertEqual(self.append("--status", "open", "--words", "none", "--quote", ""), 0)
        self.assertEqual(self.append("--resolves", "G1"), 0)
        self.assertIn("resolves=G1", self.last_row())
        self.assertEqual(self.append("--resolves", "G1"), 1)
        self.assertIn("G1", self.err.getvalue())
        self.assertIn("already-closed", self.err.getvalue())
        legacy = self.fixture_row("G1", "resolved:done")
        self.ledger.write_text(legacy + "\n", encoding="utf-8")
        self.assertEqual(self.open_gates(), [])

        self.assertEqual(self.append_review(), 0)
        review_id = self.last_row().split(" | ")[0]
        self.assertEqual(self.append_correction(review_id), 0, self.err.getvalue())
        self.assertIn(f" | void={review_id} | ", self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append_correction(review_id), 1)
        self.assertIn("already voided", self.err.getvalue())
        self.assertEqual(self.append_correction("G404"), 1)
        self.assertIn("not an earlier row of this ledger", self.err.getvalue())
        self.ledger.write_text(self.fixture_row("G1", "open", kind="merge") + "\n",
                               encoding="utf-8")
        self.assertEqual(self.append_correction("G1"), 1)
        self.assertIn("target must be a kind=review", self.err.getvalue())

        for args, reason in (
            (("--kind", "correction", "--status", "recorded:wrong", "--void", review_id),
             "requires status=recorded:correction"),
            (("--kind", "correction", "--status", "recorded:correction"), "requires exactly one void="),
            (("--kind", "correction", "--status", "recorded:correction",
              "--void", review_id, "--void", review_id), "exactly one --void"),
            (("--void", review_id), "only meaningful on kind=correction"),
        ):
            self.assertEqual(self.append(*args), 1)
            self.assertIn(reason, self.err.getvalue())

        prior = self.fixture_row("G1", "open", kind="merge")
        bad_rows = [
            (self.fixture_row("G2", "recorded:correction", kind="merge").replace(
                " | words=", " | void=G1 | words=", 1), "only on a kind=correction"),
            (self.fixture_row("G2", "recorded:wrong", kind="correction").replace(
                " | words=", " | void=G1 | words=", 1), "requires status=recorded:correction"),
            (self.fixture_row("G2", "recorded:correction", kind="correction"), "requires exactly one void="),
            (self.fixture_row("G2", "recorded:correction", kind="correction").replace(
                " | words=", " | void=G1 | words=", 1), "target must be a kind=review"),
            (self.fixture_row("G2", "recorded:correction", kind="correction").replace(
                " | words=", " | void=G404 | words=", 1), "not an earlier row of this ledger"),
            (self.fixture_row("G2", "recorded:correction", kind="correction").replace(
                " | words=", " | void=G1 | void=G1 | words=", 1), "field 'void' is out of order or duplicated"),
        ]
        for row, reason in bad_rows:
            row = row.replace(" | words=", f" | prev_hash={gate_row.row_hash(prior)} | words=", 1)
            with self.subTest(reason=reason), self.assertRaisesRegex(gate_row.RowError, re.escape(reason)):
                gate_row.validate_ledger([prior, row], self.repo)

        failed_review = self.fixture_row("G1", "recorded:review-fail", kind="review")
        voided_failed_review = self.fixture_row(
            "G2", "recorded:correction", kind="correction"
        ).replace(" | words=", " | void=G1 | words=", 1)
        voided_failed_review = voided_failed_review.replace(
            " | words=", f" | prev_hash={gate_row.row_hash(failed_review)} | words=", 1
        )
        with self.assertRaisesRegex(
            gate_row.RowError, "target must be a kind=review status=recorded:review-pass"
        ):
            gate_row.validate_ledger([failed_review, voided_failed_review], self.repo)

        review = self.fixture_row("G1", "recorded:review-pass", kind="review")
        first = self.fixture_row("G2", "recorded:correction", kind="correction").replace(
            " | words=", " | void=G1 | words=", 1
        ).replace(" | words=", f" | prev_hash={gate_row.row_hash(review)} | words=", 1)
        repeated = self.fixture_row("G3", "recorded:correction", kind="correction").replace(
            " | words=", " | void=G1 | words=", 1
        ).replace(" | words=", f" | prev_hash={gate_row.row_hash(first)} | words=", 1)
        with self.assertRaisesRegex(gate_row.RowError, "already voided"):
            gate_row.validate_ledger([review, first, repeated], self.repo)

    def test_open_gate_mode_uses_last_rows_and_structured_resolves_only(self):
        rows = [
            self.fixture_row("G1", "open", "none", ""),
            self.fixture_row("G2", "open", "none", "", note="prose says resolves=G2"),
            self.fixture_row("G3", "open", "none", ""),
            self.fixture_row("G4", "resolved:done", resolves="G3"),
            self.fixture_row("G5", "open", "none", ""),
            self.fixture_row("G6", "resolved:done"),
        ]
        self.ledger.write_text("# fixture\n" + "\n".join(self.chained(rows)) + "\n")
        self.assertEqual(self.open_gates(), ["G1", "G2", "G5"])

    def test_words_values_require_the_matching_quote_presence(self):
        self.assertEqual(self.append("--status", "open", "--words", "none", "--quote", ""), 0)
        self.assertEqual(self.append("--words", "seat", "--quote", "seat text"), 0)
        for words in gate_row.HUMAN_WORDS:
            self.assertEqual(self.append("--words", words), 0, self.err.getvalue())
            self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append("--words", "none", "--quote", "not empty"), 1)
        self.assertIn("words=none", self.err.getvalue())
        self.assertEqual(self.append("--words", "seat", "--quote", ""), 1)
        self.assertIn("words=none", self.err.getvalue())

    def test_human_words_row_stores_a_brief_and_no_quote(self):
        for words in gate_row.HUMAN_WORDS:
            with self.subTest(words=words):
                before = self.ledger.read_bytes()
                self.assertEqual(self.append("--words", words, "--quote", "Human text"), 1)
                self.assertIn(f"words={words} stores no Human text", self.err.getvalue())
                said = self.tmp / "said.txt"
                said.write_text("Human text", encoding="utf-8")
                self.assertEqual(self.append("--words", words, "--quote-file", str(said)), 1)
                self.assertIn(f"words={words} stores no Human text", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
                self.assertEqual(self.append("--words", words), 0, self.err.getvalue())
                row = self.last_row()
                self.assertIn(f" | words={words} | brief={BRIEF} | note=", row)
                self.assertTrue(row.endswith(' | quote=""'))
                self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_human_words_row_without_a_brief_is_refused_on_append_and_check(self):
        base = ["--ledger", str(self.ledger), "--repo", str(self.repo), "--kind", "merge",
                "--status", "resolved:human", "--note", "merged", "--quote", ""]
        for words in gate_row.HUMAN_WORDS:
            with self.subTest(words=words):
                before = self.ledger.read_bytes()
                for brief in ([], ["--brief", ""], ["--brief", "  "]):
                    self.assertEqual(self.run_main([*base, "--words", words, *brief]), 1)
                    self.assertIn(f"brief= is required with words={words}", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual(self.append(), 0, self.err.getvalue())
        briefless = self.last_row().replace(f" | brief={BRIEF}", "")
        self.ledger.write_text(briefless + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("brief= is required", self.err.getvalue())
        emptied = briefless.replace(" | note=", " | brief= | note=", 1)
        self.ledger.write_text(emptied + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("brief= is required", self.err.getvalue())
        quoted = briefless.replace(" | note=", f" | brief={BRIEF} | note=", 1).replace('quote=""', 'quote="said"')
        self.ledger.write_text(quoted + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("stores no Human text", self.err.getvalue())

    def test_a_brief_on_a_seat_or_none_row_is_refused_on_append_and_check(self):
        for words, quote in (("seat", "act"), ("none", "")):
            with self.subTest(words=words):
                before = self.ledger.read_bytes()
                self.assertEqual(self.append(
                    "--status", "open", "--words", words, "--quote", quote, "--brief", BRIEF), 1)
                self.assertIn(f"brief= is only on words=human or words=selected rows, not words={words}",
                              self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
                row = self.fixture_row("G1", "open", words=words, quote=quote).replace(
                    " | note=", f" | brief={BRIEF} | note=", 1)
                self.ledger.write_text(row + "\n", encoding="utf-8")
                self.assertEqual(self.check_last(), 1)
                self.assertIn("brief= is only on", self.err.getvalue())
                self.ledger.write_bytes(before)

    def test_a_non_open_row_needs_a_brief_or_a_quote(self):
        self.assertEqual(self.append("--words", "none", "--quote", ""), 1)
        self.assertIn("quote= or brief= is required unless status=open", self.err.getvalue())
        row = self.fixture_row("G1", "resolved:x", words="none", quote="")
        self.ledger.write_text(row + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("quote= or brief= is required unless status=open", self.err.getvalue())

    def test_a_malformed_brief_is_refused_on_append_and_check(self):
        over = "x" * (gate_row.BRIEF_MAX + 1)
        cases = [("|", "brief= refuses"), ('"', "brief= refuses"),
                 (over, f"over the {gate_row.BRIEF_MAX} cap")]
        for brief, message in cases:
            with self.subTest(brief=brief[:12]):
                before = self.ledger.read_bytes()
                bad = f"a{brief}" if len(brief) == 1 else brief
                self.assertEqual(self.append("--brief", bad), 1)
                self.assertIn(message, self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
        for sep in gate_row.LINE_BREAKS:
            with self.subTest(sep=sep):
                self.assertEqual(self.append("--brief", f"a{sep}b"), 1)
                self.assertIn("is one line", self.err.getvalue())
        self.assertEqual(self.append("--brief", "x" * gate_row.BRIEF_MAX), 0, self.err.getvalue())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        row = self.last_row()
        for bad in (f"a{chr(34)}b", over):
            self.ledger.write_text(row.replace("x" * gate_row.BRIEF_MAX, bad) + "\n", encoding="utf-8")
            self.assertEqual(self.check_last(), 1)
            self.assertIn("brief=", self.err.getvalue())

    def test_explicit_head_requires_full_sha_and_reconstruction_for_a_past_head(self):
        current = self.rev("HEAD")
        past = self.rev("HEAD~1")
        self.assertEqual(self.append("--head", f"main@{past}"), 1)
        self.assertIn("--record reconstruction", self.err.getvalue())
        self.assertEqual(self.append("--head", f"main@{past[:7]}"), 1)
        self.assertIn("full 40-hex", self.err.getvalue())
        self.assertEqual(self.append(
            "--head", f"main@{past}", "--record", "reconstruction",
        ), 0)
        self.assertIn(f"main@{past}", self.last_row())
        self.assertNotIn(current, self.last_row().split(" | ")[3])

        (self.repo / "later.txt").write_text("later\n")
        support.git(self.repo, "add", "later.txt")
        support.git(self.repo, "commit", "-qm", "later review time")
        self.assertEqual(self.append(
            "--kind", "review", "--status", "recorded:review-pass",
            "--review-base", self.rev("HEAD~3"), "--head", f"main@{past}",
            "--words", "seat", "--note", "replacement review", "--quote", "PASS",
        ), 0, self.err.getvalue())
        self.assertIn(f"main@{past}", self.last_row().split(" | ")[3])
        self.assertIn("record=timely", self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append(
            "--kind", "review", "--status", "recorded:review-pass",
            "--review-base", self.rev("HEAD~3"), "--head", f"main@{past}",
            "--record", "reconstruction", "--words", "seat",
            "--note", "reconstructed replacement review", "--quote", "PASS",
        ), 0, self.err.getvalue())
        self.assertIn("record=reconstruction", self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        for row in (("--kind", "deploy-gate", "--status", "open", "--words", "none", "--quote", ""),
                    ("--kind", "handoff", "--status", "recorded:handoff", "--words", "seat",
                     "--quote", "STATUS: accepted")):
            self.assertEqual(self.append(*row, "--head", f"main@{past}"), 0, self.err.getvalue())
            self.assertIn(f"main@{past}", self.last_row().split(" | ")[3])
            self.assertIn("record=timely", self.last_row())
            self.assertEqual(self.check_last(), 0, self.err.getvalue())

        self.add_remote(past)
        push = ("--kind", "push", "--push-base", self.rev("HEAD~3"), "--boundary", ".")
        self.assertEqual(self.append(*push, "--head", f"main@{past}"), 0, self.err.getvalue())
        self.assertIn(f"main@{past}", self.last_row().split(" | ")[3])
        self.assertIn("record=timely", self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        side = support.git(self.repo, "commit-tree", f"{past}^{{tree}}", "-p", past, "-m", "side")
        self.assertEqual(self.append(*push, "--head", f"main@{side}"), 1)
        self.assertIn("--record reconstruction", self.err.getvalue())

    def test_zero_base_push_requires_whole_history_review_coverage(self):
        zero = gitops.NULL_OID
        self.add_remote("HEAD")
        before = self.ledger.read_bytes()
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", zero, "--boundary", ".",
        ), 1)
        self.assertIn("not covered by any review range", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual(self.append_review(zero), 0)
        self.assertIn(f"review={zero}..{self.rev('HEAD')} count=3", self.last_row())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", zero, "--boundary", ".",
        ), 0)
        self.assertIn(f"push={zero}..{self.rev('HEAD')} count=3", self.last_row())

    def test_a_past_head_is_landed_when_a_newer_remote_tip_is_on_top(self):
        zero = gitops.NULL_OID
        past = self.rev("HEAD")
        self.assertEqual(self.append_review(zero), 0)
        self.add_remote("HEAD")
        (self.repo / "later.txt").write_text("later\n")
        support.git(self.repo, "add", "later.txt")
        support.git(self.repo, "commit", "-qm", "later remote commit")
        support.git(self.repo, "push", "-q", "origin", "main")
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", zero, "--boundary", ".",
            "--head", f"main@{past}", "--record", "reconstruction",
        ), 0)
        self.assertIn(f"main@{past}", self.last_row())

    def test_a_remote_tip_not_present_locally_is_refused_with_fetch_action(self):
        zero = gitops.NULL_OID
        self.assertEqual(self.append_review(zero), 0)
        self.add_remote("HEAD")
        other = self.tmp / "other"
        support.git(self.tmp, "clone", "-q", str(self.tmp / "origin.git"), str(other))
        (other / "unknown.txt").write_text("unknown\n")
        support.git(other, "add", "unknown.txt")
        support.git(other, "commit", "-qm", "unknown remote commit")
        support.git(other, "push", "-q", "origin", "main")
        before = self.ledger.read_bytes()
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", zero, "--boundary", ".",
        ), 1)
        self.assertIn("git fetch", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_row_whose_id_is_not_the_next_local_id_is_refused(self):
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        row = rows[-1].replace("G2", "G9", 1)
        with self.assertRaisesRegex(gate_row.RowError, "next local id G2"):
            gate_row.validate_ledger([*rows[:-1], row], self.repo)

    def test_a_delimiter_in_note_is_refused(self):
        for note in ("a | b", 'a " b'):
            with self.subTest(note=note):
                self.assertEqual(self.append("--note", note), 1)
                self.assertIn("note= refuses", self.err.getvalue())
        self.assertEqual(self.append("--note", "a b"), 0, self.err.getvalue())
        text = self.ledger.read_text(encoding="utf-8")
        self.ledger.write_text(text.replace(" | note=a b | ", ' | note=a " b | '), encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("note= refuses", self.err.getvalue())

    def test_seat_quote_marker_text_is_kept_verbatim(self):
        for human in (
            'literal | quote=" text',
            "à cho các lead revert lại model từ abc-tunnel về cliproxy gpt luna|zai/glm 5.3 flash đi",
        ):
            with self.subTest(human):
                self.assertEqual(self.append("--words", "seat", "--quote", human), 0)
                self.assertTrue(self.last_row().endswith(f'quote="{human}"'))
                self.assertEqual(self.run_main(
                    ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 0)

    def add_remote(self, ref: str) -> None:
        bare = support.temp_git_repo(self.tmp / "origin.git", bare=True)
        support.git(self.repo, "remote", "add", "origin", str(bare))
        support.git(self.repo, "push", "-q", "origin", f"{self.rev(ref)}:refs/heads/main")

    def test_a_landed_push_derives_its_own_count_and_boundary(self):
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        self.assertEqual(self.append("--kind", "push", "--push-base", self.rev("HEAD~2"),
                                     "--boundary", "f1.txt", "--boundary", "f2.txt"), 0)
        row = self.last_row()
        self.assertIn("count=2", row)
        self.assertRegex(row, r"push=[0-9a-f]{40}\.\.[0-9a-f]{40} count=2 "
                              r'boundary="f1.txt f2.txt" \| ')

    def test_a_path_added_and_deleted_inside_the_range_is_still_outside_the_boundary(self):
        base = self.rev("HEAD")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "out-of-boundary.py").write_text("x\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "add outside the boundary")
        support.git(self.repo, "rm", "-q", "src/out-of-boundary.py")
        support.git(self.repo, "commit", "-qm", "delete it again")

        net = support.git(self.repo, "diff", "--name-only", f"{base}..HEAD")
        self.assertEqual(net, "", "the net tree diff must be empty, or this case proves nothing")

        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        self.assertEqual(self.append("--kind", "push", "--push-base", base, "--boundary", "docs"), 1)
        self.assertIn("outside --boundary", self.err.getvalue())
        self.assertIn("src/out-of-boundary.py", self.err.getvalue())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)

    def valid_push_row(self) -> tuple[str, list[str]]:
        boundary = ["f1.txt", "f2.txt"]
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", self.rev("HEAD~2"),
            "--channel", "supervisor-relay:typed", "--writer", "lead-beo-skills",
            *[a for b in boundary for a in ("--boundary", b)]), 0)
        return self.last_row(), boundary

    def test_every_tamper_the_receive_record_found_passing_is_now_refused(self):
        row, boundary = self.valid_push_row()
        prior_rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))[:-1]
        tampers = {
            "boundary": ('boundary="f1.txt f2.txt"', 'boundary="f1.txt"', "outside --boundary"),
            "record": ("record=timely", "record=bogus", "not one of"),
            "quote": ('quote=""', 'quote="said"', "stores no Human text"),
            "head": (
                f"main@{self.rev('HEAD')}", f"main@{'0' * 40}",
                "git rev-parse --verify",
            ),
            "channel": ("channel=supervisor-relay:typed", "channel=bogus:bogus", "valid channel"),
            "writer": ("writer=lead-beo-skills", "writer=NOT_A_SEAT", "valid writer"),
            "push-kind": ("kind=push", "kind=merge", "push= is only on a kind=push row"),
            "boundary-empty": ('boundary="f1.txt f2.txt"', 'boundary=""', "empty boundary"),
            "count": ("count=2", "count=7", "carries 2 commits"),
        }
        for name, (before, after, message) in tampers.items():
            with self.subTest(name):
                tampered = row.replace(before, after)
                self.assertNotEqual(tampered, row, "the tamper did not change the row")
                with self.assertRaisesRegex(gate_row.RowError, re.escape(message)):
                    gate_row.validate_ledger([*prior_rows, tampered], self.repo)

    def test_a_push_row_requires_a_preceding_review_pass_on_append_and_check(self):
        self.add_remote("HEAD")
        base = self.rev("HEAD~2")
        self.assertEqual(self.append("--kind", "push", "--push-base", base,
                                     "--boundary", "."), 1)
        self.assertIn("not covered by any review range", self.err.getvalue())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 0)

        self.assertEqual(self.append_review(), 0)
        self.assertEqual(self.append("--kind", "push", "--push-base", base,
                                     "--boundary", "."), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        review = rows[0].replace("status=recorded:review-pass", "status=recorded:review-fail")
        row = self.last_row().replace(
            f"prev_hash={hashlib.sha256(rows[0].encode('utf-8')).hexdigest()}",
            f"prev_hash={hashlib.sha256(review.encode('utf-8')).hexdigest()}",
        )
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + review + "\n" + row + "\n", encoding="utf-8"
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("not covered by any review range", self.err.getvalue())

    def test_a_self_check_row_covers_a_push_but_is_not_a_voidable_review_pass(self):
        self.add_remote("HEAD")
        self.assertEqual(self.append_review(status="recorded:self-check"), 0, self.err.getvalue())
        self.assertEqual(self.append("--kind", "push", "--push-base", self.rev("HEAD~2"),
                                     "--boundary", "."), 0, self.err.getvalue())
        self.assertEqual(self.append(
            "--kind", "correction", "--status", "recorded:correction", "--void", "G1",
            "--words", "seat", "--note", "not a verdict", "--quote", "void"), 1)
        self.assertIn("target must be a kind=review status=recorded:review-pass", self.err.getvalue())

    def merged_branch(self, land_main: bool, edit_merge: bool) -> str:
        """feat (reviewed) merges a later main commit; returns the push base. origin/HEAD is origin/main."""
        git = lambda *a: support.git(self.repo, *a)
        base = self.rev("HEAD")
        self.add_remote("HEAD")
        git("fetch", "-q", "origin")
        git("remote", "set-head", "origin", "main")
        git("switch", "-q", "-c", "feat")
        (self.repo / "feat.txt").write_text("feat\n")
        git("add", "-A")
        git("commit", "-qm", "feat")
        self.assertEqual(self.append_review(base), 0)
        git("switch", "-q", "main")
        (self.repo / "main.txt").write_text("main\n")
        git("add", "-A")
        git("commit", "-qm", "main")
        if land_main:
            git("push", "-q", "origin", "main")
            git("fetch", "-q", "origin")
        git("switch", "-q", "feat")
        if edit_merge:
            git("merge", "-q", "--no-commit", "main")
            (self.repo / "extra.txt").write_text("extra\n")
            git("add", "-A")
            git("commit", "-qm", "merge main with an edit")
        else:
            git("merge", "-q", "--no-edit", "main")
        git("push", "-q", "origin", "feat")
        return base

    def feature_with_origin(self) -> str:
        """origin/main (origin/HEAD) is c0; feat is c2, two commits ahead. Returns the push base."""
        self.add_remote("HEAD~2")
        support.git(self.repo, "fetch", "-q", "origin")
        support.git(self.repo, "remote", "set-head", "origin", "main")
        support.git(self.repo, "switch", "-q", "-c", "feat")
        return self.rev("HEAD~2")

    def remote_refs(self) -> dict[str, str]:
        return {ref: sha for sha, ref in (line.split("\t") for line in support.git(self.repo, "ls-remote", "origin").splitlines())}

    def push(self, base: str, *extra: str) -> int:
        return self.append("--kind", "push", "--push", "--push-base", base, "--boundary", ".", *extra)

    def test_push_cannot_skip_unpublished_parent_on_new_or_existing_branch(self):
        base = self.feature_with_origin()
        unpushed = self.rev("HEAD~1")
        self.assertEqual(self.append_review(unpushed), 0)
        for existing in (False, True):
            if existing:
                support.git(self.repo, "push", "-q", "origin", f"{base}:refs/heads/feat")
            before = self.remote_refs()
            rows = self.ledger.read_bytes()
            self.assertEqual(self.push(unpushed), 1)
            self.assertIn("--push-base", self.err.getvalue())
            self.assertEqual(self.remote_refs(), before)
            self.assertEqual(self.ledger.read_bytes(), rows)

    def test_new_stack_can_start_on_a_published_parent(self):
        self.feature_with_origin()
        parent = self.rev("HEAD~1")
        support.git(self.repo, "push", "-q", "origin", f"{parent}:refs/heads/lower")
        self.assertEqual(self.append_review(parent), 0)
        self.assertEqual(self.push(parent), 0, self.err.getvalue())
        self.assertEqual(self.remote_refs()["refs/heads/feat"], self.rev("HEAD"))
        self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_push_refuses_stale_product_line_and_different_push_destination(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        support.git(self.repo, "update-ref", "refs/remotes/origin/main", self.rev("HEAD"))
        self.assertEqual(self.push(base), 1)
        self.assertNotIn("refs/heads/feat", self.remote_refs())
        support.git(self.repo, "update-ref", "refs/remotes/origin/main", base)
        other = support.temp_git_repo(self.tmp / "other.git", bare=True)
        support.git(self.repo, "remote", "set-url", "--push", "origin", str(other))
        self.assertEqual(self.push(base), 1)
        self.assertEqual(support.git(other, "for-each-ref"), "")
        self.assertNotIn("refs/heads/feat", self.remote_refs())

    def test_zero_base_checks_root_and_all_descendants_before_feature_publication(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.append("--kind", "push", "--push", "--push-base", gitops.NULL_OID,
                                     "--boundary", "f1.txt", "--boundary", "f2.txt"), 1)
        self.assertIn("f0.txt", self.err.getvalue())
        self.assertNotIn("refs/heads/feat", self.remote_refs())
        self.assertEqual(self.append_review(gitops.NULL_OID), 0)
        self.assertEqual(self.push(gitops.NULL_OID), 0, self.err.getvalue())
        self.assertIn("count=3", self.last_row())

    def test_push_checks_the_row_then_pushes_only_the_named_branch_at_its_head(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.push(base), 0, self.err.getvalue())
        self.assertEqual(self.remote_refs(), {"HEAD": base, "refs/heads/main": base,
                                              "refs/heads/feat": self.rev("HEAD")})
        self.assertIn(f"kind=push | feat@{self.rev('HEAD')}", self.last_row())
        self.assertEqual(self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 0)

    def test_push_refuses_an_uncovered_head_before_pushing(self):
        base = self.feature_with_origin()
        self.assertEqual(self.push(base), 1)
        self.assertIn("is not covered by any review range", self.err.getvalue())
        self.assertNotIn("refs/heads/feat", self.remote_refs())
        self.assertEqual(gate_row.ledger_rows(self.ledger.read_text()), [])

    def test_push_refuses_a_malformed_head_before_pushing(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.push(base, "--head", f"feat@{self.rev('HEAD')[:7]}"), 1)
        self.assertIn("is not <branch>@<full 40-hex commit SHA>", self.err.getvalue())
        self.assertNotIn("refs/heads/feat", self.remote_refs())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)

    def test_push_names_only_the_checked_out_branch(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        before = self.remote_refs()
        self.assertEqual(self.push(base, "--head", f"other@{self.rev('HEAD')}"), 1)
        self.assertIn("--push refused: other is not the checked-out branch feat", self.err.getvalue())
        self.assertEqual(self.remote_refs(), before)
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)

    def test_push_pushes_only_the_checked_out_commit_whatever_record_says(self):
        base = self.feature_with_origin()
        head = self.rev("HEAD")
        support.git(self.repo, "switch", "-q", "-c", "side", base)
        (self.repo / "side.txt").write_text("side\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "side")
        side = self.rev("HEAD")
        support.git(self.repo, "switch", "-q", "feat")
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--kind", "review",
            "--status", "recorded:review-pass", "--review-base", base, "--head", f"feat@{side}",
            "--record", "reconstruction", "--words", "seat", "--note", "side reviewed", "--quote", "PASS",
        ]), 0, self.err.getvalue())
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--kind", "review",
            "--status", "recorded:review-pass", "--review-base", base, "--head", f"feat@{self.rev('HEAD~1')}",
            "--words", "seat", "--note", "ancestor reviewed", "--quote", "PASS",
        ]), 0, self.err.getvalue())
        before, rows = self.remote_refs(), self.ledger.read_bytes()
        for label, extra, refusal in (
            ("reconstructed head", ("--head", f"feat@{side}", "--record", "reconstruction"),
             "cannot be combined with --record reconstruction"),
            ("ancestor head", ("--head", f"feat@{self.rev('HEAD~1')}"), "is not the checked-out commit"),
            ("reconstruction at HEAD", ("--head", f"feat@{head}", "--record", "reconstruction"),
             "cannot be combined with --record reconstruction"),
        ):
            with self.subTest(label):
                self.assertEqual(self.push(base, *extra), 1)
                self.assertIn(refusal, self.err.getvalue())
                self.assertEqual(self.remote_refs(), before)
                self.assertEqual(self.ledger.read_bytes(), rows)

    def test_push_never_moves_the_product_line(self):
        base = self.feature_with_origin()
        support.git(self.repo, "switch", "-q", "main")
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.push(base), 1)
        self.assertIn("main is not a feature branch; the product line origin/main moves only by merge",
                      self.err.getvalue())
        support.git(self.repo, "remote", "set-head", "origin", "--delete")
        support.git(self.repo, "switch", "-q", "feat")
        self.assertEqual(self.push(base), 1)
        self.assertIn("origin/HEAD is unset", self.err.getvalue())
        self.assertEqual(self.remote_refs()["refs/heads/main"], base)
        self.assertNotIn("refs/heads/feat", self.remote_refs())

    def test_push_never_forces_over_a_diverged_remote_branch(self):
        base = self.feature_with_origin()
        support.git(self.repo, "switch", "-q", "-c", "side", base)
        (self.repo / "side.txt").write_text("side\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "side")
        support.git(self.repo, "push", "-q", "origin", "side:feat")
        side = self.rev("HEAD")
        support.git(self.repo, "switch", "-q", "feat")
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.push(base), 1)
        self.assertIn("git push", self.err.getvalue())
        self.assertEqual(self.remote_refs()["refs/heads/feat"], side)
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)

    def test_a_push_that_lands_before_its_row_is_refused_says_so(self):
        base = self.feature_with_origin()
        hook = self.tmp / "origin.git" / "hooks" / "post-receive"
        hook.write_text("#!/bin/sh\ngit update-ref -d refs/heads/feat\n")
        hook.chmod(0o755)
        self.assertEqual(self.append_review(base), 0)
        self.assertEqual(self.push(base), 1)
        self.assertIn(f"git push origin {self.rev('HEAD')}:refs/heads/feat ran, but origin/feat is absent",
                      self.err.getvalue())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)

    def test_a_push_whose_landed_ancestry_check_errors_reports_the_git_failure(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)

        def broken(repo, ancestor, descendant, *, run):
            return run(repo, "merge-base", "--is-ancestor", ancestor, "missing-test-object")

        with mock.patch.object(gate_row.gitops, "is_ancestor", side_effect=broken):
            self.assertEqual(self.push(base), 1)
        self.assertIn("ran, but", self.err.getvalue())
        self.assertIn("missing-test-object", self.err.getvalue())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)
        self.assertEqual(self.remote_refs()["refs/heads/feat"], self.rev("HEAD"))

    def test_a_hung_push_is_killed_at_its_limit_and_records_nothing(self):
        base = self.feature_with_origin()
        hook_pid = self.tmp / "hook.pid"
        hook = self.repo / ".git" / "hooks" / "pre-push"
        hook.write_text(f"#!/bin/sh\nsleep 300 &\necho $! > {hook_pid}\nwait\n")
        hook.chmod(0o755)
        self.addCleanup(support.kill_recorded, hook_pid)
        self.assertEqual(self.append_review(base), 0)
        started = lambda: hook_pid.is_file() and hook_pid.read_text().endswith("\n")
        with support.limit_starts_when("communicate", started, command="push"), support.outer_bound(90, "gate_row push"):
            self.assertEqual(self.push(base, "--push-seconds", "1"), 1)
        self.assertIn(f"git push origin {self.rev('HEAD')}:refs/heads/feat passed its 1s limit; its process "
                      "group was killed and no row was written", self.err.getvalue())
        self.assertNotIn("ran, but", self.err.getvalue())
        sleeper, deadline = int(hook_pid.read_text()), time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                os.kill(sleeper, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(sleeper, 9)
            self.fail(f"the hook's sleep {sleeper} outlived the killed push")
        self.assertNotIn("refs/heads/feat", self.remote_refs())
        self.assertEqual(len(gate_row.ledger_rows(self.ledger.read_text())), 1)
        hook.unlink()
        self.assertEqual(self.push(base), 0, self.err.getvalue())

    def test_push_seconds_is_an_integer_within_its_cap_and_refused_before_anything_is_pushed(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        before = self.ledger.read_bytes()
        for value in ("0", str(gate_row.PUSH_TIMEOUT_MAX_S + 1), "-1", "+5", " 5", "5.0", "abc", "", "9" * 5000):
            with self.subTest(value[:8]):
                self.assertEqual(self.push(base, "--push-seconds", value), 1)
                self.assertIn("--push-seconds must be", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
                self.assertNotIn("refs/heads/feat", self.remote_refs())
        self.assertEqual(self.push(base, "--push-seconds", str(gate_row.PUSH_TIMEOUT_MAX_S)), 0, self.err.getvalue())

    def test_a_plain_push_runs_under_the_default_limit(self):
        base = self.feature_with_origin()
        self.assertEqual(self.append_review(base), 0)
        seen = []
        real = support._REAL_POPEN.communicate

        def spy(proc, *args, timeout=None, **kwargs):
            if "push" in proc.args:
                seen.append(timeout)
            return real(proc, *args, timeout=timeout, **kwargs)

        with mock.patch.object(support._REAL_POPEN, "communicate", spy):
            self.assertEqual(self.push(base), 0, self.err.getvalue())
        self.assertEqual(seen, [gate_row.PUSH_TIMEOUT_S])
        self.assertEqual(gate_row.PUSH_TIMEOUT_S, 120)

    def test_push_is_refused_with_check(self):
        self.assertEqual(self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), "--check", "--push"]), 1)
        self.assertIn("--check cannot be combined with append arguments", self.err.getvalue())

    def test_push_seconds_is_refused_with_every_read_mode(self):
        self.assertEqual(self.append(), 0, self.err.getvalue())
        for mode in (["--check"], ["--open-gates"], ["--deployed-head", "any-skill"]):
            with self.subTest(mode):
                code = self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), *mode,
                                      "--push-seconds", "5"])
                self.assertEqual(code, 1)
                self.assertIn("cannot be combined with append arguments", self.err.getvalue())

    def test_a_clean_merge_of_landed_main_is_covered_by_its_parents(self):
        base = self.merged_branch(land_main=True, edit_merge=False)
        self.assertEqual(self.append("--kind", "push", "--push-base", base, "--boundary", "."), 0, self.err.getvalue())
        self.assertEqual(self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 0)

    def test_a_merge_that_adds_content_needs_its_own_review(self):
        base = self.merged_branch(land_main=True, edit_merge=True)
        self.assertEqual(self.append("--kind", "push", "--push-base", base, "--boundary", "."), 1)
        self.assertIn(f"{self.rev('HEAD')} is not covered by any review range", self.err.getvalue())

    def test_a_merged_main_commit_not_yet_landed_stays_uncovered(self):
        base = self.merged_branch(land_main=False, edit_merge=False)
        self.assertEqual(self.append("--kind", "push", "--push-base", base, "--boundary", "."), 1)
        self.assertIn("is not covered by any review range", self.err.getvalue())
        for unreviewed in (self.rev("main"), self.rev("HEAD")):
            self.assertIn(unreviewed, self.err.getvalue())

    def test_a_push_row_with_no_declared_boundary_never_reaches_the_ledger(self):
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        before = self.ledger.read_text()
        self.assertEqual(self.append("--kind", "push",
                                     "--push-base", self.rev("HEAD~2")), 1)
        self.assertIn("a push row needs --boundary", self.err.getvalue())
        self.assertEqual(self.ledger.read_text(), before, "the refused row landed anyway")

    def test_a_declared_boundary_holding_a_quote_or_a_pipe_never_reaches_the_ledger(self):
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        before = self.ledger.read_bytes()
        for bad, refusal in (('f1.txt"x', "is malformed"), ("f1.txt|x", "holds |")):
            with self.subTest(bad=bad):
                self.assertEqual(self.append("--kind", "push", "--push-base", self.rev("HEAD~2"),
                                             "--boundary", ".", "--boundary", bad), 1)
                self.assertIn(refusal, self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_review_row_needs_a_review_base(self):
        before = self.ledger.read_text()
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "review", "--status", "recorded:review-pass",
            "--words", "seat", "--note", "review", "--quote", "PASS",
        ]), 1)
        self.assertIn("a review row needs --review-base", self.err.getvalue())
        self.assertEqual(self.ledger.read_text(), before, "the refused row landed anyway")

    def test_a_review_row_with_a_wrong_count_is_refused_by_check(self):
        self.assertEqual(self.append_review(), 0)
        tampered = self.last_row().replace("count=2", "count=5")
        self.ledger.write_text("# Gate ledger — test\n\n" + tampered + "\n", encoding="utf-8")
        self.assertEqual(self.run_main(
            ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 1)
        self.assertIn("carries 2 commits", self.err.getvalue())

    def test_a_review_row_with_no_review_block_is_refused_by_check(self):
        self.assertEqual(self.append_review(), 0)
        stripped = " | ".join(
            p for p in self.last_row().split(" | ") if not p.startswith("review=")
        )
        self.ledger.write_text("# Gate ledger — test\n\n" + stripped + "\n", encoding="utf-8")
        self.assertEqual(self.run_main(
            ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 1)
        self.assertIn("carries no review block", self.err.getvalue())

    def test_a_dot_boundary_covers_the_whole_repository(self):
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        self.assertEqual(self.append("--kind", "push", "--push-base", self.rev("HEAD~2"),
                                     "--boundary", "."), 0)
        row = self.last_row()
        self.assertIn('boundary="."', row)

    def test_a_row_outlives_the_branch_that_named_it(self):
        support.git(self.repo, "checkout", "-q", "-b", "topic")
        self.assertEqual(self.append(), 0)
        row = self.last_row()
        self.assertIn("topic@", row)
        support.git(self.repo, "checkout", "-q", "main")
        support.git(self.repo, "branch", "-D", "topic")
        gate_row.validate_ledger([row], self.repo)
        gate_row.validate_ledger([row.replace("topic@", "nonexistent-branch@")], self.repo)
        push_row, _ = self.valid_push_row()
        prior_rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))[:-1]
        gate_row.validate_ledger([*prior_rows, push_row.replace("main@", "nonexistent-branch@")], self.repo)

    def test_a_push_row_without_push_base_never_reaches_the_ledger(self):
        self.assertEqual(self.append_review(), 0)
        self.add_remote("HEAD")
        before = self.ledger.read_text()
        self.assertEqual(self.append("--kind", "push", "--boundary", "f1.txt"), 1)
        self.assertIn("a push row needs --push-base", self.err.getvalue())
        self.assertEqual(self.ledger.read_text(), before, "the refused row landed anyway")

    def test_a_kind_push_row_with_no_push_block_is_refused_by_check(self):
        row, _ = self.valid_push_row()
        blockless = re.sub(r" \| push=[^|]+", " ", row)
        self.assertNotIn("push=", blockless)
        self.assertIn("kind=push", blockless)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + "\n".join([rows[0], blockless]) + "\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_main(
            ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check"]), 1)
        self.assertIn("carries no push block", self.err.getvalue())

    def test_deploy_targets_select_latest_applicable_completed_row(self):
        skill_root = self.repo / "skills" / "example"
        skill_root.mkdir(parents=True)
        (skill_root / "SKILL.md").write_text("test skill\n", encoding="utf-8")
        support.git(self.repo, "add", "skills/example")
        support.git(self.repo, "commit", "-qm", "add skill")
        first_head = self.rev("HEAD")
        args = [
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "deploy", "--status", "resolved:deploy", "--skill", "example",
            "--words", "seat", "--note", "deployed", "--quote", "ok",
        ]
        self.assertEqual(self.run_main(args), 0, self.err.getvalue())
        first_row = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))[-1]
        self.assertIn("skills=example", first_row)
        (skill_root / "SKILL.md").write_text("newer skill\n", encoding="utf-8")
        support.git(self.repo, "add", "skills/example")
        support.git(self.repo, "commit", "-qm", "update skill")
        second_head = self.rev("HEAD")
        self.assertEqual(self.run_main(args), 0, self.err.getvalue())
        selected = gate_row.select_deployed_head(self.ledger, "example", self.repo)
        self.assertEqual(selected[:2], ("main", second_head))
        self.assertEqual(selected[2], gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))[-1])
        self.assertNotEqual(first_head, second_head)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--deployed-head", "missing",
        ]), 1)
        self.assertIn("no completed target-bearing deploy row", self.err.getvalue())

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(gate_row.main([
                "--ledger", str(self.ledger), "--repo", str(self.repo),
                "--deployed-head", "example",
            ]), 0)
        branch_head, source_row = output.getvalue().splitlines()
        self.assertEqual(branch_head, f"main@{second_head}")
        self.assertEqual(source_row, selected[2])

    def test_binary_deploy_without_skill_is_chained_but_not_a_recovery_target(self):
        skill_root = self.repo / "skills" / "example"
        skill_root.mkdir(parents=True)
        (skill_root / "SKILL.md").write_text("test skill\n", encoding="utf-8")
        support.git(self.repo, "add", "skills/example")
        support.git(self.repo, "commit", "-qm", "add skill")

        def cli(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(SCRIPTS / "gate_row.py"),
                 "--ledger", str(self.ledger), "--repo", str(self.repo), *args],
                capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False,
            )

        common = ("--kind", "deploy", "--words", "seat", "--note", "installed binary",
                  "--quote", "ok")
        before = self.ledger.read_bytes()
        for extra, error in (
            (("--status", "open"), "kind=deploy requires a completed deploy status"),
            (("--status", "resolved:deploy", "--skill", "example", "--skill", "example"),
             "skills= must contain sorted, unique top-level skill names"),
            (("--status", "resolved:deploy", "--skill", "../example"),
             "--skill '../example' is not a top-level skill name"),
        ):
            with self.subTest(extra=extra):
                rejected = cli(*common, *extra)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn(error, rejected.stderr)
                self.assertEqual(self.ledger.read_bytes(), before)

        deployed = cli(*common, "--status", "resolved:deploy")
        self.assertEqual(deployed.returncode, 0, deployed.stderr)
        first_row = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))[0]
        self.assertNotIn("skills=", first_row)

        chained = cli(
            "--kind", "merge", "--status", "resolved:human", "--words", "human",
            "--brief", BRIEF, "--note", "continue ledger", "--quote", "",
        )
        self.assertEqual(chained.returncode, 0, chained.stderr)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 2)
        self.assertIn(f"prev_hash={gate_row.row_hash(rows[0])}", rows[1])

        checked = cli("--check")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(checked.stdout, "ok: G2 checks out\n")

        recovery = cli("--deployed-head", "example")
        self.assertEqual(recovery.returncode, 1)
        self.assertIn("no completed target-bearing deploy row", recovery.stderr)

    def test_fresh_ledger_g1_to_g2_forms_an_intact_chain(self):
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.assertEqual([row.split(" | ")[0] for row in rows], ["G1", "G2"])
        self.assertNotIn("prev_hash=", rows[0])
        expected = hashlib.sha256(rows[0].encode("utf-8")).hexdigest()
        with_newline = hashlib.sha256((rows[0] + "\n").encode("utf-8")).hexdigest()
        self.assertNotEqual(expected, with_newline)
        self.assertIn(f"prev_hash={expected}", rows[1])
        self.assertRegex(rows[1], rf"(?:^| \\| )prev_hash={expected}(?: \\| |$)")
        self.assertNotIn(f"prev_hash={with_newline}", rows[1])
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0)

    def test_a_second_row_without_prev_hash_is_refused_on_every_load(self):
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        stripped = "# Gate ledger — test\n\n" + "\n".join([rows[0], rows[1].replace(
            " | prev_hash=" + gate_row.row_hash(rows[0]), ""
        )]) + "\n"
        self.ledger.write_text(stripped, encoding="utf-8")
        for mode in (["--check"], ["--open-gates"], []):
            with self.subTest(mode=mode):
                argv = ["--ledger", str(self.ledger), "--repo", str(self.repo), *mode]
                if not mode:
                    self.assertEqual(self.append(), 1)
                else:
                    self.assertEqual(self.run_main(argv), 1)
                self.assertIn("gate_row: row 'G2' is missing prev_hash=", self.err.getvalue())
                self.assertEqual(self.ledger.read_text(encoding="utf-8"), stripped)

    def test_a_first_row_carrying_prev_hash_is_refused_on_load(self):
        self.assertEqual(self.append(), 0)
        self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        self.ledger.write_text("# Gate ledger — test\n\n" + rows[1] + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("row 'G2' carries prev_hash= without a predecessor", self.err.getvalue())

    def assert_chain_tamper_rejected(self, rows: list[str]) -> None:
        self.ledger.write_text(
            "# Gate ledger — test\n\n" + "\n".join(rows) + "\n", encoding="utf-8"
        )
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("prev_hash", self.err.getvalue())

    def test_a_mid_chain_edit_deletion_or_reorder_is_rejected_by_the_cli_loader(self):
        for _ in range(3):
            self.assertEqual(self.append(), 0)
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        edited = rows[1].replace("note=merged the reviewed head", "note=edited historical row")
        for name, tampered in (
            ("edit", [rows[0], edited, rows[2]]),
            ("deletion", [rows[0], rows[2]]),
            ("reorder", [rows[0], rows[2], rows[1]]),
        ):
            with self.subTest(name):
                self.assert_chain_tamper_rejected(tampered)

    def test_repo_defaults_to_the_working_directory(self):
        with contextlib.chdir(self.repo):
            self.assertEqual(self.run_main([
                "--ledger", str(self.ledger), "--kind", "merge", "--status", "resolved:human",
                "--words", "human", "--brief", BRIEF, "--note", "merged the reviewed head",
                "--quote", "",
            ]), 0, self.err.getvalue())
        self.assertIn(f" | main@{self.rev('HEAD')} | ", self.last_row())

    def test_append_requires_kind_status_note_and_words(self):
        before = self.ledger.read_bytes()
        base = ["--ledger", str(self.ledger), "--repo", str(self.repo)]
        for extra, message in (
            (["--kind", "merge", "--note", "n", "--words", "human", "--brief", BRIEF, "--quote", ""],
             "--kind and --status are required"),
            (["--kind", "merge", "--status", "open", "--words", "human", "--brief", BRIEF, "--quote", ""],
             "note= is required"),
            (["--kind", "merge", "--status", "resolved:human",
              "--note", "merged the reviewed head", "--quote", "merge it"],
             "--words is required"),
        ):
            with self.subTest(extra):
                self.assertEqual(self.run_main(base + extra), 1)
                self.assertIn(message, self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_ledger_without_a_trailing_newline_gets_one_before_the_row(self):
        self.ledger.write_text("# Gate ledger — test", encoding="utf-8")
        self.assertEqual(self.append(), 0, self.err.getvalue())
        self.assertEqual(self.ledger.read_text(encoding="utf-8"),
                         f"# Gate ledger — test\n{self.last_row()}\n")

    def test_a_row_is_stamped_in_utc_whatever_the_local_zone(self):
        self.addCleanup(time.tzset)
        with mock.patch.dict(os.environ, {"TZ": "Etc/GMT-7"}):
            time.tzset()
            self.assertEqual(self.append(), 0, self.err.getvalue())
        stamp = datetime.strptime(self.last_row().split(" | ")[1], "%Y-%m-%dT%H:%M:%SZ")
        drift = abs(stamp.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc))
        self.assertLess(drift.total_seconds(), 600)

    def test_a_note_of_exactly_the_cap_lands_and_one_over_is_refused(self):
        self.assertEqual(self.append("--note", "x" * (gate_row.NOTE_MAX + 1)), 1)
        self.assertEqual(self.append("--note", "n" * gate_row.NOTE_MAX), 0, self.err.getvalue())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_every_special_flag_is_refused_on_a_kind_it_does_not_belong_to(self):
        before = self.ledger.read_bytes()
        base = self.rev("HEAD~2")
        cases = [((flag, "x"), f"{flag} is only meaningful") for flag in (
            "--op", "--after", "--who", "--scope", "--conditions", "--expiry", "--finding")]
        cases += [
            (("--review-base", base), "--review-base is only meaningful on a review row"),
            (("--push-base", base, "--boundary", "f1.txt"), "only meaningful on a push row"),
            (("--boundary", "f1.txt"), "--boundary is only meaningful on a push row"),
            (("--kind", "review", "--status", "recorded:review-pass", "--review-base", base,
              "--boundary", "f1.txt"), "only meaningful on a push row"),
            (("--push",), "--push is only meaningful on kind=push, not kind=merge"),
            (("--push-seconds", "5"), "--push-seconds is only meaningful with --push"),
        ]
        for extra, message in cases:
            with self.subTest(extra):
                self.assertEqual(self.append(*extra), 1)
                self.assertIn(message, self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_supplied_list_flag_is_a_value_even_when_its_item_is_empty_or_padded(self):
        self.assertEqual(self.append("--status", "open", "--words", "none", "--quote", ""), 0, self.err.getvalue())
        before = self.ledger.read_bytes()
        for extra in (
            ("--resolves", ""), ("--resolves", " G1"), ("--resolves", "G1,"),
            ("--void", ""), ("--void", " G1"),
            ("--kind", "correction", "--status", "recorded:correction", "--void", ""),
        ):
            with self.subTest(extra):
                self.assertEqual(self.append(*extra), 1)
                self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_correction_refuses_a_padded_void_id(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        before = self.ledger.read_bytes()
        self.assertEqual(self.append_correction(" G1"), 1)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_structured_field_refuses_the_row_delimiters(self):
        before = self.ledger.read_bytes()
        for op in ("git|status", 'git "status"', "git\nstatus"):
            with self.subTest(op=op):
                self.assertEqual(self.append_local_ops("--op", op), 1)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_human_gate_closes_only_on_human_words_or_a_delegation_but_a_seat_constraint_on_a_seat_row(self):
        seat = ("--words", "seat", "--quote", "the seat closed it")
        self.assertEqual(self.append_standing_delegation(), 0, self.err.getvalue())  # G1
        for opener in (
            ("--status", "open"),                                   # a Human gate opened with the Human's words
            ("--status", "open", "--words", "none", "--quote", ""),  # a merge is not a seat-permission kind
            ("--kind", "merge-gate", "--status", "open"),           # a seat-permission kind, but not a denial row
            ("--kind", "merge-gate", "--status", "open", "--words", "none", "--quote", "",
             "--note", "Human: approve the merge?"),                 # no quote, but no seat-permission token
        ):
            with self.subTest(opener=opener):
                self.assertEqual(self.append(*opener), 0, self.err.getvalue())
                gid = f"G{len(gate_row.ledger_rows(self.ledger.read_text(encoding='utf-8')))}"
                before = self.ledger.read_bytes()
                self.assertEqual(self.append(*seat, "--resolves", gid), 1)
                self.assertIn(f"resolves={gid} closes a Human gate", self.err.getvalue())
                self.assertEqual(self.ledger.read_bytes(), before)
                self.assertEqual(self.append(*seat, "--under", "G1", "--resolves", gid), 0, self.err.getvalue())
        self.assertEqual(self.append("--status", "open"), 0, self.err.getvalue())
        gid = f"G{len(gate_row.ledger_rows(self.ledger.read_text(encoding='utf-8')))}"
        self.assertEqual(self.append("--resolves", gid), 0, self.err.getvalue())
        self.assertEqual(self.append(
            "--kind", "push-gate", "--status", "open", "--words", "none", "--quote", "",
            "--note", "blocked:seat-permission push"), 0, self.err.getvalue())
        gid = f"G{len(gate_row.ledger_rows(self.ledger.read_text(encoding='utf-8')))}"
        self.assertEqual(self.append(*seat, "--resolves", gid), 0, self.err.getvalue())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_one_resolves_flag_can_close_several_gates(self):
        self.assertEqual(self.append("--status", "open"), 0, self.err.getvalue())
        self.assertEqual(self.append("--status", "open"), 0, self.err.getvalue())
        self.assertEqual(self.append("--resolves", "G1,G2"), 0, self.err.getvalue())
        self.assertIn(" | resolves=G1,G2 | ", self.last_row())
        self.assertEqual(self.open_gates(), [])

    def test_only_a_progress_boundary_resets_the_repair_cap(self):
        self.add_remote("HEAD")
        cases = (
            ("review pass", True, lambda: self.append_review()),
            ("self-check", True, lambda: self.append_review(status="recorded:self-check")),
            ("review fail", False, lambda: self.append_review_fail()),
            ("merge resolved", True, lambda: self.append()),
            ("repair-cap-gate", True, lambda: self.append("--kind", "repair-cap-gate", "--status", "open")),
            ("push", True, lambda: self.append(
                "--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", ".")),
            ("merge open", False, lambda: self.append("--status", "open")),
            ("resolved non-merge", False, lambda: self.append("--kind", "deploy-gate")),
        )
        for name, resets, boundary in cases:
            with self.subTest(name):
                self.ledger.write_text("# Gate ledger — test\n\n")
                self.assertEqual(self.append_review(), 0, self.err.getvalue())
                self.assertEqual(self.append_repair_grant(), 0, self.err.getvalue())
                self.assertEqual(boundary(), 0, self.err.getvalue())
                self.assertEqual(self.append_repair_grant(), 0 if resets else 1, self.err.getvalue())
                if resets:
                    self.assertEqual(self.check_last(), 0, self.err.getvalue())
                else:
                    self.assertIn("repair cap", self.err.getvalue())

    def test_the_landed_check_reads_origins_copy_of_the_rows_branch(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.add_remote("HEAD")
        support.git(self.repo, "push", "-q", "origin", f"{self.rev('HEAD~1')}:refs/heads/aaa")
        support.git(self.tmp / "origin.git", "symbolic-ref", "HEAD", "refs/heads/aaa")
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", "."), 0, self.err.getvalue())

    def test_a_head_that_is_not_under_the_remote_tip_has_not_landed(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.add_remote("HEAD~1")
        before = self.ledger.read_bytes()
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", "."), 1)
        self.assertIn("has not landed", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_every_path_outside_the_boundary_is_named_and_the_row_is_refused(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.add_remote("HEAD")
        before = self.ledger.read_bytes()
        self.assertEqual(self.append(
            "--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", "docs"), 1)
        self.assertIn("outside --boundary: f1.txt f2.txt", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_the_touched_set_counts_the_root_commit_merges_and_both_rename_sides(self):
        self.assertEqual(gate_row.derive_push(self.repo, gitops.NULL_OID, self.rev("HEAD"), ["f1.txt", "f2.txt"]),
                         ("3", ["f0.txt"]))
        base = self.rev("HEAD")
        support.git(self.repo, "checkout", "-qb", "side")
        (self.repo / "side.txt").write_text("s\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "side")
        support.git(self.repo, "checkout", "-q", "main")
        support.git(self.repo, "mv", "f0.txt", "kept.txt")
        support.git(self.repo, "commit", "-qm", "rename")
        support.git(self.repo, "merge", "-q", "--no-ff", "--no-commit", "side")
        (self.repo / "evil.txt").write_text("e\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "merge with a change of its own")
        _, outside = gate_row.derive_push(self.repo, base, self.rev("HEAD"), ["side.txt", "kept.txt"])
        self.assertEqual(outside, ["evil.txt", "f0.txt"])

    def test_a_directory_boundary_covers_its_files_only_with_or_without_a_slash(self):
        base = self.rev("HEAD")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "a.md").write_text("a\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "docs")
        docs = self.rev("HEAD")
        (self.repo / "lib").mkdir()
        (self.repo / "lib" / "core.py").write_text("c\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "lib")
        for boundary, since, until, expected in (
            ("docs", base, docs, ("1", [])),
            ("docs/", base, docs, ("1", [])),
            ("lib/X", docs, self.rev("HEAD"), ("1", ["lib/core.py"])),
        ):
            with self.subTest(boundary):
                self.assertEqual(gate_row.derive_push(self.repo, since, until, [boundary]), expected)

    def test_a_boundary_holding_whitespace_is_refused(self):
        with self.assertRaises(gate_row.RowError):
            gate_row.derive_push(self.repo, self.rev("HEAD~1"), self.rev("HEAD"), ["a b"])

    def test_cutover_genesis_rows_are_accepted_and_next_g_id_continues(self):
        head = self.rev("HEAD")
        gid, timestamp, branch, writer = "G608", "2026-09-23T06:17:11Z", "main", "lead-beo-skills"
        archive = "31c7e7ed3e4fa153dc53c991c7205ee58f0bc6390b333dbb9cd2ade4435ed143"
        genesis = (
            f'{gid} | {timestamp} | kind=cutover | {branch}@{head} | '
            f'status=recorded:cutover | writer={writer} | record=timely | '
            f'archive={archive} | words=seat | note=genesis fixture | quote="cutover"'
        )
        self.ledger.write_text("# Gate ledger — test\n\n" + genesis + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0, self.err.getvalue())
        self.assertIn(f"ok: {gid} checks out", self.out.getvalue())
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "merge", "--status", "resolved:human",
            "--words", "human", "--brief", BRIEF, "--note", "continue genesis chain",
            "--quote", "",
        ]), 0, self.err.getvalue())
        second = self.last_row()
        self.assertTrue(second.startswith(f"G{int(gid[1:]) + 1} | "))
        self.assertIn(f"prev_hash={gate_row.row_hash(genesis)}", second)
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 0, self.err.getvalue())
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "push-gate", "--status", "open", "--words", "none",
            "--note", "carried open gate",
        ]), 0, self.err.getvalue())
        carried = self.last_row()
        self.assertTrue(carried.startswith(f"G{int(gid[1:]) + 2} | "))
        self.assertIn(f"prev_hash={gate_row.row_hash(second)}", carried)
        self.assertEqual(self.open_gates(), [f"G{int(gid[1:]) + 2}"])

        for malformed in (
            genesis.replace("status=recorded:cutover", "status=recorded:handoff"),
            genesis.replace(f"archive={archive}", f"archive={'A' * 64}"),
            genesis.replace(f"archive={archive} | ", ""),
            genesis.replace("kind=cutover", "kind=merge"),
            genesis.replace(gid, "decision-abc", 1),
            genesis.replace(gid, "G0", 1),
            genesis.replace(f"archive={archive}", f"archive={archive}=x"),
            genesis.replace(f"archive={archive}", f"archive=x={archive}"),
        ):
            self.ledger.write_text("# Gate ledger — test\n\n" + malformed + "\n", encoding="utf-8")
            self.assertEqual(self.run_main([
                "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
            ]), 1)

        later_cutover = genesis.replace(gid, f"G{int(gid[1:]) + 1}", 1).replace(
            f"archive={archive}", f"prev_hash={gate_row.row_hash(genesis)} | archive={archive}"
        )
        rows = [genesis, later_cutover]
        self.ledger.write_text("# Gate ledger — test\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("kind=cutover is only valid as the first row", self.err.getvalue())

        broken = genesis.replace(f"archive={archive}", f"archive={'A' * 64}")
        re_chained = (
            f'G{int(gid[1:]) + 1} | {timestamp} | kind=merge | {branch}@{head} | '
            f'status=resolved:human | writer={writer} | record=timely | '
            f'prev_hash={gate_row.row_hash(broken)} | words=human | brief={BRIEF} | note=re-chained | quote=""'
        )
        rows = [broken, re_chained]
        self.ledger.write_text("# Gate ledger — test\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo), "--check",
        ]), 1)
        self.assertIn("is not a 64-character lowercase hex archive=", self.err.getvalue())

        self.ledger.write_text("# Gate ledger — test\n\n" + genesis + "\n", encoding="utf-8")
        before = self.ledger.read_bytes()
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "cutover", "--status", "recorded:cutover",
            "--words", "seat", "--note", "no cutover append", "--quote", "cutover",
        ]), 1)
        self.assertIn("valid only as a stored first-row genesis", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_prev_hash_mismatch_names_the_expected_hash(self):
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        first, second = [l for l in self.ledger.read_text().splitlines() if gate_row.ID_RE.match(l)]
        bad = second.replace(f"prev_hash={gate_row.row_hash(first)}", "prev_hash=" + "0" * 64)
        with self.assertRaises(gate_row.RowError) as caught:
            gate_row.verify_chain([first, bad])
        self.assertEqual(str(caught.exception),
                         f"prev_hash mismatch at row {second.split(' | ')[0]!r}: "
                         f"expected {gate_row.row_hash(first)}, got {'0' * 64}")

    def test_local_ops_values_are_read_up_to_the_first_equals(self):
        self.assertEqual(self.append_local_ops("--op", "export X="), 0, self.err.getvalue())
        support.git(self.repo, "branch", "a=")
        self.assertEqual(self.append_local_ops("--after", f"a=@{self.rev('HEAD')}"), 0, self.err.getvalue())

    def test_resolving_a_standing_delegation_still_checks_the_next_target(self):
        self.assertEqual(self.append_standing_delegation(), 0, self.err.getvalue())
        self.assertEqual(self.append("--resolves", "G1,G9"), 1)
        self.assertIn(
            "resolves=G9 refused: never-open; supersede by citing its id in note=",
            self.err.getvalue(),
        )

    def test_a_prior_repair_grant_finding_is_read_whole(self):
        row = self.fixture_row("G1", "recorded:granted", kind="repair-grant").replace(
            " | words=", " | finding=a=b | words=", 1)
        self.ledger.write_text(row + "\n", encoding="utf-8")
        self.assertEqual(self.append_repair_grant("c"), 1)
        self.assertIn("finding='a=b' is not an identity token", self.err.getvalue())

    def test_read_only_modes_do_not_create_a_missing_ledger(self):
        missing = self.tmp / "missing" / "gates.md"
        missing.parent.mkdir()
        for mode in ("--check", "--open-gates"):
            with self.subTest(mode):
                self.assertEqual(self.run_main(["--ledger", str(missing), "--repo", str(self.repo), mode]), 1)
                self.assertFalse(missing.exists())

    def test_a_non_ascii_path_is_read_as_itself_inside_or_outside_the_boundary(self):
        base = self.rev("HEAD")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "café.md").write_text("x\n")
        (self.repo / "naïve.txt").write_text("x\n")
        support.git(self.repo, "add", "-A")
        support.git(self.repo, "commit", "-qm", "non-ascii paths")
        self.assertEqual(gate_row.derive_push(self.repo, base, self.rev("HEAD"), ["docs"]), ("1", ["naïve.txt"]))

    def test_a_hung_ls_remote_is_killed_at_its_limit_and_records_nothing(self):
        self.assertEqual(self.append_review(), 0, self.err.getvalue())
        self.add_remote("HEAD")
        helpers = self.tmp / "bin"
        helpers.mkdir()
        helper = helpers / "git-remote-hang"
        hang_pid = self.tmp / "hang.pid"
        helper.write_text(f"#!/bin/sh\nsleep 300 &\necho $! > {hang_pid}\nwait\n")
        helper.chmod(0o755)
        self.addCleanup(support.kill_recorded, hang_pid)
        support.git(self.repo, "remote", "set-url", "origin", "hang://origin")
        before = self.ledger.read_bytes()
        with mock.patch.dict(os.environ, {"PATH": f"{helpers}{os.pathsep}{os.environ['PATH']}"}), \
                mock.patch.object(gate_row, "PUSH_TIMEOUT_S", 1), support.outer_bound(90, "gate_row ls-remote"):
            code = self.append("--kind", "push", "--push-base", self.rev("HEAD~2"), "--boundary", ".")
        self.assertEqual(code, 1)
        self.assertIn("passed its 1s limit", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_mailbox_attention_is_required_only_of_an_open_human_gate(self):
        mailbox = self.tmp / "supervisor-mailbox.md"
        mailbox.write_text("", encoding="utf-8")
        argv = ["--ledger", str(self.ledger), "--repo", str(self.repo), "--check", "--mailbox", str(mailbox)]
        self.assertEqual(self.append(), 0, self.err.getvalue())
        self.assertEqual(self.run_main(argv), 0, self.err.getvalue())
        self.assertEqual(self.append("--kind", "decision", "--status", "open"), 0, self.err.getvalue())
        self.assertEqual(self.run_main(argv), 0, self.err.getvalue())
        self.assertEqual(self.append("--kind", "repair-cap-gate", "--status", "open"), 0, self.err.getvalue())
        self.assertEqual(self.run_main(argv), 1)
        self.assertIn("no matching ATTENTION entry", self.err.getvalue())

    def test_a_kind_outside_the_table_is_refused_on_append_and_on_check(self):
        before = self.ledger.read_bytes()
        self.assertEqual(self.append("--kind", "merge-gat", "--status", "open"), 1)
        self.assertIn("kind=merge-gat is not a ledger kind", self.err.getvalue())
        self.assertEqual(self.ledger.read_bytes(), before)
        self.ledger.write_text(self.fixture_row("G1", "open", kind="merge-gat") + "\n", encoding="utf-8")
        self.assertEqual(self.check_last(), 1)
        self.assertIn("kind=merge-gat is not a ledger kind", self.err.getvalue())

    def test_a_field_value_carrying_a_second_equals_is_refused_by_check(self):
        self.assertEqual(self.append("--status", "open", "--channel", "supervisor-relay:typed",
                                     "--writer", "lead-beo-skills"), 0, self.err.getvalue())
        self.assertEqual(self.append("--resolves", "G1"), 0, self.err.getvalue())
        self.assertEqual(self.append_repair_grant(), 0, self.err.getvalue())
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        names = {"channel", "writer", "record", "status", "resolves", "finding", "after", "prev_hash", "words"}
        for index, row in enumerate(rows):
            for field in row.split(" | ")[1:-1]:
                name, _, value = field.partition("=")
                if name not in names:
                    continue
                # A branch name may hold "=", so after=x=<branch>@<sha> is a valid after=.
                prefixed = () if name == "after" else (f"{name}=x={value}",)
                for forged in (f"{field}=x", *prefixed):
                    with self.subTest(forged):
                        tampered = row.replace(f" | {field} | ", f" | {forged} | ", 1)
                        self.assertNotEqual(tampered, row)
                        if name == "prev_hash":
                            with self.assertRaises(gate_row.RowError):
                                gate_row.verify_chain([*rows[:index], tampered])
                        else:
                            with self.assertRaises(gate_row.RowError):
                                gate_row.validate_ledger([*rows[:index], tampered], self.repo)

    def test_a_truncated_row_is_a_row_error_not_a_crash(self):
        head = self.rev("HEAD")
        record = " | record=timely"

        def row(kind: str, status: str, tail: str) -> str:
            return f'G1 | 2026-09-06T00:00:00Z | kind={kind} | main@{head} | status={status}{tail} | quote=""'

        rows = [
            (row("merge", "open", ""), "record="),
            (row("merge", "open", " | channel=supervisor-relay:typed"), ""),
            (row("merge", "open", " | writer=lead-beo-skills"), ""),
            (row("merge", "open", record), ""),
            (row("merge", "open", record + " | words=none"), ""),
            (row("local-ops", gate_row.LOCAL_OPS_STATUS, record), ""),
            (row("repair-grant", "recorded:granted", record), "finding="),
            (row("cutover", gate_row.CUTOVER_STATUS, record), "archive="),
            (row("standing-delegation", gate_row.STANDING_DELEGATION_STATUS,
                 record + " | who=w | scope=s | conditions=c | expiry=e"), ""),
        ]
        for text, needle in rows:
            with self.subTest(text), self.assertRaisesRegex(gate_row.RowError, re.escape(needle)):
                gate_row.validate_ledger([text], self.repo)
        cutover = row("cutover", gate_row.CUTOVER_STATUS,
                      f"{record} | archive={'a' * 64} | words=none | note=n")
        with self.assertRaises(gate_row.RowError):
            gate_row.validate_ledger([cutover], self.repo)

    def test_check_refuses_hand_edits_the_writer_never_emits(self):
        self.assertEqual(self.append(), 0, self.err.getvalue())
        push, _ = self.valid_push_row()
        rows = gate_row.ledger_rows(self.ledger.read_text(encoding="utf-8"))
        merge, review = rows[0], rows[1]
        head, mid = self.rev("HEAD"), self.rev("HEAD~1")
        tampers = [
            (merge, "status=resolved:human", "status=Done"),
            (merge, "kind=merge", "kind=Merge"),
            (merge, "note=merged the reviewed head", "writer=lead-beo-skills"),
            (merge, "note=merged the reviewed head", "note=merged|the reviewed head"),
            (merge, "note=merged the reviewed head", 'note=merged "the" reviewed head'),
            (merge, 'quote=""', 'quote="x'),
            (merge, 'quote=""', 'quote=x"'),
            (merge, 'quote=""', 'quote="said"', "stores no Human text"),
            (merge, f"brief={BRIEF} | ", "", "brief= is required"),
            (review, f"main@{head}", f"main@{mid}"),
            (push, f"main@{head}", f"main@{mid}"),
            (review, " | words=", f" | archive={'a' * 64} | words=", "words= is missing or out of order"),
            (merge, "words=human", "words=bogus", "is not one of"),
        ]
        for row, before, after, *message in tampers:
            with self.subTest(after):
                tampered = row.replace(before, after, 1)
                self.assertNotEqual(tampered, row)
                with self.assertRaisesRegex(gate_row.RowError, re.escape("".join(message))):
                    gate_row.validate_ledger([*rows[:rows.index(row)], tampered], self.repo)

    def test_an_unknown_commit_is_refused_naming_git_rev_parse_verify(self):
        bad = "1" * 40
        appends = {
            "--after": lambda: self.append_local_ops("--after", f"main@{bad}"),
            "--head": lambda: self.append("--head", f"main@{bad}", "--record", "reconstruction"),
        }
        for name, append in appends.items():
            with self.subTest(name):
                self.assertEqual(append(), 1)
                self.assertIn(f"git rev-parse --verify {bad}^{{commit}} failed: fatal: Needed a single revision",
                              self.err.getvalue())

    def test_a_field_without_an_equals_sign_is_refused_naming_it(self):
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        row = self.last_row()
        for edited, message in (
            (row.replace(" | words=", " | junk | words="), "field 'junk' is not in the row schema"),
            (row.replace(" | quote=", " | op=x | quote="), "field 'op' is out of order or duplicated"),
            (row.replace(" | words=", " | bogus=x | words="), "field 'bogus' is not in the row schema"),
            (row.replace("op=git status --short", "op="), "op= is required"),
        ):
            with self.subTest(message):
                self.err.truncate(0)
                self.err.seek(0)
                self.ledger.write_text(edited + "\n", encoding="utf-8")
                self.assertEqual(self.check_last(), 1)
                self.assertIn(message, self.err.getvalue())

    def test_a_row_in_a_linked_worktree_records_that_worktrees_branch_and_head(self):
        worktree = self.tmp / "wt"
        support.git(self.repo, "worktree", "add", "-q", "-b", "side", str(worktree))
        (worktree / "s.txt").write_text("s\n")
        support.git(worktree, "add", "s.txt")
        support.git(worktree, "commit", "-qm", "s1")
        side = support.git(worktree, "rev-parse", "HEAD")
        self.repo = worktree
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        self.assertIn(f" | side@{side} | ", self.last_row())

    def test_a_row_on_a_detached_head_records_the_branch_as_HEAD(self):
        support.git(self.repo, "checkout", "-q", "--detach")
        self.assertEqual(self.append_local_ops(), 0, self.err.getvalue())
        self.assertIn(f" | HEAD@{self.rev('HEAD')} | ", self.last_row())

    def run_in_locale(self, locale: str, *argv: str) -> subprocess.CompletedProcess:
        return support.run_in_locale(locale, "import sys; sys.path.insert(0, sys.argv[1]); import gate_row; "
                                     "sys.exit(gate_row.main(sys.argv[2:]))", str(SCRIPTS), *argv)

    def test_a_quote_file_is_read_as_utf8_whatever_the_locale(self):
        quote = self.tmp / "quote.txt"
        quote.write_text("café\n", encoding="utf-8")
        proc = self.run_in_locale("en_US.ISO8859-1", "--ledger", str(self.ledger), "--repo", str(self.repo),
                                  "--kind", "merge", "--status", "resolved:human", "--words", "seat",
                                  "--note", "merged", "--quote-file", str(quote))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('quote="café"'.encode("latin-1"), proc.stdout)

    def test_a_mailbox_is_read_as_utf8_whatever_the_locale(self):
        self.ledger.write_text("# Gate ledger\n\n", encoding="utf-8")
        self.assertEqual(self.run_main([
            "--ledger", str(self.ledger), "--repo", str(self.repo),
            "--kind", "push-gate", "--status", "open", "--words", "none", "--note", "push gate",
        ]), 0, self.err.getvalue())
        mailbox = self.tmp / "mailbox.md"
        mailbox.write_text(f"## lead -> supervisor | 2026-09-25T01:02:03Z | ATTENTION G1 café | HEAD {self.rev('HEAD')}\n",
                           encoding="utf-8")
        proc = self.run_in_locale("C", "--ledger", str(self.ledger), "--repo", str(self.repo),
                                  "--check", "--mailbox", str(mailbox))
        self.assertEqual(proc.returncode, 0, proc.stderr)


    def test_every_line_separator_in_quote_quote_file_or_note_is_refused_and_writes_nothing(self):
        quote_file = self.tmp / "quote.txt"
        before = self.ledger.read_bytes()
        for sep in (*gate_row.LINE_BREAKS, "\r\n"):
            quote_file.write_bytes(f"a{sep}b".encode("utf-8"))
            for name, extra in (
                ("quote", ("--words", "seat", "--quote", f"a{sep}b")),
                ("quote", ("--words", "seat", "--quote", "", "--quote-file", str(quote_file))),
                ("note", ("--note", f"a{sep}b")),
            ):
                with self.subTest(sep=sep, args=extra[::2]):
                    self.assertEqual(self.append(*extra), 1)
                    self.assertIn(f"{name}= is one line", self.err.getvalue())
                    self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual(self.append(), 0, self.err.getvalue())
        self.assertEqual(self.check_last(), 0, self.err.getvalue())

    def test_every_ledger_read_refuses_a_chained_row_holding_a_line_separator_by_field(self):
        cases = (
            ("note=", self.fixture_row("G2", "open", words="none", quote="", note="a\x0cb")),
            ("quote=", self.fixture_row("G2", "resolved:x", quote="a\u2029b")),
            ("words=", self.fixture_row("G2", "open", words="none\x85", quote="")),
        )
        for label, row in cases:
            with self.subTest(label):
                rows = self.chained([self.fixture_row("G1", "open", words="none", quote=""), row])
                self.ledger.write_text("\n".join(rows) + "\n", encoding="utf-8")
                for mode in ("--check", "--open-gates"):
                    self.assertEqual(self.run_main(
                        ["--ledger", str(self.ledger), "--repo", str(self.repo), mode]), 1)
                    self.assertIn(f"row 'G2' {label} is one line", self.err.getvalue())

    def test_a_malformed_ledger_is_refused_cleanly_by_every_read(self):
        first = self.fixture_row("G1", "open", words="none", quote="")
        second = self.fixture_row("G2", "open", words="none", quote="")
        cases = (
            ("empty field", self.chained([first, second.replace(" | record=", " |  | record=")]),
             "row 'G2' field 6 is empty or holds |"),
            ("field holding |", self.chained([first, second.replace(" | record=", " | | record=")]),
             "row 'G2' field 6 is empty or holds |"),
            ("short predecessor", self.chained(['G1 | quote=""', second]),
             "row 'G1' has 1 fields before quote=, expected at least 5"),
            ("invalid single status", [first.replace("status=open", "status=bogus")],
             "field 'status=bogus' is not a valid status="),
            ("invalid single prev_hash", [first, second.replace(" | words=", " | prev_hash=zz | words=")],
             "field 'prev_hash=zz' is not a 64-character lowercase hex prev_hash="),
            ("id token without the field delimiter", [first.replace("G1 | ", "G1 |x | ", 1)],
             "row does not start with a G id"),
            *(
                (f"{bad} id row", self.chained([first, second.replace("G2 | ", f"{bad} | ", 1)]),
                 "row has no G id")
                for bad in ("S3", "G-1", "G1x")
            ),
        )
        for name, rows, message in cases:
            self.ledger.write_text("\n".join(rows) + "\n", encoding="utf-8")
            for mode in ("--check", "--open-gates"):
                with self.subTest(name, mode=mode):
                    self.assertEqual(self.run_main(
                        ["--ledger", str(self.ledger), "--repo", str(self.repo), mode]), 1)
                    self.assertIn(message, self.err.getvalue())
        self.ledger.write_bytes(first.encode("utf-8") + b"\n" + b"G2 | caf\xe9\n")
        for argv in (["--check"], ["--open-gates"], [*self.append_args()]):
            with self.subTest("non-UTF-8", argv=argv[:1]):
                self.assertEqual(self.run_main(["--ledger", str(self.ledger), "--repo", str(self.repo), *argv]), 1)
                self.assertIn("ledger is not UTF-8", self.err.getvalue())

    def append_args(self) -> list[str]:
        return ["--kind", "merge", "--status", "open", "--words", "none", "--note", "n"]


if __name__ == "__main__":
    unittest.main()
