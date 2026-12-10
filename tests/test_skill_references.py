#!/usr/bin/env python3
"""Cross-references in the repository's Markdown and skill templates resolve to what they name."""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

import support

TRACKED = [support.ROOT / path for path in support.git(support.ROOT, "ls-files").splitlines()]
MARKDOWN = [path for path in TRACKED if path.suffix == ".md"]
SKILL_TEXT = [
    path for path in TRACKED
    if path.parts[len(support.ROOT.parts)] == "skills" and (path.suffix == ".md" or path.parent.name == "templates")
]
FENCE = re.compile(r"^```.*?^```", re.M | re.S)
LINK = re.compile(r"\]\(([^)\s#]*)(?:#([^)\s]+))?\)")
SECTION_REF = re.compile(r"`([\w./-]+\.md)`,? \"([^\"]+)\"")


def headings(path: Path) -> list[str]:
    return re.findall(r"^#{1,6} (.+)$", FENCE.sub("", path.read_text(encoding="utf-8")), re.M)


def slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def label(text: str) -> str:
    return " ".join(text.split()).strip("`").rstrip(".").lower()


def section_labels(path: Path) -> set[str]:
    bold = re.findall(r"\*\*([^*\n]+?)\*\*", path.read_text(encoding="utf-8"))
    return {label(name) for name in headings(path) + bold}


def skill_dir(path: Path) -> Path:
    return support.ROOT.joinpath(*path.relative_to(support.ROOT).parts[:2])


def ref_target(source: Path, name: str) -> Path | None:
    """The file a `file.md` reference names: beside the source, in its skill, else the one skill that has it."""
    for candidate in (source.parent / name, skill_dir(source) / name):
        if candidate.is_file():
            return candidate
    owners = [path for path in (support.ROOT / "skills").glob(f"*/{name}") if path.is_file()]
    return owners[0] if len(owners) == 1 else None


def scripts() -> dict[str, Path]:
    return {path.name: path for path in (support.ROOT / "skills").glob("*/scripts/*.py")}


class _Parsed(Exception):
    pass


def defined_flags(script: Path) -> set[str]:
    """Every --flag the script's argparse defines, on any parser or subparser main() builds."""
    flags = {"--help"}
    real_add = argparse._ActionsContainer.add_argument

    def add_argument(container, *names, **kwargs):
        flags.update(name for name in names if name.startswith("--"))
        return real_add(container, *names, **kwargs)

    spec = importlib.util.spec_from_file_location(f"refcheck_{script.stem}", script)
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve string annotations through sys.modules[cls.__module__]
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        with mock.patch.object(argparse._ActionsContainer, "add_argument", add_argument), \
                mock.patch.object(argparse.ArgumentParser, "parse_args", side_effect=_Parsed):
            try:
                module.main([])
            except _Parsed:
                pass
    finally:
        sys.modules.pop(spec.name, None)
    return flags


def mentioned_flags() -> set[tuple[str, str, str]]:
    """(text file, script, flag) for each --flag written after a script name in one command."""
    names = scripts()
    command = re.compile(r"([\w-]+\.py)((?: +(?:--?[a-z][\w-]*|<[^>]+>|\[[^\]]+\]|[\w./~<>@=-]+|\"[^\"]*\"))*)")
    found = set()
    for path in SKILL_TEXT:
        for line in path.read_text(encoding="utf-8").splitlines():
            for match in command.finditer(line):
                if match.group(1) in names:
                    for flag in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", match.group(2)):
                        found.add((path.relative_to(support.ROOT).as_posix(), match.group(1), flag))
    return found


class LinkTest(unittest.TestCase):
    def test_every_relative_link_and_anchor_resolves(self) -> None:
        checked = 0
        for path in MARKDOWN:
            for target, anchor in LINK.findall(path.read_text(encoding="utf-8")):
                if re.match(r"[a-z]+:", target):
                    continue
                checked += 1
                resolved = (path.parent / target) if target else path
                with self.subTest(source=path.relative_to(support.ROOT).as_posix(), target=target, anchor=anchor):
                    self.assertTrue(resolved.exists())
                    if path.parts[len(support.ROOT.parts)] == "skills":
                        # skills install one directory at a time
                        self.assertTrue(resolved.resolve().is_relative_to(skill_dir(path)), "link leaves its skill")
                    if anchor:
                        self.assertIn(anchor, {slug(name) for name in headings(resolved)})
        self.assertGreater(checked, 50)

    def test_every_quoted_section_reference_names_a_heading_or_bold_label(self) -> None:
        checked = 0
        for path in SKILL_TEXT:
            if path.suffix != ".md":
                continue
            for name, section in SECTION_REF.findall(path.read_text(encoding="utf-8")):
                checked += 1
                target = ref_target(path, name)
                with self.subTest(source=path.relative_to(support.ROOT).as_posix(), file=name, section=section):
                    self.assertIsNotNone(target)
                    self.assertTrue(label(section) in section_labels(target), f"no heading or bold label {section!r} in {name}")
        self.assertGreater(checked, 100)


class ScriptFlagTest(unittest.TestCase):
    def test_every_flag_written_after_a_script_name_is_defined_by_that_script(self) -> None:
        mentions = mentioned_flags()
        self.assertGreater(len(mentions), 40)
        defined = {name: defined_flags(path) for name, path in scripts().items() if name in {m[1] for m in mentions}}
        for source, script, flag in sorted(mentions):
            with self.subTest(source=source, script=script, flag=flag):
                self.assertIn(flag, defined[script])


if __name__ == "__main__":
    unittest.main()
