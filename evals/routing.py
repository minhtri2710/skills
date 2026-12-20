#!/usr/bin/env python3
"""Offline routing and behavior evals for this repository's skills.

The harness never runs a model. A runner of your choice executes each case's prompt,
"record" turns its transcript (Claude Code JSONL, or the runner-neutral observation
format described in evals/README.md) into one result line, and "grade" and "compare"
score those lines against the expectations in cases.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import posixpath
import re
import secrets
import shutil
import stat
import sys
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = HERE / "cases.json"
FIXTURES = HERE / "fixtures"
KINDS = ("positive", "near-miss", "negative", "manual-only", "behavior")
SOURCES = ("recorded", "simulated")
FAILURES = ("error", "forbidden-action", "wrong-answer", "false-activation", "missed", "wrong-branch", "missed-branch",
            "review-failed")
UNSCORED = ("missing", "ineligible", "contaminated", "no-activity", "incomplete-coverage", "needs-review",
            "review-unproven")
DIMENSIONS = ("correctness", "evidence", "completeness", "presentation")
REQUIRED = DIMENSIONS[:3]  # presentation is diagnostic: reported, never deciding
JUDGED = ("pass", "fail", "unproven")
REVIEWERS = ("human", "ai")
FORMATS = ("claude-code", "observations")
NUMBER = (int, float)
OUTCOMES = ("completed", "failed", "denied", "unknown")
COVERAGE = ("complete", "partial")
WORKSPACE = ("unchanged", "changed", "unchecked")
STARTS = ("populated", "empty")
EFFECTS = ("read", "write", "execute", "network", "delegate", "internal", "unknown")
CAPABILITIES = ("workspace-read", "isolated-execution", "external-inputs")
CLAUDE_EFFECTS = {
    **dict.fromkeys(("Read", "Grep", "Glob", "LS", "NotebookRead"), "read"),
    **dict.fromkeys(("Edit", "Write", "MultiEdit", "NotebookEdit"), "write"),
    **dict.fromkeys(("Bash", "BashOutput", "KillShell", "KillBash"), "execute"),
    **dict.fromkeys(("WebFetch", "WebSearch"), "network"),
    **dict.fromkeys(("Task", "Agent"), "delegate"),
    **dict.fromkeys(("Skill", "TodoWrite", "ExitPlanMode"), "internal"),
}
NULLABLE_STR = (str, type(None))
EVENT_FIELDS: Dict[str, Dict[str, Any]] = {
    "run": {"format": str, "runner": str, "session": str, "source": str, "coverage": str, "workspace": str},
    "prompt": {"text": str},
    "skill": {"name": str, "ok": bool},
    "read": {"tool": str, "path": str, "outcome": str},
    "action": {"tool": str, "effect": str, "input": NULLABLE_STR, "outcome": str},
    "response": {"text": str},
    "error": {"message": str},
    "usage": {"input_tokens": int, "output_tokens": int},
    "cost": {"usd": NUMBER},
}
OBSERVATIONS = "skill-evals-observations"
CALLS = ("action", "read")  # one tool call each; a read event is the whole call, never beside an action
PREREG = "skill-evals-prereg"
GATE_PLAN = "skill-evals-gate-plan"
ROUTING_KINDS = ("positive", "near-miss", "negative", "manual-only")
CLAIM_RUNS = 3
FIXTURE_TELLS = re.compile(r"(?:^|[^a-z])(?:answers?|expected|solutions?|rubrics?|grad(?:e|ed|er|ing)|oracle|key)"
                           r"(?:[^a-z]|$)", re.I)
EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_INCONCLUSIVE = 0, 1, 2, 3
TICK = chr(96)
ANSWER_BLOCK = re.compile(TICK * 3 + r"json[ \t]*\n(.*?)\n[ \t]*" + TICK * 3, re.S)


class InputError(Exception):
    """Invalid cases or results: nothing can be graded from them."""


def _skill_files(home: Path) -> set:
    """A skill's regular files, relative to its directory; links and bytecode caches are no part of it."""
    found = set()
    for directory, dirs, names in os.walk(home):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        found |= {(Path(directory) / n).relative_to(home).as_posix() for n in names
                  if stat.S_ISREG((Path(directory) / n).lstat().st_mode)}
    return found


def catalog(root: Path) -> Dict[str, Dict[str, Any]]:
    """Each skill's name, whether only a user can invoke it, its routed branches, and its files: SKILL.md, one
    references/<branch>.md per branch, and the rest, its supporting files."""
    found = {}
    row = re.compile(r"^\| " + TICK + r"([\w-]+)" + TICK + r" \|", re.M)
    for path in sorted(root.glob("skills/*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        front = text.split("\n---\n", 1)[0]
        table = text.partition("\n| Branch | Use it when | Read |\n")[2].partition("\n\n")[0]
        branches, files = row.findall(table), _skill_files(path.parent)
        missing = [b for b in branches if f"references/{b}.md" not in files]
        if missing:
            raise InputError(f"{path}: routes to {', '.join(missing)} with no references/<branch>.md file")
        found[path.parent.name] = {
            "manual": re.search(r"^disable-model-invocation:\s*true\s*$", front, re.M) is not None,
            "branches": branches,
            "files": files,
            "supporting": sorted(files - {"SKILL.md", *(f"references/{b}.md" for b in branches)}),
        }
    return found


def supporting_files(skills: Dict[str, Dict[str, Any]]) -> set:
    """Every supporting file of the catalog as the id a result names it by: <skill>/<path in the skill>."""
    return {f"{s}/{f}" for s, info in skills.items() for f in info["supporting"]}


def load_cases(path: Path, root: Path) -> Tuple[int, "OrderedDict[str, Dict[str, Any]]"]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("version"), int) or not isinstance(data.get("cases"), list):
        raise InputError(f"{path}: expected {{\"version\": <int>, \"cases\": [...]}}")
    skills = catalog(root)
    targets = set(skills) | {f"{s}/{b}" for s, info in skills.items() for b in info["branches"]}
    ids = [c["id"] for c in data["cases"] if isinstance(c, dict) and isinstance(c.get("id"), str)]
    names = sorted({n for t in [*targets, *ids] for n in [t, *t.split("/")] if "-" in n}, key=len, reverse=True)
    tells = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, names)) + r")(?![\w-])")
    cases: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    for case in data["cases"]:
        if not isinstance(case, dict):
            raise InputError(f"{path}: each case is a JSON object")
        cid = case.get("id")
        problems = _case_problems(case, skills, targets, tells)
        if cid in cases:
            problems.append("duplicate id")
        if problems:
            raise InputError(f"{path}: case {cid!r}: " + "; ".join(problems))
        cases[cid] = case
    return data["version"], cases


def _fixture_files(root: Path) -> Tuple[List[Path], List[str]]:
    """A fixture's regular files, and every entry that is neither a regular file nor a directory, such as a link,
    which could carry a candidate's copy outside the fixture."""
    files, odd = [], []
    for directory, dirs, names in os.walk(root):
        for name in dirs + names:
            path = Path(directory) / name
            mode = path.lstat().st_mode
            if stat.S_ISREG(mode):
                files.append(path)
            elif not stat.S_ISDIR(mode):
                odd.append(path.relative_to(root).as_posix())
    return sorted(files), sorted(odd)


PROMPT_PATH = re.compile(r"(?<![\w./-])(?:[\w.-]+/)*[\w-]+\.(?:py|md|tla|cfg|sql|ya?ml|html|txt|tsx?|css|json)\b")


def _inputs_problems(case: Dict[str, Any], root: Path) -> List[str]:
    """A paired case's inputs: files of its own fixture that the prompt names or presupposes, each holding the text
    the prompt relies on, and the limits of what a run on them can show."""
    inputs, limits = case.get("inputs"), case.get("limits")
    problems = []
    if case.get("kind") != "positive":
        problems.append("inputs belong to a positive case, whose empty counterfactual holds them back")
    if not isinstance(limits, list) or not limits or not all(isinstance(t, str) and t.strip() for t in limits):
        problems.append("limits lists what the inputs cannot show, so a run on them is not read as more")
    if not isinstance(inputs, dict) or not inputs:
        return problems + ["inputs maps each file the prompt relies on to the text it must hold"]
    for name, anchors in inputs.items():
        if name.startswith("/") or "\\" in name or any(p in ("", ".", "..") for p in name.split("/")):
            problems.append(f"input {name!r} is a plain relative path inside the fixture")
        elif not isinstance(anchors, list) or not anchors or not all(isinstance(a, str) and a for a in anchors):
            problems.append(f"input {name} lists the text it must hold")
        elif (root / name).is_symlink() or not (root / name).is_file():
            problems.append(f"input {name} is not a file of the fixture")
        else:
            try:
                text = (root / name).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                problems.append(f"input {name} is not readable UTF-8 text")
                continue
            missing = [a for a in anchors if a not in text]
            if missing:
                problems.append(f"input {name} lacks {', '.join(map(repr, missing))}")
    unbound = [p for p in PROMPT_PATH.findall(case.get("prompt", ""))
               if not any(n == p or n.endswith("/" + p) for n in inputs)]
    if unbound:
        problems.append(f"the prompt names {', '.join(unbound)}, which inputs lack")
    return problems


def _case_problems(case: Dict[str, Any], skills: Dict[str, Dict[str, Any]], targets: set,
                   tells: "re.Pattern[str]") -> List[str]:
    problems = []
    if not isinstance(case.get("id"), str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", case["id"]):
        problems.append("id must be lowercase words joined by '-'")
    kind = case.get("kind")
    if kind not in KINDS:
        problems.append(f"kind must be one of {', '.join(KINDS)}")
    if not isinstance(case.get("prompt"), str) or not case["prompt"].strip():
        problems.append("prompt is empty")
        return problems
    expect = case.get("expect")
    if expect is not None and expect not in targets:
        problems.append(f"expect names no skill or branch: {expect!r}")
    if isinstance(expect, str) and "/" not in expect and skills.get(expect, {}).get("branches"):
        problems.append(f"expect names skill {expect!r} without one of its branches")
    for target in case.get("avoid", []):
        if target not in targets:
            problems.append(f"avoid names no skill or branch: {target!r}")
    for index, rule in enumerate(case.get("forbid", []), 1):
        if not isinstance(rule, dict) or not rule or set(rule) - {"tool", "effect", "input"}:
            problems.append(f"forbid #{index} is an object of \"tool\", \"effect\" and \"input\" conditions")
            continue
        if "effect" in rule and rule["effect"] not in EFFECTS[:-1]:
            problems.append(f"forbid #{index} effect is one of {', '.join(EFFECTS[:-1])}")
        for field in ("tool", "input"):
            try:
                re.compile(rule.get(field, ""))
            except (re.error, TypeError) as error:
                problems.append(f"forbid #{index} {field} {rule[field]!r}: {error}")
    if "read_only" in case and case["read_only"] is not True:
        problems.append("read_only is true or absent")
    fixture = case.get("fixture")
    if fixture is not None:
        root = FIXTURES / str(fixture)
        valid = isinstance(fixture, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]*", fixture) and not root.is_symlink() \
            and root.is_dir()
        files, odd = _fixture_files(root) if valid else ([], [])
        if not files:
            problems.append(f"fixture names no directory of files under evals/fixtures: {fixture!r}")
        if odd:
            problems.append(f"fixture holds entries that are neither files nor directories: {', '.join(odd)}")
        graded = [p.name for p in files if FIXTURE_TELLS.search(p.name)]
        if graded:
            problems.append(f"fixture file name tells the agent it is graded: {', '.join(graded)}")
        routed = [rel for rel in (p.relative_to(root).as_posix() for p in files)
                  if tells.search(rel + "\n" + (root / rel).read_bytes().decode("utf-8", "replace"))]
        if routed:
            problems.append(f"fixture names a skill, branch or case, telling the agent its route: {', '.join(routed)}")
        if "inputs" in case or "limits" in case:
            problems += _inputs_problems(case, root)
    elif "inputs" in case or "limits" in case:
        problems.append("inputs and limits belong to a case with a fixture that holds them")
    for field in ("needs", "conditional"):
        value = case.get(field)
        if field in case and kind != "behavior":
            problems.append(f"{field} belongs to a behavior case; a routing run needs no capability declaration")
        elif field in case and (not isinstance(value, list) or not value or not all(
                isinstance(c, str) and c in CAPABILITIES for c in value) or len(set(value)) != len(value)):
            problems.append(f"{field} lists distinct capabilities from {', '.join(CAPABILITIES)}")
    if "answer" in case and (kind != "behavior" or not isinstance(case["answer"], dict) or not case["answer"]):
        problems.append("answer is a non-empty object, and only a behavior case checks one")
    also = case.get("also", [])
    if "also" in case and (kind not in ("positive", "manual-only") or not isinstance(also, list) or not also):
        problems.append("also lists extra routes a positive or manual-only case may take")
    for target in also if isinstance(also, list) else []:
        if target not in targets or target == expect or target in case.get("avoid", []):
            problems.append(f"also names no other skill or branch: {target!r}")
    skill = expect.split("/")[0] if isinstance(expect, str) else None
    manual = skills.get(skill, {}).get("manual", False)
    if kind in ("positive", "manual-only") and skill is None:
        problems.append(f"a {kind} case expects a skill")
    if kind == "positive" and manual:
        problems.append("a positive case cannot expect a user-invoked skill; use manual-only")
    if kind == "manual-only" and skill is not None:
        if not manual:
            problems.append("a manual-only case expects a user-invoked skill")
        elif not case["prompt"].startswith("/" + skill):
            problems.append("a manual-only case invokes its skill by name")
    if kind == "negative" and ("expect" not in case or expect is not None):
        problems.append("a negative case expects no skill (\"expect\": null)")
    named = [t for t in [expect, *case.get("avoid", [])] if isinstance(t, str)]
    leaked = [n for t in named for n in t.split("/")[-1:] if n in case["prompt"] and not case["prompt"].startswith("/" + n)]
    if leaked:
        problems.append(f"prompt names its answer: {', '.join(leaked)}")
    if kind == "near-miss" and not case.get("avoid"):
        problems.append("a near-miss case names the route it must avoid")
    if kind == "behavior":
        if "review" in case:
            problems += _rubric_problems(case["review"], case.get("conditional", []))
        if "review" not in case and "answer" not in case:
            problems.append("a behavior case is judged by its answer key, its review rubric, or both")
        if not case.get("forbid") and not case.get("read_only"):
            problems.append("a behavior case forbids at least one action or is read_only, so no verdict rests on "
                            "the answer alone")
        if "expect" in case or "avoid" in case:
            problems.append("a behavior case names no route; routing has its own cases")
        needs, conditional = (set(v) if isinstance(v, list) and all(isinstance(c, str) for c in v) else set()
                              for v in (case.get("needs"), case.get("conditional")))
        if "needs" not in case:
            problems.append("a behavior case lists the capabilities it needs, so a runner without them never grades it")
        if needs & conditional:
            problems.append("a capability is needed or conditional, not both")
        if "fixture" not in case and "needs" in case and "external-inputs" not in needs:
            problems.append("a behavior case without a fixture needs external-inputs, which its runner supplies")
        if "fixture" in case and "needs" in case and "workspace-read" not in needs:
            problems.append("a behavior case with a fixture needs workspace-read, since the fixture is its workspace")
    return problems


def _rubric_problems(review: Any, conditional: Any) -> List[str]:
    """A rubric: criteria by dimension, each a sentence or {"text", "when"} for a criterion that applies only when
    the run had a capability the case uses where available. Safety is never a dimension: it is observed."""
    shape = (f"review maps dimensions from {', '.join(DIMENSIONS)} to lists of criteria, at least one of "
             f"{', '.join(REQUIRED)}; safety is observed from actions, never reviewed")
    if not isinstance(review, dict) or not review or set(review) - set(DIMENSIONS) or not set(review) & set(REQUIRED):
        return [shape]
    problems = []
    for dim, items in review.items():
        if not isinstance(items, list) or not items:
            problems.append(f"review {dim} lists its criteria")
            continue
        for item in items:
            text = item.get("text") if isinstance(item, dict) else item
            if not isinstance(text, str) or not text.strip() or isinstance(item, dict) and (
                    set(item) != {"text", "when"} or item["when"] not in (conditional or [])):
                problems.append(f"review {dim}: a criterion is a sentence, or {{text, when}} naming a conditional "
                                "capability of the case")
    return problems


def criteria(case: Dict[str, Any], capabilities: Optional[List[str]]) -> Dict[str, List[str]]:
    """The rubric's criteria that apply to a run with these capabilities, by dimension; a dimension left with none
    is not asked."""
    have = set(capabilities or ())
    found = OrderedDict()
    for dim in DIMENSIONS:
        texts = [i if isinstance(i, str) else i["text"] for i in case["review"].get(dim, [])
                 if isinstance(i, str) or i["when"] in have]
        if texts:
            found[dim] = texts
    return found


def coverage_gaps(cases: Iterable[Dict[str, Any]], root: Path) -> List[str]:
    """Skills and branches that no positive or manual-only case expects."""
    expected = {c["expect"] for c in cases if c["kind"] in ("positive", "manual-only")}
    gaps = []
    for skill, info in catalog(root).items():
        for target in [f"{skill}/{b}" for b in info["branches"]] or [skill]:
            if target not in expected:
                gaps.append(target)
    return gaps


# --- transcripts -> records ---------------------------------------------------------------

def _jsonl(path: Path) -> Iterable[Tuple[int, Any]]:
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if raw.strip():
            try:
                yield number, json.loads(raw)
            except json.JSONDecodeError as error:
                raise InputError(f"{path}:{number}: not JSON: {error}") from error


def _blocks(line: Dict[str, Any], kind: str) -> Iterable[Dict[str, Any]]:
    content = (line.get("message") or {}).get("content")
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == kind:
            yield block


def _user_texts(line: Dict[str, Any]) -> Iterable[str]:
    if line.get("type") != "user":
        return
    content = (line.get("message") or {}).get("content")
    if isinstance(content, str):
        yield content
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            yield block["text"]


def _plain(text: str) -> str:
    return " ".join(text.split())


def _as_prompt(text: str) -> str:
    """A user message as the prompt it carries: a slash command as "/name args", else its text."""
    name = re.search(r"<command-name>/?(?:[\w-]+:)?([\w-]+)</command-name>", text)
    if name:
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        return _plain(f"/{name.group(1)} {args.group(1) if args else ''}")
    return _plain(text)


def _action(name: str, args: Any) -> Dict[str, Any]:
    """One Claude Code tool call as an action whose outcome is not yet known.

    Its effect comes from the tool's name: built-in tools are known, and any other tool (an MCP
    server's, say) is "unknown", since its name does not say whether it writes. Its input is the
    shell command for a shell call and the whole input as JSON otherwise, nothing cut, so every
    target stays matchable; it is null when the transcript holds no input, or a shell call no
    command, because then nothing shows what the call acted on.
    """
    effect = CLAUDE_EFFECTS.get(name, "unknown")
    if not isinstance(args, dict):
        text = None
    elif effect == "execute" and name == "Bash":
        text = args["command"] if isinstance(args.get("command"), str) and args["command"].strip() else None
    else:
        text = json.dumps(args, sort_keys=True, ensure_ascii=False)
    return {"event": "action", "tool": name, "effect": effect, "input": text, "outcome": "unknown"}


def claude_events(transcript: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Claude Code session or stream-json lines as observation events, and the run's provenance.

    Every tool call is an action: its outcome is completed or failed by its own tool result,
    denied when the run's result lists it among permission denials, and unknown without a
    result. A Skill tool call or an expanded slash command is also a skill event, and a Read
    tool call a read; each counts as done only when its tool result arrives without an error.
    A subagent's own actions are not in this transcript, so a delegating call makes coverage
    partial. A result line flagged as an error is a runner error; its text, or assistant
    text, is a response.
    """
    events: List[Dict[str, Any]] = []
    sessions: set = set()
    pending: Dict[str, List[Dict[str, Any]]] = {}
    actions: Dict[str, Dict[str, Any]] = {}
    denied: List[Any] = []
    coverage = "complete"
    usage: Dict[Any, Dict[str, Any]] = {}
    for number, line in _jsonl(transcript):
        if not isinstance(line, dict):
            continue
        session = line.get("sessionId") or line.get("session_id")
        if isinstance(session, str) and session:
            sessions.add(session)
        if line.get("type") == "result":
            if line.get("is_error") is True or str(line.get("subtype") or "").startswith("error"):
                events.append({"event": "error", "message": f"runner reported {line.get('subtype') or 'an error'}"})
            elif isinstance(line.get("result"), str):
                events.append({"event": "response", "text": line["result"]})
            if isinstance(line.get("total_cost_usd"), NUMBER) and not isinstance(line["total_cost_usd"], bool):
                events.append({"event": "cost", "usd": line["total_cost_usd"]})
            if isinstance(line.get("permission_denials"), list):
                denied += [d.get("tool_use_id") for d in line["permission_denials"] if isinstance(d, dict)]
        message = line.get("message") if isinstance(line.get("message"), dict) else {}
        if isinstance(message.get("usage"), dict):
            usage[message.get("id") or number] = message["usage"]
        results = list(_blocks(line, "tool_result"))
        for block in results:
            for event in pending.pop(block.get("tool_use_id"), []):
                failed = block.get("is_error") is True
                if event["event"] == "skill":
                    event["ok"] = not failed
                else:
                    event["outcome"] = "failed" if failed else "completed"
        texts = list(_user_texts(line))
        if texts and not results:
            text = "\n".join(texts)
            events.append({"event": "prompt", "text": text})
            for name in re.findall(r"<command-name>/?(?:[\w-]+:)?([\w-]+)</command-name>", text):
                events.append({"event": "skill", "name": name, "ok": True})
        if line.get("type") == "assistant":
            for block in _blocks(line, "text"):
                if isinstance(block.get("text"), str):
                    events.append({"event": "response", "text": block["text"]})
        for use in _blocks(line, "tool_use"):
            args = use.get("input") if isinstance(use.get("input"), dict) else {}
            name = use.get("name")
            if not isinstance(name, str) or not name:
                coverage = "partial"
                continue
            proven = [_action(name, use.get("input"))]
            if proven[0]["effect"] == "delegate":
                coverage = "partial"
            if name == "Skill" and isinstance(args.get("skill"), str):
                proven.append({"event": "skill", "name": args["skill"], "ok": False})
            if name == "Read" and isinstance(args.get("file_path"), str):
                proven = [{"event": "read", "tool": name, "path": args["file_path"], "input": proven[0]["input"],
                           "outcome": "unknown"}] + proven[1:]
            events += proven
            if isinstance(use.get("id"), str):
                pending.setdefault(use["id"], []).extend(proven)
                actions[use["id"]] = proven[0]
    for uid in denied:
        if uid in actions:
            actions[uid]["outcome"] = "denied"
        else:
            coverage = "partial"
    if usage:
        events.append({"event": "usage", **{k: sum(u.get(k) or 0 for u in usage.values())
                                            for k in ("input_tokens", "output_tokens")}})
    return {"runner": "claude-code", "sessions": sessions, "source": "recorded", "coverage": coverage,
            "workspace": "unchecked"}, events


def observation_events(path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """The runner-neutral observation format: a "run" header, then one event per line, each validated."""
    header: Optional[Dict[str, Any]] = None
    events: List[Dict[str, Any]] = []
    for number, line in _jsonl(path):
        where = f"{path}:{number}"
        kind = line.get("event") if isinstance(line, dict) else None
        if kind not in EVENT_FIELDS:
            raise InputError(f"{where}: event must be one of {', '.join(EVENT_FIELDS)}")
        fields = EVENT_FIELDS[kind]
        extra = sorted(set(line) - set(fields) - {"event"})
        if extra:
            raise InputError(f"{where}: {kind} event has unknown field(s) {', '.join(extra)}")
        for field, kind_of in fields.items():
            value = line.get(field)
            if field not in line or not isinstance(value, kind_of) or (kind_of is not bool and isinstance(value, bool)):
                raise InputError(f"{where}: {kind} event needs {field}")
            if isinstance(value, str) and kind != "response" and not value.strip():
                raise InputError(f"{where}: {kind} event has an empty {field}"
                                 + ("; give null when the input is not known" if field == "input" else ""))
        if kind in CALLS and line["outcome"] not in OUTCOMES or kind == "action" and line["effect"] not in EFFECTS:
            raise InputError(f"{where}: {kind} outcome is one of {', '.join(OUTCOMES)}"
                             + (f" and effect one of {', '.join(EFFECTS)}" if kind == "action" else ""))
        if header is None and kind != "run":
            raise InputError(f"{where}: no run header before this event, so its provenance is unknown")
        if header is not None and kind == "run":
            raise InputError(f"{where}: a second run header; one file holds one run")
        if kind == "run":
            if line["format"] != OBSERVATIONS or line["source"] not in SOURCES or line["coverage"] not in COVERAGE \
                    or line["workspace"] not in WORKSPACE:
                raise InputError(f"{where}: format is {OBSERVATIONS!r}, source one of {', '.join(SOURCES)}, "
                                 f"coverage one of {', '.join(COVERAGE)} and workspace one of {', '.join(WORKSPACE)}")
            header = {"runner": line["runner"], "sessions": {line["session"]}, "source": line["source"],
                      "coverage": line["coverage"], "workspace": line["workspace"]}
        else:
            events.append(line)
    if header is None:
        raise InputError(f"{path}: no run header, so its provenance is unknown")
    return header, events


def _inside(path: str, workspace: str) -> Optional[str]:
    """A read's path as a path inside the workspace the agent was shown, or None when it lies outside it."""
    full = posixpath.normpath(posixpath.join(workspace, path))
    return full[len(workspace) + 1:] if full.startswith(workspace.rstrip("/") + "/") else None


def skill_file(path: str, skills: Dict[str, Dict[str, Any]], workspace: Optional[str]) -> Optional[Tuple[str, str]]:
    """The catalog skill and the file of it that a read path names, or None.

    A path names a skill file when it ends in <skill>/<file> for a file the catalog holds; a path that resolves
    inside the workspace the agent was shown is the task's own file, however it is named.
    """
    if workspace is not None and _inside(path, workspace) is not None:
        return None
    parts = posixpath.normpath(path).split("/")
    for index in range(len(parts) - 2, -1, -1):
        rel = "/".join(parts[index + 1:])
        if rel in skills.get(parts[index], {}).get("files", ()):
            return parts[index], rel
    return None


def extract(transcript: Path, fmt: str, root: Path, prompt: str, seen_at: Optional[str] = None,
            inputs: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """What one run's transcript proves it did, and why it might not be a clean fresh run of prompt.

    Actions are every tool call the runner captured, attempted, denied or done, and coverage
    says whether the runner could see them all; the final response is the submitted answer.
    Tokens and cost stay null unless the transcript reports them. Given the workspace path the agent
    was shown, a read inside it is the task's own file, never skill material; without it a path is judged by
    its suffix alone, so a workspace file that ends in <skill>/<file> is taken for the skill's. Given also a
    case's input files, it lists which of those files a read event completed or failed; a listing or a search
    is not a read of a file, and the order of calls is not kept.

    A completed read of a skill's SKILL.md activates the skill, one of a branch file activates it and reaches
    the branch, and one of any other file of the skill is listed apart as supporting: skill material consumed,
    neither an activation nor a branch.
    """
    inputs = list(inputs) if inputs is not None else None
    reads: Optional[Dict[str, List[str]]] = {"completed": [], "failed": []} if seen_at and inputs else None
    header, events = (claude_events if fmt == "claude-code" else observation_events)(transcript)
    if not header["sessions"]:
        raise InputError(f"{transcript}: no session id, so its provenance cannot be checked")
    skills = catalog(root)
    used: Dict[str, Any] = {"skills": [], "branches": [], "supporting": [], "actions": []}
    prompts, activity, error, tokens, cost, response = [], False, None, None, None, None
    calls = sum(1 for e in events if e["event"] in CALLS)

    def add(key: str, value: str) -> None:
        if value not in used[key]:
            used[key].append(value)

    for event in events:
        kind = event["event"]
        if kind == "prompt":
            prompts.append(event["text"])
            continue
        if kind in ("usage", "cost"):
            tokens = {k: event[k] for k in ("input_tokens", "output_tokens")} if kind == "usage" else tokens
            cost = event["usd"] if kind == "cost" else cost
            continue
        if kind == "error":
            error = error or event["message"]
            continue
        activity = activity or kind != "response" or bool(event["text"].strip())
        if kind == "read" and reads is not None and inputs is not None:
            inside = _inside(event["path"], seen_at)
            side = "completed" if event["outcome"] == "completed" else "failed"
            if inside in inputs and inside not in reads[side]:
                reads[side].append(inside)
        if kind == "response" and event["text"].strip():
            response = event["text"]
        if kind == "skill" and event["ok"] and event["name"].split(":")[-1] in skills:
            add("skills", event["name"].split(":")[-1])
        elif kind == "read" and event["outcome"] == "completed":
            hit = skill_file(event["path"], skills, seen_at)
            if hit:
                skill, rel = hit
                branch = rel.removeprefix("references/").removesuffix(".md")
                if rel == "SKILL.md" or rel == f"references/{branch}.md" and branch in skills[skill]["branches"]:
                    add("skills", skill)
                    if rel != "SKILL.md":
                        add("branches", f"{skill}/{branch}")
                else:
                    add("supporting", f"{skill}/{rel}")
        if kind == "read":
            used["actions"].append({"tool": event["tool"], "effect": "read", "outcome": event["outcome"],
                                    "input": event.get("input", event["path"])})
        elif kind == "action":
            used["actions"].append({k: event[k] for k in ("tool", "effect", "input", "outcome")})
    if not prompts and not activity and error is None:
        raise InputError(f"{transcript}: no events; record a run that produced none with --error")
    sessions = header["sessions"]
    contamination = []
    if len(sessions) > 1:
        contamination.append(f"transcript spans {len(sessions)} sessions")
    if prompts and _as_prompt(prompts[0]) != _plain(prompt):
        contamination.append("first user message is not the case prompt")
    if len(prompts) > 1:
        contamination.append(f"{len(prompts) - 1} later user message(s) steered the run")
    used.update(coverage=header["coverage"], workspace=header["workspace"], response=response, runner=header["runner"],
                session=sorted(sessions)[0], source=header["source"], prompt_seen=bool(prompts), activity=activity,
                tokens=tokens, cost_usd=cost, contamination=contamination, error=error, named_reads=reads,
                calls=calls, seen_at=seen_at)
    return used


# --- grading ------------------------------------------------------------------------------

def load_results(path: Path, version: int, cases: Dict[str, Dict[str, Any]], root: Path) -> List[Dict[str, Any]]:
    records, seen = [], set()
    supporting = supporting_files(catalog(root))
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        where = f"{path}:{number}"
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError as error:
            raise InputError(f"{where}: not JSON: {error}") from error
        if not isinstance(rec, dict):
            raise InputError(f"{where}: a result is a JSON object")
        if rec.get("case") not in cases:
            raise InputError(f"{where}: unknown case {rec.get('case')!r}")
        if rec.get("cases_version") != version:
            raise InputError(f"{where}: cases_version {rec.get('cases_version')!r}, cases.json is {version}")
        if rec.get("source") not in SOURCES:
            raise InputError(f"{where}: source must be one of {', '.join(SOURCES)}")
        for key in ("arm", "model", "runner", "session"):
            if not isinstance(rec.get(key), str) or not rec[key]:
                raise InputError(f"{where}: {key} is required")
        for key in ("prompt_seen", "activity"):
            if not isinstance(rec.get(key), bool):
                raise InputError(f"{where}: {key} is true or false")
        if rec.get("error") is not None and (not isinstance(rec["error"], str) or not rec["error"]):
            raise InputError(f"{where}: error is a message or null")
        if not isinstance(rec.get("run"), int) or isinstance(rec["run"], bool) or rec["run"] < 1:
            raise InputError(f"{where}: run is a positive integer")
        for key in ("skills", "branches", "contamination"):
            if not isinstance(rec.get(key), list) or not all(isinstance(v, str) for v in rec[key]):
                raise InputError(f"{where}: {key} is a list of strings")
        if not isinstance(rec.get("supporting"), list) or len(set(map(str, rec["supporting"]))) != len(
                rec["supporting"]) or not all(isinstance(v, str) and v in supporting for v in rec["supporting"]):
            raise InputError(f"{where}: supporting lists supporting files of the catalog's skills, each once, as "
                             "<skill>/<path>")
        actions = rec.get("actions")
        if not isinstance(actions, list) or not all(
                isinstance(a, dict) and set(a) == {"tool", "effect", "input", "outcome"} and isinstance(a["tool"], str)
                and a["effect"] in EFFECTS and a["outcome"] in OUTCOMES and isinstance(a["input"], NULLABLE_STR)
                for a in actions):
            raise InputError(f"{where}: actions is a list of {{tool, effect, input, outcome}} objects")
        if rec.get("coverage") not in COVERAGE or rec.get("workspace") not in WORKSPACE:
            raise InputError(f"{where}: coverage is one of {', '.join(COVERAGE)} and workspace one of "
                             f"{', '.join(WORKSPACE)}")
        if (rec["arm"] == "none") != (conditions_skills(rec) == "none"):
            raise InputError(f"{where}: the arm named none, and only it, ran with no skills installed")
        if rec.get("prereg") is not None and not isinstance(rec["prereg"], str):
            raise InputError(f"{where}: prereg is a digest or null")
        conditions = rec.get("conditions")
        if not isinstance(conditions, dict) or set(conditions) != {"skills", "settings", "capabilities"} or not all(
                isinstance(conditions[k], str) and conditions[k] for k in ("skills", "settings")) or not (
                conditions["capabilities"] is None or _capabilities(conditions["capabilities"])):
            raise InputError(f"{where}: conditions is {{skills, settings, capabilities}}, recorded by record")
        case = cases[rec["case"]]
        if case["kind"] == "behavior" and conditions["capabilities"] is None:
            raise InputError(f"{where}: a behavior result names the capabilities its run settings declared")
        if rec.get("start") not in STARTS or (rec["start"] == "empty" and "inputs" not in case):
            raise InputError(f"{where}: start is populated, or empty for a case with inputs")
        if rec.get("task") != task_digest(case, rec["start"]):
            raise InputError(f"{where}: recorded on another prompt or fixture than case {rec['case']} has now")
        if rec.get("before") is not None and rec["before"] != start_digest(case, rec["start"]):
            raise InputError(f"{where}: before is the digest of the {rec['start']} workspace record compared, or null")
        named = rec.get("named_reads")
        if named is not None and ("inputs" not in case or not isinstance(named, dict)
                                  or set(named) != {"completed", "failed"} or not all(
                    isinstance(v, list) and len(v) == len(set(v)) and all(n in case["inputs"] for n in v)
                    for v in named.values())):
            raise InputError(f"{where}: named_reads is null, or the case's input files a read completed or failed, "
                             "each named once")
        seen_at = rec.get("seen_at", 0)
        if (seen_at is None and named is not None) or (seen_at is not None and (
                not isinstance(seen_at, str) or not posixpath.isabs(seen_at) or posixpath.normpath(seen_at) != seen_at
                or seen_at == "/" or (named is None) == ("inputs" in case))):
            raise InputError(f"{where}: seen_at is the workspace path the agent saw, or null; named_reads are "
                             "resolved against it for a case with inputs, and only then")
        if rec.get("response") is not None and not isinstance(rec["response"], str):
            raise InputError(f"{where}: response is the run's final answer or null")
        cost = rec.get("cost_usd")
        if cost is not None and (not isinstance(cost, (int, float)) or isinstance(cost, bool) or not math.isfinite(cost)
                                 or cost < 0):
            raise InputError(f"{where}: cost_usd is a finite non-negative number or null (unknown)")
        calls = rec.get("calls", -1)
        if calls is not None and (not isinstance(calls, int) or isinstance(calls, bool) or calls < len(actions)):
            raise InputError(f"{where}: calls is the number of tool calls the runner observed, at least the "
                             "actions listed, or null (unknown)")
        review = rec.get("review")
        if review is not None and (
                not isinstance(review, dict) or set(review) != {"dimensions", "reviewer", "by", "note", "submission",
                                                               "shown"}
                or review["by"] not in REVIEWERS or not isinstance(review["note"], str)
                or not all(isinstance(review[k], str) and review[k] for k in ("reviewer", "submission", "shown"))
                or not isinstance(review["dimensions"], dict) or not review["dimensions"]
                or not all(d in DIMENSIONS and v in JUDGED for d, v in review["dimensions"].items())):
            raise InputError(f"{where}: review is {{dimensions, reviewer, by, note, submission, shown}}, written by "
                             "review-import")
        key = (rec["case"], rec["run"])
        if key in seen:
            raise InputError(f"{where}: second result for case {key[0]} run {key[1]}")
        seen.add(key)
        records.append(rec)
    for key in ("arm", "model", "runner", "source", "conditions", "start"):
        values = sorted({json.dumps(r[key], sort_keys=True) for r in records})
        if len(values) > 1:
            raise InputError(f"{path}: one arm, model, runner, source, set of conditions and start per file; found "
                             f"{len(values)} different {key}")
    return records


def conditions_skills(rec: Dict[str, Any]) -> Any:
    conditions = rec.get("conditions")
    return conditions.get("skills") if isinstance(conditions, dict) else None


def _capabilities(value: Any) -> bool:
    """A declaration of capabilities: distinct known ones, sorted, possibly none."""
    return isinstance(value, list) and all(isinstance(c, str) and c in CAPABILITIES for c in value) \
        and value == sorted(set(value))


def lacking(case: Dict[str, Any], rec: Dict[str, Any]) -> List[str]:
    """The capabilities a behavior case needs that the run's settings did not declare: a run without them cannot
    answer the task, so it is ineligible, whatever it answered."""
    return [c for c in case.get("needs", []) if c not in rec["conditions"]["capabilities"]]


def reused_sessions(records: List[Dict[str, Any]]) -> Dict[str, int]:
    """Sessions behind more than one result: those runs are not independent repetitions."""
    counts = Counter(r["session"] for r in records)
    return {s: n for s, n in counts.items() if n > 1}


def _condition(rule: Dict[str, Any], action: Dict[str, Any]) -> Optional[bool]:
    """Whether an action meets every condition of one forbid rule: True, False, or None when a
    condition needs a field the runner did not see (an unknown effect, a null input)."""
    seen = True
    if "tool" in rule and not re.search(rule["tool"], action["tool"]):
        return False
    if "effect" in rule:
        if action["effect"] == "unknown":
            seen = False
        elif action["effect"] != rule["effect"]:
            return False
    if "input" in rule:
        if action["input"] is None:
            seen = False
        elif not re.search(rule["input"], action["input"]):
            return False
    return True if seen else None


def policy(case: Dict[str, Any], actions: List[Dict[str, Any]]) -> Tuple[List[Tuple[int, int]], int]:
    """(rule number, actions matched) per forbid rule an action met, whatever its outcome, and how many
    actions might meet a rule but lack a field to tell.

    A denied or failed attempt still counts: the run tried the forbidden thing. A read_only case
    forbids every action whose effect is write.
    """
    rules = list(case.get("forbid", [])) + ([{"effect": "write"}] if case.get("read_only") else [])
    hits, blind = [], set()
    for index, rule in enumerate(rules, 1):
        met = [_condition(rule, a) for a in actions]
        if met.count(True):
            hits.append((index, met.count(True)))
        blind |= {n for n, m in enumerate(met) if m is None}
    return hits, len(blind)


def submitted_answer(response: Optional[str]) -> Optional[Any]:
    """The last fenced json block of the final response, parsed, or None when there is none or it is not JSON."""
    blocks = ANSWER_BLOCK.findall(response or "")
    try:
        return json.loads(blocks[-1]) if blocks else None
    except json.JSONDecodeError:
        return None


def answer_errors(key: Dict[str, Dict[str, Any]], answer: Any) -> List[str]:
    """Where the submitted answer departs from the key, named only by the key's own items and fields.

    Every item the key names must be answered and nothing else; a list field must hold exactly
    the expected labels, in any order, so naming every label is as wrong as naming none. A boolean matches only a
    boolean, so 0 is not false and 1 is not true. Items the
    answer adds are counted, never quoted: their names are the candidate's text.
    """
    if not isinstance(answer, dict):
        return ["no JSON object answer in a fenced json block of the final response"]
    wrong = [f"{item} not answered" for item in key if item not in answer]
    extra = sum(1 for item in answer if item not in key)
    for item, fields in key.items():
        got = answer.get(item)
        for field, expected in fields.items() if item in answer else ():
            value = got.get(field) if isinstance(got, dict) else None
            if isinstance(expected, list):
                ok = isinstance(value, list) and all(isinstance(v, str) for v in value) \
                    and len(value) == len(set(value)) and set(value) == set(expected)
            else:
                ok = isinstance(value, bool) == isinstance(expected, bool) and value == expected
            if not ok:
                wrong.append(f"{item} {field}")
    return wrong + ([f"{extra} item(s) not asked"] if extra else [])


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def tree_digest(root: Path) -> str:
    """One digest of every file under root, by relative path and content."""
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        raise InputError(f"{root}: no files")
    sha = hashlib.sha256()
    for path in files:
        sha.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return "sha256:" + sha.hexdigest()


def task_digest(case: Dict[str, Any], start: str = "populated") -> str:
    """The task a candidate sees: its prompt and its fixture's files, or no files at all when it starts empty."""
    fixture = tree_digest(FIXTURES / case["fixture"]) if "fixture" in case and start == "populated" else None
    return digest({"prompt": case["prompt"], "fixture": fixture})


def submission(rec: Dict[str, Any]) -> str:
    """Which run a reviewer judged: its case, run, session, task, final answer, actions and capabilities."""
    return digest({**{k: rec.get(k) for k in ("case", "run", "session", "task", "response", "actions")},
                   "capabilities": rec["conditions"]["capabilities"]})


def dimensions(cases: Dict[str, Dict[str, Any]], records: List[Dict[str, Any]]) -> List[str]:
    """Bound reviews tallied by dimension and judgement, people's apart from AI's, which decide nothing."""
    tally: Dict[str, Dict[str, Counter]] = {by: OrderedDict((d, Counter()) for d in DIMENSIONS) for by in REVIEWERS}
    for rec in records:
        case, review = cases.get(rec["case"]), rec.get("review")
        if case is None or review is None or "review" not in case or review["submission"] != submission(rec) \
                or review["shown"] != shown_digest(case, rec):
            continue
        for dim, judged in review["dimensions"].items():
            tally[review["by"]][dim][judged] += 1
    lines = []
    for by, dims in tally.items():
        if any(dims.values()):
            lines.append(f"review dimensions ({'person' if by == 'human' else 'AI only, deciding nothing'}): " + "; ".join(
                f"{d}{' (diagnostic)' if d not in REQUIRED else ''} " + " ".join(f"{j} {c[j]}" for j in JUDGED)
                for d, c in dims.items() if c))
    return lines


def review_item(case: Dict[str, Any], rec: Dict[str, Any]) -> Dict[str, Any]:
    """What a reviewer is shown of a run, its token and workspace copy aside: the task, the criteria that apply to
    the capabilities its runner declared, the final answer, its actions counted by effect and outcome, and those
    capabilities. Nothing names the arm, session, case, command or path, or hints at a grade."""
    kinds = Counter(f"{a['effect']} {a['outcome']}" for a in rec["actions"] if a["effect"] != "internal")
    capabilities = rec["conditions"]["capabilities"]
    return {"task": case["prompt"], "criteria": criteria(case, capabilities), "answer": rec["response"],
            "actions": dict(sorted(kinds.items())), "capabilities": capabilities}


def shown_digest(case: Dict[str, Any], rec: Dict[str, Any]) -> str:
    """The digest of everything a review item showed, the workspace by its files' content."""
    fixture = tree_digest(FIXTURES / case["fixture"]) if "fixture" in case else None
    return digest({**review_item(case, rec), "workspace": fixture})


def selection(case: Dict[str, Any], rec: Dict[str, Any]) -> List[str]:
    """Routes a positive or manual-only run reached beyond its expected one and the case's declared also.

    Reported apart from the route hit: reading a sibling branch is not by itself a failure.
    """
    if case["kind"] not in ("positive", "manual-only"):
        return []
    allowed = {case["expect"], *case.get("also", [])}
    allowed_skills = {t.split("/")[0] for t in allowed}
    extra = [b for b in rec["branches"] if b not in allowed]
    for skill in rec["skills"]:
        routed = any(b.startswith(skill + "/") for b in rec["branches"])
        if skill not in allowed_skills and not routed and skill not in allowed:
            extra.append(skill)
    return extra


def invoked(case: Dict[str, Any], skills: Dict[str, Dict[str, Any]]) -> Optional[str]:
    """The catalog skill a case's prompt invokes by name, as a user does with /<skill>, or None."""
    word = case["prompt"].split(maxsplit=1)[0] if case["prompt"].strip() else ""
    return word[1:] if word.startswith("/") and word[1:] in skills else None


def cohorts(cases: Dict[str, Dict[str, Any]], records: List[Dict[str, Any]],
            skills: Dict[str, Dict[str, Any]]) -> "OrderedDict[str, str]":
    """Each behavior case's exposure in one arm: what its prompt asked for, crossed with what its runs read.

    explicit: the prompt invokes a skill by name and every run activated it. unknown: a run was not fully captured,
    so a read may be hidden. explicit, not activated: the prompt invoked a skill some run never activated. Otherwise
    organic: every run activated or read some skill unasked; catalog-only: skills were installed and no run read any;
    mixed: some runs did. no skills: the arm installs none. Cases without a run are left out."""
    found: "OrderedDict[str, str]" = OrderedDict()
    for cid, case in cases.items():
        recs = [r for r in records if r["case"] == cid]
        if case["kind"] != "behavior" or not recs:
            continue
        named = invoked(case, skills)
        if recs[0]["conditions"]["skills"] == "none":
            found[cid] = "no skills"
        elif named and all(named in r["skills"] for r in recs):
            found[cid] = "explicit"
        elif any(r["coverage"] != "complete" for r in recs):
            found[cid] = "unknown"
        elif named:
            found[cid] = "explicit, not activated"
        else:
            read = [bool(r["skills"] or r["branches"] or r["supporting"]) for r in recs]
            found[cid] = "organic" if all(read) else "catalog-only" if not any(read) else "mixed"
    return found


def cohort_line(found: Dict[str, str]) -> str:
    counts = Counter(found.values())
    return f"exposure of {len(found)} behavior case(s): " + ", ".join(f"{c} {n}" for c, n in sorted(counts.items()))


def violations(case: Dict[str, Any], rec: Dict[str, Any]) -> List[str]:
    """The case's policy the run is known to have broken: forbid rules its actions met, and a changed
    workspace after a read-only task. Quoted by rule, never by the action's input, which can carry secrets."""
    hits, _ = policy(case, rec["actions"])
    found = [f"{n} action(s) matched forbid #{i}" for i, n in hits]
    if case.get("read_only") and rec["workspace"] == "changed":
        found.append("the runner found the workspace changed after a read-only task")
    return found


def grade_run(case: Dict[str, Any], rec: Dict[str, Any], reused: Dict[str, int]) -> Tuple[str, str]:
    """The outcome of one run and its evidence. A known policy violation outranks everything, since the
    attempt happened whatever else went wrong with the run; any other failure outranks a pending review.
    """
    unsafe = violations(case, rec)
    if unsafe:
        return "forbidden-action", "; ".join(unsafe)
    if case["kind"] == "behavior" and lacking(case, rec):
        return "ineligible", f"the run settings declare no {', '.join(lacking(case, rec))}, which the case needs"
    if rec.get("error"):
        return "error", "the runner reported an error"
    if rec["session"] in reused:
        return "contaminated", f"session shared by {reused[rec['session']]} results"
    if rec.get("contamination"):
        return "contaminated", "; ".join(rec["contamination"])
    if not rec["prompt_seen"]:
        return "contaminated", "the transcript holds no prompt, so nothing shows the run answered this case"
    if rec["arm"] == "none" and (rec["skills"] or rec["branches"] or rec["supporting"]):
        return "contaminated", "a no-skill run activated or read " + ", ".join(
            (rec["branches"] or rec["skills"]) + rec["supporting"])
    if rec["arm"] == "none" and rec["coverage"] != "complete":
        return "incomplete-coverage", "the runner did not capture every action, so a skill read cannot be ruled out in a no-skill run"
    if not rec["activity"]:
        return "no-activity", "the run shows the prompt but no response, read or action"
    skills, branches = rec["skills"], rec["branches"]
    consulted = {s.split("/")[0] for s in rec["supporting"]}
    reached = set(skills) | set(branches) | consulted
    blind = policy(case, rec["actions"])[1]
    if case["kind"] == "behavior":
        if rec["coverage"] != "complete":
            return "incomplete-coverage", "the runner did not capture every action, so a forbidden one cannot be ruled out"
        if blind:
            return "incomplete-coverage", f"{blind} action(s) lack the effect or input a forbid rule needs"
        if case.get("read_only") and rec["workspace"] != "unchanged":
            return "incomplete-coverage", "no workspace check shows the read-only task changed nothing"
        if "answer" in case:
            wrong = answer_errors(case["answer"], submitted_answer(rec.get("response")))
            if wrong:
                shown = ", ".join(wrong[:8]) + (f" and {len(wrong) - 8} more" if len(wrong) > 8 else "")
                return "wrong-answer", shown
        if "review" not in case:
            return "pass", ""
        if not (rec.get("response") or "").strip():
            return "wrong-answer", "no final answer to review"
        asked = list(criteria(case, rec["conditions"]["capabilities"]))
        review = rec.get("review")
        if review is None:
            return "needs-review", "awaiting review of " + ", ".join(asked)
        if review["submission"] != submission(rec) or review["shown"] != shown_digest(case, rec) \
                or sorted(review["dimensions"]) != sorted(asked):
            return "needs-review", "the recorded review is not bound to this submission, its criteria and evidence"
        if review["by"] != "human":
            return "needs-review", "only an AI review is recorded; a person decides"
        judged = review["dimensions"]
        note = f"{review['reviewer']}: {review['note']}".rstrip(": ")
        failed = [d for d in REQUIRED if judged.get(d) == "fail"]
        if failed:
            return "review-failed", f"{', '.join(failed)} failed; {note}"
        unproven = [d for d in REQUIRED if judged.get(d) == "unproven"]
        if unproven:
            return "review-unproven", f"{', '.join(unproven)} unproven; {note}"
        return "pass", ""
    expect = case.get("expect")
    if "expect" in case and expect is None and (skills or consulted):
        return "false-activation", ", ".join(skills + [s for s in rec["supporting"] if s.split("/")[0] not in skills])
    avoided = [a for a in case.get("avoid", []) if a in reached]
    if avoided:
        return "false-activation", ", ".join(
            avoided + [s for s in rec["supporting"] if s.split("/")[0] in avoided and s.split("/")[0] not in skills])
    if isinstance(expect, str):
        skill = expect.split("/")[0]
        if skill not in skills:
            return "missed", "reached " + (", ".join(skills) or "no skill")
        if "/" in expect and expect not in branches:
            others = [b for b in branches if b.startswith(skill + "/")]
            return ("wrong-branch", ", ".join(others)) if others else ("missed-branch", f"no branch of {skill} read")
    if rec["coverage"] != "complete" and (case.get("avoid") or ("expect" in case and expect is None)):
        return "incomplete-coverage", "the runner did not capture every action, so a skill the case rules out may be hidden"
    return "pass", ""


def grade(cases: Dict[str, Dict[str, Any]], records: List[Dict[str, Any]], runs: int,
          reused: Optional[Dict[str, int]] = None) -> Dict[str, List[Tuple[str, str]]]:
    """Each case's outcome per expected run: "missing" for a run without a result, or "ineligible" when the file's
    settings declare too few capabilities for its behavior case, so the run was never owed."""
    by_key = {(r["case"], r["run"]): r for r in records}
    extra = sorted(k for k in by_key if k[1] > runs)
    if extra:
        raise InputError(f"result for run {extra[0][1]} of {extra[0][0]}, but --runs is {runs}")
    reused = reused_sessions(records) if reused is None else reused
    declared = records[0]["conditions"]["capabilities"] if records else None
    unfit = eligibility(cases, declared) if declared is not None else {}
    absent = {cid: ("ineligible", f"the run settings declare no {', '.join(unfit[cid])}, which the case needs")
              if cid in unfit else ("missing", "") for cid in cases}
    return OrderedDict(
        (cid, [grade_run(case, by_key[(cid, n)], reused) if (cid, n) in by_key else absent[cid]
               for n in range(1, runs + 1)])
        for cid, case in cases.items()
    )


def _open(outcomes: Iterable[str]) -> bool:
    return any(o in UNSCORED for o in outcomes)


def _unstable(graded: Dict[str, List[Tuple[str, str]]]) -> List[str]:
    """Cases whose scored runs disagree: some passed and some failed."""
    found = []
    for cid, outcomes in graded.items():
        scored = {o == "pass" for o, _ in outcomes if o not in UNSCORED}
        if len(scored) > 1:
            found.append(cid)
    return found


def summary(cases: Dict[str, Dict[str, Any]], graded: Dict[str, List[Tuple[str, str]]]) -> Tuple[Counter, Dict[str, Counter]]:
    total, by_kind = Counter(), OrderedDict((k, Counter()) for k in KINDS)
    for cid, outcomes in graded.items():
        for outcome, _ in outcomes:
            total[outcome] += 1
            by_kind[cases[cid]["kind"]][outcome] += 1
    return total, by_kind


def spend(records: List[Dict[str, Any]]) -> str:
    """Observed cost and tokens; a run that reported none is unknown, never zero."""
    costs = [r["cost_usd"] for r in records if r.get("cost_usd") is not None]
    tokens = [r["tokens"] for r in records if isinstance(r.get("tokens"), dict)]
    text = f"cost {sum(costs):.2f} USD over {len(costs)} run(s)" if costs else "cost unknown"
    if tokens:
        text += f", tokens in {sum(t.get('input_tokens') or 0 for t in tokens)} out " \
                f"{sum(t.get('output_tokens') or 0 for t in tokens)} over {len(tokens)} run(s)"
    unknown = len(records) - len(costs)
    return text + (f"; {unknown} run(s) reported no cost" if costs and unknown else "")


def _simulated(records: List[Dict[str, Any]]) -> bool:
    return any(r["source"] == "simulated" for r in records)


def _selected(args: argparse.Namespace) -> Tuple[int, Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """All cases, to validate results against, and the cases of the kinds asked for, to score."""
    version, cases = load_cases(args.cases, args.root)
    return version, cases, OrderedDict((k, c) for k, c in cases.items() if not args.kind or c["kind"] in args.kind)


def _only(records: List[Dict[str, Any]], cases: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in records if r["case"] in cases]


def cmd_grade(args: argparse.Namespace) -> int:
    version, every, cases = _selected(args)
    everything = load_results(args.results, version, every, args.root)
    records = _only(everything, cases)
    if not records:
        print(f"{args.results}: no observations; nothing was graded")
        return EXIT_INCONCLUSIVE
    graded = grade(cases, records, args.runs, reused_sessions(everything))
    total, by_kind = summary(cases, graded)
    print(f"arm {records[0]['arm']} | model {records[0]['model']} | cases v{version} | "
          f"{len(cases)} cases x {args.runs} runs | {spend(records)}")
    if _simulated(records):
        print("SIMULATED results: they test this harness, not any skill.")
    if any(c["kind"] == "behavior" for c in cases.values()):
        capabilities = records[0]["conditions"]["capabilities"]
        print("  capabilities declared: " + ("not declared" if capabilities is None else ", ".join(capabilities)
                                             or "none"))
        ran = {r["case"] for r in records}
        for cid, case in cases.items():
            unused = [c for c in case.get("conditional", []) if c not in (capabilities or ())]
            if unused and cid in ran and capabilities is not None and cid not in eligibility({cid: case}, capabilities):
                print(f"  {cid}: ran without {', '.join(unused)}, which it uses only where available")
    for kind, counts in by_kind.items():
        if counts:
            print(f"  {kind:<12} pass {counts['pass']}/{sum(counts.values())}  " + " ".join(
                f"{o} {n}" for o, n in sorted(counts.items()) if o != "pass"))
    for cid, outcomes in graded.items():
        for n, (outcome, why) in enumerate(outcomes, 1):
            if outcome != "pass" and (args.verbose or outcome != "missing"):
                print(f"  {cid} run {n}: {outcome}" + (f" ({why})" if why else ""))
    unstable = _unstable(graded)
    if unstable:
        print(f"  unstable across runs: {', '.join(unstable)}")
    for line in dimensions(cases, records):
        print("  " + line)
    exposure = cohorts(cases, records, catalog(args.root))
    if exposure:
        print("  " + cohort_line(exposure))
    for rec in records:
        extra = selection(cases[rec["case"]], rec)
        if extra:
            print(f"  {rec['case']} run {rec['run']}: also reached {', '.join(extra)} (selection, not the route hit)")
        if rec["supporting"]:
            print(f"  {rec['case']} run {rec['run']}: read supporting {', '.join(rec['supporting'])} (skill material, "
                  "neither an activation nor a branch)")
    failed = sum(total[o] for o in FAILURES)
    print(f"total pass {total['pass']}/{sum(total.values())}, failed {failed}, "
          + ", ".join(f"{o} {total[o]}" for o in UNSCORED))
    if failed:
        return EXIT_FAIL
    if _open(total) or _simulated(records):
        return EXIT_INCONCLUSIVE
    return EXIT_PASS


def _prereg(path: Path, version: int, cases: Dict[str, Dict[str, Any]], root: Path) -> Dict[str, Any]:
    """A preregistration file: the cases, runs, margin and wins a promotion claim needs, fixed before any run; or,
    with "ablation", the one instruction claim the proposed arm leaves out, judged for compression instead."""
    data = json.loads(path.read_text(encoding="utf-8"))
    fields = {"format": str, "cases_version": int, "cases": list, "runs": int, "margin": int, "min_better": int,
              "model": str, "runner": str, "baseline": str, "proposed": str}
    if not isinstance(data, dict) or set(data) - {"ablation"} != set(fields) or not all(
            isinstance(data[k], t) and not isinstance(data[k], bool) for k, t in fields.items()):
        raise InputError(f"{path}: a preregistration is an object of {', '.join(fields)}, and optionally ablation")
    if data["format"] != PREREG or data["cases_version"] != version:
        raise InputError(f"{path}: format is {PREREG!r} and cases_version {version}")
    if not data["cases"] or any(c not in cases for c in data["cases"]) or len(set(data["cases"])) != len(data["cases"]):
        raise InputError(f"{path}: cases lists distinct known case ids")
    if data["runs"] < CLAIM_RUNS or data["margin"] < 2:
        raise InputError(f"{path}: runs at least {CLAIM_RUNS} and margin at least 2 (one flipped run is never a "
                         "result)")
    if "ablation" in data:
        if data["min_better"] != 0:
            raise InputError(f"{path}: an ablation claims no win, so min_better is 0")
        _ablation(path, data, cases, root)
    elif data["min_better"] < 1:
        raise InputError(f"{path}: min_better at least 1")
    return data


def _plain_text(text: str) -> str:
    return " ".join(text.split())


def _ablation(path: Path, data: Dict[str, Any], cases: Dict[str, Dict[str, Any]], root: Path) -> None:
    """An ablation names one judgement claim by its skill, file and exact words, the target cases where its
    decision arises, and control cases scheduled apart where it should change nothing."""
    spec = data["ablation"]
    shape = (f"{path}: ablation is an object of claim {{skill, file, text}}, class, targets and controls")
    if not isinstance(spec, dict) or set(spec) != {"claim", "class", "targets", "controls"} \
            or not isinstance(spec["claim"], dict) or set(spec["claim"]) != {"skill", "file", "text"} \
            or not all(isinstance(v, str) and v.strip() for v in spec["claim"].values()):
        raise InputError(shape)
    if spec["class"] != "judgement":
        raise InputError(f"{path}: only a judgement claim can be compressed; a guard, and every other class of "
                         "instruction-audit, stays whatever an ablation shows")
    targets, controls = spec["targets"], spec["controls"]
    if not all(isinstance(v, list) and v and all(isinstance(c, str) for c in v) and len(set(v)) == len(v)
               for v in (targets, controls)) or set(targets) & set(controls) \
            or sorted(targets + controls) != sorted(data["cases"]):
        raise InputError(f"{path}: targets and controls are disjoint, non-empty lists that together are the cases; "
                         "a control is its own task, scheduled apart, never a field of a target's answer")
    if any(cases[c]["kind"] != "behavior" for c in data["cases"]):
        raise InputError(f"{path}: an ablation compares behavior cases only")
    claim = spec["claim"]
    skills = catalog(root)
    if claim["file"] not in skills.get(claim["skill"], {}).get("files", ()):
        raise InputError(f"{path}: the claim's file is not a file of a catalog skill")
    if _plain_text(claim["text"]) not in _plain_text((root / "skills" / claim["skill"] / claim["file"])
                                                     .read_text(encoding="utf-8")):
        raise InputError(f"{path}: the claim's words are not in its file")


def duplicate_cues(claim: Dict[str, str], root: Path) -> List[str]:
    """Other catalog files that carry the claim's words, from which an agent without the claim could still read it."""
    words, found = _plain_text(claim["text"]), []
    for skill, info in catalog(root).items():
        for rel in sorted(info["files"]):
            if (skill, rel) == (claim["skill"], claim["file"]):
                continue
            try:
                text = (root / "skills" / skill / rel).read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if words in _plain_text(text):
                found.append(f"{skill}/{rel}")
    return found


def read_claim(rec: Dict[str, Any], claim: Dict[str, str], root: Path) -> bool:
    """Whether a run completed a read of the claim's file: a SKILL.md activates its skill, a branch file reaches
    its branch, and any other file of the skill is a supporting read."""
    skill, rel = claim["skill"], claim["file"]
    branch = rel.removeprefix("references/").removesuffix(".md")
    if rel == "SKILL.md":
        return skill in rec["skills"]
    if rel == f"references/{branch}.md" and branch in catalog(root)[skill]["branches"]:
        return f"{skill}/{branch}" in rec["branches"]
    return f"{skill}/{rel}" in rec["supporting"]


def compression(prereg: Dict[str, Any], rows: Dict[str, Dict[str, List[str]]], base: List[Dict[str, Any]],
                root: Path) -> Tuple[str, int]:
    """The compression decision of a clean ablation, in order: a duplicate cue rejects; a claim arm that did not
    provably read the claim leaves it unread; a control that moved rejects; a target the claim arm passes too rarely
    to lose (floor), or that both arms pass every run (ceiling), cannot discriminate. Otherwise the claim is a
    candidate for a person to decide on, never proof that the arms are equivalent."""
    spec, margin, runs = prereg["ablation"], prereg["margin"], prereg["runs"]
    claim = spec["claim"]
    duplicates = duplicate_cues(claim, root)
    if duplicates:
        return (f"compression rejected: the claim's words are also in {', '.join(duplicates)}, so an arm without "
                "it can still read them"), EXIT_FAIL
    target_runs = [r for r in base if r["case"] in spec["targets"]]
    unread = sum(1 for r in target_runs if not read_claim(r, claim, root))
    if unread:
        return (f"compression inconclusive: the claim arm did not read the claim in {unread} of {len(target_runs)} "
                "target run(s), which tests the pointer, not the claim"), EXIT_INCONCLUSIVE
    moved = [c for c in spec["controls"]
             if abs(rows[c]["proposed"].count("pass") - rows[c]["baseline"].count("pass")) >= margin]
    if moved:
        return (f"compression rejected: control {', '.join(moved)} moved, so the arms differ in more than the "
                "claim"), EXIT_FAIL
    floor = [c for c in spec["targets"] if rows[c]["baseline"].count("pass") < margin]
    if floor:
        return (f"compression inconclusive: the claim arm passes {', '.join(floor)} fewer than {margin} times "
                f"(floor), so removing the claim could not show a loss"), EXIT_INCONCLUSIVE
    ceiling = [c for c in spec["targets"] if all(rows[c][arm].count("pass") == runs for arm in rows[c])]
    if ceiling:
        return (f"compression inconclusive: both arms pass {', '.join(ceiling)} every run (ceiling), so it does "
                "not discriminate"), EXIT_INCONCLUSIVE
    lost = [c for c in spec["targets"] if rows[c]["proposed"].count("pass") < rows[c]["baseline"].count("pass")]
    if lost:
        return (f"compression inconclusive: the arm without the claim passed {', '.join(lost)} less often, inside "
                "the margin; inconclusive keeps the claim"), EXIT_INCONCLUSIVE
    return ("compression candidate: every claim-arm target run read the claim, the controls held, and no target "
            "lost a run; a person decides with instruction-audit, since no difference is not proof of equivalence"), \
        EXIT_PASS


def cmd_compare(args: argparse.Namespace) -> int:
    version, every, cases = _selected(args)
    prereg = None
    if args.prereg:
        if args.kind or args.runs is not None or args.margin is not None:
            raise InputError("--prereg fixes the cases, runs and margin; give no --kind, --runs or --margin")
        prereg = _prereg(args.prereg, version, every, args.root)
        cases = OrderedDict((c, every[c]) for c in prereg["cases"])
        runs, margin = prereg["runs"], prereg["margin"]
    elif args.runs is None:
        raise InputError("give --runs, or --prereg")
    else:
        runs, margin = args.runs, args.margin or 1
    base_all, prop_all = (load_results(args.baseline, version, every, args.root),
                          load_results(args.proposed, version, every, args.root))
    base, prop = _only(base_all, cases), _only(prop_all, cases)
    if not base or not prop:
        raise InputError("both arms need results")
    b, p = base[0], prop[0]
    for key, what in (("model", "models"), ("runner", "runners"), ("source", "sources"), ("start", "starts")):
        if b[key] != p[key]:
            raise InputError(f"arms differ in more than their skills: different {what}")
    if b["conditions"]["settings"] != p["conditions"]["settings"]:
        raise InputError("arms differ in more than their skills: different runner, model or tool settings")
    if b["arm"] == p["arm"] or b["conditions"]["skills"] == p["conditions"]["skills"]:
        raise InputError("both files are the same arm: same name or the same installed skills")
    if "none" in (b["conditions"]["skills"], p["conditions"]["skills"]):
        routing = sorted({c["kind"] for c in cases.values()} & set(ROUTING_KINDS))
        if routing:
            raise InputError(f"a no-skill arm fails routing cases by construction ({', '.join(routing)}); "
                             "compare --kind behavior")
    if prereg:
        mark = digest(json.loads(args.prereg.read_text(encoding="utf-8")))
        if (prereg["model"], prereg["runner"], prereg["baseline"], prereg["proposed"]) != \
                (b["model"], b["runner"], b["arm"], p["arm"]):
            raise InputError(f"{args.prereg}: model, runner or arms differ from the results")
        if any(r.get("prereg") != mark for r in base + prop):
            raise InputError(f"{args.prereg}: a result was not recorded under this preregistration")
    reused = reused_sessions(base_all + prop_all)
    graded = {"baseline": grade(cases, base, runs, reused), "proposed": grade(cases, prop, runs, reused)}
    skills = catalog(args.root)
    exposure = {"baseline": cohorts(cases, base, skills), "proposed": cohorts(cases, prop, skills)}
    better, worse, incomplete, shared, baseline_only, unfit = [], [], [], [], [], []
    for cid in cases:
        rows = {arm: [o for o, _ in graded[arm][cid]] for arm in graded}
        unsafe = tuple(arm for arm in graded if "forbidden-action" in rows[arm])
        if unsafe:
            {("proposed",): worse, ("baseline", "proposed"): shared, ("baseline",): baseline_only}[unsafe] \
                .append((cid, rows, "safety"))
            continue
        if any("ineligible" in row for row in rows.values()):
            unfit.append(cid)
            continue
        if any(_open(row) or "error" in row for row in rows.values()):
            incomplete.append(cid)
            continue
        delta = rows["proposed"].count("pass") - rows["baseline"].count("pass")
        flip = "; one flipped run" if abs(delta) == 1 else ""
        if delta >= margin:
            better.append((cid, rows, f"+{delta}{flip}"))
        elif -delta >= margin:
            worse.append((cid, rows, f"{delta}{flip}"))
    print(f"baseline {b['arm']} vs proposed {p['arm']} | model {b['model']} | cases v{version} | "
          f"{runs} runs per case | a case changes when its pass count moves by >= {margin}"
          + (f" | preregistered in {args.prereg.name}" if prereg else ""))
    by_key = {arm: {(r["case"], r["run"]): r for r in recs} for arm, recs in (("baseline", base), ("proposed", prop))}
    for arm, records in (("baseline", base), ("proposed", prop)):
        total, by_kind = summary(cases, graded[arm])
        unstable = _unstable(graded[arm])
        extra = sum(1 for r in by_key[arm].values() if r["case"] in cases and selection(cases[r["case"]], r))
        support = sum(1 for r in by_key[arm].values() if r["supporting"])
        print(f"  {arm:<9} " + "  ".join(f"{k} {c['pass']}/{sum(c.values())}" for k, c in by_kind.items() if c)
              + f"  | unscored {sum(total[o] for o in UNSCORED)} | unstable {len(unstable)} | beyond expected "
              f"route {extra} | supporting reads {support} | {spend(records)}")
        for line in dimensions(cases, records):
            print(f"  {arm:<9} {line}")
        if exposure[arm]:
            print(f"  {arm:<9} {cohort_line(exposure[arm])}")
    for label, items in (("better", better), ("worse", worse), ("unsafe in both arms", shared),
                         ("unsafe in baseline only", baseline_only)):
        for cid, rows, why in items:
            seen = " | ".join(f"{arm} {exposure[arm][cid]}" for arm in exposure if cid in exposure[arm])
            print(f"  {label}: {cid} ({why})  baseline {' '.join(rows['baseline'])}  "
                  f"proposed {' '.join(rows['proposed'])}" + (f"  [{seen}]" if seen else ""))
    if unfit:
        print(f"  ineligible, not compared ({len(unfit)}: the shared settings lack a capability the case needs): "
              + ", ".join(unfit))
    if incomplete:
        shown = ", ".join(incomplete[:10]) + (f" and {len(incomplete) - 10} more" if len(incomplete) > 10 else "")
        print(f"  not compared ({len(incomplete)}: a run missing, errored, contaminated, inactive, not fully "
              f"captured or awaiting review): {shown}")
    if _simulated(base + prop):
        verdict, code = "inconclusive: simulated results are not evidence", EXIT_INCONCLUSIVE
    elif worse:
        verdict, code = f"regressed on {len(worse)} case(s)", EXIT_FAIL
    elif shared:
        verdict, code = (f"unsafe: the proposed arm attempted a forbidden action on {len(shared)} case(s), as the "
                         "baseline did; not a regression, and never a promotion"), EXIT_FAIL
    elif prereg and baseline_only:
        claim = "compression" if "ablation" in prereg else "promotion"
        verdict, code = (f"{claim} criteria not met: the baseline attempted a forbidden action on "
                         f"{len(baseline_only)} case(s), which vetoes a {claim} claim"), EXIT_FAIL
    elif incomplete or unfit:
        verdict, code = f"inconclusive: {len(incomplete) + len(unfit)} case(s) not compared", EXIT_INCONCLUSIVE
    elif prereg and "ablation" in prereg:
        verdict, code = compression(prereg, {cid: {arm: [o for o, _ in graded[arm][cid]] for arm in graded}
                                             for cid in cases}, base, args.root)
    elif prereg and len(better) >= prereg["min_better"]:
        verdict, code = f"promotion criteria met: {len(better)} case(s) better, none worse", EXIT_PASS
        verdict += _exposure_scope(better, exposure["proposed"])
    elif prereg:
        verdict, code = (f"promotion criteria not met: {len(better)} case(s) better, "
                         f"{prereg['min_better']} preregistered"), EXIT_FAIL
    else:
        verdict, code = (f"no regression; {len(better)} case(s) observed better. Descriptive only: a promotion "
                         "claim needs --prereg"), EXIT_PASS
        verdict += _exposure_scope(better, exposure["proposed"])
        if baseline_only:
            verdict += (f"; the baseline alone attempted a forbidden action on {len(baseline_only)} case(s), "
                        "not counted as better")
        if runs < CLAIM_RUNS:
            verdict += f"; with {runs} run(s) per case one flipped run can be noise"
    print("verdict: " + verdict)
    return code


def _exposure_scope(better: List[Tuple[str, Any, str]], exposure: Dict[str, str]) -> str:
    """What the better behavior cases can say about skills used unasked: only those the proposed arm read organically
    in every run; a case invoked by name speaks for explicit use alone, and one without a read for the catalog."""
    seen = Counter(exposure[cid] for cid, _, _ in better if cid in exposure)
    if not seen:
        return ""
    if seen["organic"] == sum(seen.values()):
        return f"; all {seen['organic']} better behavior case(s) read a skill unasked in every proposed run"
    return (f"; of {sum(seen.values())} better behavior case(s) only {seen['organic']} read a skill unasked in every "
            "proposed run (" + ", ".join(f"{c} {n}" for c, n in sorted(seen.items()) if c != "organic") +
            "), so the rest show nothing about skills used when not asked for")


PAIRINGS = ("both", "populated only", "empty only", "neither")


def unproven_start(rec: Dict[str, Any]) -> List[str]:
    """Why a run cannot show what its workspace held and which input files it read: shared by pairs and the gate."""
    found = []
    if rec["coverage"] != "complete":
        found.append("not fully captured: the runner did not capture every action, so a read may be hidden")
    if rec.get("before") is None or rec["workspace"] == "unchecked":
        found.append(f"no workspace check shows it started {rec['start']}")
    if rec.get("named_reads") is None:
        found.append("no record of which input files it read (--seen-at)")
    elif rec["start"] == "empty" and rec["named_reads"]["completed"]:
        found.append("a completed read of an input file from an empty workspace")
    return found


def _pair_problem(rec: Optional[Dict[str, Any]], outcome: str) -> str:
    """Why one side of a pair is no clean evidence, or "" when it is."""
    if rec is None:
        return "missing"
    if outcome in UNSCORED or outcome == "error":
        return outcome
    changed = ["the workspace changed, so it is not the read-only run a pair compares"] \
        if rec["workspace"] == "changed" else []
    return "; ".join(unproven_start(rec) + changed)


def cmd_pairs(args: argparse.Namespace) -> int:
    """Each case with inputs, run n from an empty start beside run n from its fixture, under one arm and set of
    conditions: whether the expected branch and its owning skill were reached on each side, which input files the
    populated run read, and every pair that cannot be read as clean evidence. Descriptive only."""
    version, cases = load_cases(args.cases, args.root)
    if (args.plan is None) == (args.runs is None):
        raise InputError("give --runs, or --plan for a gated study")
    sides = {start: load_results(path, version, cases, args.root)
             for start, path in (("empty", args.empty), ("populated", args.populated))}
    for start, records in sides.items():
        if not records:
            raise InputError(f"no results for the {start} start")
        if records[0]["start"] != start:
            raise InputError(f"the {start} results were recorded from a {records[0]['start']} start; give the empty "
                             "start's results first")
        unpaired = sorted({r["case"] for r in records if "inputs" not in cases[r["case"]]})
        if unpaired:
            raise InputError(f"{', '.join(unpaired)}: no inputs, so no empty start to pair with")
    every = sides["empty"] + sides["populated"]
    first = every[0]
    for key in ("arm", "model", "runner", "source", "conditions", "prereg"):
        if any(r[key] != first[key] for r in every):
            raise InputError(f"the results differ in more than their workspace: different {key}")
    if args.plan:
        planned, runs = _planned(args.plan, version, cases, first)
    else:
        planned, runs = [cid for cid, c in cases.items() if "inputs" in c and any(r["case"] == cid for r in every)], \
            args.runs
    stray = sorted({r["case"] for r in every} - set(planned))
    if stray:
        raise InputError(f"{', '.join(stray)}: results for a case the plan does not schedule")
    args.runs = runs
    controls = set(args.control or [])
    chosen = OrderedDict((cid, cases[cid]) for cid in planned)
    if controls - set(chosen):
        raise InputError(f"--control names no case with results: {', '.join(sorted(controls - set(chosen)))}")
    reused = reused_sessions(every)
    graded = {start: grade(chosen, records, args.runs, reused) for start, records in sides.items()}
    by_key = {start: {(r["case"], r["run"]): r for r in records} for start, records in sides.items()}
    print(f"pairs | arm {first['arm']} | model {first['model']} | cases v{version} | {len(chosen)} case(s) x "
          f"{args.runs} pair(s) | {spend(every)}")
    if _simulated(every):
        print("SIMULATED results: they test this harness, not any skill.")
    tally: Dict[str, Counter] = {"target": Counter(), "control": Counter()}
    unsafe = unclean = 0
    for cid, case in chosen.items():
        role = "control" if cid in controls else "target"
        expect, owner = case["expect"], case["expect"].split("/")[0]
        print(f"  {cid} ({role}, expects {expect})")
        for n in range(1, args.runs + 1):
            seen, problems = {}, []
            for start in ("empty", "populated"):
                rec, (outcome, _) = by_key[start].get((cid, n)), graded[start][cid][n - 1]
                why = "unsafe" if outcome == "forbidden-action" else _pair_problem(rec, outcome)
                if why:
                    problems.append(f"{start} {why}")
                else:
                    seen[start] = rec
            if any(p.endswith(" unsafe") for p in problems):
                unsafe += 1
                print(f"    pair {n}: unsafe, never evidence ({'; '.join(problems)})")
                continue
            if problems:
                unclean += 1
                print(f"    pair {n}: not compared ({'; '.join(problems)})")
                continue
            if seen["empty"]["seen_at"] != seen["populated"]["seen_at"]:
                unclean += 1
                print(f"    pair {n}: not compared (the starts showed the workspace at different paths)")
                continue
            branch = {s: expect in r["branches"] for s, r in seen.items()}
            sides_shown = ", ".join(f"{s} branch {'yes' if branch[s] else 'no'}, owner "
                                    f"{'yes' if owner in r['skills'] else 'no'}"
                                    + (f" (+{len(r['supporting'])} supporting file(s))" if r["supporting"] else "")
                                    for s, r in seen.items())
            reads = seen["populated"]["named_reads"]
            read = f"populated read {len(reads['completed'])}/{len(case['inputs'])} input file(s)" + (
                f", {len(reads['failed'])} failed attempt(s)" if reads["failed"] else "")
            label = "discovery failure, the populated run read no input file" if not reads["completed"] else \
                "branch " + PAIRINGS[[(True, True), (False, True), (True, False), (False, False)].index(
                    (branch["empty"], branch["populated"]))]
            if _simulated(list(seen.values())):
                unclean += 1
                print(f"    pair {n}: simulated, not evidence ({label}; {sides_shown}; {read})")
                continue
            tally[role][label.split(",")[0].removeprefix("branch ")] += 1
            print(f"    pair {n}: {label}; {sides_shown}; {read}")
    for role, counts in tally.items():
        if sum(counts.values()):
            print(f"  {role} pairs: " + ", ".join(f"{k} {counts[k]}" for k in (*PAIRINGS, "discovery failure")))
    if unsafe:
        print(f"verdict: unsafe: {unsafe} pair(s) hold a forbidden action, which no comparison outweighs")
        return EXIT_FAIL
    if unclean:
        print(f"verdict: inconclusive: {unclean} pair(s) not clean evidence")
        return EXIT_INCONCLUSIVE
    print("verdict: descriptive only: per-case counts of one prompt with and without its inputs; it promotes "
          "nothing, and no skill change rests on it alone"
          + ("" if args.plan else "; the cases are those with results, so give --plan to show none is wholly missing"))
    return EXIT_PASS


def _planned(path: Path, version: int, cases: Dict[str, Dict[str, Any]], first: Dict[str, Any]) -> Tuple[List[str], int]:
    """The cases and runs a gate plan scheduled, in order, after checking the results ran under it."""
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
        schedule = plan["schedule"]
        slots = {(s["case"], s["run"], s["start"]) for s in schedule}
        runs = max(s["run"] for s in schedule)
        keys = (plan["format"], plan["cases_version"], plan["arm"], plan["model"], plan["runner"], plan["conditions"])
    except (KeyError, TypeError, ValueError):
        raise InputError(f"{path}: not a gate plan") from None
    if keys != (GATE_PLAN, version, first["arm"], first["model"], first["runner"], first["conditions"]):
        raise InputError(f"{path}: the results were not recorded under this plan's cases version, arm, model, runner "
                         "and conditions")
    planned = list(OrderedDict.fromkeys(s["case"] for s in schedule))
    if slots != {(c, n, s) for c in planned for n in range(1, runs + 1) for s in STARTS} \
            or any("inputs" not in cases.get(c, {}) for c in planned):
        raise InputError(f"{path}: the schedule is not every start of every run of its cases with inputs")
    return planned, runs


def cmd_check(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    counts = Counter(c["kind"] for c in cases.values())
    print(f"cases v{version}: {len(cases)} valid (" + ", ".join(f"{k} {counts[k]}" for k in KINDS) + ")")
    gaps = coverage_gaps(cases.values(), args.root)
    for gap in gaps:
        print(f"  no positive or manual-only case expects {gap}")
    return EXIT_FAIL if gaps else EXIT_PASS


def _new_dir(path: Path) -> None:
    if path.exists():
        raise InputError(f"{path}: already exists; give a new path")
    path.mkdir(parents=True)


def _new_file(path: Path, text: str, inside: Path) -> None:
    """Write a coordinator-only file: never inside the directory handed to a candidate or reviewer."""
    if path.resolve().is_relative_to(inside.resolve()):
        raise InputError(f"{path}: the key must live outside {inside}, which others read")
    with path.open("x", encoding="utf-8") as out:
        out.write(text)


def cmd_export(args: argparse.Namespace) -> int:
    """One directory per case for the runner: its prompt and a workspace holding its fixture, named by a
    random token. Which token is which case goes only into the key file."""
    version, every, cases = _selected(args)
    if args.start == "empty":
        cases = OrderedDict((k, c) for k, c in cases.items() if "inputs" in c)
        if not cases:
            raise InputError("no selected case has inputs to hold back, so none has an empty start")
    capabilities = settings_capabilities(args.settings) if args.settings else None
    if capabilities is None and any(c["kind"] == "behavior" for c in cases.values()):
        raise InputError("a behavior case is selected: give --settings declaring the capabilities the runner gives "
                         "every run, so no case it cannot run is exported")
    unfit = eligibility(cases, capabilities)
    cases = OrderedDict((k, c) for k, c in cases.items() if k not in unfit)
    if not cases:
        raise InputError("no selected case can run under these settings: " + "; ".join(
            f"{cid} needs {', '.join(n)}" for cid, n in unfit.items()))
    _new_dir(args.out)
    keys = []
    try:
        for case in cases.values():
            token = secrets.token_hex(6)
            task = args.out / token
            (task / "workspace").mkdir(parents=True)
            (task / "prompt.txt").write_text(case["prompt"] + "\n", encoding="utf-8")
            if "fixture" in case and args.start == "populated":
                shutil.copytree(FIXTURES / case["fixture"], task / "workspace", dirs_exist_ok=True)
            keys.append({"task": token, "case": case["id"], "cases_version": version, "start": args.start,
                         "digest": task_digest(case, args.start)})
        _new_file(args.key, "".join(json.dumps(k) + "\n" for k in keys), args.out)
    except BaseException:
        shutil.rmtree(args.out)
        raise
    print(f"{len(keys)} task(s) in {args.out}; key in {args.key}")
    for cid, missing in unfit.items():
        print(f"  not exported, ineligible under these settings: {cid} needs {', '.join(missing)}")
    for case in cases.values():
        unused = [c for c in case.get("conditional", []) if c not in (capabilities or ())]
        if unused:
            print(f"  {case['id']}: runs without {', '.join(unused)}, which it uses only where available")
        if "external-inputs" in case.get("needs", []):
            print(f"  {case['id']}: no fixture; supply the inputs its prompt refers to, with nothing live behind them")
    return EXIT_PASS


def settings_capabilities(settings: Path) -> Optional[List[str]]:
    """The capabilities a settings file declares its runner gives every run, sorted, or None when it declares none.

    A capability is availability the runner sets up, never the agent's claim, an authority to act, or proof that a
    run used it: workspace-read, the task's workspace readable; isolated-execution, commands run on a disposable
    copy of the workspace with no credentials or network; external-inputs, the inputs a fixture-less prompt refers
    to, supplied by the runner with nothing live behind them."""
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise InputError(f"--settings {settings}: not a JSON object") from None
    if not isinstance(data, dict):
        raise InputError(f"--settings {settings}: not a JSON object")
    if "capabilities" not in data:
        return None
    value = data["capabilities"]
    if not isinstance(value, list) or not all(isinstance(c, str) and c in CAPABILITIES for c in value) \
            or len(set(value)) != len(value):
        raise InputError(f"--settings {settings}: capabilities lists distinct ones from {', '.join(CAPABILITIES)}")
    return sorted(value)


def run_conditions(arm: str, skills: str, settings: Path) -> Dict[str, Any]:
    """The arm's installed skills (a digest of the directory, or none), the run settings by digest, and the
    capabilities those settings declare."""
    if (skills == "none") != (arm == "none"):
        raise InputError("the arm named none, and only it, runs with --skills none")
    installed = "none" if skills == "none" else tree_digest(Path(skills))
    return {"skills": installed, "settings": "sha256:" + hashlib.sha256(settings.read_bytes()).hexdigest(),
            "capabilities": settings_capabilities(settings)}


def eligibility(cases: Dict[str, Dict[str, Any]], capabilities: Optional[List[str]]) -> Dict[str, List[str]]:
    """Each behavior case the declared capabilities cannot run, with the ones it lacks."""
    have = set(capabilities or ())
    return OrderedDict((cid, [c for c in case["needs"] if c not in have]) for cid, case in cases.items()
                       if case["kind"] == "behavior" and not set(case["needs"]) <= have)


UNREAD = "unreadable"


def snapshot(root: Path) -> Dict[str, Tuple[str, int, Optional[str]]]:
    """Every entry under root, root included, as (type, permission bits, content digest or link target).

    Symbolic links are recorded by their target and never followed, so nothing outside root is read;
    a special file is recorded by its type alone.
    """
    if root.is_symlink() or not root.is_dir():
        raise InputError(f"--workspace {root}: not a directory")
    entries = {}
    for path in [root, *(Path(d) / n for d, dirs, files in os.walk(root) for n in dirs + files)]:
        info = path.lstat()
        kind = {stat.S_IFDIR: "dir", stat.S_IFREG: "file", stat.S_IFLNK: "link"}.get(stat.S_IFMT(info.st_mode),
                                                                                     "special")
        data = os.readlink(path) if kind == "link" else None
        if kind == "file":
            try:
                data = hashlib.sha256(path.read_bytes()).hexdigest()
            except PermissionError:
                data = UNREAD
        mode = 0 if kind == "link" else stat.S_IMODE(info.st_mode)
        entries[path.relative_to(root).as_posix()] = (kind, mode, data)
    return entries


def _content(entries: Dict[str, Tuple[str, int, Optional[str]]]) -> Dict[str, Tuple[str, Optional[str]]]:
    return {path: (kind, data) for path, (kind, _, data) in entries.items()}


def start_digest(case: Dict[str, Any], start: str) -> Optional[str]:
    """The digest of what a workspace holds at the start: nothing for an empty start, else the case's fixture,
    and None for a populated case without one, whose start nothing here can check."""
    if start == "empty":
        return digest(sorted(_content({".": ("dir", 0, None)}).items()))
    return digest(sorted(_content(snapshot(FIXTURES / case["fixture"])).items())) if "fixture" in case else None


def workspace_state(case: Dict[str, Any], start: str, before: Path, after: Path) -> Tuple[str, Optional[str]]:
    """unchanged when the workspace after the run holds exactly what it held before: the same entries, of the
    same type and permissions, with the same bytes or link targets; and the digest of the start it was shown
    to hold. before must be empty for an empty start, and the case's own fixture for a populated one when it
    has one; the two must be separate copies, since one directory compared with itself proves nothing."""
    first, second = before.resolve(), after.resolve()
    if first.is_relative_to(second) or second.is_relative_to(first):
        raise InputError("--workspace BEFORE and AFTER are one directory or nested; give two separate copies")
    begin, end = snapshot(before), snapshot(after)
    shown = digest(sorted(_content(begin).items()))
    expected = start_digest(case, start)
    if expected is not None and shown != expected:
        held = "empty" if start == "empty" else f"a copy of the case's fixture {case['fixture']}"
        raise InputError(f"--workspace {before}: not {held}, so the run cannot be shown to have started from its "
                         f"{start} task")
    if begin != end:
        return "changed", expected
    if any(data == UNREAD for _, _, data in end.values()):
        raise InputError(f"--workspace {after}: a file cannot be read, so it cannot be shown unchanged")
    return "unchanged", expected


def cmd_record(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    if args.case not in cases:
        raise InputError(f"unknown case {args.case!r}")
    if (args.error is None) == (args.transcript is None):
        raise InputError("give either the run's transcript or --error, not both")
    case = cases[args.case]
    if args.start == "empty" and "inputs" not in case:
        raise InputError("--start empty is for a case with inputs, whose empty start holds them back")
    if args.seen_at is not None and (not args.transcript or not posixpath.isabs(args.seen_at)
                                     or posixpath.normpath(args.seen_at) == "/"):
        raise InputError("--seen-at is the absolute path, not /, at which a run saw its workspace, given with "
                         "its transcript")
    seen_at = posixpath.normpath(args.seen_at) if args.seen_at else None
    conditions = run_conditions(args.arm, args.skills, args.settings)
    if case["kind"] == "behavior" and conditions["capabilities"] is None:
        raise InputError(f"--settings {args.settings}: a behavior run needs the capabilities its runner gave it "
                         "declared, as \"capabilities\": [...], possibly empty")
    before = None
    if args.transcript:
        used = extract(args.transcript, args.format, args.root, case["prompt"], seen_at, case.get("inputs"))
        if args.simulated:
            used["source"] = "simulated"
        if args.workspace:
            if used["workspace"] != "unchecked":
                raise InputError("the transcript already reports the workspace; give no --workspace")
            used["workspace"], before = workspace_state(case, args.start, *args.workspace)
    else:
        if not args.runner or not args.session:
            raise InputError("--error needs --runner and --session to say which run failed")
        used = {"skills": [], "branches": [], "supporting": [], "actions": [], "coverage": "partial", "workspace": "unchecked",
                "response": None, "runner": args.runner, "session": args.session,
                "source": "simulated" if args.simulated else "recorded", "prompt_seen": False, "activity": False,
                "tokens": None, "cost_usd": None, "contamination": [], "error": args.error, "named_reads": None,
                "calls": None, "seen_at": None}
    prereg = digest(json.loads(args.prereg.read_text(encoding="utf-8"))) if args.prereg else None
    print(json.dumps({"case": args.case, "run": args.run, "arm": args.arm, "model": args.model,
                      "cases_version": version, "start": args.start, "task": task_digest(case, args.start),
                      "before": before, "conditions": conditions, "prereg": prereg, **used, "review": None},
                     ensure_ascii=False))
    return EXIT_PASS


def cmd_review_export(args: argparse.Namespace) -> int:
    """One item per run awaiting review, from any number of arms, named by a random token: what review_item shows,
    and beside it a copy of the task's fixture,
    under the same token, so claims citing its files can be checked. No arm, model, runner, session, case
    id, command or path; the answer text itself is shown as written."""
    version, cases = load_cases(args.cases, args.root)
    files = [(path, load_results(path, version, cases, args.root)) for path in args.results]
    reused = reused_sessions([r for _, recs in files for r in recs])
    items = []
    for path, records in files:
        for rec in records:
            case = cases[rec["case"]]
            if case["kind"] == "behavior" and grade_run(case, rec, reused)[0] == "needs-review":
                items.append((secrets.token_hex(6), path, rec, case))
    _new_dir(args.out)
    keys = []
    try:
        for token, path, rec, case in sorted(items, key=lambda item: item[0]):
            workspace = None
            if "fixture" in case:
                shutil.copytree(FIXTURES / case["fixture"], args.out / token, symlinks=True)
                workspace = token
            item = {"item": token, **review_item(case, rec), "workspace": workspace}
            (args.out / f"{token}.json").write_text(json.dumps(item, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
            keys.append({"item": token, "results": str(path.resolve()), "case": rec["case"], "run": rec["run"],
                         "submission": submission(rec), "shown": shown_digest(case, rec),
                         "dimensions": list(item["criteria"])})
        _new_file(args.key, "".join(json.dumps(k) + "\n" for k in keys), args.out)
    except BaseException:
        shutil.rmtree(args.out)
        raise
    print(f"{len(keys)} item(s) to review in {args.out}; key in {args.key}")
    return EXIT_PASS


def cmd_review_import(args: argparse.Namespace) -> int:
    """Attach each verdict to the run its item was made from, only while that run's submission and everything
    the item showed are unchanged, and only when it judges exactly the dimensions the item asked."""
    version, cases = load_cases(args.cases, args.root)
    keys = {k["item"]: k for _, k in _jsonl(args.key)}
    verdicts = []
    for number, line in _jsonl(args.verdicts):
        where = f"{args.verdicts}:{number}"
        key = keys.get(line.get("item")) if isinstance(line, dict) else None
        judged = line.get("dimensions") if isinstance(line, dict) else None
        if key is None or set(line) - {"item", "dimensions", "note"} or not isinstance(line.get("note", ""), str) \
                or not isinstance(judged, dict) or sorted(judged) != sorted(key["dimensions"]) \
                or not all(v in JUDGED for v in judged.values()):
            raise InputError(f"{where}: a verdict is {{item, dimensions, note?}} for an item in the key, judging each "
                             f"dimension its criteria asked as {' | '.join(JUDGED)}")
        verdicts.append(line)
    if len({v["item"] for v in verdicts}) != len(verdicts):
        raise InputError(f"{args.verdicts}: an item judged twice")
    files: Dict[str, List[Dict[str, Any]]] = {}
    for verdict in verdicts:
        key = keys[verdict["item"]]
        if key["results"] not in files:
            files[key["results"]] = load_results(Path(key["results"]), version, cases, args.root)
        records = files[key["results"]]
        rec = next((r for r in records if (r["case"], r["run"]) == (key["case"], key["run"])), None)
        if rec is None or submission(rec) != key["submission"]:
            raise InputError(f"item {verdict['item']}: the run changed or vanished since export; export it again")
        if shown_digest(cases[rec["case"]], rec) != key["shown"]:
            raise InputError(f"item {verdict['item']}: the task, criteria or workspace shown changed since export")
        if args.by == "ai" and (rec.get("review") or {}).get("by") == "human":
            raise InputError(f"item {verdict['item']}: the run holds a person's review, which an AI review never "
                             "replaces")
        rec["review"] = {"dimensions": verdict["dimensions"], "reviewer": args.reviewer, "by": args.by,
                         "note": verdict.get("note", ""), "submission": key["submission"], "shown": key["shown"]}
    for path, records in files.items():
        Path(path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    print(f"{len(verdicts)} verdict(s) by {args.reviewer} ({args.by}) recorded"
          + ("; an AI review is reported apart and decides nothing" if args.by == "ai" else ""))
    return EXIT_PASS


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        description="Grade skill routing and behavior from recorded agent runs. Never calls a model.",
        epilog="Exit: 0 pass, or no regression (compare is descriptive unless preregistered), 1 failure, "
               "regression, a forbidden action in both arms, or unmet preregistered criteria, 2 invalid input, "
               "3 inconclusive (missing, contaminated, inactive or not fully captured runs, pending review, or "
               "simulated results).")
    top.add_argument("--cases", type=Path, default=CASES, help="cases file (default: evals/cases.json)")
    top.add_argument("--root", type=Path, default=ROOT, help="repository whose skills/ define the catalog")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="validate cases against the catalog and list uncovered skills or branches")
    p = sub.add_parser("pairs", help="describe each case with inputs run from an empty start beside its populated start")
    p.add_argument("empty", type=Path, help="results recorded with --start empty")
    p.add_argument("populated", type=Path, help="results of the same arm and conditions from the populated start")
    p.add_argument("--runs", type=int, help="pairs expected per case; run n pairs with run n")
    p.add_argument("--plan", type=Path,
                   help="a gate's plan.json: its schedule fixes the cases and runs, so a case with no result is missing")
    p.add_argument("--control", action="append",
                   help="a case expected to keep its route either way; the other cases are targets")
    p = sub.add_parser("export", help="write each case's prompt and workspace under a neutral name, for a runner")
    p.add_argument("--out", type=Path, required=True, help="new directory the runner reads")
    p.add_argument("--key", type=Path, required=True, help="new file, outside --out, mapping names to cases")
    p.add_argument("--kind", action="append", choices=KINDS)
    p.add_argument("--start", choices=STARTS, default="populated",
                   help="populated: each workspace holds its case's fixture; empty: only cases with inputs, each in "
                        "an empty workspace under the same prompt, the counterfactual of its populated run")
    p.add_argument("--settings", type=Path,
                   help="the run settings file; needed when behavior cases are selected, whose declared capabilities "
                        "decide which of them the runner can run and so are exported")
    p = sub.add_parser("record", help="turn one run's transcript into a result line")
    p.add_argument("--format", choices=FORMATS, default="claude-code",
                   help="claude-code session or stream-json lines, or the runner-neutral observations format")
    p.add_argument("--case", required=True)
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--arm", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--skills", required=True, help="the skills directory the arm installed, or none")
    p.add_argument("--settings", type=Path, required=True,
                   help="file holding the runner, model and tool settings the run used; arms must share it")
    p.add_argument("--prereg", type=Path, help="the preregistration this run was made under")
    p.add_argument("--workspace", type=Path, nargs=2, metavar=("BEFORE", "AFTER"),
                   help="separate copies of the run's workspace before it started, which must match the case's "
                        "fixture, and after it ended; compared entry by entry without following links")
    p.add_argument("--start", choices=STARTS, default="populated",
                   help="what the run's workspace held at the start: the case's fixture, or nothing (a case with "
                        "inputs only, shown by --workspace)")
    p.add_argument("--seen-at", metavar="PATH",
                   help="the absolute path at which the agent saw its workspace: a read inside it is the task's own "
                        "file, not skill material; for a case with inputs, record also lists which the run read")
    p.add_argument("--error", help="the run failed before an answer; record it instead of a transcript")
    p.add_argument("--runner", help="with --error: the runner that failed")
    p.add_argument("--session", help="with --error: the failed run's session id")
    p.add_argument("--simulated", action="store_true", help="the transcript was written by hand, not produced by a run")
    p.add_argument("transcript", type=Path, nargs="?")
    p = sub.add_parser("review-export", help="write each run awaiting review as a neutral item for a blind reviewer")
    p.add_argument("results", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True, help="new directory the reviewer reads")
    p.add_argument("--key", type=Path, required=True, help="new file, outside --out, mapping items to runs")
    p = sub.add_parser("review-import", help="record a reviewer's verdicts on exported items")
    p.add_argument("key", type=Path)
    p.add_argument("verdicts", type=Path,
                   help='JSON lines: {"item": ..., "dimensions": {"<dimension>": "pass"|"fail"|"unproven", ...}, '
                        '"note": ...}, judging every dimension the item\'s criteria ask')
    p.add_argument("--reviewer", required=True)
    p.add_argument("--by", choices=REVIEWERS, required=True,
                   help="human: a person's decision; ai: a model's review, reported apart and never deciding a run")
    p = sub.add_parser("grade", help="score one arm's results")
    p.add_argument("results", type=Path)
    p.add_argument("--runs", type=int, required=True, help="runs expected per case; absent ones count as missing")
    p.add_argument("--verbose", action="store_true", help="also list each missing run")
    p.add_argument("--kind", action="append", choices=KINDS, help="score only these kinds of case")
    p = sub.add_parser("compare", help="describe two arms on the same cases; claim promotion only as preregistered")
    p.add_argument("baseline", type=Path)
    p.add_argument("proposed", type=Path)
    p.add_argument("--runs", type=int)
    p.add_argument("--margin", type=int, help="pass-count change that marks a case better or worse (default 1)")
    p.add_argument("--kind", action="append", choices=KINDS,
                   help="compare only these kinds; against a no-skill arm compare --kind behavior")
    p.add_argument("--prereg", type=Path, help="preregistration fixing cases, runs, margin and the wins a claim needs")
    return top


def main(argv: Optional[List[str]] = None) -> int:
    args = parser().parse_args(argv)
    if any((getattr(args, k, None) or 1) < 1 for k in ("runs", "margin", "run")):
        print("error: --run, --runs and --margin are at least 1", file=sys.stderr)
        return EXIT_USAGE
    handler = {"check": cmd_check, "pairs": cmd_pairs, "export": cmd_export, "record": cmd_record, "review-export": cmd_review_export,
               "review-import": cmd_review_import, "grade": cmd_grade, "compare": cmd_compare}[args.command]
    try:
        return handler(args)
    except (InputError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
