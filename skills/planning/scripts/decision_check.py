#!/usr/bin/env python3
"""Check a UTF-8 decision trail without executing any command or writing files.

TSV header: what, why, evidence, result (separated by tabs). Evidence is
cmd:COMMAND exit=N (0-255) or file:PATH relative to the log's directory.
Exit 0 for complete rows, 1 for missing fields or rows, 2 for unreadable input,
3 for malformed evidence, 4 for an unresolved artifact.
"""
import argparse
import re
import sys
from pathlib import Path


def check(log: Path, lines: list[str]) -> tuple[int, str]:
    if not lines or lines[0] != "what\twhy\tevidence\tresult":
        return 1, "1: expected TSV header: what, why, evidence, result"
    if len(lines) == 1:
        return 1, "2: no decisions"
    for number, line in enumerate(lines[1:], 2):
        fields = [cell.strip() for cell in line.split("\t")]
        if len(fields) != 4 or not all(fields):
            return 1, f"{number}: expected four nonempty fields"
        evidence = fields[2]
        command = re.fullmatch(r"cmd:\S.* exit=([0-9]{1,3})", evidence)
        if command and int(command[1]) <= 255:
            continue
        path = evidence.removeprefix("file:")
        if path == evidence or not path.strip() or Path(path).is_absolute():
            return 3, f"{number}: expected cmd:COMMAND exit=N or file:RELATIVE_PATH"
        artifact = log.parent / path
        if not artifact.is_file() or artifact.samefile(log):
            return 4, f"{number}: expected an existing file other than the log: {path}"
    return 0, ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    log = parser.parse_args(argv).log
    try:
        code, error = check(log, log.read_text(encoding="utf-8").splitlines())
    except (OSError, UnicodeError, ValueError) as exc:
        code, error = 2, str(exc)
    if error:
        print(f"{log}:{error}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
