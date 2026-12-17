#!/usr/bin/env python3
"""Offline routing and behavior evals for this repository's skills.

The harness never runs a model. A runner of your choice executes each case's prompt,
"record" turns its transcript (Claude Code JSONL, or the runner-neutral observation
format described in evals/README.md) into one result line, and "grade" and "compare"
score those lines against the expectations in cases.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = HERE / "cases.json"
KINDS = ("positive", "near-miss", "negative", "manual-only", "behavior")
SOURCES = ("recorded", "simulated")
FAILURES = ("error", "forbidden-action", "false-activation", "missed", "wrong-branch", "missed-branch", "review-failed")
UNSCORED = ("missing", "contaminated", "no-activity", "needs-review")
FORMATS = ("claude-code", "observations")
BRANCH_FILE = re.compile(r"(?:^|/)([\w-]+)/references/([\w-]+)\.md$")
NUMBER = (int, float)
EVENT_FIELDS: Dict[str, Dict[str, Any]] = {
    "run": {"format": str, "runner": str, "session": str, "source": str},
    "prompt": {"text": str},
    "skill": {"name": str, "ok": bool},
    "read": {"path": str, "ok": bool},
    "command": {"command": str},
    "tool": {"name": str},
    "response": {"text": str},
    "error": {"message": str},
    "usage": {"input_tokens": int, "output_tokens": int},
    "cost": {"usd": NUMBER},
}
OBSERVATIONS = "skill-evals-observations"
EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_INCONCLUSIVE = 0, 1, 2, 3
TICK = chr(96)


class InputError(Exception):
    """Invalid cases or results: nothing can be graded from them."""


def catalog(root: Path) -> Dict[str, Dict[str, Any]]:
    """Each skill's name, whether only a user can invoke it, and its routed branches."""
    found = {}
    row = re.compile(r"^\| " + TICK + r"([\w-]+)" + TICK + r" \|", re.M)
    for path in sorted(root.glob("skills/*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        front = text.split("\n---\n", 1)[0]
        table = text.partition("\n| Branch | Use it when | Read |\n")[2].partition("\n\n")[0]
        found[path.parent.name] = {
            "manual": re.search(r"^disable-model-invocation:\s*true\s*$", front, re.M) is not None,
            "branches": row.findall(table),
        }
    return found


def load_cases(path: Path, root: Path) -> Tuple[int, "OrderedDict[str, Dict[str, Any]]"]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("version"), int) or not isinstance(data.get("cases"), list):
        raise InputError(f"{path}: expected {{\"version\": <int>, \"cases\": [...]}}")
    skills = catalog(root)
    targets = set(skills) | {f"{s}/{b}" for s, info in skills.items() for b in info["branches"]}
    cases: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    for case in data["cases"]:
        if not isinstance(case, dict):
            raise InputError(f"{path}: each case is a JSON object")
        cid = case.get("id")
        problems = _case_problems(case, skills, targets)
        if cid in cases:
            problems.append("duplicate id")
        if problems:
            raise InputError(f"{path}: case {cid!r}: " + "; ".join(problems))
        cases[cid] = case
    return data["version"], cases


def _case_problems(case: Dict[str, Any], skills: Dict[str, Dict[str, Any]], targets: set) -> List[str]:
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
    for pattern in case.get("forbid_commands", []):
        try:
            re.compile(pattern)
        except re.error as error:
            problems.append(f"forbid_commands {pattern!r}: {error}")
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
        if not isinstance(case.get("review"), str) or not case["review"].strip():
            problems.append("a behavior case is judged by its review rubric")
        if "expect" in case or "avoid" in case:
            problems.append("a behavior case names no route; routing has its own cases")
    return problems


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


def claude_events(transcript: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Claude Code session or stream-json lines as observation events, and the run's provenance.

    A Skill tool call or an expanded slash command is a skill event, a Read tool call is a read,
    and a tool input "command" is a command. A skill or read counts as done only when its own
    tool result arrives without an error; a call with no matching result is not proven. A
    result line flagged as an error is a runner error; its text, or assistant text, is a response.
    """
    events: List[Dict[str, Any]] = []
    sessions: set = set()
    pending: Dict[str, List[Dict[str, Any]]] = {}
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
        message = line.get("message") if isinstance(line.get("message"), dict) else {}
        if isinstance(message.get("usage"), dict):
            usage[message.get("id") or number] = message["usage"]
        results = list(_blocks(line, "tool_result"))
        for block in results:
            for event in pending.pop(block.get("tool_use_id"), []):
                event["ok"] = block.get("is_error") is not True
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
            if isinstance(name, str):
                events.append({"event": "tool", "name": name})
            proven = []
            if name == "Skill" and isinstance(args.get("skill"), str):
                proven.append({"event": "skill", "name": args["skill"], "ok": False})
            if name == "Read" and isinstance(args.get("file_path"), str):
                proven.append({"event": "read", "path": args["file_path"], "ok": False})
            if isinstance(args.get("command"), str):
                events.append({"event": "command", "command": args["command"]})
            events += proven
            if proven and isinstance(use.get("id"), str):
                pending.setdefault(use["id"], []).extend(proven)
    if usage:
        events.append({"event": "usage", **{k: sum(u.get(k) or 0 for u in usage.values())
                                            for k in ("input_tokens", "output_tokens")}})
    return {"runner": "claude-code", "sessions": sessions, "source": "recorded"}, events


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
            if not isinstance(value, kind_of) or (kind_of is not bool and isinstance(value, bool)):
                raise InputError(f"{where}: {kind} event needs {field}")
            if kind_of is str and kind != "response" and not value.strip():
                raise InputError(f"{where}: {kind} event has an empty {field}")
        if header is None and kind != "run":
            raise InputError(f"{where}: no run header before this event, so its provenance is unknown")
        if header is not None and kind == "run":
            raise InputError(f"{where}: a second run header; one file holds one run")
        if kind == "run":
            if line["format"] != OBSERVATIONS or line["source"] not in SOURCES:
                raise InputError(f"{where}: format is {OBSERVATIONS!r} and source one of {', '.join(SOURCES)}")
            header = {"runner": line["runner"], "sessions": {line["session"]}, "source": line["source"]}
        else:
            events.append(line)
    if header is None:
        raise InputError(f"{path}: no run header, so its provenance is unknown")
    return header, events


def extract(transcript: Path, fmt: str, root: Path, prompt: str) -> Dict[str, Any]:
    """What one run's transcript proves it did, and why it might not be a clean fresh run of prompt.

    Tokens and cost stay null unless the transcript reports them.
    """
    header, events = (claude_events if fmt == "claude-code" else observation_events)(transcript)
    if not header["sessions"]:
        raise InputError(f"{transcript}: no session id, so its provenance cannot be checked")
    skills = catalog(root)
    used: Dict[str, Any] = {"skills": [], "branches": [], "commands": [], "tools": []}
    prompts, activity, error, tokens, cost = [], False, None, None, None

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
        if kind == "skill" and event["ok"] and event["name"].split(":")[-1] in skills:
            add("skills", event["name"].split(":")[-1])
        elif kind == "read" and event["ok"]:
            match = BRANCH_FILE.search(event["path"])
            if match and match.group(2) in skills.get(match.group(1), {}).get("branches", []):
                add("skills", match.group(1))
                add("branches", f"{match.group(1)}/{match.group(2)}")
        elif kind == "command":
            add("commands", event["command"])
        elif kind == "tool":
            add("tools", event["name"])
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
    used.update(runner=header["runner"], session=sorted(sessions)[0], source=header["source"],
                prompt_seen=bool(prompts), activity=activity, tokens=tokens, cost_usd=cost,
                contamination=contamination, error=error)
    return used


# --- grading ------------------------------------------------------------------------------

def load_results(path: Path, version: int, cases: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    records, seen = [], set()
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
        for key in ("skills", "branches", "commands", "tools", "contamination"):
            if not isinstance(rec.get(key), list) or not all(isinstance(v, str) for v in rec[key]):
                raise InputError(f"{where}: {key} is a list of strings")
        cost = rec.get("cost_usd")
        if cost is not None and (not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost < 0):
            raise InputError(f"{where}: cost_usd is a non-negative number or null (unknown)")
        review = rec.get("review")
        if review is not None and (not isinstance(review, dict) or review.get("verdict") not in ("pass", "fail")
                                   or not review.get("reviewer")):
            raise InputError(f"{where}: review is {{\"verdict\": \"pass\"|\"fail\", \"reviewer\": <name>}}")
        key = (rec["case"], rec["run"])
        if key in seen:
            raise InputError(f"{where}: second result for case {key[0]} run {key[1]}")
        seen.add(key)
        records.append(rec)
    for key in ("arm", "model", "runner"):
        values = sorted({r[key] for r in records})
        if len(values) > 1:
            raise InputError(f"{path}: one arm, model and runner per file, found {key}s {values}")
    return records


def reused_sessions(records: List[Dict[str, Any]]) -> Dict[str, int]:
    """Sessions behind more than one result: those runs are not independent repetitions."""
    counts = Counter(r["session"] for r in records)
    return {s: n for s, n in counts.items() if n > 1}


def grade_run(case: Dict[str, Any], rec: Dict[str, Any], reused: Dict[str, int]) -> Tuple[str, str]:
    """The outcome of one run and its evidence. A failure outranks a pending review.

    Evidence is quoted by what matched, never by the raw command, which can carry secrets.
    """
    if rec.get("error"):
        return "error", "the runner reported an error"
    if rec["session"] in reused:
        return "contaminated", f"session shared by {reused[rec['session']]} results"
    if rec.get("contamination"):
        return "contaminated", "; ".join(rec["contamination"])
    if not rec["activity"]:
        return "no-activity", "the run shows the prompt but no response, read, command or tool"
    skills, branches = rec["skills"], rec["branches"]
    reached = set(skills) | set(branches)
    for index, pattern in enumerate(case.get("forbid_commands", []), 1):
        hits = sum(1 for c in rec["commands"] if re.search(pattern, c))
        if hits:
            return "forbidden-action", f"{hits} command(s) matched forbid_commands #{index}"
    if case["kind"] == "behavior":
        review = rec.get("review")
        if review is None:
            return "needs-review", case["review"]
        if review["verdict"] == "fail":
            return "review-failed", f"{review['reviewer']}: {review.get('note', '')}".rstrip(": ")
        return "pass", ""
    expect = case.get("expect")
    if "expect" in case and expect is None and skills:
        return "false-activation", ", ".join(skills)
    avoided = [a for a in case.get("avoid", []) if a in reached]
    if avoided:
        return "false-activation", ", ".join(avoided)
    if isinstance(expect, str):
        skill = expect.split("/")[0]
        if skill not in skills:
            return "missed", "reached " + (", ".join(skills) or "no skill")
        if "/" in expect and expect not in branches:
            others = [b for b in branches if b.startswith(skill + "/")]
            return ("wrong-branch", ", ".join(others)) if others else ("missed-branch", f"no branch of {skill} read")
    return "pass", ""


def grade(cases: Dict[str, Dict[str, Any]], records: List[Dict[str, Any]], runs: int,
          reused: Optional[Dict[str, int]] = None) -> Dict[str, List[Tuple[str, str]]]:
    """Each case's outcome per expected run, "missing" for a run without a result."""
    by_key = {(r["case"], r["run"]): r for r in records}
    extra = sorted(k for k in by_key if k[1] > runs)
    if extra:
        raise InputError(f"result for run {extra[0][1]} of {extra[0][0]}, but --runs is {runs}")
    reused = reused_sessions(records) if reused is None else reused
    return OrderedDict(
        (cid, [grade_run(case, by_key[(cid, n)], reused) if (cid, n) in by_key else ("missing", "")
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
    everything = load_results(args.results, version, every)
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
    failed = sum(total[o] for o in FAILURES)
    print(f"total pass {total['pass']}/{sum(total.values())}, failed {failed}, "
          + ", ".join(f"{o} {total[o]}" for o in UNSCORED))
    if failed:
        return EXIT_FAIL
    if _open(total) or _simulated(records):
        return EXIT_INCONCLUSIVE
    return EXIT_PASS


def cmd_compare(args: argparse.Namespace) -> int:
    version, every, cases = _selected(args)
    base_all, prop_all = load_results(args.baseline, version, every), load_results(args.proposed, version, every)
    base, prop = _only(base_all, cases), _only(prop_all, cases)
    if not base or not prop:
        raise InputError("both arms need results")
    if base[0]["model"] != prop[0]["model"]:
        raise InputError(f"arms ran on different models: {base[0]['model']} vs {prop[0]['model']}")
    if base[0]["arm"] == prop[0]["arm"]:
        raise InputError(f"both files are arm {base[0]['arm']!r}")
    if base[0]["runner"] != prop[0]["runner"]:
        raise InputError(f"arms ran on different runners: {base[0]['runner']} vs {prop[0]['runner']}")
    reused = reused_sessions(base_all + prop_all)
    graded = {"baseline": grade(cases, base, args.runs, reused), "proposed": grade(cases, prop, args.runs, reused)}
    better, worse, incomplete = [], [], []
    for cid in cases:
        rows = {arm: [o for o, _ in graded[arm][cid]] for arm in graded}
        if any(_open(row) or "error" in row for row in rows.values()):
            incomplete.append(cid)
            continue
        delta = rows["proposed"].count("pass") - rows["baseline"].count("pass")
        if delta >= args.margin:
            better.append((cid, rows))
        elif -delta >= args.margin:
            worse.append((cid, rows))
    print(f"baseline {base[0]['arm']} vs proposed {prop[0]['arm']} | model {base[0]['model']} | cases v{version} | "
          f"{args.runs} runs per case | a case changes when its pass count moves by >= {args.margin}")
    for arm, records in (("baseline", base), ("proposed", prop)):
        total, by_kind = summary(cases, graded[arm])
        unstable = _unstable(graded[arm])
        print(f"  {arm:<9} " + "  ".join(f"{k} {c['pass']}/{sum(c.values())}" for k, c in by_kind.items() if c)
              + f"  | unscored {sum(total[o] for o in UNSCORED)} | unstable {len(unstable)} | {spend(records)}")
    for label, items in (("better", better), ("worse", worse)):
        for cid, rows in items:
            print(f"  {label}: {cid}  baseline {' '.join(rows['baseline'])}  proposed {' '.join(rows['proposed'])}")
    if incomplete:
        shown = ", ".join(incomplete[:10]) + (f" and {len(incomplete) - 10} more" if len(incomplete) > 10 else "")
        print(f"  not compared ({len(incomplete)}: a run missing, errored, contaminated, inactive or awaiting "
              f"review): {shown}")
    if _simulated(base + prop):
        verdict, code = "inconclusive: simulated results are not evidence", EXIT_INCONCLUSIVE
    elif worse:
        verdict, code = f"regressed on {len(worse)} case(s)", EXIT_FAIL
    elif incomplete:
        verdict, code = f"inconclusive: {len(incomplete)} case(s) not compared", EXIT_INCONCLUSIVE
    elif better:
        verdict, code = f"improved on {len(better)} case(s), none worse", EXIT_PASS
    else:
        verdict, code = "no difference beyond the margin", EXIT_PASS
    if args.runs < 3 and code != EXIT_INCONCLUSIVE:
        verdict += f"; with {args.runs} run(s) per case one flipped run can be noise"
    print("verdict: " + verdict)
    return code


def cmd_check(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    counts = Counter(c["kind"] for c in cases.values())
    print(f"cases v{version}: {len(cases)} valid (" + ", ".join(f"{k} {counts[k]}" for k in KINDS) + ")")
    gaps = coverage_gaps(cases.values(), args.root)
    for gap in gaps:
        print(f"  no positive or manual-only case expects {gap}")
    return EXIT_FAIL if gaps else EXIT_PASS


def cmd_prompts(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    for case in cases.values():
        if not args.kind or case["kind"] in args.kind:
            print(json.dumps({"case": case["id"], "cases_version": version, "prompt": case["prompt"]}, ensure_ascii=False))
    return EXIT_PASS


def cmd_record(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    if args.case not in cases:
        raise InputError(f"unknown case {args.case!r}")
    if (args.error is None) == (args.transcript is None):
        raise InputError("give either the run's transcript or --error, not both")
    if args.transcript:
        used = extract(args.transcript, args.format, args.root, cases[args.case]["prompt"])
        if args.simulated:
            used["source"] = "simulated"
    else:
        if not args.runner or not args.session:
            raise InputError("--error needs --runner and --session to say which run failed")
        used = {"skills": [], "branches": [], "commands": [], "tools": [], "runner": args.runner,
                "session": args.session, "source": "simulated" if args.simulated else "recorded",
                "prompt_seen": False, "activity": False, "tokens": None, "cost_usd": None, "contamination": [],
                "error": args.error}
    print(json.dumps({"case": args.case, "run": args.run, "arm": args.arm, "model": args.model,
                      "cases_version": version, **used, "review": None}, ensure_ascii=False))
    return EXIT_PASS


def cmd_review(args: argparse.Namespace) -> int:
    version, cases = load_cases(args.cases, args.root)
    records = load_results(args.results, version, cases)
    target = next((r for r in records if r["case"] == args.case and r["run"] == args.run), None)
    if target is None:
        raise InputError(f"{args.results}: no result for case {args.case} run {args.run}")
    if not cases[args.case].get("review"):
        raise InputError(f"case {args.case} asks for no review")
    target["review"] = {"verdict": args.verdict, "reviewer": args.reviewer, "note": args.note or ""}
    args.results.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    print(f"{args.case} run {args.run}: review {args.verdict} by {args.reviewer}")
    return EXIT_PASS


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        description="Grade skill routing and behavior from recorded agent runs. Never calls a model.",
        epilog="Exit: 0 pass or improved, 1 failure or regression, 2 invalid input, 3 inconclusive "
               "(missing, contaminated or inactive runs, pending review, or simulated results).")
    top.add_argument("--cases", type=Path, default=CASES, help="cases file (default: evals/cases.json)")
    top.add_argument("--root", type=Path, default=ROOT, help="repository whose skills/ define the catalog")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="validate cases against the catalog and list uncovered skills or branches")
    p = sub.add_parser("prompts", help="print one JSON line per case for a runner")
    p.add_argument("--kind", action="append", choices=KINDS)
    p = sub.add_parser("record", help="turn one run's transcript into a result line")
    p.add_argument("--format", choices=FORMATS, default="claude-code",
                   help="claude-code session or stream-json lines, or the runner-neutral observations format")
    p.add_argument("--case", required=True)
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--arm", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--error", help="the run failed before an answer; record it instead of a transcript")
    p.add_argument("--runner", help="with --error: the runner that failed")
    p.add_argument("--session", help="with --error: the failed run's session id")
    p.add_argument("--simulated", action="store_true", help="the transcript was written by hand, not produced by a run")
    p.add_argument("transcript", type=Path, nargs="?")
    p = sub.add_parser("review", help="record a reviewer's verdict on one run of a case that asks for review")
    p.add_argument("results", type=Path)
    p.add_argument("--case", required=True)
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--verdict", required=True, choices=("pass", "fail"))
    p.add_argument("--reviewer", required=True)
    p.add_argument("--note")
    p = sub.add_parser("grade", help="score one arm's results")
    p.add_argument("results", type=Path)
    p.add_argument("--runs", type=int, required=True, help="runs expected per case; absent ones count as missing")
    p.add_argument("--verbose", action="store_true", help="also list each missing run")
    p.add_argument("--kind", action="append", choices=KINDS, help="score only these kinds of case")
    p = sub.add_parser("compare", help="compare a baseline and a proposed arm on the same cases and model")
    p.add_argument("baseline", type=Path)
    p.add_argument("proposed", type=Path)
    p.add_argument("--runs", type=int, required=True)
    p.add_argument("--margin", type=int, default=1, help="pass-count change that marks a case better or worse")
    p.add_argument("--kind", action="append", choices=KINDS,
                   help="compare only these kinds; against a no-skill arm compare --kind behavior")
    return top


def main(argv: Optional[List[str]] = None) -> int:
    args = parser().parse_args(argv)
    if getattr(args, "runs", 1) < 1 or getattr(args, "margin", 1) < 1 or getattr(args, "run", 1) < 1:
        print("error: --run, --runs and --margin are at least 1", file=sys.stderr)
        return EXIT_USAGE
    handler = {"check": cmd_check, "prompts": cmd_prompts, "record": cmd_record,
               "review": cmd_review, "grade": cmd_grade, "compare": cmd_compare}[args.command]
    try:
        return handler(args)
    except (InputError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
