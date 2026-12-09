#!/usr/bin/env python3
"""Skill scripts and hooks run under /usr/bin/python3, which is 3.9 on macOS: no newer syntax or typing names."""
from __future__ import annotations

import ast
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYSTEM_PYTHON = Path("/usr/bin/python3")
SOURCES = sorted([*ROOT.glob("skills/*/scripts/**/*.py"), *ROOT.glob("hooks/*.py")])
SCRIPTS = sorted(ROOT.glob("skills/*/scripts/*.py"))
TYPING_AFTER_39 = {
    "TypeAlias", "ParamSpec", "Concatenate", "TypeGuard", "Self", "Never", "LiteralString", "Required",
    "NotRequired", "Unpack", "override", "TypeVarTuple", "assert_never", "reveal_type", "dataclass_transform",
}


def _postponed(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.ImportFrom) and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in tree.body
    )


def _annotations(tree: ast.Module) -> list[ast.expr]:
    found: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign):
            found.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            every = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
            found += [arg.annotation for arg in every if arg is not None and arg.annotation is not None]
            if node.returns is not None:
                found.append(node.returns)
    return found


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    if not _postponed(tree):
        for annotation in _annotations(tree):
            if any(isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) for node in ast.walk(annotation)):
                found.append(f"line {annotation.lineno}: X | Y annotation without from __future__ import annotations")
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "typing":
            found += [f"line {node.lineno}: typing.{a.name}" for a in node.names if a.name in TYPING_AFTER_39]
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "typing"
              and node.attr in TYPING_AFTER_39):
            found.append(f"line {node.lineno}: typing.{node.attr}")
    return found


class PythonFloorSourceTest(unittest.TestCase):
    def test_sources_parse_under_python_39_rules(self) -> None:
        self.assertTrue(SOURCES)
        for path in SOURCES:
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertEqual(_violations(path), [])


class SystemPythonTest(unittest.TestCase):
    def test_every_script_helps_under_system_python_39(self) -> None:
        if not SYSTEM_PYTHON.exists():
            self.skipTest("no /usr/bin/python3")
        version = subprocess.run([str(SYSTEM_PYTHON), "-c", "import sys; print(sys.version_info[:2])"],
                                 capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()
        if version != "(3, 9)":
            self.skipTest(f"/usr/bin/python3 is {version}, not 3.9")
        self.assertTrue(SCRIPTS)
        for script in SCRIPTS:
            with self.subTest(script=str(script.relative_to(ROOT))):
                result = subprocess.run([str(SYSTEM_PYTHON), str(script), "--help"], capture_output=True, text=True,
                                        encoding="utf-8", env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
                                        timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_module_imports_under_system_python_39(self) -> None:
        # --help never reaches modules loaded later, such as the backends/ adapters backend.py imports by name
        self._require_39()
        modules = [path for path in SOURCES if path.parent.name != "hooks"]
        self.assertTrue(modules)
        for path in modules:
            scripts = next(parent for parent in path.parents if parent.name == "scripts")
            name = ".".join(path.relative_to(scripts).with_suffix("").parts)
            with self.subTest(module=str(path.relative_to(ROOT))):
                result = subprocess.run([str(SYSTEM_PYTHON), "-c", "import importlib, sys; importlib.import_module(sys.argv[1])", name],
                                        capture_output=True, text=True, encoding="utf-8", cwd=scripts,
                                        env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_session_tmpdir_hook_starts_under_system_python_39(self) -> None:
        self._require_39()
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "env"
            env_file.write_text("", encoding="utf-8")
            result = subprocess.run([str(SYSTEM_PYTHON), str(ROOT / "hooks" / "session-tmpdir.py"), "start"],
                                    input='{"session_id": "floor-test-0001"}', capture_output=True, text=True,
                                    encoding="utf-8", timeout=60,
                                    env={"PATH": "/usr/bin:/bin", "TMPDIR": tmp, "CLAUDE_ENV_FILE": str(env_file)})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("export TMPDIR=", env_file.read_text(encoding="utf-8"))

    def _require_39(self) -> None:
        if not SYSTEM_PYTHON.exists():
            self.skipTest("no /usr/bin/python3")
        version = subprocess.run([str(SYSTEM_PYTHON), "-c", "import sys; print(sys.version_info[:2])"],
                                 capture_output=True, text=True, encoding="utf-8", check=True).stdout.strip()
        if version != "(3, 9)":
            self.skipTest(f"/usr/bin/python3 is {version}, not 3.9")


if __name__ == "__main__":
    unittest.main()
