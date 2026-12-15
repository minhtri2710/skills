#!/usr/bin/env python3
"""Check the dispatch-critical fields in a charter and staffing record."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path
from typing import NamedTuple

import backend
import gitops
import peer_reports
from staffing import PEER_DISPOSITIONS, StaffedSeat, staffed_seats

DISPOSITION_RE = re.compile(
    r"^\s*[*#`_-]*\s*Disposition:\s*[*_`]*\s*(" + "|".join(PEER_DISPOSITIONS) + r")\b",
    re.IGNORECASE | re.MULTILINE,
)
HEAD_RE = re.compile(rf"(?<![0-9a-f]){gitops.FULL_SHA}(?![0-9a-f])", re.IGNORECASE)
RANGE_RE = re.compile(
    rf"(?<![0-9a-f])({gitops.FULL_SHA})\.\.\.?({gitops.FULL_SHA})(?![0-9a-f])", re.IGNORECASE
)
STAFFED_HEAD_RE = re.compile(
    rf"(?:^\s*HEAD:\s*|\bhead=)(?:\S*@)?({gitops.FULL_SHA})(?![0-9a-f])",
    re.IGNORECASE | re.MULTILINE,
)
EXACT_HEAD_RE = re.compile(rf"\bexact\s+head\s+({gitops.FULL_SHA})(?![0-9a-f])", re.IGNORECASE)
SPLICE_PREFIX = 7
PRIOR_RE = re.compile(r"^\W*Prior reviews?\W*:?[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)
PRIOR_GLOSS_RE = re.compile(r"\(`none`, or the prior FAIL report[^)]*\)")
UNIT_RANGE_RE = re.compile(
    rf"^\W*Reviewed unit\W*:?.*?(?<![0-9a-f])({gitops.FULL_SHA})\.\.\.?({gitops.FULL_SHA})(?![0-9a-f])",
    re.IGNORECASE | re.MULTILINE,
)
SHORT_SHA_RE = re.compile(r"(?<![0-9a-f])[0-9a-f]{7,40}(?![0-9a-f])", re.IGNORECASE)
STAFFING_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "reviewer-staffing-record.txt"
# The keys that identify a seat; every other key all seat lines of the template share is evidence checked here.
IDENTITY_KEYS = ("kind", "model", "seat", "workspace")
PLACEHOLDER_RE = re.compile(r"<[^>\r\n]+>")


class Clause(NamedTuple):
    name: str
    patterns: tuple[re.Pattern[str], ...]  # all must match
    dispositions: tuple[str, ...] | None  # None: every disposition
    message: str


def _clause(name: str, patterns: tuple[str, ...], dispositions: tuple[str, ...] | None, message: str,
            flags: int = re.IGNORECASE) -> Clause:
    return Clause(name, tuple(re.compile(pattern, flags) for pattern in patterns), dispositions, message)


# The clauses a charter must carry; templates/reviewer-charter.txt words each Reviewer clause. The check-depth and
# heavy-suite clauses bind Engineer charters too (lead.md, "Light and heavy checks").
REQUIRED_CLAUSES = (
    _clause("owned paths", (r"owned paths",), ("engineer",), "missing owned paths section"),
    Clause("exact head", (EXACT_HEAD_RE,), ("reviewer",), "missing exact-head 40-hex SHA"),
    _clause("live-wake guard", (r"never\s+run\s+`?mailbox\.py\s+--wake`?\s+against\s+a\s+real\s+seat",), ("reviewer",),
            "missing live-wake guard: Never run `mailbox.py --wake` against a real seat"),
    _clause("OCR delegate step", (r"ocr\s+delegate\s+preview", r"ocr\s+delegate\s+rule"), ("reviewer",),
            "missing OCR delegate step: ocr delegate preview and ocr delegate rule"),
    _clause("review order", (r"only\s+then\s+read\s+the\s+implementation\s+reports",), ("reviewer",),
            "missing review order: only then read the implementation reports"),
    _clause("time limit", (r"^\s*time\s+limit:[^\n]*BLOCKED\s+\(time\s+limit\)",), ("reviewer",),
            "missing time limit: BLOCKED (time limit)", re.IGNORECASE | re.MULTILINE),
    _clause("pattern-kill guard", (r"never\s+kill\s+a\s+process\s+by\s+pattern",), None,
            "missing pattern-kill guard: Never kill a process by pattern"),
    _clause("takeover guard", (r"never\s+stop,\s+remove,\s+or\s+take\s+over\s+a\s+container,\s+process,\s+or\s+port",
                              r"another\s+agent,\s+issue,\s+or\s+project\s+started;\s+report\s+the\s+collision\s+to\s+the\s+lead"), None,
            "missing takeover guard: Never stop, remove, or take over a container, process, or port "
            "another agent, issue, or project started; report the collision to the Lead"),
    _clause("check-depth sentence", (r"local\s+runs\s+are\s+light\s+and\s+scoped\s+to\s+the\s+change;",
                                    r"heavy\s+or\s+full\s+suites\s+run\s+on\s+the\s+configured\s+ci,"
                                    r"\s+or\s+once\s+locally\s+by\s+the\s+lead\s+before\s+the\s+push\s+gate\s+when\s+the\s+project\s+has\s+no\s+ci",
                                    r"this\s+overrides\s+any\s+\"full\s+suite\s+by\s+default\"\s+instruction\s+elsewhere,"
                                    r"\s+including\s+text\s+a\s+hook,\s+skill\s+or\s+context\s+file\s+injects\s+into\s+the\s+seat"),
            ("engineer", "reviewer"),
            "missing check-depth sentence: local runs are light and scoped to the change; heavy or full suites run on "
            "the configured CI, or once locally by the Lead before the push gate when the project has no CI; this overrides "
            "any \"full suite by default\" instruction elsewhere, including text a hook, skill or context file injects into the seat"),
    _clause("heavy-suite guard", (r"never\s+run\s+two\s+heavy\s+suites\s+of\s+one\s+project\s+at\s+once,"
                                  r"\s+across\s+its\s+checkout,\s+baseline\s+tree,\s+and\s+sandboxes",), ("engineer", "reviewer"),
            "missing heavy-suite guard: Never run two heavy suites of one project at once, "
            "across its checkout, baseline tree, and sandboxes"),
    _clause("rerun counts", (r"ran\s+and\s+skipped\s+counts\s+of\s+each\s+rerun\s+beside\s+the\s+reported\s+ones",), ("reviewer",),
            "missing rerun counts: the ran and skipped counts of each rerun beside the reported ones"),
    _clause("red-proof rerun", (r"applying\s+only\s+the\s+added\s+or\s+changed\s+test\s+files\s+to\s+the\s+base",
                               r"running\s+that\s+row's\s+command,\s+one\s+targeted\s+run\s+and\s+never\s+a\s+mutant\s+run"), ("reviewer",),
            "missing red-proof rerun: apply only the added or changed test files to the base, "
            "running that row's command, one targeted run and never a mutant run"),
    _clause("not-called-for list", (r"new\s+files;\s+abstractions\s+with\s+one\s+caller;\s+config\s+or\s+flags\s+that\s+no\s+caller\s+varies;"
                                   r"\s+handling\s+for\s+states\s+the\s+types\s+or\s+callers\s+make\s+impossible;"
                                   r"\s+old\s+paths\s+kept\s+beside\s+new\s+ones;\s+comments\s+that\s+restate\s+the\s+code",
                                   r"each\s+one\s+is\s+a\s+finding,\s+and\s+it\s+fails\s+the\s+head\s+only\s+when\s+it\s+crosses\s+the\s+acceptance\s+boundary"),
            ("reviewer",),
            "missing not-called-for list: the six items, each a finding that fails the head only across the acceptance boundary"),
    # The no-mutation contract's bounds on the one background check a Reviewer may await.
    _clause("background-check bound: one charter-named check at a time", (r"one\s+charter-named\s+check\s+at\s+a\s+time",), ("reviewer",),
            "missing background-check bound: one charter-named check at a time"),
    _clause("background-check bound: a runtime task id", (r"runtime\s+task\s+id",), ("reviewer",),
            "missing background-check bound: a runtime task id"),
    _clause("background-check bound: never detached (no nohup, setsid, disown, trailing &)", (r"never\s+detached\s+\(no\s+`nohup`,\s+`setsid`,\s+`disown`,\s+trailing\s+`&`",), ("reviewer",),
            "missing background-check bound: never detached (no nohup, setsid, disown, trailing &)"),
    _clause("background-check bound: awaited through the runtime's completion notice, not a sleep or poll loop", (r"awaited\s+through\s+the\s+runtime's\s+completion\s+notice,\s+not\s+a\s+sleep\s+or\s+poll\s+loop",), ("reviewer",),
            "missing background-check bound: awaited through the runtime's completion notice, not a sleep or poll loop"),
    _clause("background-check bound: stopped only by its own task id", (r"stopped\s+only\s+by\s+its\s+own\s+task\s+id",), ("reviewer",),
            "missing background-check bound: stopped only by its own task id"),
    _clause("background-check bound: reported only after it ends", (r"reported\s+only\s+after\s+it\s+ends",), ("reviewer",),
            "missing background-check bound: reported only after it ends"),
    _clause("background-check bound: task id, command, how it started, end state and exit code", (r"task\s+id,\s+command,\s+how\s+it\s+started,\s+end\s+state\s+and\s+exit\s+code",), ("reviewer",),
            "missing background-check bound: task id, command, how it started, end state and exit code"),
    _clause("send-failed fallback", (r"SEND-FAILED",), None,
            "missing report-by-prompt block: SEND-FAILED fallback", 0),
)


def _required_keys() -> tuple[str, ...]:
    seats = staffed_seats(_read(STAFFING_TEMPLATE, "staffing template")[0])
    if not seats:
        raise ValueError(f"no staffed seats in {STAFFING_TEMPLATE}")
    return tuple(
        key for key in seats[0].fields
        if key not in IDENTITY_KEYS and all(key in seat.fields for seat in seats)
    )


def _read(path: Path, label: str) -> tuple[str, bytes]:
    try:
        content = path.read_bytes()
        return content.decode("utf-8"), content
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"could not read {label} {path}: {exc}") from exc


def _send_block_problems(text: str, lead: str, seats: backend.Backend) -> list[str]:
    paths = list(dict.fromkeys(peer_reports.CHARTER_PATH_RE.findall(text)))
    if not paths:
        return ["missing report-by-prompt block: absolute <run-dir>/report-<peer>.md path"]
    try:
        blocks = [seats.send_block(lead, path) for path in paths]
    except ValueError as exc:
        return [f"report-by-prompt block cannot be rendered: {exc}"]
    if any(
        block.send_command in text and (block.failure_notice is None or block.failure_notice in text)
        for block in blocks
    ):
        return []
    return [f"missing report-by-prompt block, as {seats.name} renders it:\n{blocks[0].text}"]


def _disposition(text: str) -> str | None:
    match = DISPOSITION_RE.search(text)
    return match.group(1).lower() if match else None


def _charter_problems(text: str, lead: str, seats: backend.Backend) -> list[str]:
    problems: list[str] = []
    disposition = _disposition(text)
    if disposition is None:
        problems.append("missing Disposition: Engineer / Reviewer / Architect line")

    problems.extend(
        clause.message for clause in REQUIRED_CLAUSES
        if (clause.dispositions is None or disposition in clause.dispositions)
        and not all(pattern.search(text) for pattern in clause.patterns)
    )
    problems.extend(_send_block_problems(text, lead, seats))
    return problems


def _sandbox_exec_available() -> bool:
    return shutil.which("sandbox-exec") is not None


def _charter_allows_docker(charter: str) -> bool:
    for clause in re.split(r"[;.!?:\n]", charter):
        if not re.search(r"\bdocker\b", clause, re.IGNORECASE):
            continue
        prohibited = re.search(
            r"\b(?:no|never|not|without|prohibit\w*|forbid\w*)\b[^,]*\bdocker\b"
            r"|\bdocker\b[^,]*\b(?:not allowed|prohibit\w*|forbid\w*)\b",
            clause,
            re.IGNORECASE,
        )
        if prohibited is not None:
            continue
        if re.search(
            r"\bdocker\s+(?:run|compose|exec|build|ps|pull|push|image|container|volume|"
            r"network|logs|inspect|start|stop|rm|create|version)\b"
            r"|\ballows?\s+(?:containers|docker)\b"
            r"|\bdocker\s+(?:is\s+)?allowed\b",
            clause,
            re.IGNORECASE,
        ):
            return True
    return False


def _dispatched_seat_problems(staffed: list[StaffedSeat], disposition: str | None, charter: str) -> list[str]:
    """The seat line the charter dispatches: its disposition's role, named by the charter's report path."""
    peers = list(dict.fromkeys(peer_reports.send_file(path)[0] for path in peer_reports.CHARTER_PATH_RE.findall(charter)))
    if disposition is None or not peers:
        return []  # the charter problems already name the missing line or report path
    role = disposition.upper()
    seat = next((seat for seat in staffed if seat.role == role and seat.name in peers), None)
    if seat is None:
        return [f"staffing record has no {role} seat named {' or '.join(peers)}, the charter's report peer"]
    head = EXACT_HEAD_RE.search(charter)
    if role != "REVIEWER" or head is None:
        return []
    head_sha = head.group(1).lower()
    problems = []
    if seat.name != f"review-{head_sha[:12]}":
        problems.append(f"REVIEWER seat {seat.name} must be named review-{head_sha[:12]} for the charter's exact head")
    if seat.fields.get("head", "").lower() != head_sha:
        problems.append(f"REVIEWER seat {seat.name} must record head={head_sha}, the charter's exact head")
    return problems


def _staffing_problems(
    text: str, disposition: str | None, staffing_path: Path, charter: str
) -> list[str]:
    staffed = staffed_seats(text)
    if not staffed:
        return ["staffing record has no ENGINEER, REVIEWER, or ARCHITECT seat lines"]

    problems = _dispatched_seat_problems(staffed, disposition, charter)
    required_keys = _required_keys()
    for seat_line in staffed:
        seat, line, fields = seat_line.role, seat_line.line, seat_line.fields
        for key in required_keys:
            if key not in fields:
                problems.append(f"{seat} seat missing {key}=")
        dialog = fields.get("dialog")
        evidence = [fields.get(key) for key in ("dialog-tools", "dialog-deny", "dialog-source")]
        if dialog and dialog.lower() not in {"denied", "absent"}:
            problems.append(f"{seat} seat cannot have dialog={dialog}")
        elif dialog and all(evidence):
            tool_names, deny, source = evidence
            if source.lower() == "none":
                problems.append(f"{seat} seat dialog-source must identify inventory evidence")
            if dialog.lower() == "absent":
                if tool_names.lower() != "none" or deny.lower() != "none":
                    problems.append(f"{seat} dialog=absent requires dialog-tools=none and dialog-deny=none")
            elif tool_names.lower() == "none" or deny.lower() == "none":
                problems.append(f"{seat} dialog=denied requires tool names and a deny pattern")
            else:
                names = tool_names.split(",")
                patterns = deny.split(",")
                for name in names:
                    if not name or not any(
                        re.fullmatch(re.escape(pattern).replace(r"\*", ".*"), name)
                        for pattern in patterns
                    ):
                        problems.append(f"{seat} dialog-deny does not cover {name or 'empty tool name'}")
        if (
            disposition == seat.lower()
            and seat in {"REVIEWER", "ARCHITECT"}
            and re.search(r"(?:^|\s)fence=sandbox-exec(?:\s|\()", line, re.IGNORECASE)
            and _charter_allows_docker(charter)
            and re.search(r"\bresidual\s+docker-daemon\s+writes\b", line, re.IGNORECASE) is None
        ):
            problems.append(f"{seat} fenced seat missing residual docker-daemon writes")
        if disposition == seat.lower() and PLACEHOLDER_RE.search(line):
            problems.append(f"{seat} seat still contains a placeholder token")

        if seat in {"REVIEWER", "ARCHITECT"}:
            fence_match = re.search(
                r"(?:^|\s)fence=(sandbox-exec|none)",
                line,
                re.IGNORECASE,
            )
            if fence_match is None:
                problems.append(f"{seat} seat missing fence=")
                continue
            fence = fence_match.group(1)
            evidence = None
            fence_open = fence_match.end()
            if fence_open < len(line) and line[fence_open] == "(":
                depth = 0
                first_close = None
                for index in range(fence_open, len(line)):
                    if line[index] == "(":
                        depth += 1
                    elif line[index] == ")":
                        depth -= 1
                        if first_close is None:
                            first_close = index
                        if depth == 0:
                            evidence = line[fence_open + 1:index]
                            break
                else:
                    if first_close is not None:
                        evidence = line[fence_open + 1:first_close]
            if fence.lower() == "none":
                if evidence is None or not evidence.strip():
                    problems.append(f"{seat} fence=none requires a reason in parentheses")
                    continue
                needs_fence = (
                    fields.get("kind", "").lower() == "pi"
                    or fields.get("posture", "").lower() in {"bypassed", "none"}
                )
                if needs_fence and _sandbox_exec_available():
                    problems.append(
                        f"{seat} fence=none is not allowed for a seat requiring a fence "
                        "when sandbox-exec is available"
                    )
                continue

            profile_text, separator, probe_text = (evidence or "").partition(";")
            probe_match = re.search(r"\bprobe\s+(.+?)\s*->\s*(.+)", probe_text, re.IGNORECASE)
            profile_name = profile_text.strip()
            profile_path = Path(profile_name)
            if not profile_path.is_absolute():
                profile_path = staffing_path.parent / profile_path
            if (
                not separator
                or not profile_name.endswith(".sb")
                or probe_match is None
                or "Operation not permitted" not in probe_match.group(2)
                or not profile_path.is_file()
            ):
                problems.append(
                    f"{seat} fence=sandbox-exec must record an existing .sb file and a probe "
                    "result containing 'Operation not permitted'"
                )
    return problems


def _missing_objects(repo: Path, shas: list[str]) -> set[str]:
    try:
        out = gitops.git(repo, "cat-file", "--batch-check", stdin="".join(f"{sha}\n" for sha in shas))
    except gitops.GitError as exc:
        raise ValueError(f"could not read repo {repo}: {exc}") from None
    return {line.split()[0] for line in out.splitlines() if line.endswith(" missing")}


def _sha_problems(repo: Path, texts: dict[str, str]) -> list[str]:
    found: dict[str, str] = {}
    critical: set[str] = set()
    for label, text in texts.items():
        for sha in HEAD_RE.findall(text):
            found.setdefault(sha.lower(), label)
        critical.update(sha.lower() for pair in RANGE_RE.findall(text) for sha in pair)
        critical.update(sha.lower() for sha in STAFFED_HEAD_RE.findall(text))
    missing = _missing_objects(repo, list(found))
    missing.discard(gitops.NULL_OID)
    anchors = {sha[:SPLICE_PREFIX] for sha in critical - missing if sha != gitops.NULL_OID}
    return [
        f"unresolved SHA {sha} in {label}: not an object in {repo}"
        for sha, label in found.items()
        if sha in missing and (sha in critical or sha[:SPLICE_PREFIX] in anchors)
    ]


def _repair_range_problems(repo: Path, charter: str) -> list[str]:
    prior = PRIOR_RE.search(charter)
    line = PRIOR_GLOSS_RE.sub("", prior.group(1)) if prior else ""
    if not re.search(r"\bFAIL", line):
        return []
    unit = UNIT_RANGE_RE.search(charter)
    if unit is None:
        return ["repair re-review has no Reviewed unit range"]
    base, head = (sha.lower() for sha in unit.groups())
    names = "".join(f"{sha}^{{commit}}\n" for sha in SHORT_SHA_RE.findall(line))
    named = {out.split()[0] for out in gitops.git(repo, "cat-file", "--batch-check", stdin=names).splitlines()
             if out.split()[1:2] == ["commit"]}
    if not named:
        return ["repair re-review Prior review names a FAIL but no commit in --repo"]
    try:
        listed = gitops.range_commits(repo, base, head)
    except gitops.GitError:
        return [f"repair re-review range {base}..{head} does not resolve in {repo}"]
    below_head = set(listed[1:])  # rev-list lists the head first; naming it proves nothing
    if not named.isdisjoint(below_head):
        return []
    for commit in named:
        try:
            merge_base = gitops.git(repo, "merge-base", commit, head)
        except gitops.GitError:
            continue
        if merge_base in {commit, head}:
            continue
        if base == gitops.NULL_OID or gitops.is_ancestor(repo, base, merge_base):
            return []
    return [
        f"repair re-review range {base}..{head} must keep the slice base: "
        "no commit named on the Prior review line lies inside it below its head, or was rewritten with the range starting at or below where the head diverged from it"
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lint the charter and optional staffing record supplied for dispatch."
    )
    parser.add_argument("--charter", required=True, type=Path, help="path to the charter")
    parser.add_argument("--lead", required=True, help="Lead seat name or handle used by the report block")
    parser.add_argument("--staffing", type=Path, help="optional staffing record")
    parser.add_argument(
        "--repo", required=True, type=Path, help="checkout whose objects the SHAs must name"
    )
    backend.add_backend_option(parser)
    args = parser.parse_args(argv)

    try:
        seats = backend.open_backend(os.environ, args.backend)
        charter, charter_bytes = _read(args.charter, "charter")
        problems = _charter_problems(charter, args.lead, seats)
        disposition = _disposition(charter)
        if disposition is not None and args.staffing is None:
            problems.append(
                "staffing record is required for an Engineer/Reviewer/Architect disposition"
            )
        texts = {"charter": charter}
        digests = {"charter": hashlib.sha256(charter_bytes).hexdigest()}
        if args.staffing is not None:
            staffing, staffing_bytes = _read(args.staffing, "staffing record")
            texts["staffing record"] = staffing
            digests["staffing record"] = hashlib.sha256(staffing_bytes).hexdigest()
            problems.extend(_staffing_problems(staffing, disposition, args.staffing, charter))
        problems.extend(_sha_problems(args.repo, texts))
        problems.extend(_repair_range_problems(args.repo, charter))
    except (ValueError, gitops.GitError, backend.BackendError) as exc:
        print(f"charter_lint: {exc}", file=sys.stderr)
        return 1

    if problems:
        for problem in problems:
            print(f"charter_lint: {problem}", file=sys.stderr)
        return 1

    digest_text = "; ".join(f"{label} sha256={digest}" for label, digest in digests.items())
    print(f"OK: {digest_text}; dispatch requirements linted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
