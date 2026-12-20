#!/usr/bin/env python3
"""Check a pause note's state block for completeness and, given fresh captures, against the present.

The note is markdown with one fenced block whose info string is pause-state, holding a JSON object:

  "branch": str, "head": full 40-hex SHA,
  "paths": {path: "staged" | "unstaged" | "staged+unstaged" | "untracked"}   every changed path,
  "jobs": [{"what": str, "pid": int or null, "state": "running" | "finished", "check": str, "stops": str}],
  "waiting": [str]   decisions still waiting on the user (may be empty),
  "next": str        the exact next step,
  "verify": [{"command": str, "result": str}]   at least one

A running job needs how to check it and who stops it. Captures are files the agent saved from read-only
commands; this script runs nothing and writes nothing:

  --status FILE   output of git status --short --branch
  --head SHA      output of git rev-parse HEAD
  --ps FILE       output of ps -o pid,etime,command (first column the PID)

Against captures, each changed path must appear with its state and no other, the branch and HEAD must
match, and a job with a PID is running exactly when that PID is listed. A mismatch makes the note stale:
rebuild the state from the repository. Whether the prose is right, or the next step is the right one,
stays the user's call.

Exit codes: 0 complete (and current, when captures are given), 1 incomplete or stale, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

FENCE = re.compile(r"^(\x60{3,})[ \t]*pause-state[ \t]*\n(.*?)^\1[ \t]*$", re.M | re.S)
STATES = ("staged", "unstaged", "staged+unstaged", "untracked")
SHA = re.compile(r"[0-9a-f]{40}")


class InputError(Exception):
    pass


def state_block(note: str) -> dict:
    blocks = FENCE.findall(note)
    if len(blocks) != 1:
        raise InputError(f"the note needs exactly one pause-state block, found {len(blocks)}")
    try:
        state = json.loads(blocks[0][1])
    except ValueError as error:
        raise InputError(f"the pause-state block is not JSON: {error}") from None
    if not isinstance(state, dict):
        raise InputError("the pause-state block must be a JSON object")
    return state


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def gaps(state: dict) -> List[str]:
    found = []
    if not _text(state.get("branch")):
        found.append("no branch")
    if not (isinstance(state.get("head"), str) and SHA.fullmatch(state["head"])):
        found.append("head is not a full 40-hex SHA")
    paths = state.get("paths")
    if not isinstance(paths, dict):
        found.append("paths is not an object of changed paths (use {} for a clean tree)")
    else:
        found += [f"path {p}: state {s!r} is not one of {', '.join(STATES)}" for p, s in paths.items() if s not in STATES]
    jobs = state.get("jobs")
    if not isinstance(jobs, list):
        found.append("jobs is not a list (use [] when nothing runs)")
    else:
        for number, job in enumerate(jobs, 1):
            name = job.get("what") if isinstance(job, dict) and _text(job.get("what")) else f"job {number}"
            if not isinstance(job, dict) or not _text(job.get("what")):
                found.append(f"{name}: no what")
                continue
            pid = job.get("pid")
            if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0):
                found.append(f"{name}: pid must be a positive integer or null")
            if job.get("state") not in ("running", "finished"):
                found.append(f"{name}: state is not running or finished")
            elif job["state"] == "running":
                found += [f"{name}: running with no {key}" for key in ("check", "stops") if not _text(job.get(key))]
    waiting = state.get("waiting")
    if not isinstance(waiting, list) or not all(_text(item) for item in waiting):
        found.append("waiting is not a list of decisions (use [] when none)")
    if not _text(state.get("next")):
        found.append("no next step")
    verify = state.get("verify")
    if not isinstance(verify, list) or not verify or not all(
            isinstance(v, dict) and _text(v.get("command")) and _text(v.get("result")) for v in verify):
        found.append("verify needs at least one command with its last result")
    return found


def porcelain(text: str) -> tuple:
    lines = text.splitlines()
    if not lines or not lines[0].startswith("## "):
        raise InputError("--status must be git status --short --branch output, starting with a ## line")
    branch = re.split(r"\.\.\.| ", lines[0][3:], maxsplit=1)[0]
    paths: Dict[str, str] = {}
    for line in lines[1:]:
        if len(line) < 4 or line[2] != " ":
            raise InputError(f"--status line {line!r} is not short format")
        xy, path = line[:2], line[3:].split(" -> ")[-1]
        if xy == "??":
            paths[path] = "untracked"
        elif xy[0] != " " and xy[1] != " ":
            paths[path] = "staged+unstaged"
        else:
            paths[path] = "staged" if xy[1] == " " else "unstaged"
    return branch, paths


def drift(state: dict, status: Optional[str], head: Optional[str], ps: Optional[str]) -> List[str]:
    found = []
    if status is not None:
        branch, paths = porcelain(status)
        if branch != state["branch"]:
            found.append(f"branch is now {branch}, the note says {state['branch']}")
        for path in sorted(set(paths) | set(state["paths"])):
            now, noted = paths.get(path, "unchanged"), state["paths"].get(path, "not in the note")
            if now != noted:
                found.append(f"{path}: {now} now, the note says {noted}")
    if head is not None and head.strip() != state["head"]:
        found.append(f"HEAD is now {head.strip()}, the note says {state['head']}")
    if ps is not None:
        live = {int(m) for m in re.findall(r"^\s*(\d+)\s", ps, re.M)}
        for job in state["jobs"]:
            if job.get("pid") is not None and (job["pid"] in live) != (job["state"] == "running"):
                now = "running" if job["pid"] in live else "not running"
                found.append(f"{job['what']} (pid {job['pid']}): {now}, the note says {job['state']}")
    return found


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\nExit codes")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="Exit 0 complete and current, 1 incomplete or stale, 2 invalid input.")
    parser.add_argument("note", type=Path, help="the pause note")
    parser.add_argument("--status", type=Path, help="saved git status --short --branch output")
    parser.add_argument("--head", help="the current HEAD SHA")
    parser.add_argument("--ps", type=Path, help="saved ps -o pid,etime,command output")
    args = parser.parse_args(argv)
    try:
        state = state_block(args.note.read_text(encoding="utf-8"))
        missing = gaps(state)
        stale = [] if missing else drift(state, args.status and args.status.read_text(encoding="utf-8"), args.head,
                                         args.ps and args.ps.read_text(encoding="utf-8"))
    except (InputError, OSError, UnicodeDecodeError) as error:
        print(f"pause_check: {error}", file=sys.stderr)
        return 2
    for line in missing:
        print(f"incomplete: {line}")
    for line in stale:
        print(f"stale: {line}")
    if not missing and not stale:
        checked = [name for name, given in (("status", args.status), ("HEAD", args.head), ("jobs", args.ps)) if given]
        print("complete" + (f"; matches the present {', '.join(checked)}" if checked else "; no captures compared"))
    return 1 if missing or stale else 0


if __name__ == "__main__":
    sys.exit(main())
