#!/usr/bin/env python3
"""Flag diff moves that lower a repository's quality bar.

Compares staged, unstaged and untracked files against the merge base with
``--base``, or the empty tree for 40 zeros. Reports rule and location only, never
line text, so a secret never reaches the transcript. A complete exception
row (id, rule or ``*``, path glob, reason, removal condition) in the merge base's
CONSTRAINTS.md suppresses matching findings; a row added by the diff does not. An
incomplete row is itself a finding.

Exit codes: 0 clean, 1 at least one violation, 2 the guard could not run.
"""
from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from fnmatch import fnmatch
from dataclasses import dataclass
from pathlib import Path

SUPPRESSION = re.compile(
    r"@ts-ignore|@ts-nocheck|@ts-expect-error|eslint-disable|biome-ignore|"
    r"#\s*noqa|#\s*type:\s*ignore|#\s*pyright:\s*ignore|#\s*pragma:\s*no cover|"
    r"//\s*nolint|#\[allow\(|@SuppressWarnings|istanbul ignore|c8 ignore|"
    r"nosemgrep|gitleaks:allow|Stryker disable"
)
STUB = re.compile(
    r"raise NotImplementedError|throw new Error\(.*not implemented|"
    r"\btodo!\(|\bunimplemented!\(|panic\(\"not implemented|"
    r"catch\s*(\([^)]*\))?\s*\{\s*\}|except\b[^:\n]*:\s*pass\b",
    re.IGNORECASE,
)
TODO_MARK = re.compile(r"(?:#|//|/\*|<!--|\*|--|;)\s*(?:TODO|FIXME)\b")
SKIP = re.compile(
    r"\b(it|test|describe|context)\.(skip|todo|only)\(|\bxit\(|\bxdescribe\(|@pytest\.mark\.(skip|xfail)|"
    r"@unittest\.skip|\bt\.Skip\(|#\[ignore\]|"
    r"\bself\.skipTest\(|\bpytest\.skip\(|\bt\.SkipNow\(|"
    r"^\s*pytestmark\s*=.*mark\.(skip|xfail)|^\s*(fit|fdescribe)\("
)
ASSERTION = re.compile(r"\b(expect|assert\w*|should)\b")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.|\.(test|spec)\.")
PY_COVERAGE = re.compile(r"(^|/)(pyproject\.toml|setup\.cfg|\.coveragerc|tox\.ini|pytest\.ini)$")
PY_THRESHOLD = re.compile(r"(fail_under|--cov-fail-under)(?:\s*[=:]\s*|\s+)(\d+(?:\.\d+)?)")
JS_COVERAGE = re.compile(r"(^|/)(jest\.config\.\w+|vitest\.config\.\w+|\.nycrc(\.\w+)?|\.c8rc(\.\w+)?|package\.json)$")
JS_METRICS = {"branches", "functions", "lines", "statements"}
# Match quoted globs as a unit: /**/ inside a string is not a block comment.
JS_TOKEN = re.compile(
    r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|'''
    r"\d+(?:\.\d+)?|[\w$]+|\S", re.DOTALL,
)
ESLINT_CONFIG = re.compile(r"(^|/)(\.eslintrc(\.\w+)?|eslint\.config\.\w+)$")
ESLINT_OFF = re.compile(r"[\"']?(?P<rule>[@\w/.-]+)[\"']?\s*:\s*\[?\s*[\"']?(?:off|0)[\"']?\s*(?=[,\]}]|$)")
RUFF_CONFIG = re.compile(r"(^|/)(pyproject\.toml|\.?ruff\.toml)$")
RUFF_IGNORE_KEY = re.compile(r"^\s*(?:extend-)?ignore\s*=")
RUFF_BARE_ENTRY = re.compile(r"^\s*[\"'][^\"']+[\"']\s*,?\s*(?:#.*)?$")
TOML_KEY = re.compile(r"^\s*([\w.-]+)\s*=")
TOML_TABLE = re.compile(r"^\s*\[\[?[\w. -]+\]\]?\s*(?:#.*)?$")
QUOTED = re.compile(r"[\"']([^\"']+)[\"']")
HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
NULL_OID = "0" * 40
CONSTRAINTS = "CONSTRAINTS.md"
EXCEPTION_ID = re.compile(r"E\d+")
# Files whose removed lines raise findings. Lint configs are not here: deleting one is not flagged either.
WATCHED_REMOVALS = (
    lambda path: Path(path).name == CONSTRAINTS,
    PY_COVERAGE.search, JS_COVERAGE.search,
)


@dataclass(frozen=True)
class Line:
    path: str
    number: int
    text: str


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    number: int

    def render(self) -> str:
        return f"[{self.rule}] {self.path}:{self.number}"


class GuardError(Exception):
    pass


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="surrogateescape")


def _lines(text: str) -> list[str]:
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def _git_bytes(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-c", "core.quotePath=false", *args], cwd=repo, capture_output=True, input=stdin
        )
    except OSError as exc:
        raise GuardError(f"git unavailable: {exc}") from exc
    if result.returncode != 0:
        raise GuardError(f"git {' '.join(args)} failed: {_decode(result.stderr).strip()}")
    return result.stdout


def _git(repo: Path, *args: str) -> str:
    return _decode(_git_bytes(repo, *args))


def _decode_git_path(raw: str) -> str:
    value = raw.rstrip("\t")
    if not (value.startswith('"') and value.endswith('"')):
        return value
    encoded = value[1:-1]
    decoded = bytearray()
    escapes = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13}
    index = 0
    while index < len(encoded):
        char = encoded[index]
        if char != "\\":
            decoded.extend(char.encode(errors="surrogateescape"))
            index += 1
            continue
        index += 1
        if index >= len(encoded):
            decoded.append(ord("\\"))
            break
        char = encoded[index]
        if char in escapes:
            decoded.append(escapes[char])
            index += 1
        elif char in '01234567':
            end = index
            while end < len(encoded) and end < index + 3 and encoded[end] in '01234567':
                end += 1
            decoded.append(int(encoded[index:end], 8))
            index = end
        else:
            decoded.extend(char.encode(errors="surrogateescape"))
            index += 1
    return decoded.decode(errors="surrogateescape")


def _header_path(raw: str, prefix: str) -> str:
    path = _decode_git_path(raw[4:])
    return path[len(prefix):] if path.startswith(prefix) else ""


def parse_diff(diff: str) -> tuple[list[Line], list[Line]]:
    added: list[Line] = []
    removed: list[Line] = []
    old_path = new_path = ""
    new_number = old_number = 0
    in_header = False
    for raw in _lines(diff):
        if raw.startswith("diff --git "):
            in_header = True
        elif in_header and raw.startswith("--- "):
            old_path = _header_path(raw, "a/")
        elif in_header and raw.startswith("+++ "):
            new_path = _header_path(raw, "b/")
        elif raw.startswith("@@"):
            in_header = False
            match = HUNK.match(raw)
            if match:
                old_number, new_number = int(match.group(1)), int(match.group(2))
        elif in_header:
            continue
        elif raw.startswith("+"):
            added.append(Line(new_path, new_number, raw[1:]))
            new_number += 1
        elif raw.startswith("-"):
            removed.append(Line(old_path, old_number, raw[1:]))
            old_number += 1
        elif raw == "" or raw.startswith(" "):
            old_number += 1
            new_number += 1
    return added, removed


def _row(text: str) -> list[str] | None:
    if not text.lstrip().startswith("|"):
        return None
    cells = [c.strip() for c in text.strip().strip("|").split("|")]
    if not cells[0] or set(cells[0]) <= set("-: "):
        return None
    return cells


BOUND = re.compile(r"(>=|<=|≥|≤)\s*(\d+(?:\.\d+)?)")


def _bound(text: str) -> tuple[str, float] | None:
    match = BOUND.search(text)
    if not match:
        return None
    op = ">=" if match.group(1) in (">=", "≥") else "<="
    return op, float(match.group(2))


def check_constraints(added: list[Line], removed: list[Line]) -> list[Finding]:
    findings: list[Finding] = []
    new = [line for line in added if Path(line.path).name == CONSTRAINTS]
    old = [line for line in removed if Path(line.path).name == CONSTRAINTS]
    new_rows = {cells[0]: line for line in new if (cells := _row(line.text))}
    new_bullets = {line.text.strip() for line in new}
    for line in old:
        cells = _row(line.text)
        if cells is None:
            if line.text.lstrip().startswith("- ") and line.text.strip() not in new_bullets:
                findings.append(Finding("floor-rule-removed", line.path, line.number))
            continue
        replacement = new_rows.get(cells[0])
        if replacement is None:
            if not EXCEPTION_ID.fullmatch(cells[0]):
                findings.append(Finding("constraint-removed", line.path, line.number))
            continue
        # Only the bound _bound reads is exempt; a second bound in another cell is a changed cell.
        if _row(BOUND.sub("", line.text, count=1)) != _row(BOUND.sub("", replacement.text, count=1)):
            findings.append(Finding("constraint-changed", replacement.path, replacement.number))
        before, after = _bound(line.text), _bound(replacement.text)
        if before and (
            after is None
            or after[0] != before[0]
            or (before[0] == ">=" and after[1] < before[1])
            or (before[0] == "<=" and after[1] > before[1])
        ):
            findings.append(Finding("threshold-loosened", replacement.path, replacement.number))
    return findings


def _python_thresholds(lines: list[str]) -> Iterator[tuple[tuple[str, ...], float, int]]:
    section = ""
    for number, raw in enumerate(lines, 1):
        text = re.split(r"[#;]", raw, maxsplit=1)[0].strip()
        if text.startswith("[") and text.endswith("]"):
            section = text[1:-1].strip()
        for key, value in PY_THRESHOLD.findall(text):
            yield (section, key), float(value), number


def _js_thresholds(lines: list[str]) -> Iterator[tuple[tuple[str, ...], float, int]]:
    text = "\n".join(lines)
    scope: list[str] = []
    previous = key = ""
    number, pos = 1, 0
    for match in JS_TOKEN.finditer(text):
        token = match[0]
        if token.startswith(("//", "/*")):
            continue
        number += text.count("\n", pos, match.start())
        pos = match.start()
        if token == "{":
            scope.append(key)
        elif token == "}" and scope:
            scope.pop()
        elif key in JS_METRICS and token[0].isdecimal():
            yield (*scope, key), float(token), number
        key = previous.strip("'\"") if token == ":" else ""
        previous = token


def _loosened(path: str, before: list[str], after: list[str]) -> list[Finding]:
    scan = _python_thresholds if PY_COVERAGE.search(path) else _js_thresholds
    old: dict[tuple[str, ...], list[tuple[float, int]]] = defaultdict(list)
    new: dict[tuple[str, ...], list[tuple[float, int]]] = defaultdict(list)
    for lines, into in ((before, old), (after, new)):
        for key, value, number in scan(lines):
            into[key].append((value, number))
    found: set[int] = set()
    for key, bounds in old.items():
        current = sorted(new[key], reverse=True)
        for i, (value, number) in enumerate(sorted(bounds, reverse=True)):
            if i >= len(current):
                found.add(number)
            elif current[i][0] < value:
                found.add(current[i][1])
    return [Finding("threshold-loosened", path, number) for number in sorted(found)]


def check_thresholds(added: list[Line], removed: list[Line], configs: dict[str, list[str]]) -> list[Finding]:
    if not configs:
        return []
    # Scope headers and block comment delimiters can lie outside the hunks. Apply
    # the patch to the base text rather than reopening paths or following links.
    dropped: dict[str, set[int]] = defaultdict(set)
    inserted: dict[str, dict[int, str]] = defaultdict(dict)
    for line in removed:
        if line.path in configs:
            dropped[line.path].add(line.number)
    for line in added:
        if line.path in configs:
            inserted[line.path][line.number] = line.text
    findings: list[Finding] = []
    for path in sorted(configs):
        before = configs[path]
        kept = (text for i, text in enumerate(before, 1) if i not in dropped[path])
        new = inserted[path]
        size = len(before) - len(dropped[path]) + len(new)
        after = [new[i] if i in new else next(kept) for i in range(1, size + 1)]
        findings.extend(_loosened(path, before, after))
    return findings


def _toml_key(lines: list[str], number: int) -> str | None:
    for text in reversed(lines[:number]):
        if TOML_TABLE.match(text):
            return None
        match = TOML_KEY.match(text)
        if match:
            return match.group(1)
    return None


def check_lint(added: list[Line], removed: list[Line], toml: dict[str, list[str]]) -> list[Finding]:
    off: dict[str, set[str]] = defaultdict(set)
    ignored: dict[str, set[str]] = defaultdict(set)
    for line in removed:
        if ESLINT_CONFIG.search(line.path):
            off[line.path].update(m["rule"] for m in ESLINT_OFF.finditer(line.text))
        if RUFF_CONFIG.search(line.path):
            ignored[line.path].update(QUOTED.findall(line.text))
    findings: list[Finding] = []
    for line in added:
        if ESLINT_CONFIG.search(line.path):
            hit = any(m["rule"] not in off[line.path] for m in ESLINT_OFF.finditer(line.text))
        elif RUFF_CONFIG.search(line.path):
            fresh = [e for e in QUOTED.findall(line.text) if e not in ignored[line.path]]
            hit = bool(fresh) and (
                bool(RUFF_IGNORE_KEY.match(line.text))
                or (
                    bool(RUFF_BARE_ENTRY.match(line.text))
                    and _toml_key(toml[line.path], line.number) in ("ignore", "extend-ignore")
                )
            )
        else:
            continue
        if hit:
            findings.append(Finding("lint-rule-disabled", line.path, line.number))
    return findings


@dataclass(frozen=True)
class Exception_:
    rule: str
    path_glob: str


def parse_exceptions(text: str) -> tuple[list[Exception_], list[int]]:
    usable: list[Exception_] = []
    incomplete: list[int] = []
    for number, raw in enumerate(_lines(text), start=1):
        cells = _row(raw)
        if cells is None or not EXCEPTION_ID.fullmatch(cells[0]):
            continue
        if len(cells) < 5 or not cells[3] or not cells[4]:
            incomplete.append(number)
            continue
        usable.append(Exception_(cells[1], cells[2]))
    return usable, incomplete


def _excepted(finding: Finding, exceptions: list[Exception_]) -> bool:
    return any(
        (e.rule in ("*", finding.rule)) and fnmatch(finding.path, e.path_glob)
        for e in exceptions
    )


def _stub_lines(added: list[Line]) -> set[tuple[str, int]]:
    """Lines where a STUB match starts, matched over each run of adjacent added lines."""
    # shortcut: a handler whose first line is unchanged context is not seen; upgrade by reading the new file's lines.
    hits: set[tuple[str, int]] = set()
    run: list[Line] = []
    for line in [*added, None]:
        if run and (line is None or line.path != run[-1].path or line.number != run[-1].number + 1):
            text = "\n".join(l.text for l in run)
            hits.update((run[0].path, run[0].number + text.count("\n", 0, m.start())) for m in STUB.finditer(text))
            run = []
        if line is not None:
            run.append(line)
    return hits


def _check_changes(
    *,
    added: list[Line],
    removed: list[Line],
    deleted: list[str],
    constraints: str,
    base_constraints: str,
    configs: dict[str, list[str]],
    toml: dict[str, list[str]],
) -> list[Finding]:
    # Only exceptions already in the merge base count: a diff cannot excuse itself.
    exceptions, _ = parse_exceptions(base_constraints)
    _, incomplete = parse_exceptions(constraints)
    findings: list[Finding] = []
    stubs = _stub_lines([l for l in added if Path(l.path).name != CONSTRAINTS])
    for line in added:
        if Path(line.path).name == CONSTRAINTS:
            continue
        if SUPPRESSION.search(line.text):
            findings.append(Finding("silenced-checker", line.path, line.number))
        if (line.path, line.number) in stubs or TODO_MARK.search(line.text):
            findings.append(Finding("unfinished-work", line.path, line.number))
        if SKIP.search(line.text):
            findings.append(Finding("test-made-easier", line.path, line.number))

    findings += [Finding("test-deleted", path, 0) for path in deleted]

    lost = Counter(l.path for l in removed if TEST_PATH.search(l.path) and ASSERTION.search(l.text))
    gained = Counter(l.path for l in added if TEST_PATH.search(l.path) and ASSERTION.search(l.text))
    for path, count in sorted(lost.items()):
        if path not in deleted and count > gained[path]:
            first = next(l for l in removed if l.path == path and ASSERTION.search(l.text))
            findings.append(Finding("assertion-removed", path, first.number))

    findings += check_thresholds(added, removed, configs) + check_lint(added, removed, toml)
    findings = [f for f in findings if not _excepted(f, exceptions)]
    findings += [Finding("exception-incomplete", CONSTRAINTS, n) for n in incomplete]
    return findings + check_constraints(added, removed)


def _raw_changes(raw: str) -> tuple[list[str], dict[str, str], dict[str, str]]:
    tokens = raw.split("\0")
    gone: list[str] = []
    renames: dict[str, str] = {}
    base_blobs: dict[str, str] = {}
    index = 0
    while index < len(tokens) and tokens[index]:
        old_mode, _, old_blob, _, status = tokens[index][1:].split()
        kind = status[0]
        has_blob = old_mode not in ("000000", "160000")
        if has_blob:
            base_blobs[tokens[index + 1]] = old_blob
        if kind in "RC":
            old, new = tokens[index + 1], tokens[index + 2]
            if kind == "R":
                renames[old] = new
                if has_blob:
                    base_blobs[new] = old_blob
                if TEST_PATH.search(old) and not TEST_PATH.search(new):
                    gone.append(old)
            index += 3
        else:
            if kind == "D" and TEST_PATH.search(tokens[index + 1]):
                gone.append(tokens[index + 1])
            index += 2
    return gone, renames, base_blobs


def _is_binary(data: bytes) -> bool:
    return b"\0" in data[:8000]


def _blobs(repo: Path, ids: set[str]) -> dict[str, bytes]:
    out = _git_bytes(repo, "cat-file", "--batch", stdin="".join(f"{i}\n" for i in sorted(ids)).encode())
    blobs: dict[str, bytes] = {}
    pos = 0
    while pos < len(out):
        end = out.index(b"\n", pos)
        fields = out[pos:end].split()
        if len(fields) != 3:
            raise GuardError(f"git cat-file --batch: {_decode(out[pos:end])}")
        pos = end + 1 + int(fields[2]) + 1
        blobs[_decode(fields[0])] = out[end + 1 : pos - 1]
    return blobs


def _fs_path(repo: Path, name: str) -> Path:
    return repo / os.fsdecode(name.encode(errors="surrogateescape"))


def _leaves_watch(old: str, new: str) -> bool:
    return any(watched(old) and not watched(new) for watched in WATCHED_REMOVALS)


def check(repo: Path, base: str) -> list[Finding]:
    if base == NULL_OID:
        # Git knows the empty tree even when it has never been written.
        baseline = _git_bytes(repo, "hash-object", "-t", "tree", "--stdin", stdin=b"").decode().strip()
    else:
        baseline = _git(repo, "merge-base", base, "HEAD").strip()
    # ponytail: --text makes git diff a real binary as text before the guard drops it; cost is time and memory on very large binaries.
    added, removed = parse_diff(_git(repo, "diff-index", "-p", "--text", "--unified=0", "-M", baseline, "--"))
    deleted, renames, base_blobs = _raw_changes(_git(repo, "diff-index", "--raw", "-z", "-M", baseline, "--"))
    leaving = {old for old, new in renames.items() if _leaves_watch(old, new)}
    stays = {old: new for old, new in renames.items() if old not in leaving}
    named = {l.path for l in added + removed}
    blobs = _blobs(repo, {base_blobs[path] for path in named | leaving if path in base_blobs})
    nul = {l.path for l in added if "\0" in l.text}
    # A text base keeps its removed lines when the new side is binary: the file lost them.
    base_binary = {path for path in named if _is_binary(blobs.get(base_blobs.get(path, ""), b""))}
    added = [l for l in added if l.path not in nul | base_binary]
    removed = [l for l in removed if l.path not in base_binary]
    removed = [Line(stays.get(line.path, line.path), line.number, line.text) for line in removed if line.path not in leaving]
    for old in sorted(leaving):
        removed.extend(Line(old, i, t) for i, t in enumerate(_lines(_decode(blobs[base_blobs[old]])), start=1))
    configs = {
        path: _lines(_decode(blobs[base_blobs[path]]))
        for path in {l.path for l in added + removed} & base_blobs.keys()
        if PY_COVERAGE.search(path) or JS_COVERAGE.search(path)
    }
    for name in _git(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if not name:
            continue
        try:
            path = _fs_path(repo, name)
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            with open(path, "rb") as handle:
                head = handle.read(8000)
                if _is_binary(head):
                    continue
                data = head + handle.read()
        except OSError as exc:
            raise GuardError(f"cannot read {name}: {exc}") from exc
        added.extend(Line(name, i, t) for i, t in enumerate(_lines(_decode(data)), start=1))
    try:
        constraints = _decode((repo / CONSTRAINTS).read_bytes())
    except OSError:
        constraints = ""
    base_constraints = ""
    if base != NULL_OID and _git(repo, "ls-tree", "--name-only", baseline, "--", CONSTRAINTS).strip():
        base_constraints = _git(repo, "show", f"{baseline}:{CONSTRAINTS}")
    toml: dict[str, list[str]] = {}
    for path in {l.path for l in added if RUFF_CONFIG.search(l.path)}:
        try:
            toml[path] = _lines(_fs_path(repo, path).read_bytes().decode("utf-8"))
        except (UnicodeDecodeError, OSError) as exc:
            raise GuardError(f"cannot read {path}: {exc}") from exc
    return _check_changes(added=added, removed=removed, deleted=deleted,
                          constraints=constraints, base_constraints=base_constraints, configs=configs, toml=toml)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main",
                        help="ref for the merge base (default: origin/main), or 40 zeros for the empty tree")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="a directory inside the repository (default: cwd)")
    args = parser.parse_args(argv)
    try:
        root = Path(_git(args.repo, "rev-parse", "--show-toplevel").strip())
        findings = check(root, args.base)
    except GuardError as exc:
        print(f"floor-guard: cannot run: {exc}", file=sys.stderr)
        return 2
    if not findings:
        print("floor-guard: clean")
        return 0
    print(f"floor-guard: {len(findings)} violation(s)", file=sys.stderr)
    for finding in findings:
        print(f"  {finding.render()}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
