#!/usr/bin/env python3
"""repo-refresh's worktree_inventory.py reports every worktree, branch and stash read-only."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

SCRIPT = support.ROOT / "skills" / "repo-refresh" / "scripts" / "worktree_inventory.py"


def run(*args: str, env: "dict[str, str] | None" = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=60,
                          env={"PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin", **support.GIT_IDENTITY,
                               **support.GIT_ISOLATION, **(env or {})})


def state(repo: Path) -> str:
    """Everything the inventory must leave unchanged."""
    return "\n".join([support.git(repo, "for-each-ref"), support.git(repo, "worktree", "list", "--porcelain"),
                      support.git(repo, "stash", "list"), support.git(repo, "status", "--porcelain", "--ignored", "-uall"),
                      (repo / ".git" / "index").read_bytes().hex()])


class WorktreeInventoryTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        support.git(self.repo, "init", "-q", "-b", "main")
        (self.repo / ".gitignore").write_text("build/\n", encoding="utf-8")
        (self.repo / "a.txt").write_text("one\n", encoding="utf-8")
        support.git(self.repo, "add", ".")
        support.git(self.repo, "commit", "-q", "-m", "first")
        support.git(self.repo, "branch", "merged-topic")
        support.git(self.repo, "checkout", "-q", "-b", "open-topic")
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        support.git(self.repo, "add", "b.txt")
        support.git(self.repo, "commit", "-q", "-m", "second")
        support.git(self.repo, "checkout", "-q", "main")
        (self.repo / "a.txt").write_text("edited\n", encoding="utf-8")
        (self.repo / "new file.txt").write_text("untracked\n", encoding="utf-8")
        (self.repo / "build").mkdir()
        (self.repo / "build" / "out.bin").write_text("x", encoding="utf-8")
        (self.repo / "stash-me.txt").write_text("s\n", encoding="utf-8")
        support.git(self.repo, "add", "stash-me.txt")
        support.git(self.repo, "stash", "push", "-q", "-m", "parked", "--", "stash-me.txt")
        support.git(self.repo, "worktree", "add", "-q", str(self.base / "side"), "open-topic")
        (self.base / "side" / "side-note.txt").write_text("dirty\n", encoding="utf-8")
        support.git(self.repo, "worktree", "add", "-q", "--detach", str(self.base / "gone"), "main")
        support.git(self.repo, "worktree", "lock", "--reason", "in use by ci", str(self.base / "side"))
        subprocess.run(["rm", "-rf", str(self.base / "gone")], check=True)

    def test_reports_every_worktree_branch_and_stash_with_unknowns(self) -> None:
        before = state(self.repo)
        done = run(str(self.repo), "--base", "main", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(state(self.repo), before)
        report = json.loads(done.stdout)
        trees = {Path(t["path"]).name: t for t in report["worktrees"]}
        self.assertEqual(trees["repo"]["modified"], ["a.txt"])
        self.assertEqual(trees["repo"]["untracked"], ["new file.txt"])
        self.assertEqual(trees["repo"]["ignored"], ["build/"])
        self.assertEqual((trees["side"]["branch"], trees["side"]["locked"], trees["side"]["untracked"]),
                         ("open-topic", "in use by ci", ["side-note.txt"]))
        self.assertTrue(trees["gone"]["detached"])
        self.assertIsNotNone(trees["gone"]["prunable"])
        self.assertIsNone(trees["gone"]["modified"])
        branches = {b["name"]: b for b in report["branches"]}
        self.assertEqual(branches["merged-topic"]["merged_into_base"], True)
        self.assertEqual(branches["open-topic"]["merged_into_base"], False)
        self.assertTrue(branches["open-topic"]["worktree"].endswith("side"))
        self.assertEqual(branches["merged-topic"]["remote"], "no upstream")
        self.assertEqual(len(report["stashes"]), 1)
        self.assertIn("parked", report["stashes"][0])
        self.assertIn("remote state newer than the last fetch", report["not_checked"])

    def test_text_output_marks_unknowns_and_merge_state(self) -> None:
        done = run(str(self.repo), "--base", "main")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("modified unknown, untracked unknown", done.stdout)
        self.assertIn("open-topic", done.stdout)
        self.assertIn("NOT merged into base", done.stdout)
        self.assertIn("stashes: 1", done.stdout)
        without_base = run(str(self.repo))
        self.assertNotIn("merged into base", without_base.stdout)

    def test_refuses_a_non_repository_and_an_unknown_base(self) -> None:
        self.assertEqual(run(str(self.base), env=support.no_repo_above(self.base)).returncode, 2)
        bad = run(str(self.repo), "--base", "no-such-branch")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("no-such-branch", bad.stderr)

    def test_paths_with_newlines_and_names_shared_with_tags_stay_exact(self) -> None:
        odd = self.base / "odd\nrepo "
        support.git(self.repo, "worktree", "add", "-q", str(odd), "merged-topic")
        (odd / "trailing space ").write_text("x\n", encoding="utf-8")
        support.git(self.repo, "tag", "open-topic", "merged-topic")
        support.git(self.repo, "update-ref", "refs/heads/heads/open-topic", "open-topic")
        before = state(self.repo)
        done = run(str(odd), "--base", "main", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(state(self.repo), before)
        report = json.loads(done.stdout)
        self.assertEqual(Path(report["repository"]).name, "odd\nrepo ")
        trees = {Path(t["path"]).name: t for t in report["worktrees"]}
        self.assertEqual(set(trees), {"repo", "side", "gone", "odd\nrepo "})
        self.assertEqual((trees["odd\nrepo "]["branch"], trees["odd\nrepo "]["untracked"]),
                         ("merged-topic", ["trailing space "]))
        branches = {b["name"]: b for b in report["branches"]}
        self.assertEqual(branches["open-topic"]["merged_into_base"], False)
        self.assertEqual(branches["heads/open-topic"]["merged_into_base"], True)
        self.assertTrue(branches["open-topic"]["worktree"].endswith("side"))
        self.assertIsNone(branches["heads/open-topic"]["worktree"])
        text = run(str(self.repo))
        self.assertIn('/odd\\nrepo "  merged-topic @', text.stdout)
        ambiguous = run(str(self.repo), "--base", "open-topic")
        self.assertEqual(ambiguous.returncode, 2)
        self.assertIn("ambiguous", ambiguous.stderr)
        self.assertEqual(run(str(self.repo), "--base", "refs/heads/open-topic").returncode, 0)

    def test_a_partial_clone_is_inventoried_without_fetching_missing_objects(self) -> None:
        support.git(self.repo, "config", "uploadpack.allowFilter", "true")
        lines = "".join(f"line {n} of a file long enough to compare\n" for n in range(20))
        (self.repo / "a.txt").write_text(lines, encoding="utf-8")
        support.git(self.repo, "add", "a.txt")
        support.git(self.repo, "commit", "-q", "-m", "edit")
        clone = self.base / "partial"
        support.git(self.base, "clone", "-q", "--no-checkout", "--filter=blob:none", f"file://{self.repo}",
                    str(clone))
        support.git(clone, "read-tree", "HEAD")
        support.git(clone, "rm", "-q", "--cached", "a.txt")
        (clone / "b.txt").write_text(lines.replace("line 3 ", "line three "), encoding="utf-8")
        support.git(clone, "add", "b.txt")
        missing = support.git(clone, "rev-list", "--objects", "--missing=print", "HEAD")
        self.assertIn("?", missing)
        done = run(str(clone), "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(support.git(clone, "rev-list", "--objects", "--missing=print", "HEAD"), missing)
        self.assertIn("b.txt", json.loads(done.stdout)["worktrees"][0]["modified"])


if __name__ == "__main__":
    unittest.main()
