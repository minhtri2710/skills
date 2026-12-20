#!/usr/bin/env python3
"""Flag mechanically decidable mobile-web, design and motion mistakes in HTML, JSX, TSX and CSS.

Reads the files, or the directories searched recursively, named on the command line and writes nothing.
Exit 0 if clean, 1 for findings, 2 for a missing or unreadable input."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MARKUP = {".html", ".htm", ".jsx", ".tsx"}
SUFFIXES = MARKUP | {".css"}
SKIPPED_DIRS = {"node_modules"}

COMMENT = re.compile(r"/\*.*?\*/|<!--.*?-->", re.S)
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.S | re.I)
META = re.compile(r"<meta\b[^>]*>", re.S | re.I)
HOVER_MEDIA = re.compile(r"\(\s*hover\s*:\s*hover\s*\)", re.I)
REDUCED_MEDIA = re.compile(r"@media[^{]*prefers-reduced-motion\s*:\s*(?:reduce|no-preference)", re.I)
MOTION = re.compile(r"@keyframes\b|(?<![\w-])transition(?:-property)?\s*:\s*(?!none\s*[;}!]|none\s*$)", re.I)
TRANSITION_ALL = re.compile(r"(?<![\w-])transition(?:-property)?\s*:\s*['\"]?all\b", re.I)
TRANSITION_ALL_CLASS = re.compile(r"(?<![\w-])transition-all(?![\w-])")
USER_SELECT_NONE = re.compile(r"(?<![\w-])(?:-webkit-|-moz-)?user-select\s*:\s*none", re.I)
SAFE_AREA = re.compile(r"safe-area-inset-", re.I)
VIEWPORT_FIT = re.compile(r"viewport-fit\s*=\s*cover", re.I)


def blank(match: re.Match) -> str:
    return re.sub(r"[^\n]", " ", match[0])


def style_text(text: str, suffix: str) -> str:
    """The CSS of a file, with everything else blanked so offsets and line numbers still hold."""
    if suffix == ".css":
        return text
    out = list(re.sub(r"[^\n]", " ", text))
    for found in STYLE_BLOCK.finditer(text):
        out[found.start(1):found.end(1)] = found[1]
    return "".join(out)


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def css_blocks(css: str):
    """Yield (selector prelude, prelude offset, body, body offset, enclosing preludes) for each closed block."""
    stack = []
    start = 0
    for index, char in enumerate(css):
        if char in ";}":
            if char == "}" and stack:
                prelude, offset, body_at = stack.pop()
                yield prelude, offset, css[body_at:index], body_at, [item[0] for item in stack]
            start = index + 1
        elif char == "{":
            stack.append((css[start:index], start, index + 1))
            start = index + 1


def check_css(css: str):
    for prelude, offset, body, body_at, enclosing in css_blocks(css):
        if prelude.lstrip().startswith("@"):
            continue
        hover = prelude.find(":hover")
        if hover >= 0 and not any(HOVER_MEDIA.search(p) for p in enclosing if p.lstrip().startswith("@media")):
            yield line_of(css, offset + hover), "ungated-hover", "put :hover rules inside @media (hover: hover) and (pointer: fine)"
        selectors = {s.strip().lower() for s in prelude.split(",")}
        select = USER_SELECT_NONE.search(body)
        if select and selectors & {"html", "body"}:
            yield (line_of(css, body_at + select.start()), "body-user-select-none",
                   "user-select: none on html or body blocks text selection for the whole page; scope it to controls")
    for found in TRANSITION_ALL.finditer(css):
        yield line_of(css, found.start()), "transition-all", "name each transitioned property instead of all"


def check_markup(text: str):
    for found in META.finditer(text):
        tag = found[0]
        line = line_of(text, found.start())
        if re.search(r"name\s*=\s*['\"]?viewport", tag, re.I):
            content = re.search(r"content\s*=\s*['\"]([^'\"]*)['\"]", tag, re.I)
            value = content[1] if content else ""
            scale = re.search(r"maximum-scale\s*=\s*([0-9.]+)", value, re.I)
            if re.search(r"user-scalable\s*=\s*(?:no|0)\b", value, re.I) or (scale and float(scale[1] or 0) <= 1):
                yield line, "viewport-no-zoom", "never disable zoom with user-scalable=no or maximum-scale=1"
        elif re.search(r"name\s*=\s*['\"]?theme-color", tag, re.I) and not re.search(
                r"media\s*=\s*['\"][^'\"]*prefers-color-scheme", tag, re.I):
            yield line, "theme-color-unscoped", "give each theme-color meta a media=\"(prefers-color-scheme: ...)\""
    for found in TRANSITION_ALL_CLASS.finditer(text):
        yield line_of(text, found.start()), "transition-all", "name each transitioned property instead of transition-all"
    for found in TRANSITION_ALL.finditer(re.sub(r"<style\b.*?</style>", blank, text, flags=re.S | re.I)):
        yield line_of(text, found.start()), "transition-all", "name each transitioned property instead of all"


def collect(paths):
    """Yield (path, explicit) for every checkable file; raise OSError for a path that does not exist."""
    for path in paths:
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                relative = child.relative_to(path).parts[:-1]
                if (child.suffix.lower() in SUFFIXES and child.is_file()
                        and not any(p in SKIPPED_DIRS or p.startswith(".") for p in relative)):
                    yield child
        elif path.is_file():
            if path.suffix.lower() not in SUFFIXES:
                raise OSError(f"{path}: not an HTML, JSX, TSX or CSS file")
            yield path
        else:
            raise OSError(f"{path}: no such file or directory")


def lint(files):
    findings = []
    css_all = []
    has_html = False
    cover = None
    inset = None
    for path, text in files:
        suffix = path.suffix.lower()
        text = COMMENT.sub(blank, text)
        css = style_text(text, suffix)
        css_all.append((path, css))
        has_html = has_html or suffix in {".html", ".htm"}
        findings += [(path, *item) for item in check_css(css)]
        if suffix in MARKUP:
            findings += [(path, *item) for item in check_markup(text)]
            found = VIEWPORT_FIT.search(text)
            cover = cover or (found and (path, line_of(text, found.start())))
        found = SAFE_AREA.search(text)
        inset = inset or (found and (path, line_of(text, found.start())))
    if cover and not inset:
        findings.append((*cover, "safe-area-mismatch", "viewport-fit=cover needs env(safe-area-inset-*) padding on every unsafe edge"))
    if inset and not cover and has_html:
        findings.append((*inset, "safe-area-mismatch", "safe-area-inset-* is 0 without viewport-fit=cover in the viewport meta"))
    if not any(REDUCED_MEDIA.search(css) for _, css in css_all):
        for path, css in css_all:
            found = MOTION.search(css)
            if found:
                findings.append((path, line_of(css, found.start()), "missing-reduced-motion",
                                 "add an @media (prefers-reduced-motion: reduce) rule for the motion this CSS defines"))
                break
    return findings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="+", type=Path, help="HTML, JSX, TSX or CSS file, or a directory of them")
    paths = parser.parse_args(argv).path
    try:
        files = [(path, path.read_text(encoding="utf-8")) for path in collect(paths)]
    except (OSError, UnicodeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    order = {path: number for number, (path, _) in enumerate(files)}
    findings = sorted(set(lint(files)), key=lambda item: (order[item[0]], item[1], item[2]))
    for path, line, code, message in findings:
        print(f"{path}:{line}: {code}: {message}")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
