"""Exercise the exact runbook shell example with a harmless action."""
from __future__ import annotations

import subprocess
import unittest

import support


REFERENCE = support.ROOT / "skills/docs/references/doc-manager-runbook-validation.md"


def setUpModule() -> None:
    support.never_run("bash")


class RunbookTest(unittest.TestCase):
    def test_only_passing_checks_and_an_exact_grant_can_reach_the_action(self) -> None:
        script = REFERENCE.read_text(encoding="utf-8").split("```bash\n", 1)[1].split("\n```", 1)[0]
        script = script.replace("'<tool>'", "'bash'").replace("action='' target=''", "action=publish target=fixture").replace(
            '  man "no automated action"\n  exit 1', '  printf "reached\\n"'
        )
        run = "--run-destructive"
        granted = script.replace("approved() { return 1; }", 'approved() { [[ $1 == publish && $2 == fixture ]]; }')
        failed = granted.replace("'bash'", "'missing-runbook-tool'")
        for body, args, status, reached in (
            (granted, [], 0, False), (granted, ["--check"], 0, False),
            (granted, [run, "--check"], 2, False), (granted, ["--check", run], 2, False),
            (granted, ["--help"], 0, False), (granted, ["--unknown"], 2, False),
            (script, [run], 1, False), (failed, [run], 1, False),
            (granted.replace("target=fixture", "target=other"), [run], 1, False),
            (granted, [run], 0, True),
        ):
            with self.subTest(args=args, status=status, reached=reached):
                result = subprocess.run(["bash", "-c", body, "validate", *args], capture_output=True, text=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual("reached" in result.stdout.splitlines(), reached)
