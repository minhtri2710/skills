#!/usr/bin/env python3
"""The checks AGENTS.md prescribes leave `git status --porcelain` empty: the venv they create is ignored."""
from __future__ import annotations

import shlex
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def venv_dirs(text: str) -> list[str]:
    """The directory after each `-m venv`, read the way a shell splits the line (quotes and escapes)."""
    found = []
    for line in text.splitlines():
        if "-m venv" not in line:
            continue
        words = shlex.split(line)
        found += [words[i + 2] for i in range(len(words) - 2) if words[i:i + 2] == ["-m", "venv"]]
    return found


class ChecksLeaveTreeCleanTest(unittest.TestCase):
    def test_venv_dirs_reads_quoted_and_spaced_paths(self):
        text = "python3 -c 'import sys' && python3 -m venv \"my venv\" && my\\ venv/bin/pip install x\npython3 -m venv .venv\n"
        self.assertEqual(venv_dirs(text), ["my venv", ".venv"])

    def test_the_venv_agents_md_creates_is_ignored(self):
        commands = venv_dirs((ROOT / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertTrue(commands, "AGENTS.md no longer creates a venv; update this test")
        for venv in commands:
            with self.subTest(venv=venv):
                probe = f"{venv.rstrip('/')}/bin/python"
                result = subprocess.run(["git", "check-ignore", "--no-index", "-q", probe], cwd=ROOT)
                self.assertEqual(result.returncode, 0, f"{venv} is not ignored: the checks dirty the tree")


if __name__ == "__main__":
    unittest.main()
