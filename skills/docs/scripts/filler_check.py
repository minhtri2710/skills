#!/usr/bin/env python3
"""Flag two filler phrases in a Markdown draft. Exit 0 if clear, 1 for findings, 2 for input errors."""
import argparse
import re
import sys
from pathlib import Path


FILLER = re.compile(r"\b(?:in\s+order\s+to|it\s+is\s+important\s+to\s+note\s+that)\b", re.I)
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", re.S)


def prose(lines: list[str]):
    """Join soft wraps without crossing blank lines, fenced examples or block quotes."""
    fence = ""
    paragraph = []
    for number, line in enumerate([*lines, ""], 1):
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
            continue
        opening = re.match(r"`{3,}|~{3,}", stripped)
        if opening:
            fence = opening[0]
        if opening or not stripped or stripped.startswith(">") or line.startswith(("    ", "\t")):
            if paragraph:
                yield number - len(paragraph), "\n".join(paragraph)
                paragraph.clear()
        else:
            paragraph.append(line)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    draft = parser.parse_args(argv).draft
    try:
        lines = draft.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    found = False
    for start, paragraph in prose(lines):
        text = INLINE_CODE.sub(lambda m: "`" + "\n" * m[0].count("\n"), paragraph)
        for match in FILLER.finditer(text):
            number = start + text.count("\n", 0, match.start())
            print(f"{draft}:{number}: {' '.join(match[0].lower().split())}")
            found = True
    return int(found)


if __name__ == "__main__":
    sys.exit(main())
