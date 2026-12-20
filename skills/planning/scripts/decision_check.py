#!/usr/bin/env python3
"""Check a UTF-8 decision trail without executing any command or writing files.

TSV header: what, why, evidence, result (separated by tabs). Evidence is
cmd:COMMAND exit=N (0-255) or file:PATH, relative to the log's directory and
resolving inside it (no absolute path, no ../ escape).
Every invalid row is reported, one line each. The exit code is the highest
applicable one: 0 for complete rows, 1 for a bad header or missing fields or
rows, 2 for unreadable input, 3 for malformed evidence or a path outside the
log's directory, 4 for an unresolved artifact.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def check(log: Path, lines: list[str]) -> tuple[int, list[str]]:
    if not lines or lines[0] != "what\twhy\tevidence\tresult":
        return 1, ["1: expected TSV header: what, why, evidence, result"]
    if len(lines) == 1:
        return 1, ["2: no decisions"]
    root = log.parent.resolve()
    code, errors = 0, []
    for number, line in enumerate(lines[1:], 2):
        fields = [cell.strip() for cell in line.split("\t")]
        if len(fields) != 4 or not all(fields):
            row_code, error = 1, "expected four nonempty fields"
        else:
            row_code, error = check_evidence(log, root, fields[2])
        if row_code:
            code = max(code, row_code)
            errors.append(f"{number}: {error}")
    return code, errors


def check_evidence(log: Path, root: Path, evidence: str) -> tuple[int, str]:
    command = re.fullmatch(r"cmd:\S.* exit=([0-9]{1,3})", evidence)
    if command and int(command[1]) <= 255:
        return 0, ""
    path = evidence.removeprefix("file:")
    if path == evidence or not path.strip() or Path(path).is_absolute():
        return 3, "expected cmd:COMMAND exit=N or file:RELATIVE_PATH"
    try:
        artifact = (root / path).resolve()
        if not artifact.is_relative_to(root):
            return 3, f"path escapes the log's directory: {path}"
        if not artifact.is_file() or artifact.samefile(log):
            return 4, f"expected an existing file other than the log: {path}"
    except (OSError, RuntimeError):
        return 4, f"expected an existing file other than the log: {path}"
    return 0, ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    log = parser.parse_args(argv).log
    try:
        code, errors = check(log, log.read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeError, ValueError) as exc:
        code, errors = 2, [str(exc)]
    for error in errors:
        print(f"{log}:{error}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
