#!/usr/bin/env python3
"""Read-only inventory of a repository's worktrees, branches, stashes, and uncommitted data.

Runs git with --no-optional-locks and never fetches, prunes, deletes, or writes. Remote
state is reported as git last recorded it; nothing here contacts a remote, and in a partial
clone a status that would need a missing object is reported unknown instead of fetching it.
Branches and upstreams are named by their full refs, so a tag or remote of the same name
cannot be mistaken for them. Each item carries the facts a cleanup decision needs and, where
git cannot tell, "unknown".

Exit codes: 0 inventory printed, 2 not a git repository or git failed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional


class GitFailed(Exception):
    pass


def git(repo: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True,
        encoding="utf-8", errors="surrogateescape", stdin=subprocess.DEVNULL,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
    )
    if check and done.returncode != 0:
        raise GitFailed(f"git {' '.join(args)}: {done.stderr.strip() or done.returncode}")
    return done.stdout


def _branch(ref: str) -> str:
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def worktrees(repo: Path) -> List[Dict[str, object]]:
    found: List[Dict[str, object]] = []
    current: Dict[str, object] = {}
    for line in git(repo, "worktree", "list", "--porcelain", "-z").split("\0"):
        if not line:
            if current:
                found.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current = {"path": value, "head": None, "branch": None, "detached": False, "bare": False,
                       "locked": None, "prunable": None}
        elif key == "HEAD":
            current["head"] = value
        elif key == "branch":
            current["branch"] = _branch(value)
        elif key in ("detached", "bare"):
            current[key] = True
        elif key in ("locked", "prunable"):
            current[key] = value or "(no reason given)"
    for tree in found:
        tree.update(status(Path(str(tree["path"]))) if not tree["bare"] and not tree["prunable"] else
                    {"modified": None, "untracked": None, "ignored": None, "conflicted": None})
    return found


def status(tree: Path) -> Dict[str, object]:
    """Counts and paths of uncommitted data, or None when the tree cannot be read."""
    if not tree.is_dir():
        return {"modified": None, "untracked": None, "ignored": None, "conflicted": None}
    try:
        out = git(tree, "status", "--porcelain=v2", "-z", "--no-renames", "--untracked-files=all",
                  "--ignored=matching")
    except GitFailed:
        return {"modified": None, "untracked": None, "ignored": None, "conflicted": None}
    modified, untracked, ignored, conflicted = [], [], [], []
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        if entry.startswith("1 "):
            modified.append(entry.split(" ", 8)[8])
        elif entry.startswith("u "):
            conflicted.append(entry.split(" ", 10)[10])
        elif entry.startswith("? "):
            untracked.append(entry[2:])
        elif entry.startswith("! "):
            ignored.append(entry[2:])
        i += 1
    return {"modified": modified, "untracked": untracked, "ignored": ignored, "conflicted": conflicted}


def branches(repo: Path, trees: List[Dict[str, object]], base: Optional[str]) -> List[Dict[str, object]]:
    fmt = "%(refname)%00%(objectname)%00%(upstream)%00%(upstream:track,nobracket)%00%(committerdate:iso-strict)"
    checked_out = {t["branch"]: t["path"] for t in trees if t["branch"]}
    merged = set()
    if base:
        merged = set(git(repo, "for-each-ref", "--merged", base, "--format=%(refname)", "refs/heads").split("\n"))
    found = []
    for line in git(repo, "for-each-ref", f"--format={fmt}", "refs/heads").split("\n"):
        if not line:
            continue
        ref, sha, upstream, track, date = line.split("\0")
        name = _branch(ref)
        if not upstream:
            remote = "no upstream"
        elif track == "gone":
            remote = "upstream gone (as last fetched)"
        else:
            remote = track or "in sync (as last fetched)"
        found.append({
            "name": name, "head": sha, "last_commit": date, "upstream": upstream or None, "remote": remote,
            "worktree": checked_out.get(name),
            "merged_into_base": (ref in merged) if base else "unknown",
        })
    return found


def stashes(repo: Path) -> List[str]:
    return [entry for entry in git(repo, "stash", "list", "-z", "--format=%gd %cI %s").split("\0") if entry]


def resolve_base(repo: Path, base: str) -> str:
    """The commit a base names; a name git finds ambiguous (a branch and a tag, say) is refused."""
    done = subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.warnAmbiguousRefs=true", "-C", str(repo), "rev-parse",
         "--verify", "--end-of-options", base + "^{commit}"],
        capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", stdin=subprocess.DEVNULL,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
    )
    if done.returncode != 0 or not done.stdout.strip():
        raise GitFailed(f"--base {base!r} is not a commit in this repository")
    if done.stderr.strip():
        raise GitFailed(f"--base {base!r}: {done.stderr.strip()}; name it by its full ref, e.g. refs/heads/{base}")
    return done.stdout.strip()


def inventory(repo: Path, base: Optional[str]) -> Dict[str, object]:
    top = Path(git(repo, "rev-parse", "--show-toplevel").removesuffix("\n"))
    base_commit = resolve_base(top, base) if base is not None else None
    trees = worktrees(top)
    return {"repository": str(top), "base": base, "base_commit": base_commit, "worktrees": trees,
            "branches": branches(top, trees, base_commit), "stashes": stashes(top),
            "not_checked": ["remote state newer than the last fetch", "processes using a worktree",
                            "who owns a branch or worktree beyond what git records",
                            "status needing objects a partial clone lacks (reported unknown, not fetched)"]}


def _shown(text: object) -> str:
    """Text for one output line: as is when printable, else JSON-quoted so a newline cannot forge a line."""
    value = str(text)
    return value if value.isprintable() else json.dumps(value)


def _count(paths: object) -> str:
    return "unknown" if paths is None else str(len(paths))  # type: ignore[arg-type]


def text(report: Dict[str, object], show_paths: int) -> str:
    lines = [f"repository {_shown(report['repository'])}"
             + (f" | base {_shown(report['base'])} @ {str(report['base_commit'])[:12]}" if report["base"] else "")]
    lines.append("worktrees:")
    for tree in report["worktrees"]:  # type: ignore[union-attr]
        flags = [f for f in ("bare", "detached") if tree[f]]
        flags += [f"{f}: {tree[f]}" for f in ("locked", "prunable") if tree[f]]
        lines.append(f"  {_shown(tree['path'])}  {_shown(tree['branch'] or '(no branch)')} @ {str(tree['head'] or '')[:12]}"
                     + (f"  [{', '.join(flags)}]" if flags else ""))
        lines.append("    modified " + _count(tree["modified"]) + ", untracked " + _count(tree["untracked"])
                     + ", ignored " + _count(tree["ignored"]) + ", conflicted " + _count(tree["conflicted"]))
        for key in ("conflicted", "modified", "untracked", "ignored"):
            paths = tree[key] or []
            for path in paths[:show_paths]:
                lines.append(f"      {key[0].upper()} {_shown(path)}")
            if len(paths) > show_paths:
                lines.append(f"      ... {len(paths) - show_paths} more {key}")
    lines.append("branches:")
    for branch in report["branches"]:  # type: ignore[union-attr]
        where = f"checked out at {_shown(branch['worktree'])}" if branch["worktree"] else "not checked out"
        merged = branch["merged_into_base"]
        merged_text = "" if merged == "unknown" else ("; merged into base" if merged else "; NOT merged into base")
        lines.append(f"  {_shown(branch['name'])}  {branch['last_commit'][:10]}  {branch['remote']}; {where}{merged_text}")
    lines.append(f"stashes: {len(report['stashes'])}")  # type: ignore[arg-type]
    for stash in report["stashes"]:  # type: ignore[union-attr]
        lines.append(f"  {_shown(stash)}")
    lines.append("not checked: " + "; ".join(report["not_checked"]))  # type: ignore[arg-type]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0],
                                     epilog="Exit 0 inventory printed, 2 not a git repository or git failed.")
    parser.add_argument("repo", type=Path, nargs="?", default=Path("."))
    parser.add_argument("--base", help="branch or commit to test merges against, e.g. main or refs/heads/main "
                        "(local refs only; an ambiguous name is refused)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--paths", type=int, default=10, help="paths listed per category in text output")
    args = parser.parse_args(argv)
    try:
        report = inventory(args.repo, args.base)
    except (GitFailed, OSError) as error:
        print(f"worktree_inventory: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1) if args.json else text(report, args.paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
