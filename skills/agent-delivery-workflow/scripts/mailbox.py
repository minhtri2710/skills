#!/usr/bin/env python3
"""Append to and select entries from an append-only Supervisor mailbox."""
from __future__ import annotations

import argparse
import fcntl
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import backend
import gitops
import state_root

ISO_RE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
)
HEADER_RE = re.compile(
    r"^## (?P<sender>[^|\r\n]+) -> (?P<recipient>[^|\r\n]+) \| "
    rf"(?P<timestamp>{ISO_RE.pattern}) \|"
    r"(?P<event>.*?)(?: \| HEAD (?P<head>[0-9a-f]{7,40}))?\s*$"
)
ATTENTION = "ATTENTION "
# Every character str.splitlines() splits on; a header is one line, so no field holds one.
LINE_BREAKS = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"

SEAT_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")


@dataclass(frozen=True)
class Header:
    line: str
    sender: str
    recipient: str
    timestamp: str
    event: str
    head: str | None
    attention: str | None


@dataclass(frozen=True)
class Entry:
    header: Header
    body: str


def parse_header(line: str) -> Header | None:
    """The fields of a header line this module writes, or None when the line is not one."""
    match = HEADER_RE.match(line)
    if match is None:
        return None
    event = match["event"].strip()
    attention = event[len(ATTENTION):] if event.startswith(ATTENTION) else None
    return Header(
        line, match["sender"], match["recipient"], match["timestamp"], event,
        match["head"], attention or None,
    )


def attention_text(slug: str, kind: str, event: str) -> str:
    return f"{ATTENTION}{slug} {kind}: {event}"


def _entries(text: str) -> list[Entry]:
    lines = text.splitlines()
    headers = []
    for number, line in enumerate(lines, 1):
        header = parse_header(line)
        if header is not None:
            headers.append((number - 1, header))
        elif line.startswith("## "):
            raise ValueError(f"unparseable header at line {number}: {line}")
    entries = []
    for index, (start, header) in enumerate(headers):
        end = headers[index + 1][0] if index + 1 < len(headers) else len(lines)
        body_lines = lines[start + 1:end]
        if body_lines and body_lines[-1] == "---":
            body_lines = body_lines[:-1]
        entries.append(Entry(header, "\n".join(body_lines)))
    return entries


def _selected_entries(
    text: str,
    *,
    since: str | None = None,
    last: int | None = None,
) -> list[Entry]:
    if since is not None and ISO_RE.fullmatch(since) is None:
        raise ValueError("since must be an ISO-8601 UTC timestamp ending in Z")
    entries = _entries(text)
    if since is not None:
        # Inclusive: an entry stamped in the second of the reader's mark is never skipped.
        entries = [entry for entry in entries if entry.header.timestamp >= since]
    elif last is not None:
        if last < 0:
            raise ValueError("last must be non-negative")
        entries = entries[-last:] if last else []
    return entries


def select_entries(
    text: str,
    *,
    since: str | None = None,
    last: int | None = None,
    headers: bool = False,
) -> list[str]:
    entries = _selected_entries(text, since=since, last=last)
    if headers:
        return [entry.header.line for entry in entries]
    return ["\n".join((entry.header.line, entry.body)) for entry in entries]


def read_mailbox(path: str) -> str:
    """The mailbox text, read under a shared lock so no append is seen half written."""
    with open(path, encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_SH)
        return handle.read()


def _project_slug(path: str, flag: str) -> str:
    # The only mailbox that may drive a live seat is a real project mailbox under
    # the state root. A scratch or test file resolving elsewhere is refused before
    # any wake so a test context can never prompt the production supervisor.
    try:
        return state_root.mailbox_slug(path)
    except ValueError as exc:
        raise ValueError(
            f"{flag} refused: {exc}; a scratch or test mailbox must never drive a live seat"
        ) from exc


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _one_line(name: str, value: str) -> str:
    if not value.strip() or "|" in value or any(ch in LINE_BREAKS for ch in value):
        raise ValueError(f"{name} must be one non-empty line without '|'")
    return value.strip()


def append_entry(
    path: str,
    *,
    sender: str,
    recipient: str,
    repo: str,
    event: str,
    attention: str | None,
    body: str | None,
) -> str:
    slug = _project_slug(path, "--append")
    if SEAT_RE.fullmatch(sender) is None:
        raise ValueError(f"--from {sender!r} is not a seat name: {SEAT_RE.pattern}")
    state_root.seat_record(slug, recipient)
    text = _one_line("--event", event)
    if attention is not None:
        text = attention_text(slug, _one_line("--attention", attention), text)
    body = None if body is None else body.rstrip("\n")
    if body is not None and not body.strip():
        raise ValueError("stdin body must be non-empty")
    for line in (body or "").splitlines():
        # Every "## " line a script writes is a header; readers fail closed on any other.
        if line.startswith("## "):
            raise ValueError("stdin body must not contain a line starting '## '")
    try:
        head = gitops.git(Path(repo), "rev-parse", "HEAD")
    except gitops.GitError as exc:
        raise ValueError(f"--repo {repo}: {exc}") from None
    if gitops.SHA_RE.fullmatch(head) is None:
        raise ValueError(f"--repo {repo}: git rev-parse HEAD returned {head!r}, not a full SHA")
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        # Stamp and write under one exclusive lock, never earlier than the last header:
        # stamps then follow file order, so a reader's mark never passes an unread entry.
        fcntl.flock(fd, fcntl.LOCK_EX)
        with open(path, encoding="utf-8", errors="replace") as existing:
            current = existing.read()
        # A damaged line is the readers' finding; it must not block this append.
        stamps = [header.timestamp for header in map(parse_header, current.splitlines()) if header]
        stamp = max([_now().strftime("%Y-%m-%dT%H:%M:%SZ"), *stamps[-1:]])
        header = f"## {sender} -> {recipient} | {stamp} | {text} | HEAD {head}"
        data = f"---\n{header}\n" + ("" if body is None else f"{body}\n")
        if current and not current.endswith("\n"):
            data = "\n" + data
        os.write(fd, data.encode("utf-8"))
    finally:
        os.close(fd)
    return header


def _default_wake_text(seat: str, mailbox_path: str, header: str) -> str:
    return f"Seat {seat}: read project mailbox {mailbox_path} for the latest entry ({header})."


def wake(role: str, mailbox_path: str, open_backend: Callable[[], backend.Backend]) -> int:
    slug = _project_slug(mailbox_path, "--wake")
    text = read_mailbox(mailbox_path)
    output = select_entries(text, last=1, headers=True)
    if not output:
        print("mailbox: UNSENT: no parseable last header; wake not attempted", file=sys.stderr)
        return 1
    wake_text = _default_wake_text(role, mailbox_path, output[0])
    try:
        record = state_root.seat_record(slug, role)
        try:
            recorded = backend.read_seat_record(record)
        except (OSError, ValueError) as exc:
            raise ValueError(f"no usable {role} seat record: {exc}") from exc
        seats = open_backend()
        if recorded.name != seats.name:
            raise ValueError(
                f"{role} seat record names {recorded.name}, this seat runs under {seats.name}; "
                "no cross-backend wake"
            )
        seats.prompt(recorded.handle, wake_text)
    except (backend.BackendError, ValueError) as exc:
        print(f"mailbox: wake failed: {exc}", file=sys.stderr)
        return 1
    print(f"mailbox: prompted {recorded.handle} on {seats.name}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="select Supervisor mailbox entries")
    parser.add_argument("--file", required=True, metavar="PATH", help="mailbox file")
    selectors = parser.add_mutually_exclusive_group()
    selectors.add_argument("--since", metavar="ISO")
    selectors.add_argument("--last", metavar="N", type=int)
    parser.add_argument("--headers", action="store_true")
    parser.add_argument("--wake", metavar="ROLE", help="read the last header and re-wake the seat of this role")
    parser.add_argument("--append", action="store_true",
                        help="append one entry, header only unless --stdin, then wake --to")
    parser.add_argument("--from", dest="sender", metavar="SEAT")
    parser.add_argument("--to", dest="recipient", metavar="SEAT")
    parser.add_argument("--repo", metavar="PATH", help="checkout whose HEAD the header carries")
    parser.add_argument("--event", metavar="LINE", help="the header's one-line event or answer")
    parser.add_argument("--attention", metavar="EVENT_KIND", help="make the header an ATTENTION event of this kind")
    parser.add_argument("--stdin", action="store_true", help="read the entry body from stdin")
    backend.add_backend_option(parser)
    args = parser.parse_args(argv)
    open_backend = lambda: backend.open_backend(os.environ, args.backend)  # noqa: E731

    append_args = (args.sender, args.recipient, args.repo, args.event)
    if args.append:
        if None in append_args:
            parser.error("--append requires --from, --to, --repo and --event")
        if args.since is not None or args.last is not None or args.headers:
            parser.error("--append cannot be combined with mailbox selectors")
        if args.wake is not None:
            parser.error("--append wakes its --to seat; --wake is only a standalone re-wake")
    elif any(value is not None for value in append_args) or args.attention or args.stdin:
        parser.error("--from, --to, --repo, --event, --attention and --stdin require --append")

    try:
        if args.append:
            header = append_entry(
                args.file, sender=args.sender, recipient=args.recipient, repo=args.repo,
                event=args.event, attention=args.attention,
                body=sys.stdin.read() if args.stdin else None,
            )
            print(header)
            return wake(args.recipient, args.file, open_backend)
        if args.wake is not None:
            if args.since is not None or args.last is not None or args.headers:
                raise ValueError("--wake cannot be combined with mailbox selectors")
            return wake(args.wake, args.file, open_backend)
        text = read_mailbox(args.file)

        if args.since is None and args.last is None and not args.headers:
            raise ValueError("at least one of --headers, --since, or --last is required")
        output = select_entries(text, since=args.since, last=args.last, headers=args.headers)
    except (OSError, ValueError) as exc:
        print(f"mailbox: {args.file}: {exc}", file=sys.stderr)
        return 1

    if output:
        print(("\n" if args.headers else "\n\n").join(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
