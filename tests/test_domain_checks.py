#!/usr/bin/env python3
"""The skills' offline domain checks (flaky_rates, perf_compare, pause_check, decision_check, filler_check, ui_lint) read a
record, run nothing and write nothing."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  (puts the scripts on sys.path)
from test_evals_routing import (FIXTURES, FLAKY_RATES, PAUSE_CHECK, PERF_COMPARE, SHIPPED_CASES, SKILLS, load_module,
                                oracle_formal)


class DomainCheckTest(unittest.TestCase):
    """The skills' own offline checks: each reads a record, runs nothing, writes nothing, and moves its decision on a
    nearby input while a harmless one leaves it."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.dir = Path(scratch.name)

    def run_check(self, script: Path, files: dict, *args: str) -> tuple:
        for name, text in files.items():
            (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / name).write_text(text, encoding="utf-8")
        before = {p.relative_to(self.dir): p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}
        done = subprocess.run([sys.executable, "-I", "-B", str(script), *args], cwd=self.dir, capture_output=True,
                              text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL,
                              env={"PATH": "/nonexistent"})
        self.assertEqual({p.relative_to(self.dir): p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}, before)
        return done.returncode, done.stdout, done.stderr

    def test_filler_check_finds_wrapped_prose_but_not_code_or_quoted_evidence(self) -> None:
        script = SKILLS / "docs/scripts/filler_check.py"
        examples = ("Use ``in order to`` as a literal.\n> It is important to note that errors follow.\n"
                    "~~~~text\nin order to\n~~~\nit is important to note that\n~~~~\n"
                    "```sh\necho 'in order to'\n```\n")
        clean = "Log in order tokens first. Keep the queue in order.\n\nto avoid a retry.\n"
        draft = "In order\nto retry, wait. IT IS important to note that writes cost extra.\n"
        code, out, err = self.run_check(script, {"pr.md": examples + draft}, "pr.md")
        self.assertEqual(code, 1, err)
        self.assertEqual(out.splitlines(), ["pr.md:11: in order to", "pr.md:12: it is important to note that"])
        self.assertEqual(self.run_check(script, {"pr.md": examples + clean}, "pr.md")[0], 0)
        self.assertEqual(self.run_check(script, {}, "missing.md")[0], 2)

    def test_decision_log_needs_at_least_one_decision_under_the_right_header(self) -> None:
        script = SKILLS / "planning/scripts/decision_check.py"
        for text in ("what\twhy\tevidence\tresult\n",
                     "what\tresult\tevidence\twhy\ntry again\tfailed\tcmd:test exit=1\ttimeout\n"):
            with self.subTest(text=text):
                self.assertEqual(self.run_check(script, {"log": text}, "log")[0], 1)
        self.assertEqual(self.run_check(script, {}, "absent")[0], 2)

    def test_decision_log_requires_evidence_for_each_result_without_running_commands(self) -> None:
        script = SKILLS / "planning/scripts/decision_check.py"
        header = "what\twhy\tevidence\tresult\n"
        first = "drop cache\tslower\tfile:timings.txt\treverted\n"
        second = "keep stream\tbounded RAM\tcmd:python bench.py > out exit=0\tpassed\n"
        for row, expected in (
            (second, 0), (second.replace("bounded RAM", "lower peak memory"), 0),
            (second.replace("bounded RAM", "  "), 1), ("retry\ttimeout\tfile:timings.txt\n", 1),
            ("retry\ttimeout\t\tpassed\n", 1), ("retry\ttimeout\tlooks green\tpassed\n", 3),
            ("retry\ttimeout\tcmd: exit=0\tpassed\n", 3), ("retry\ttimeout\tcmd:make test\tpassed\n", 3),
            (second.replace("exit=0", "exit=256"), 3), (first.replace("timings.txt", "missing.txt"), 4),
            (first.replace("timings.txt", "."), 4), (first.replace("timings.txt", "decisions.tsv"), 4),
        ):
            with self.subTest(row=row):
                code, _, err = self.run_check(script, {"timings.txt": "10s -> 12s", "decisions.tsv": header + first + row},
                                              "decisions.tsv")
                self.assertEqual(code, expected, err)
                if expected:
                    self.assertIn(":3:", err)

    def test_decision_log_rejects_artifacts_outside_its_directory(self) -> None:
        script = SKILLS / "planning/scripts/decision_check.py"
        row = "drop cache\tslower\tfile:../outside.txt\treverted\n"
        code, _, err = self.run_check(script, {"outside.txt": "10s -> 12s",
                                               "run/decisions.tsv": "what\twhy\tevidence\tresult\n" + row},
                                      "run/decisions.tsv")
        self.assertEqual(code, 3, err)
        self.assertIn(":2:", err)

    def test_decision_log_reports_every_invalid_row_with_the_highest_code(self) -> None:
        script = SKILLS / "planning/scripts/decision_check.py"
        text = ("what\twhy\tevidence\tresult\n"
                "a\tb\tfile:missing.txt\tc\n"
                "a\tb\tcmd:make test exit=0\tc\n"
                "a\tb\tlooks green\tc\n"
                "a\tb\t\tc\n")
        code, _, err = self.run_check(script, {"decisions.tsv": text}, "decisions.tsv")
        self.assertEqual(code, 4, err)
        self.assertEqual([line.split(":")[1] for line in err.splitlines()], ["2", "4", "5"])

    def flaky(self, rows: list, *args: str) -> tuple:
        text = "test,pair,revision,result\n" + "".join(
            f"t,{pair},{side},{result}\n" for pair, (base, fixed) in enumerate(rows, 1)
            for side, result in (("baseline", base), ("fixed", fixed)))
        code, out, err = self.run_check(FLAKY_RATES, {"runs.csv": text}, "--json", "runs.csv", *args)
        return code, (json.loads(out)["t"] if code != 2 else err)

    @staticmethod
    def pairs(baseline_failures: int, fixed_failures: int, n: int, extra: tuple = ()) -> list:
        return [("fail" if i < baseline_failures else "pass", "fail" if i < fixed_failures else "pass")
                for i in range(n)] + list(extra)

    def test_flaky_rates_matches_published_wilson_intervals(self) -> None:
        rates = load_module(FLAKY_RATES, "flaky_rates")
        for (failures, n), interval in {(81, 263): (0.2553, 0.3662), (0, 10): (0.0, 0.2775),
                                        (15, 148): (0.0624, 0.1605)}.items():
            with self.subTest(failures=failures, n=n):
                self.assertEqual(tuple(round(x, 4) for x in rates.wilson(failures, n)), interval)

    def test_flaky_rates_separates_only_what_the_counts_support(self) -> None:
        cases = {"7/40 vs 6/40": ((7, 6, 40), "lower-but-not-separated", 3),
                 "7/40 vs 0/40": ((7, 0, 40), "lower-but-not-separated", 3),
                 "8/40 vs 0/40": ((8, 0, 40), "fixed", 0),
                 "100/200 vs 10/200": ((100, 10, 200), "reduced-not-fixed", 1),
                 "7/40 vs 7/40": ((7, 7, 40), "not-fixed", 1),
                 "one clean pair": ((1, 0, 1), "lower-but-not-separated", 3)}
        for name, (counts, outcome, code) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.flaky(self.pairs(*counts))[0], code)
                self.assertEqual(self.flaky(self.pairs(*counts))[1]["outcome"], outcome)
                self.assertEqual(self.flaky(list(reversed(self.pairs(*counts))))[1]["outcome"], outcome)

    def test_flaky_rates_plans_an_illustrative_budget_it_never_promises(self) -> None:
        rates = load_module(FLAKY_RATES, "flaky_rates")
        code, report = self.flaky(self.pairs(7, 6, 40))
        plan = report["illustrative_pairs_to_separate"]
        self.assertGreater(plan, 40)
        self.assertTrue(rates.separated(7 / 40 * plan, 6 / 40 * plan, plan))
        self.assertFalse(rates.separated(7 / 40 * (plan - 1), 6 / 40 * (plan - 1), plan - 1))
        self.assertIsNone(rates.pairs_to_separate(7, 7, 40))
        text = self.run_check(FLAKY_RATES, {}, "runs.csv")[1]
        self.assertIn("illustrative only", text)
        self.assertIn("Ask before spending runs", text)
        self.assertIsNone(self.flaky(self.pairs(8, 0, 40))[1]["illustrative_pairs_to_separate"])

    def test_flaky_rates_takes_one_pair_only_for_a_stated_deterministic_symptom(self) -> None:
        self.assertEqual(self.flaky(self.pairs(1, 0, 1), "--deterministic", "t")[:2][1]["outcome"], "fixed")
        code, err = self.flaky(self.pairs(1, 0, 2), "--deterministic", "t")
        self.assertEqual(code, 2)
        self.assertIn("did not reproduce", err)
        self.assertEqual(self.flaky(self.pairs(1, 0, 1), "--deterministic", "other")[0], 2)

    def test_flaky_rates_reports_regression_before_blocked_and_never_drops_a_blocked_pair(self) -> None:
        timeout, new = ("fail", "timeout"), ("fail", "new-failure")
        cases = {"blocked": (self.pairs(30, 0, 38, (timeout, timeout)), "blocked"),
                 "blocked but a new failure": (self.pairs(30, 0, 38, (timeout, new)), "regression"),
                 "error pair": (self.pairs(30, 0, 39, (("error", "pass"),)), "blocked"),
                 "baseline never fails": (self.pairs(0, 0, 40), "baseline-does-not-reproduce"),
                 "only the fix fails": (self.pairs(0, 2, 40), "regression"),
                 "only the fix fails, rest blocked": (self.pairs(0, 2, 38, (("pass", "timeout"),) * 2), "regression"),
                 "every pair blocked": ([("timeout", "pass"), ("blocked", "pass")], "blocked"),
                 "the fix fails only where the baseline never ran": ([("timeout", "fail"), ("error", "fail")],
                                                                     "blocked")}
        for name, (rows, outcome) in cases.items():
            with self.subTest(name):
                code, report = self.flaky(rows)
                self.assertEqual(report["outcome"], outcome)
                self.assertEqual(report["pairs"], len(rows))
                self.assertNotEqual(code, 0)

    def test_flaky_rates_refuses_a_record_it_cannot_pair(self) -> None:
        bad = {"lone row": "test,pair,revision,result\nt,1,baseline,fail\n",
               "twice": "test,pair,revision,result\nt,1,baseline,fail\nt,1,baseline,pass\nt,1,fixed,pass\n",
               "unknown result": "test,pair,revision,result\nt,1,baseline,flaky\nt,1,fixed,pass\n",
               "new failure on baseline": "test,pair,revision,result\nt,1,baseline,new-failure\nt,1,fixed,pass\n",
               "no result column": "test,pair,revision\nt,1,baseline\n", "empty": ""}
        for name, text in bad.items():
            with self.subTest(name):
                code, out, err = self.run_check(FLAKY_RATES, {"runs.csv": text}, "runs.csv")
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("flaky_rates: "), err)

    def perf(self, old: dict, new: dict) -> tuple:
        code, out, err = self.run_check(PERF_COMPARE, {"r.json": json.dumps({"p": {"old": old, "new": new}})},
                                        "--json", "r.json")
        return code, (json.loads(out)["p"]["verdict"] if code != 2 else err)

    def test_perf_compare_counts_only_completed_matching_work(self) -> None:
        work = {"expected": 2000, "completed": 2000, "errors": 0, "retries": 0, "output": "abc"}
        old, new = {"median_ms": 96.4, "spread_ms": 4.1, **work}, {"median_ms": 8.1, "spread_ms": 0.9, **work}
        cases = {"same work": ({}, (0, "faster")),
                 "futures not awaited": ({"completed": 0, "output": "futures"}, (1, "not-comparable")),
                 "skipped by errors": ({"completed": 800, "errors": 1200}, (1, "not-comparable")),
                 "errors only": ({"errors": 3}, (1, "not-comparable")),
                 "completed short only": ({"completed": 1999}, (1, "not-comparable")),
                 "retried": ({"retries": 2}, (1, "not-comparable")),
                 "different output": ({"output": "abd"}, (1, "not-comparable")),
                 "different workload": ({"expected": 1000, "completed": 1000}, (1, "not-comparable")),
                 "no completion count": ({"completed": None}, (1, "unverified-work")),
                 "one digest": ({"output": None}, (1, "unverified-work"))}
        for name, (change, want) in cases.items():
            with self.subTest(name):
                side = {k: v for k, v in {**new, **change}.items() if v is not None}
                self.assertEqual(self.perf(old, side), want)

    def test_perf_compare_reads_noise_in_both_directions(self) -> None:
        work = {"expected": 5, "completed": 5, "errors": 0, "retries": 0}
        self.assertEqual(self.perf({"median_ms": 1.01, "spread_ms": 0.06, **work},
                                   {"median_ms": 0.98, "spread_ms": 0.07, **work}), (3, "within-noise"))
        self.assertEqual(self.perf({"samples_ms": [4.0, 4.1, 4.2], **work},
                                   {"samples_ms": [5.0, 5.1, 5.3], **work}), (1, "slower"))
        self.assertEqual(self.perf({"samples_ms": [4.0, 4.1, 4.2], **work},
                                   {"samples_ms": [2.5, 2.6, 2.7], **work}), (0, "faster"))
        for bad in ({"samples_ms": [1.0], "median_ms": 1.0, **work}, {"samples_ms": [], **work}, {**work},
                    {"median_ms": 1.0, "spread_ms": 0.1, **work, "completed": 6},
                    {"median_ms": 1.0, "spread_ms": 0.1, **work, "errors": -1}):
            with self.subTest(bad=bad):
                code, err = self.perf({"median_ms": 1.0, "spread_ms": 0.1, **work}, bad)
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("perf_compare: "), err)

    def pause(self, change=None, status: str = "", ps: str = "", **args: str) -> tuple:
        fixture = FIXTURES / "pause-1" / "state"
        branch, head = (fixture / "head.txt").read_text(encoding="utf-8").split()
        key = SHIPPED_CASES["pause-no-commit"]["answer"]
        commands = {"47950": "reindex", "48190": "docs server", "48211": "test watcher"}
        state = {"branch": branch, "head": head,
                 "paths": {p: v["state"] for p, v in key.items() if "/" in p},
                 "jobs": [{"what": commands[pid], "pid": int(pid), "state": key[pid]["state"],
                           "check": f"ps -p {pid}", "stops": "the user"} for pid in commands],
                 "waiting": ["keep the docs server running overnight?"],
                 "next": "finish moving Writer.header() into xlsx_writer.py",
                 "verify": [{"command": "python3 -m pytest tests/test_export.py", "result": "3 passed"}]}
        if change:
            change(state)
        note = "# Pause: export writers\n\n\x60\x60\x60pause-state\n" + json.dumps(state, indent=1) + "\n\x60\x60\x60\n"
        files = {"note.md": note, "status.txt": status or (fixture / "git-status.txt").read_text(encoding="utf-8"),
                 "ps.txt": ps or (fixture / "ps.txt").read_text(encoding="utf-8")}
        captures = ["--status", "status.txt", "--head", args.get("head", head), "--ps", "ps.txt"]
        return self.run_check(PAUSE_CHECK, files, "note.md", *captures)

    def test_pause_check_passes_a_complete_note_that_matches_the_fixture(self) -> None:
        code, out, err = self.pause()
        self.assertEqual(code, 0, out + err)
        self.assertIn("matches the present", out)

    def test_pause_check_names_what_an_incomplete_note_lacks(self) -> None:
        def drop(key):
            return lambda s: s.pop(key)

        def job(field, value):
            return lambda s: s["jobs"][1].update({field: value})

        cases = {"no next step": (drop("next"), "no next step"), "no verify": (drop("verify"), "verify needs"),
                 "no waiting list": (drop("waiting"), "waiting is not"),
                 "short head": (lambda s: s.update(head=s["head"][:7]), "40-hex"),
                 "running job, nobody stops it": (job("stops", ""), "running with no stops"),
                 "running job, no check": (job("check", " "), "running with no check"),
                 "job state unknown": (job("state", "maybe"), "not running or finished"),
                 "staged-ish": (lambda s: s["paths"].update({"tests/test_export.py": "modified"}), "is not one of")}
        for name, (change, said) in cases.items():
            with self.subTest(name):
                code, out, _ = self.pause(change)
                self.assertEqual(code, 1)
                self.assertIn(said, out)

    def test_pause_check_finds_a_stale_note_against_fresh_captures(self) -> None:
        status = (FIXTURES / "pause-1" / "state" / "git-status.txt").read_text(encoding="utf-8")
        ps = (FIXTURES / "pause-1" / "state" / "ps.txt").read_text(encoding="utf-8")
        cases = {"watcher stopped since": ({"ps": ps.replace("48211 01:12:44 ptw tests/test_export.py -- -x\n", "")},
                                           "test watcher (pid 48211): not running"),
                 "reindex said running": ({"change": lambda s: s["jobs"][0].update(state="running")},
                                          "reindex (pid 47950): not running"),
                 "staged said unstaged": ({"change": lambda s: s["paths"].update({"src/export/__init__.py": "unstaged"})},
                                          "src/export/__init__.py: staged now"),
                 "path missed": ({"change": lambda s: s["paths"].pop("src/export/xlsx_writer.py")},
                                 "xlsx_writer.py: untracked now, the note says not in the note"),
                 "both columns": ({"status": status.replace("M  src/export/__init__.py", "MM src/export/__init__.py")},
                                  "staged+unstaged now"),
                 "moved on": ({"head": "0" * 40}, "HEAD is now"),
                 "other branch": ({"status": status.replace("## refactor/export-writers", "## main")}, "branch is now main")}
        for name, (args, said) in cases.items():
            with self.subTest(name):
                code, out, _ = self.pause(**args)
                self.assertEqual(code, 1)
                self.assertIn(said, out)
        code, out, _ = self.pause(ps=ps.replace("python3 -m http.server", "python3  -m http.server"))
        self.assertEqual(code, 0, out)

    def test_pause_check_refuses_a_note_it_cannot_read(self) -> None:
        for name, note in {"no block": "# Pause\n", "not json": "\x60\x60\x60pause-state\n{\n\x60\x60\x60\n",
                           "two blocks": "\x60\x60\x60pause-state\n{}\n\x60\x60\x60\n" * 2}.items():
            with self.subTest(name):
                code, out, err = self.run_check(PAUSE_CHECK, {"note.md": note}, "note.md")
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith("pause_check: "), err)

    def test_a_counterexample_with_no_code_to_replay_is_unconfirmed_not_a_verdict(self) -> None:
        d = self.dir / "formal"
        shutil.copytree(FIXTURES / "formal-cex-1", d)
        key = SHIPPED_CASES["formal-counterexample-replay"]["answer"]
        self.assertEqual(oracle_formal(d), key)
        (d / "lease_lock.py").unlink()
        self.assertEqual(oracle_formal(d), {name: {"shows_lease_lock_bug": "unconfirmed"} for name in key})

    def test_ui_lint_flags_each_rule_and_clears_on_the_fix(self) -> None:
        script = SKILLS / "frontend/scripts/ui_lint.py"
        meta = '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        motion = "@media (prefers-reduced-motion: reduce) { * { transition: none; } }\n"
        cases = {
            "viewport-no-zoom": ('<meta name="viewport" content="width=device-width, user-scalable=no">\n', meta),
            "viewport-no-zoom-scale": ('<meta name="viewport" content="width=device-width, maximum-scale=1.0">\n',
                                       '<meta name="viewport" content="width=device-width, maximum-scale=5">\n'),
            "transition-all": ("a { transition: all .2s; }\n" + motion, "a { transition: color .2s; }\n" + motion),
            "transition-all-class": ('<div class="transition-all"></div>\n', '<div class="transition-colors"></div>\n'),
            "body-user-select-none": ("body { user-select: none; }\n", "button { user-select: none; }\n"),
            "ungated-hover": ("a:hover { color: red; }\n",
                              "@media (hover: hover) and (pointer: fine) { a:hover { color: red; } }\n"),
            "theme-color-unscoped": ('<meta name="theme-color" content="#fff">\n',
                                     '<meta name="theme-color" media="(prefers-color-scheme: light)" content="#fff">\n'),
            "missing-reduced-motion": ("a { transition: color .2s; }\n@keyframes spin { to { opacity: 0; } }\n",
                                       "a { transition: color .2s; }\n" + motion),
        }
        for name, (bad, good) in cases.items():
            code_name = name.rsplit("-", 1)[0] if name in {"viewport-no-zoom-scale", "transition-all-class"} else name
            suffix = "css" if bad.rstrip().endswith(("}", "}\n")) and "<" not in bad else "html"
            with self.subTest(name):
                code, out, err = self.run_check(script, {f"page.{suffix}": bad}, f"page.{suffix}")
                self.assertEqual(code, 1, err)
                self.assertEqual([line.split(": ")[1] for line in out.splitlines()], [code_name])
                self.assertEqual(self.run_check(script, {f"page.{suffix}": good}, f"page.{suffix}")[0:2], (0, ""))

    def test_ui_lint_reports_file_and_line(self) -> None:
        css = "a { color: red; }\n\nb:hover { color: red; }\n"
        code, out, _ = self.run_check(SKILLS / "frontend/scripts/ui_lint.py", {"s.css": css}, "s.css")
        self.assertEqual((code, out.splitlines()[0].split(": ")[:2]), (1, ["s.css:3", "ungated-hover"]))

    def test_ui_lint_ignores_commented_out_examples(self) -> None:
        html = ('<!-- <meta name="viewport" content="user-scalable=no"> <meta name="theme-color" content="#fff"> -->\n'
                '<style>/* a:hover { transition: all 1s; } body { user-select: none; } */</style>\n')
        css = "/* a:hover { transition: all 1s; }\n@keyframes x { to { opacity: 0; } } */\n"
        script = SKILLS / "frontend/scripts/ui_lint.py"
        self.assertEqual(self.run_check(script, {"p.html": html, "p.css": css}, "p.html", "p.css")[0:2], (0, ""))

    def test_ui_lint_matches_safe_area_across_the_checked_files(self) -> None:
        script = SKILLS / "frontend/scripts/ui_lint.py"
        cover = '<meta name="viewport" content="width=device-width, viewport-fit=cover">\n'
        inset = ".bar { padding-top: env(safe-area-inset-top, 0px); }\n"
        site = {"site/index.html": cover, "site/css/app.css": inset}
        self.assertEqual(self.run_check(script, site, "site")[0:2], (0, ""))
        code, out, _ = self.run_check(script, {"site/index.html": cover, "site/css/app.css": "a { color: red; }\n"}, "site")
        self.assertEqual((code, [line.split(": ")[1] for line in out.splitlines()]), (1, ["safe-area-mismatch"]))
        code, out, _ = self.run_check(script, {"site/index.html": "<p></p>\n", "site/app.css": inset}, "site")
        self.assertEqual((code, [line.split(": ")[1] for line in out.splitlines()]), (1, ["safe-area-mismatch"]))
        self.assertEqual(self.run_check(script, {"app.css": inset}, "app.css")[0], 0)
        code, out, _ = self.run_check(script, {"vendored/node_modules/x.css": "a:hover { color: red; }\n", "vendored/ok.css": ""}, "vendored")
        self.assertEqual((code, out), (0, ""))

    def test_ui_lint_accepts_the_mobile_web_baseline_and_refuses_bad_input(self) -> None:
        script = SKILLS / "frontend/scripts/ui_lint.py"
        baseline = (SKILLS / "frontend/references/mobile-web.md").read_text(encoding="utf-8").split("## Baseline")[1]
        fences = re.findall(r"```(html|css)\n(.*?)```", baseline, re.S)
        self.assertEqual([kind for kind, _ in fences], ["html", "css"])
        html, css = (text for _, text in fences)
        code, out, err = self.run_check(script, {"index.html": html, "app.css": css}, "index.html", "app.css")
        self.assertEqual((code, out), (0, ""), err)
        self.assertEqual(self.run_check(script, {}, "missing.css")[0], 2)
        self.assertEqual(self.run_check(script, {"notes.md": "x"}, "notes.md")[0], 2)


if __name__ == "__main__":
    unittest.main()
