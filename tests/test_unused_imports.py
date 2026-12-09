#!/usr/bin/env python3
"""Every import in tracked skill scripts, hooks and tests is used, exported, or marked # noqa: F401."""
from __future__ import annotations

import ast
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
NOQA = re.compile(r"#\s*noqa:\s*F401\b")


def tracked_python() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", ":(glob)skills/*/scripts/**/*.py", ":(glob)hooks/**/*.py",
         ":(glob)tests/**/*.py"],
        cwd=ROOT, capture_output=True, check=True, text=True, encoding="utf-8",
    ).stdout
    return sorted(ROOT / name for name in listed.split("\0") if name)


def _exported(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                names.update(n.value for n in ast.walk(node.value)
                             if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return names


def _string_annotation_names(tree: ast.Module) -> set[str]:
    """Names inside quoted annotations (x: "Foo", -> "list[Bar]"), which ast keeps as string constants."""
    annotations: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign):
            annotations.append(node.annotation)
        elif isinstance(node, ast.arg) and node.annotation is not None:
            annotations.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            annotations.append(node.returns)
    names: set[str] = set()
    for annotation in annotations:
        # Literal["x"] holds values, not type names
        literal_values = {id(const) for sub in ast.walk(annotation) if isinstance(sub, ast.Subscript)
                          and (getattr(sub.value, "id", None) == "Literal" or getattr(sub.value, "attr", None) == "Literal")
                          for const in ast.walk(sub.slice)}
        for const in ast.walk(annotation):
            if id(const) in literal_values:
                continue
            if isinstance(const, ast.Constant) and isinstance(const.value, str):
                try:
                    parsed = ast.parse(const.value, mode="eval")
                except SyntaxError:
                    continue
                names.update(n.id for n in ast.walk(parsed) if isinstance(n, ast.Name))
    return names


def unused_imports(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source, str(path))
    # An attribute chain a.b.c bottoms out in Name(a), so loaded Names cover both.
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Store)}
    used |= _exported(tree)
    used |= _string_annotation_names(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            bound = alias.asname or alias.name.partition(".")[0]
            if bound in used or NOQA.search(lines[alias.lineno - 1]):
                continue
            found.append(f"{path.name}:{alias.lineno} {bound}")
    return found


class UnusedImportsTest(unittest.TestCase):
    def test_every_import_is_used_exported_or_marked(self):
        files = tracked_python()
        self.assertTrue(files)
        found = [f"{path.parent.relative_to(ROOT)}/{site}" for path in files for site in unused_imports(path)]
        self.assertEqual(found, [], "unused import; remove it or mark a side-effect import # noqa: F401 (reason)")

    def test_rule_counts_names_attribute_chains_all_noqa_and_string_annotations(self):
        source = "\n".join((
            "from __future__ import annotations",
            "import os.path",
            "import json as j",
            "from typing import Any, Dict",
            "import support  # noqa: F401  (side effect)",
            "import sys",
            "from re import (",
            "    compile,",
            "    escape,",
            ")",
            "__all__ = ['Dict']",
            "x = os.path.join('a')",
            "def f(v: Any):",
            "    import shutil",
            "    j = 1",
            "compile",
            "from decimal import Decimal",
            "from pathlib import Path",
            "y: 'Decimal | None' = None",
            "def g() -> 'list[Path]':",
            "    pass",
            "from typing import Literal",
            "from enum import Enum",
            "z: Literal['Enum'] = 'Enum'",
        ))
        with TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.py"
            sample.write_text(source, encoding="utf-8")
            found = unused_imports(sample)
        self.assertCountEqual(found, ["sample.py:3 j", "sample.py:6 sys", "sample.py:9 escape", "sample.py:14 shutil",
                                      "sample.py:23 Enum"])


if __name__ == "__main__":
    unittest.main()
