#!/usr/bin/env python3
"""formal/mailbox_check.py explores real mailbox.py behavior exhaustively within its bounds and can fail."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "formal"))

import mailbox_check  # noqa: E402


class MailboxCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = mailbox_check.Scratch(Path(scratch.name))

    def test_after_cursor_recovers_every_entry_and_forbidden_cursors_lose_one(self) -> None:
        states, trace = mailbox_check.check_recovery(self.scratch, "after", 4)
        self.assertIsNone(trace)
        self.assertGreater(states, 100)
        for cursor in ("since", "count"):
            with self.subTest(cursor=cursor):
                _, trace = mailbox_check.check_recovery(self.scratch, cursor, 2)
                self.assertEqual(trace[-1], "drained: entry [2] never handled")
                self.assertIn("Lead appends entry 2 at second 0", trace)

    def test_a_select_entries_that_skips_an_entry_is_caught(self) -> None:
        real = mailbox_check.mailbox._selected_entries

        def off_by_one(text, *, since=None, last=None, after=None):
            entries = real(text, since=since, last=last, after=after)
            return entries[1:] if after else entries

        with mock.patch.object(mailbox_check.mailbox, "_selected_entries", off_by_one):
            _, trace = mailbox_check.check_recovery(self.scratch, "after", 2)
        self.assertIsNotNone(trace)
        self.assertIn("never handled", trace[-1])

    def test_roundtrip_holds_for_every_body_and_refusal_leaves_the_file_alone(self) -> None:
        cases, trace = mailbox_check.check_roundtrip(self.scratch, 2, 2)
        self.assertIsNone(trace)
        self.assertEqual(cases, 31 + 31 ** 2)

    def test_a_parser_that_drops_a_trailing_separator_line_at_the_end_is_caught(self) -> None:
        real = mailbox_check.mailbox._entries

        def eof_drops_separator(text):
            entries = real(text)
            last = entries[-1] if entries else None
            if last is not None and last.body.split("\n")[-1] == "---":
                entries[-1] = mailbox_check.mailbox.Entry(last.header, last.body[:-len("---")].rstrip("\n"))
            return entries

        with mock.patch.object(mailbox_check.mailbox, "_entries", eof_drops_separator):
            _, trace = mailbox_check.check_roundtrip(self.scratch, 2, 1)
        self.assertEqual(trace, ["append body '---'", "bodies read back [''], written ['---']"])

    def test_the_command_reports_the_properties_and_the_controls(self) -> None:
        done = subprocess.run([sys.executable, str(ROOT / "formal" / "mailbox_check.py"), "--appends", "2", "--lines", "1"],
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("roundtrip: 42 append sequences: holds", done.stdout)
        self.assertIn("recovery with cursor after (property): 17 states: holds", done.stdout)
        self.assertIn("recovery with cursor since (negative control, must be violated): 17 states: VIOLATED", done.stdout)


if __name__ == "__main__":
    unittest.main()
