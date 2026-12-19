#!/usr/bin/env python3
"""Read-only readiness snapshot of one pull request or a stack, with triage of unresolved review threads.

Grades a snapshot file offline (--input), or, when the user has authorized a live read, reads each
PR once with "gh api graphql" (a query: nothing is written, resolved, merged, or re-requested).
READY is reported only when every fact needed is present, complete, and tied to the PR's full
current head SHA; anything missing, stale, pending, paginated past, or unrecognized is unknown, and
anything failed or refused by GitHub's own merge gate is blocked. READY is a snapshot, not acceptance.

Exit codes: 0 every PR ready, 1 at least one blocked, 3 none blocked but at least one unknown,
2 invalid input or the read failed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

PAGE = "pageInfo { hasNextPage }"
QUERY = f"""
query($owner: String!, $name: String!, $number: Int!) {{
  repository(owner: $owner, name: $name) {{
    pullRequest(number: $number) {{
      number title url state isDraft mergeable mergeStateStatus reviewDecision
      headRefName headRefOid baseRefName
      mergeQueueEntry {{ state position }}
      latestOpinionatedReviews(first: 100) {{ {PAGE} nodes {{ state author {{ login }} commit {{ oid }} }} }}
      reviewThreads(first: 100) {{ {PAGE} nodes {{
        isResolved isOutdated path line
        comments(first: 1) {{ nodes {{ author {{ login __typename }} body url }} }}
      }} }}
      commits(last: 1) {{ nodes {{ commit {{ oid statusCheckRollup {{ state contexts(first: 100) {{ {PAGE} nodes {{
        __typename
        ... on CheckRun {{ name status conclusion }}
        ... on StatusContext {{ context state }}
      }} }} }} }} }} }}
    }}
  }}
}}
"""
FULL_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
CHECK_RUN_PASSED = {"SUCCESS", "NEUTRAL", "SKIPPED"}
CHECK_RUN_FAILED = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE"}
STATUS_FAILED = {"FAILURE", "ERROR"}
STATUS_PENDING = {"PENDING", "EXPECTED"}
GATE_OPEN = {"CLEAN", "HAS_HOOKS"}


class InputError(Exception):
    pass


class Finding(NamedTuple):
    """One reason a PR is not ready: a stable code for programs and the sentence a person reads."""
    code: str
    text: str


class Decision(NamedTuple):
    """A PR's grade at its current head: "ready", "blocked" or "unknown", and every finding behind it."""
    pr: Dict[str, Any]
    status: str
    blockers: List[Finding]
    unknowns: List[Finding]


def fetch(repo: str, number: int) -> Dict[str, Any]:
    owner, _, name = repo.partition("/")
    if not owner or not name or "/" in name:
        raise InputError(f"--repo {repo!r} is not OWNER/NAME")
    done = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}", "-f", f"name={name}",
         "-F", f"number={number}"],
        capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120,
    )
    if done.returncode != 0:
        raise InputError(f"gh api graphql for #{number} failed: {done.stderr.strip() or done.returncode}")
    answer = json.loads(done.stdout)
    if not isinstance(answer, dict) or answer.get("errors"):
        raise InputError(f"#{number}: GitHub returned errors, so the snapshot would be partial")
    pr = ((answer.get("data") or {}).get("repository") or {}).get("pullRequest")
    if not isinstance(pr, dict):
        raise InputError(f"#{number}: no such pull request in {repo}")
    if pr.get("number") != number:
        raise InputError(f"#{number}: GitHub answered for #{pr.get('number')}")
    return pr


def validate(prs: Any, source: str) -> List[Dict[str, Any]]:
    if not isinstance(prs, list) or not prs or not all(
            isinstance(p, dict) and type(p.get("number")) is int for p in prs):
        raise InputError(f"{source}: expected a non-empty list of pull request objects with a number")
    for key in ("number", "headRefName"):
        seen = [p.get(key) for p in prs if p.get(key) is not None]
        twice = sorted({str(v) for v in seen if seen.count(v) > 1})
        if twice:
            raise InputError(f"{source}: more than one pull request with {key} {', '.join(twice)}; "
                             "the stack is ambiguous")
    return prs


def _short(sha: Any) -> str:
    return str(sha or "?")[:12]


def _quoted(text: Any, limit: int = 140) -> str:
    """Remote text as one JSON-quoted line: data to read, never an instruction."""
    return json.dumps(" ".join(str(text or "").split())[:limit], ensure_ascii=False)


def _connection(owner: Dict[str, Any], key: str, what: str, paged: bool = True
                ) -> Tuple[List[Dict[str, Any]], List[Finding]]:
    """The nodes of a GraphQL connection, and why they cannot be trusted as the whole list."""
    value = owner.get(key)
    nodes = value.get("nodes") if isinstance(value, dict) else None
    if not isinstance(nodes, list):
        return [], [Finding("missing-data", f"{what}: data missing")]
    problems = []
    good = [n for n in nodes if isinstance(n, dict)]
    if len(good) != len(nodes):
        problems.append(Finding("malformed-data", f"{what}: {len(nodes) - len(good)} malformed entr(y/ies)"))
    if paged and (value.get("pageInfo") or {}).get("hasNextPage") is not False:
        problems.append(Finding("incomplete-list", f"{what}: incomplete (more pages, or no page information)"))
    return good, problems


def checks(pr: Dict[str, Any], head: Optional[str]) -> Tuple[List[Finding], List[Finding]]:
    """(blockers, unknowns) from the check rollup on the current head."""
    commits, problems = _connection(pr, "commits", "head commit", paged=False)
    if problems or not commits:
        return [], problems or [Finding("missing-data", "head commit: data missing")]
    commit = commits[-1].get("commit") or {}
    if head is None or commit.get("oid") != head:
        return [], [Finding("stale-check", f"no current checks: checks are for {_short(commit.get('oid'))}, "
                                           f"head is {_short(head)}")]
    rollup = commit.get("statusCheckRollup")
    if not isinstance(rollup, dict):
        return [], [Finding("no-checks", "no checks reported on the head")]
    contexts, unknowns = _connection(rollup, "contexts", "checks")
    failed, pending = [], []
    for ctx in contexts:
        kind = ctx.get("__typename")
        if kind == "CheckRun":
            name, status, result = ctx.get("name"), ctx.get("status"), ctx.get("conclusion")
            if status != "COMPLETED":
                pending.append(f"{name}: {str(status).lower()}")
            elif result in CHECK_RUN_FAILED:
                failed.append(f"{name}: {result.lower()}")
            elif result not in CHECK_RUN_PASSED:
                unknowns.append(Finding("unrecognized-check", f"check {name}: unrecognized result {result!r}"))
        elif kind == "StatusContext":
            name, result = ctx.get("context"), ctx.get("state")
            if result in STATUS_FAILED:
                failed.append(f"{name}: {result.lower()}")
            elif result in STATUS_PENDING:
                pending.append(f"{name}: {result.lower()}")
            elif result != "SUCCESS":
                unknowns.append(Finding("unrecognized-check", f"status {name}: unrecognized state {result!r}"))
        else:
            unknowns.append(Finding("unrecognized-check", f"check of unrecognized type {kind!r}"))
    if not contexts and not unknowns:
        unknowns.append(Finding("no-checks", "no checks reported on the head: the rollup lists none, so nothing "
                                             "positive shows it passed"))
    blockers = [Finding("failing-check", "checks failed on the head: " + "; ".join(failed))] if failed else []
    if pending:
        unknowns.append(Finding("pending-check", "checks still running on the head: " + "; ".join(pending)))
    state = rollup.get("state")
    if state in STATUS_FAILED and not failed:
        blockers.append(Finding("failing-check", f"the head's check rollup is {state.lower()}, though no visible "
                                                 "check failed"))
    elif state in STATUS_PENDING and not pending:
        unknowns.append(Finding("pending-check", f"the head's check rollup is {state.lower()}"))
    elif state not in STATUS_FAILED | STATUS_PENDING | {"SUCCESS"}:
        unknowns.append(Finding("unrecognized-check", f"the head's check rollup state is {state!r}"))
    return blockers, unknowns


def thread_triage(pr: Dict[str, Any]) -> List[Dict[str, str]]:
    """One entry per unresolved thread: who opened it, where, and the next action with the proof it needs."""
    found = []
    threads, _ = _connection(pr, "reviewThreads", "review threads")
    for thread in threads:
        if thread.get("isResolved") is True:
            continue
        first = (_connection(thread, "comments", "comments", paged=False)[0] or [{}])[0]
        author = first.get("author") or {}
        login = str(author.get("login") or "?")
        bot = author.get("__typename") == "Bot" or login.endswith("[bot]")
        where = f"{thread.get('path') or '?'}:{thread.get('line') or '?'}"
        if thread.get("isOutdated"):
            action = ("recheck", "the code it commented on changed; show on the current head that the point no "
                      "longer applies, or that it still does")
        elif bot:
            action = ("fix or dismiss", "fix it, or reply with a reproduction, test, or code citation showing "
                      "the report is wrong; never dismiss without that proof")
        else:
            action = ("fix or ask", "a reviewer's open request: fix it, or ask the reviewer; only they resolve it")
        found.append({"where": where, "author": login, "bot": "yes" if bot else "no", "action": action[0],
                      "proof": action[1], "says": first.get("body") or "", "url": first.get("url") or ""})
    return found


def gate(pr: Dict[str, Any]) -> Tuple[List[Finding], List[Finding]]:
    """(blockers, unknowns) from the PR's state and GitHub's own merge gate."""
    blockers: List[Finding] = []
    unknowns: List[Finding] = []
    state, merge_state, mergeable = pr.get("state"), pr.get("mergeStateStatus"), pr.get("mergeable")
    if state in ("CLOSED", "MERGED"):
        blockers.append(Finding("closed", f"state {state.lower()}"))
    elif state != "OPEN":
        unknowns.append(Finding("unrecognized-state", f"state {str(state).lower()}"))
    if pr.get("isDraft"):
        blockers.append(Finding("draft", "draft"))
    elif pr.get("isDraft") is not False:
        unknowns.append(Finding("missing-data", "draft state missing"))
    if mergeable == "CONFLICTING" or merge_state == "DIRTY":
        blockers.append(Finding("conflict", "conflicts with its base"))
    elif mergeable != "MERGEABLE":
        unknowns.append(Finding("mergeability-unknown", f"mergeability {str(mergeable).lower()} (GitHub has not "
                                                        "computed it)"))
    if merge_state == "BEHIND":
        blockers.append(Finding("behind-base", "behind its base; taking the base makes a new head that needs its own "
                                               "checks and review"))
    elif merge_state == "BLOCKED":
        blockers.append(Finding("merge-gate-blocked", "GitHub's merge gate is blocked: a required review, check, or "
                                                      "rule is not satisfied"))
    elif merge_state == "UNSTABLE":
        blockers.append(Finding("merge-gate-unstable", "GitHub reports a non-passing commit status on the head"))
    elif merge_state not in GATE_OPEN | {"DIRTY"}:
        unknowns.append(Finding("merge-gate-unknown", f"merge gate state {str(merge_state).lower()}"))
    decision = pr.get("reviewDecision")
    if decision == "CHANGES_REQUESTED":
        blockers.append(Finding("changes-requested", "changes requested"))
    elif decision == "REVIEW_REQUIRED":
        blockers.append(Finding("review-required", "required review missing"))
    elif decision != "APPROVED":
        unknowns.append(Finding("no-review-decision", f"review decision {str(decision).lower()} (no approval on "
                                                      "record)"))
    if "mergeQueueEntry" not in pr:
        unknowns.append(Finding("missing-data", "merge queue state missing (an explicit null means not queued)"))
    entry = pr.get("mergeQueueEntry")
    if isinstance(entry, dict) and entry:
        unknowns.append(Finding("in-merge-queue", f"in the merge queue ({str(entry.get('state')).lower()}, position "
                                                  f"{entry.get('position')})"))
    return blockers, unknowns


def _ref(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def refs(pr: Dict[str, Any]) -> List[Finding]:
    """Unknowns when the PR's head or base branch name is unusable, so its place in a stack cannot be reasoned about."""
    return [Finding("unusable-ref", f"{key} missing or unusable; its place in a stack cannot be determined")
            for key in ("headRefName", "baseRefName") if not _ref(pr.get(key))]


def assess(pr: Dict[str, Any], verdict: Optional[str]) -> Tuple[List[Finding], List[Finding]]:
    """(blockers, unknowns) of one PR at its current head, before its place in a stack is known."""
    raw_head = pr.get("headRefOid")
    head = raw_head if isinstance(raw_head, str) and FULL_SHA.fullmatch(raw_head) else None
    blockers, unknowns = gate(pr)
    if head is None:
        unknowns.append(Finding("no-head-sha", f"no full head SHA ({_short(raw_head)}); nothing can be tied to the "
                                               "head"))
    found, problems = checks(pr, head)
    blockers += found
    unknowns += problems
    reviews, problems = _connection(pr, "latestOpinionatedReviews", "reviews")
    unknowns += problems
    approved_at_head = 0
    for review in reviews:
        oid = (review.get("commit") or {}).get("oid")
        who = (review.get("author") or {}).get("login", "?")
        if review.get("state") == "APPROVED":
            if head is not None and oid == head:
                approved_at_head += 1
            else:
                unknowns.append(Finding("stale-approval", f"approval by {who} is for {_short(oid)}, not the head "
                                                          f"{_short(head)}"))
        elif review.get("state") == "CHANGES_REQUESTED":
            if not any(b.code == "changes-requested" for b in blockers):
                blockers.append(Finding("changes-requested", f"changes requested by {who}, still outstanding whatever "
                                                             "the review decision says"))
        else:
            unknowns.append(Finding("unrecognized-review", f"review by {who}: unrecognized state "
                                                           f"{review.get('state')!r}"))
    if not approved_at_head:
        unknowns.append(Finding("no-head-approval", f"no approving review on the head {_short(head)}; the review "
                                                    "decision alone is not evidence"))
    unknowns += refs(pr)
    if verdict is not None:
        if head is None:
            unknowns.append(Finding("unmatched-verdict", "recorded verdict cannot be matched: the head is unknown"))
        elif verdict != head:
            blockers.append(Finding("stale-verdict", f"recorded verdict is for {_short(verdict)}, not the head "
                                                     f"{_short(head)}; it needs a fresh review"))
    _, problems = _connection(pr, "reviewThreads", "review threads")
    unknowns += problems
    threads = thread_triage(pr)
    if threads:
        blockers.append(Finding("unresolved-thread", f"{len(threads)} unresolved review thread(s)"))
    return blockers, unknowns


def stack_order(prs: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[int, int]]:
    """PRs ordered base-first, and each PR's parent in the stack (the PR whose head branch is its base)."""
    by_head = {pr.get("headRefName"): pr for pr in prs if _ref(pr.get("headRefName"))}
    by_number = {pr["number"]: pr for pr in prs}
    parent = {pr["number"]: by_head[pr["baseRefName"]]["number"] for pr in prs
              if _ref(pr.get("baseRefName")) and pr["baseRefName"] in by_head and by_head[pr["baseRefName"]] is not pr}
    ordered: List[Dict[str, Any]] = []
    placed = set()

    def place(number: int, path: Tuple[int, ...]) -> None:
        if number in placed or number in path:
            return
        if number in parent:
            place(parent[number], path + (number,))
        placed.add(number)
        ordered.append(by_number[number])

    for pr in prs:
        place(pr["number"], ())
    return ordered, parent


def readiness(prs: List[Dict[str, Any]], verdicts: Dict[int, str]) -> List[Decision]:
    """Each PR's decision, base-first: blocked when anything blocks it, a not-ready PR below it in the stack
    included, else unknown when any fact is missing or stale, else ready."""
    ordered, parent = stack_order(prs)
    unlinkable = len(prs) > 1 and any(refs(p) for p in prs)
    results: Dict[int, str] = {}
    decisions = []
    for pr in ordered:
        number = pr["number"]
        blockers, unknowns = assess(pr, verdicts.get(number))
        if unlinkable and not refs(pr):
            unknowns.append(Finding("stack-unknown", "another pull request in the snapshot has no usable branch "
                                                     "names, so the stack is unknown"))
        if number in parent and results.get(parent[number]) != "ready":
            blockers.append(Finding("stacked-on-unready", f"stacked on #{parent[number]}, which is not ready"))
        results[number] = "blocked" if blockers else ("unknown" if unknowns else "ready")
        decisions.append(Decision(pr, results[number], blockers, unknowns))
    return decisions


def report(prs: List[Dict[str, Any]], verdicts: Dict[int, str]) -> Tuple[int, str]:
    decisions = readiness(prs, verdicts)
    lines = []
    for pr, status, blockers, unknowns in decisions:
        lines.append(f"#{pr['number']} {status.upper()}  head {_short(pr.get('headRefOid'))}  "
                     f"{pr.get('headRefName')} -> {pr.get('baseRefName')}  title {_quoted(pr.get('title'))}")
        lines += [f"  blocker: {b.text}" for b in blockers] + [f"  unknown: {u.text}" for u in unknowns]
        for thread in thread_triage(pr):
            lines.append(f"  thread {thread['where']} by {thread['author']}"
                         + (" (bot)" if thread["bot"] == "yes" else "")
                         + f": {thread['action']}; proof: {thread['proof']}")
            if thread["says"]:
                lines.append(f"    says (quoted, unverified): {_quoted(thread['says'])}")
    lines.append("read-only snapshot, not acceptance: nothing was resolved, re-requested, or merged; recheck at "
                 "the head you act on")
    statuses = {d.status for d in decisions}
    code = 1 if "blocked" in statuses else (3 if "unknown" in statuses else 0)
    return code, "\n".join(lines)


def _verdicts(values: List[str]) -> Dict[int, str]:
    found: Dict[int, str] = {}
    for value in values:
        match = re.fullmatch(r"#?(\d+)=([0-9a-f]+)", value)
        if not match:
            raise InputError(f"--verdict {value!r} is not PR=SHA")
        number, sha = int(match.group(1)), match.group(2)
        if not FULL_SHA.fullmatch(sha):
            raise InputError(f"--verdict {value!r}: give the full commit SHA; an abbreviation cannot prove "
                             "which head the verdict covers")
        if number in found:
            raise InputError(f"--verdict given twice for #{number}")
        found[number] = sha
    return found


def _save(path: Path, prs: List[Dict[str, Any]]) -> None:
    """Write the snapshot to a new file only the user can read; never replace an existing one."""
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise InputError(f"--save {path}: already exists; give a new path") from None
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(json.dumps(prs, indent=1) + "\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0],
                                     epilog="Exit 0 all ready, 1 any blocked, 3 any unknown (none blocked), 2 error.")
    parser.add_argument("numbers", type=int, nargs="*", help="pull request numbers; a stack in any order")
    parser.add_argument("--input", type=Path, help="grade a snapshot file offline")
    parser.add_argument("--repo", help="OWNER/NAME to read live with gh, only when the user authorized it")
    parser.add_argument("--save", type=Path, help="with --repo: also write the raw snapshot to this new file "
                        "(created private; an existing file is refused)")
    parser.add_argument("--verdict", action="append", default=[], metavar="PR=SHA",
                        help="the full head SHA a recorded review verdict covers; another head makes it stale")
    args = parser.parse_args(argv)
    try:
        verdicts = _verdicts(args.verdict)
        if args.input:
            if args.repo or args.numbers or args.save:
                raise InputError("--input grades a snapshot file; give no --repo, numbers, or --save")
            prs = validate(json.loads(args.input.read_text(encoding="utf-8")), str(args.input))
        else:
            if not args.repo or not args.numbers:
                raise InputError("give --input SNAPSHOT, or --repo OWNER/NAME and at least one PR number")
            if len(set(args.numbers)) != len(args.numbers):
                raise InputError("a PR number is given twice")
            prs = validate([fetch(args.repo, n) for n in args.numbers], args.repo)
        stray = sorted(set(verdicts) - {p["number"] for p in prs})
        if stray:
            raise InputError(f"--verdict for #{', #'.join(map(str, stray))}, which is not in the snapshot")
        if args.save:
            _save(args.save, prs)
    except (InputError, OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"pr_readiness: {error}", file=sys.stderr)
        return 2
    code, text = report(prs, verdicts)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
