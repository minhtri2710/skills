#!/usr/bin/env python3
"""The checks AGENTS.md prescribes leave `git status --porcelain` empty: the venv they create is ignored."""
from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ChecksLeaveTreeCleanTest(unittest.TestCase):
    def test_the_venv_agents_md_creates_is_ignored(self):
        commands = re.findall(r"-m venv (\S+)", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertTrue(commands, "AGENTS.md no longer creates a venv; update this test")
        for venv in commands:
            with self.subTest(venv=venv):
                probe = f"{venv.rstrip('/')}/bin/python"
                result = subprocess.run(["git", "check-ignore", "--no-index", "-q", probe], cwd=ROOT)
                self.assertEqual(result.returncode, 0, f"{venv} is not ignored: the checks dirty the tree")


if __name__ == "__main__":
    unittest.main()
