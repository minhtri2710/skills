"""charter_render fills the Reviewer charter template from one Lead command line."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import runpy
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
import backend
import bounded_run
import charter_lint
import charter_render
import state_root
from fake_backend import FakeBackend

LEAD = "w7:p1"
OPEN_BACKEND = backend.open_backend


def setUpModule() -> None:
    support.never_run("git")


class CharterRenderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.path.realpath("/tmp"))
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.repo = root / "review checkout"
        state = root / "state"
        patched = mock.patch.object(state_root, "STATE_ROOT", state)
        patched.start()
        self.addCleanup(patched.stop)
        self.run_dir = state_root.run_dir("demo", "demo-run")
        self.run_dir.mkdir(parents=True)
        state_root.config("demo").write_text(json.dumps({
            "lead-kind": "claude", "lead-args": ["--model", "claude-opus-5-5"],
            "reviewer-kind": "claude", "reviewer-args": ["--model", "claude-sonnet-5-5"],
            "target-line": "main",
        }), encoding="utf-8")
        (self.run_dir / "evidence-x.log").write_text("Ran 1 OK\n", encoding="utf-8")
        support.temp_git_repo(self.repo)
        for names, subject in ((("AGENTS.md",), "docs: guidance"), (("é/AGENTS.md", "é/b.py"), "feat(é): add b")):
            for name in names:
                (self.repo / name).parent.mkdir(exist_ok=True)
                (self.repo / name).write_text("x\n", encoding="utf-8")
            support.git(self.repo, "add", *names)
            support.git(self.repo, "commit", "-q", "-m", subject)
        self.base, self.head = support.git(self.repo, "rev-parse", "HEAD~1", "HEAD").split()
        self.staffing = self.run_dir / "staffing.txt"
        self.write_staffing("MODE: solo-Lead\nLEAD: kind=claude model=claude-opus-5-5 workspace=w7\n")
        self.fake = FakeBackend()
        opened = mock.patch.object(backend, "open_backend", return_value=self.fake)
        opened.start()
        self.addCleanup(opened.stop)

    def write_staffing(self, seats: str) -> None:
        self.staffing.write_text(
            f"{seats}HEAD: {self.head}\nREVIEWER: review-{self.head[:12]} kind=claude model=m posture=allowlisted "
            "dialog=absent dialog-tools=none dialog-deny=none dialog-source=inventory skills=none "
            f"extensions=none fence=none(test) seat=w7:p3 workspace=w7 head={self.head}\n",
            encoding="utf-8",
        )

    def render(self, *extra: str, main=charter_render.main) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([
                "--repo", str(self.repo), "--run-dir", str(self.run_dir), "--base", self.base,
                "--head", self.head, "--pane", "w7:p3", "--lead", LEAD, "--lane", "normal", "--reason", "new script",
                "--boundary", "b.py exists", "--validation", "G1", "--check", "git diff --check",
                "--staffing", str(self.staffing),
                *extra,
            ])
        return code, out.getvalue(), err.getvalue()

    def test_rendered_charter_passes_charter_lint(self):
        code, out, err = self.render()
        self.assertEqual((code, err), (0, ""))
        charter = self.run_dir / f"charter-review-{self.head[:12]}.md"
        self.assertTrue(out.startswith(f"{charter} sha256="))
        text = charter.read_text(encoding="utf-8")
        for expected in (
            f"Reviewed unit: the range {self.base}..{self.head} (1 commit: {self.head[:7]}). Route: Delivery.",
            "Mode: solo-Lead. Declared source scope: é/AGENTS.md, é/b.py.",
            f"Scope authors (staffing record): {LEAD} (claude claude-opus-5-5).",
            f"Governing contracts: {self.repo}/AGENTS.md, {self.repo}/é/AGENTS.md;",
            "seat w7:p3",
            self.fake.send_block(LEAD, f"{self.run_dir}/report-review-{self.head[:12]}.md").text,
            "1. git diff --check",
            f"Exit {bounded_run.TIMED_OUT} means the limit killed",
            f"Write the finished report/verdict to `{self.run_dir}/report-review-{self.head[:12]}.md`",
        ):
            self.assertIn(expected, text)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as lint_err:
            lint = charter_lint.main([
                "--charter", str(charter), "--lead", LEAD, "--staffing", str(self.staffing), "--repo", str(self.repo),
            ])
        self.assertEqual((lint, lint_err.getvalue()), (0, ""))

    def test_first_publication_runs_the_rendered_floor_guard_from_the_empty_tree(self):
        git = lambda *a: support.git(self.repo, *a)
        git("checkout", "-q", "--orphan", "publish")
        git("rm", "-q", "-r", "--cached", ".")
        (self.repo / "root.py").write_text("x = 1  # noqa\n", encoding="utf-8")
        git("add", "root.py")
        git("commit", "-q", "-m", "root")
        root = git("rev-parse", "HEAD")
        git("add", "AGENTS.md", "é")
        git("commit", "-q", "-m", "publish")
        head = git("rev-parse", "HEAD")
        base = "0" * 40
        code, _, err = self.render("--review-only", "--base", base, "--head", head)
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{head[:12]}.md").read_text(encoding="utf-8")
        self.assertIn(f"Reviewed unit: the range {base}..{head} (2 commits: {root[:7]}, {head[:7]}). Route: Review-only.", text)
        self.assertIn("Declared source scope: AGENTS.md, root.py, é/AGENTS.md, é/b.py.", text)
        command = re.search(r"`(python3 [^`]*floor_guard\.py[^`]*)`", text)
        self.assertIsNotNone(command)
        argv = shlex.split(command.group(1))
        self.assertEqual(argv[argv.index("--base") + 1], base)
        with support.guarded("python3"):
            run = subprocess.run(argv, cwd=self.repo, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        # The root commit's own line is flagged only when the baseline is the empty tree.
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (1, "", "floor-guard: 1 violation(s)\n  [silenced-checker] root.py:1\n"))

    def test_linked_workflow_requires_the_floor_checker_in_its_own_installation(self):
        collection = self.run_dir.parent / "installed skills"
        collection.mkdir()
        workflow = collection / "agent-delivery-workflow"
        workflow.symlink_to(support.ADW, target_is_directory=True)
        main = runpy.run_path(str(workflow / "scripts" / "charter_render.py"))["main"]
        checker = collection / "quality-floor" / "scripts" / "floor_guard.py"
        code, out, err = self.render(main=main)
        self.assertEqual((code, out), (1, ""))
        self.assertIn(str(checker), err)
        self.assertEqual(list(self.run_dir.glob("charter-*.md")), [])

        (collection / "quality-floor").symlink_to(support.ADW.parent / "quality-floor", target_is_directory=True)
        code, _, err = self.render(main=main)
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        commands = [raw for raw in re.findall(r"`([^`\n]+)`", text)
                    if raw.startswith(("python3 ", "git ", "ocr delegate "))]
        words = [shlex.split(raw) for raw in commands]
        self.assertIn(["python3", str(checker), "--base", self.base, "--repo", str(self.repo)], words)
        self.assertIn(["python3", str(workflow / "scripts" / "bounded_run.py"), "--seconds", "N", "--", "CMD"], words)
        self.assertIn(["git", "-C", str(self.repo), "rev-parse", "HEAD"], words)
        for raw in commands:
            if str(self.repo) in raw:
                with self.subTest(command=raw):
                    self.assertIn(str(self.repo), shlex.split(raw))

    def test_reserved_directory_alias_cannot_receive_a_charter(self):
        reserved = self.run_dir.parent / "coordination"
        reserved.symlink_to(self.run_dir, target_is_directory=True)
        code, out, err = self.render("--run-dir", str(reserved))
        self.assertEqual((code, out), (1, ""))
        self.assertIn(str(reserved), err)
        self.assertEqual(list(self.run_dir.glob("charter-*.md")), [])

    def render_with_template(self, template: str, pane: str = "w7:p3", lead: str = LEAD) -> tuple[int, str]:
        path = self.run_dir.parent / "template.txt"
        path.write_text(template, encoding="utf-8")
        with mock.patch.object(charter_render, "TEMPLATE", path):
            code, _, err = self.render("--pane", pane, "--lead", lead)
        return code, err

    def test_the_send_block_is_the_backends_block_for_the_run_report(self):
        code, err = self.render_with_template("<pane_id>\n<send_block>\n")
        self.assertEqual((code, err), (0, ""))
        report = f"{self.run_dir}/report-review-{self.head[:12]}.md"
        self.assertEqual(self.fake.calls, [("send_block", LEAD, report)])
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        self.assertEqual(text, f"w7:p3\n{self.fake.send_block(LEAD, report).text}\n")

    def test_a_model_given_as_model_equals_value_is_read_like_the_spaced_form(self):
        state_root.config("demo").write_text(json.dumps({
            "lead-kind": "claude", "lead-args": ["--model=lead-m"],
            "reviewer-kind": "claude", "reviewer-args": ["--model=reviewer-m"],
            "target-line": "main",
        }), encoding="utf-8")
        code, err = self.render_with_template("<lead_model> <reviewer_model>")
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        self.assertEqual(text, "lead-m reviewer-m")

    def test_an_empty_model_equals_value_is_refused_like_a_missing_model(self):
        state_root.config("demo").write_text(json.dumps({
            "lead-kind": "claude", "lead-args": ["--model="],
            "reviewer-kind": "claude", "reviewer-args": ["--model", "reviewer-m"],
            "target-line": "main",
        }), encoding="utf-8")
        code, err = self.render_with_template("<lead_model>")
        self.assertEqual((code, err), (1, "charter_render: config lead-args has no --model\n"))

    def test_the_seat_handle_is_taken_as_given(self):
        for handle in ("t7", "sess.blk", "w7:p3"):
            with self.subTest(handle=handle):
                code, err = self.render_with_template("<pane_id>", handle)
                self.assertEqual((code, err), (0, ""))
                text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
                self.assertEqual(text, handle)

    def test_the_lead_handle_is_the_one_given_not_a_name_derived_from_the_project(self):
        code, err = self.render_with_template("<lead_name>\n<send_block>\n", "w7:p3", "t9")
        self.assertEqual((code, err), (0, ""))
        report = f"{self.run_dir}/report-review-{self.head[:12]}.md"
        self.assertEqual(self.fake.calls, [("send_block", "t9", report)])
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        self.assertEqual(text, f"t9\n{self.fake.send_block('t9', report).text}\n")

    def test_the_backend_flag_reaches_detect_as_explicit(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(backend, "open_backend", wraps=OPEN_BACKEND), \
                mock.patch.object(backend, "detect", side_effect=backend.DetectionError("stop")) as detect, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = charter_render.main([
                "--repo", str(self.repo), "--run-dir", str(self.run_dir), "--base", self.base,
                "--head", self.head, "--pane", "w7:p3", "--lead", LEAD, "--lane", "normal", "--reason", "r",
                "--boundary", "b", "--validation", "G1", "--check", "c", "--staffing", str(self.staffing),
                "--backend", "herdr@w7:p3",
            ])
        self.assertEqual((code, err.getvalue()), (1, "charter_render: stop\n"))
        self.assertEqual(detect.call_args.args[1], backend.Explicit("herdr", "w7:p3"))

    def test_a_backend_that_cannot_render_the_send_block_fails_closed(self):
        self.fake.script("send_block", ValueError("not a seat handle"))
        code, err = self.render_with_template("<send_block>")
        self.assertEqual((code, err), (1, "charter_render: not a seat handle\n"))
        self.assertEqual(list(self.run_dir.glob("charter-*")), [])

    def merge_main(self, land: bool) -> str:
        """Merge a later main commit into the head; origin/HEAD is origin/main. Returns the merge."""
        git = lambda *a: support.git(self.repo, *a)
        bare = support.temp_git_repo(self.repo.parent / "origin.git", bare=True)
        git("remote", "add", "origin", str(bare))
        git("checkout", "-q", "-b", "trunk", self.base)
        (self.repo / "main.txt").write_text("main\n", encoding="utf-8")
        git("add", "main.txt")
        git("commit", "-q", "-m", "main")
        git("push", "-q", "origin", f"{self.base if not land else 'HEAD'}:refs/heads/main")
        git("fetch", "-q", "origin")
        git("remote", "set-head", "origin", "main")
        git("checkout", "-q", "-B", "work", self.head)
        git("merge", "-q", "--no-edit", "trunk")
        return git("rev-parse", "HEAD")

    def partitioned(self, owned: str) -> None:
        self.write_staffing(
            "MODE: partitioned\nLEAD: kind=claude model=claude-opus-5-5 workspace=w7\n"
            f"ENGINEER: eng-a kind=claude model=claude-haiku-5-5 posture=bypassed seat=w7:p4 owned={owned} extensions=none\n"
            "ENGINEER: eng-b kind=pi model=luna posture=bypassed seat=w7:p5 owned=docs/ extensions=none\n"
        )

    def test_partitioned_authors_are_the_engineers_owning_the_changed_paths(self):
        self.partitioned("é/")
        code, _, err = self.render()
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        self.assertIn("Mode: partitioned. Declared source scope: é/AGENTS.md, é/b.py. "
                      "Scope authors (staffing record): eng-a (claude claude-haiku-5-5).", text)

    def test_a_changed_path_with_no_engineer_owner_is_refused(self):
        self.partitioned("é/b.py")
        code, _, err = self.render()
        self.assertEqual(code, 1)
        self.assertIn("é/AGENTS.md has no ENGINEER owner", err)

    def test_a_staffing_record_without_a_mode_is_refused(self):
        self.write_staffing("LEAD: kind=claude model=claude-opus-5-5 workspace=w7\n")
        code, _, err = self.render()
        self.assertEqual(code, 1)
        self.assertIn("has no MODE: solo-Lead or MODE: partitioned line", err)

    def test_a_clean_merge_of_landed_main_leaves_main_out_of_the_scope(self):
        self.partitioned("é/")
        head = self.merge_main(land=True)
        code, _, err = self.render("--head", head)
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{head[:12]}.md").read_text(encoding="utf-8")
        self.assertIn("Declared source scope: é/AGENTS.md, é/b.py.", text)

    def test_only_explicit_review_can_target_an_already_landed_commit(self):
        support.git(self.repo, "update-ref", "refs/remotes/origin/HEAD", self.head)
        code, _, err = self.render()
        self.assertEqual(code, 1)
        self.assertIn(f"range {self.base}..{self.head} has no commits", err)
        code, _, err = self.render("--review-only")
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{self.head[:12]}.md").read_text(encoding="utf-8")
        self.assertIn(f"Reviewed unit: the range {self.base}..{self.head} (1 commit: {self.head[:7]}). Route: Review-only.", text)
        self.assertIn("Declared source scope: é/AGENTS.md, é/b.py.", text)

    def test_review_only_keeps_the_clean_merge_and_the_landed_side_it_brings_in(self):
        head = self.merge_main(land=True)
        landed = support.git(self.repo, "rev-parse", "origin/HEAD")
        code, _, err = self.render("--review-only", "--base", self.head, "--head", head)
        self.assertEqual((code, err), (0, ""))
        text = (self.run_dir / f"charter-review-{head[:12]}.md").read_text(encoding="utf-8")
        self.assertIn(f"2 commits: {landed[:7]}, {head[:7]}", text)
        self.assertIn("Declared source scope: main.txt.", text)

    def test_an_unlanded_main_commit_needs_an_owner(self):
        self.partitioned("é/")
        code, _, err = self.render("--head", self.merge_main(land=False))
        self.assertEqual(code, 1)
        self.assertIn("main.txt has no ENGINEER owner", err)

    def test_a_conflict_resolving_merge_owner_checks_its_own_content(self):
        git = lambda *a: support.git(self.repo, *a)
        git("checkout", "-q", "-b", "side", self.head)
        (self.repo / "é" / "b.py").write_text("side\n", encoding="utf-8")
        git("commit", "-q", "-am", "side")
        git("checkout", "-q", "-B", "work", self.head)
        (self.repo / "é" / "b.py").write_text("work\n", encoding="utf-8")
        git("commit", "-q", "-am", "work")
        with self.assertRaises(subprocess.CalledProcessError):
            git("merge", "-q", "side")
        (self.repo / "é" / "b.py").write_text("resolved\n", encoding="utf-8")
        (self.repo / "evil.txt").write_text("evil\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "merge side")
        self.partitioned("é/")
        code, _, err = self.render("--head", git("rev-parse", "HEAD"))
        self.assertEqual(code, 1)
        self.assertIn("evil.txt has no ENGINEER owner", err)

    def test_a_lead_line_without_kind_and_model_is_refused(self):
        self.write_staffing("MODE: solo-Lead\nLEAD: workspace=w7\n")
        code, _, err = self.render()
        self.assertEqual(code, 1)
        self.assertIn("LEAD line lacks kind= or model=", err)

    def test_owned_globs_cross_directories_only_with_a_double_star(self):
        for entry, path, owned in (
            ("src/*.py", "src/a.py", True), ("src/*.py", "src/x/a.py", False),
            ("*.md", "x/y.md", False), ("a?.md", "a/.md", False),
            ("src/**/*.py", "src/a.py", True), ("src/**/*.py", "src/x/y/a.py", True),
            ("src/**", "src/x/a.py", True), ("docs/", "docs/x/y.md", True),
            ("app/[id].tsx", "app/[id].tsx", True), ("app/[id].tsx", "app/i.tsx", False),
        ):
            with self.subTest(entry=entry, path=path):
                support.git(self.repo, "checkout", "-q", "-B", "case", self.base)
                (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / path).write_text("x\n", encoding="utf-8")
                support.git(self.repo, "add", "-A")
                support.git(self.repo, "commit", "-q", "-m", "case")
                self.partitioned(entry)
                code, _, err = self.render("--head", support.git(self.repo, "rev-parse", "HEAD"))
                if owned:
                    self.assertEqual((code, err), (0, ""))
                else:
                    self.assertEqual(code, 1)
                    self.assertIn(f"{path} has no ENGINEER owner", err)

    def test_a_base_that_is_not_an_ancestor_of_the_head_is_refused(self):
        unrelated = support.git(self.repo, "commit-tree", f"{self.head}^{{tree}}", "-m", "unrelated")
        code, _, err = self.render("--base", unrelated)
        self.assertEqual(code, 1)
        self.assertIn(f"git merge-base --is-ancestor {unrelated} {self.head} failed", err)

    def test_refuses_an_abbreviated_head(self):
        code, _, err = self.render("--head", self.head[:12])
        self.assertEqual(code, 1)
        self.assertIn("--head must be the full 40-hex SHA", err)


if __name__ == "__main__":
    unittest.main()
