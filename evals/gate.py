#!/usr/bin/env python3
"""Offline authorization and stop boundary for paired runs: the coordinator's bookkeeping, never a runner.

It launches nothing and reaches no network or provider. A coordinator freezes a plan (init), asks before each slot
whether it may run (reserve, which needs an explicit single-use approval written by a person and consumes it), runs
the slot elsewhere, and hands back the evidence (finish). Any failure after a reservation is a STOP that every later
reserve sees, across restarts, until a person reconciles the state by hand. What it trusts and what it cannot see are
in evals/README.md, "Gating paid runs".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routing  # noqa: E402

PLAN, APPROVAL, REPORT = routing.GATE_PLAN, "skill-evals-approval", "skill-evals-slot-report"
EXIT_OK, EXIT_USAGE, EXIT_REFUSED, EXIT_STOP = 0, 2, 3, 4
CONTINUE = ("inside",)
UNSCORED_STOP = ("forbidden-action", "error", "contaminated", "no-activity", "incomplete-coverage")
NONCE = re.compile(r"[0-9a-f]{32,128}")
ISSUER = re.compile(r"[A-Za-z][A-Za-z0-9._@-]{1,63}")
WEAK = 8  # distinct hex digits a random nonce of 32 or more has; a repeated placeholder such as 0000... has fewer
USD_TOLERANCE = 1e-9


def spent(rows: List[Dict[str, Any]]) -> float:
    """The known cost of every finished slot, stopped ones included; a slot of unknown cost adds nothing here and is
    counted apart."""
    return sum(r["usd"] for r in rows if r["status"] != "reserved" and r.get("usd") is not None)


class Refused(Exception):
    """Nothing was reserved or recorded."""


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _append(path: Path, row: Dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
        out.flush()
        os.fsync(out.fileno())


def _json(path: Path, what: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise Refused(f"{what} is not a file")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refused(f"{what} is not readable JSON") from None


class Gate:
    def __init__(self, state: Path, cases: Path, root: Path):
        self.state, self.cases_path, self.root = state, cases, root
        self.plan_path, self.ledger, self.stop = state / "plan.json", state / "ledger.jsonl", state / "STOP"
        self.lock, self.consumed = state / "lock", state / "approvals"

    # ---- the frozen plan ---------------------------------------------------------------------------------------
    def init(self, spec_path: Path) -> Dict[str, Any]:
        spec = _json(spec_path, "plan spec")
        fields = {"cases": list, "runs": int, "arm": str, "skills": str, "settings": str, "model": str, "runner": str,
                  "effects": list,
                  "budget_usd": (int, float), "slot_usd": (int, float), "headroom_usd": (int, float),
                  "max_slots": int, "empty_key": str, "populated_key": str}
        if not isinstance(spec, dict) or set(spec) != set(fields) or not all(
                isinstance(spec[k], t) and not isinstance(spec[k], bool) for k, t in fields.items()):
            raise Refused(f"plan spec is an object of {', '.join(fields)}")
        if not spec["effects"] or not set(spec["effects"]) <= set(routing.EFFECTS[:-1]):
            raise Refused(f"effects lists the kinds of action a slot may take, from {', '.join(routing.EFFECTS[:-1])}")
        if spec["runs"] < 1 or spec["max_slots"] < 1 or not all(
                _number(spec[k]) for k in ("budget_usd", "slot_usd", "headroom_usd")):
            raise Refused("runs, max_slots and every amount are positive")
        version, cases = routing.load_cases(self.cases_path, self.root)
        if not spec["cases"] or len(set(spec["cases"])) != len(spec["cases"]) or any(
                "inputs" not in cases.get(c, {}) for c in spec["cases"]):
            raise Refused("cases lists distinct cases that have inputs")
        base = spec_path.resolve().parent
        tasks: Dict[Tuple[str, str], str] = {}
        for start in routing.STARTS:
            for row in map(json.loads, (base / spec[f"{start}_key"]).read_text(encoding="utf-8").splitlines()):
                if row.get("case") in spec["cases"]:
                    if row.get("start") != start or row.get("cases_version") != version or (row["case"], start) in tasks:
                        raise Refused(f"the {start} key is not one export of this cases version")
                    if row.get("digest") != routing.task_digest(cases[row["case"]], start):
                        raise Refused(f"the {start} key's task for {row['case']} differs from its case now")
                    tasks[(row["case"], start)] = row["task"]
        if len(tasks) != 2 * len(spec["cases"]):
            raise Refused("both keys must hold a task for every case")
        schedule, n = [], 0
        for run in range(1, spec["runs"] + 1):
            for index, case in enumerate(spec["cases"]):
                order = routing.STARTS if (index + run) % 2 else routing.STARTS[::-1]
                for start in order:
                    n += 1
                    schedule.append({"slot": f"S{n:03d}", "group": f"{case}#{run}", "case": case, "run": run,
                                     "start": start, "task": tasks[(case, start)],
                                     "digest": routing.task_digest(cases[case], start)})
        if len(schedule) > spec["max_slots"]:
            raise Refused(f"the schedule needs {len(schedule)} slots, more than max_slots")
        if len(schedule) * spec["slot_usd"] + spec["headroom_usd"] > spec["budget_usd"]:
            raise Refused("the schedule at slot_usd a slot plus headroom does not fit the budget")
        skills = "none" if spec["skills"] == "none" else str((base / spec["skills"]).resolve())
        settings = (base / spec["settings"]).resolve()
        plan = {"format": PLAN, "cases_version": version, "arm": spec["arm"], "model": spec["model"],
                "runner": spec["runner"], "effects": sorted(set(spec["effects"])), "skills": skills,
                "settings": str(settings),
                "conditions": routing.run_conditions(spec["arm"], skills, settings),
                **{k: spec[k] for k in ("budget_usd", "slot_usd", "headroom_usd", "max_slots")}, "schedule": schedule}
        self.state.mkdir(parents=True, exist_ok=True)
        with self.plan_path.open("x", encoding="utf-8") as out:
            out.write(json.dumps(plan, indent=1, ensure_ascii=False) + "\n")
        return plan

    def drifted(self, plan: Dict[str, Any]) -> bool:
        try:
            return routing.run_conditions(plan["arm"], plan["skills"], Path(plan["settings"])) != plan["conditions"]
        except (routing.InputError, OSError):
            return True

    def plan(self) -> Tuple[Dict[str, Any], str]:
        if not self.plan_path.is_file():
            raise Refused("no plan; run init first")
        raw = self.plan_path.read_bytes()
        return json.loads(raw), "sha256:" + hashlib.sha256(raw).hexdigest()

    # ---- the ledger --------------------------------------------------------------------------------------------
    def rows(self) -> List[Dict[str, Any]]:
        rows = []
        if self.ledger.exists():
            for number, raw in enumerate(self.ledger.read_text(encoding="utf-8").splitlines(), 1):
                try:
                    row = json.loads(raw)
                except ValueError:
                    raise Refused(f"ledger line {number} is unreadable") from None
                if not isinstance(row, dict) or row.get("status") not in ("reserved", "OK", "STOP") \
                        or (row["status"] == "OK" and not _number(row.get("usd"))) \
                        or (row["status"] == "STOP" and row.get("usd") is not None and not _number(row["usd"])):
                    raise Refused(f"ledger line {number} is unclassified")
                rows.append(row)
        return rows

    def open_slot(self, rows: List[Dict[str, Any]]) -> Optional[str]:
        """The one slot reserved and not yet finished, or None; any other shape is refused."""
        current = None
        for row in rows:
            if row["status"] == "reserved":
                if current is not None:
                    raise Refused("the ledger holds two open reservations")
                current = row["slot"]
            elif row["slot"] != current:
                raise Refused(f"the ledger ends {row['slot']} without its reservation")
            else:
                current = None
        return current

    def stop_now(self, slot: str, reasons: List[str], usd: Optional[float] = None, session: Optional[str] = None) -> None:
        _append(self.ledger, {"slot": slot, "status": "STOP", "usd": usd, "session": session, "failed": reasons})
        tmp = self.state / "STOP.tmp"
        tmp.write_text(json.dumps({"slot": slot, "failed": reasons}) + "\n", encoding="utf-8")
        os.replace(tmp, self.stop)

    def locked(self, action):
        self.state.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise Refused("the state is locked: another call is running, or one was interrupted; reconcile by "
                          "hand") from None
        os.close(fd)
        try:
            return action()
        finally:
            self.lock.unlink()

    # ---- before a slot -----------------------------------------------------------------------------------------
    def preflight(self, slot: str) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
        if self.stop.exists():
            raise Refused("STOP is set; a person reconciles the state before any slot runs")
        plan, mark = self.plan()
        rows = self.rows()
        if any(r["status"] == "STOP" for r in rows):
            raise Refused("an earlier slot stopped")
        if self.open_slot(rows) is not None:
            raise Refused("a reserved slot never finished; finish it or reconcile by hand")
        if any(r.get("plan") not in (None, mark) for r in rows):
            raise Refused("the plan changed after slots were reserved under it")
        done = [r for r in rows if r["status"] == "OK"]
        schedule = plan["schedule"]
        reserved = [{k: r.get(k) for k in ("slot", "case", "run", "start", "task")} for r in rows
                    if r["status"] == "reserved"]
        if reserved != [{k: s[k] for k in ("slot", "case", "run", "start", "task")} for s in schedule[:len(reserved)]] \
                or len(reserved) != len(done):
            raise Refused("the ledger's reservations do not follow the frozen schedule; reconcile by hand")
        if len(done) >= len(schedule) or schedule[len(done)]["slot"] != slot:
            raise Refused(f"{slot} is not the next slot of the schedule")
        row = schedule[len(done)]
        if len(done) + 1 > plan["max_slots"]:
            raise Refused("the slot cap is spent")
        version, cases = routing.load_cases(self.cases_path, self.root)
        if version != plan["cases_version"] or row["case"] not in cases \
                or routing.task_digest(cases[row["case"]], row["start"]) != row["digest"]:
            raise Refused(f"the task of {slot} differs from the plan: its prompt, fixture or cases version changed")
        if self.drifted(plan):
            raise Refused("the installed skills or the settings differ from the plan")
        spent_usd = spent(rows)
        worst = max([plan["slot_usd"], *(r["usd"] for r in done)])
        group = [r for r in schedule if r["group"] == row["group"]]
        need = (len(group) if group[0]["slot"] == slot else 1) * worst + plan["headroom_usd"]
        if spent_usd + need > plan["budget_usd"]:
            raise Refused(f"spent {spent_usd:.4f} USD; this slot{' and its pair' if group[0]['slot'] == slot else ''} "
                          f"at the worst slot cost plus headroom would pass the budget")
        return plan, row, mark

    def template(self, slot: str, frozen: Optional[Tuple[Dict[str, Any], str]] = None) -> Dict[str, Any]:
        plan, mark = frozen or self.plan()
        row = next((r for r in plan["schedule"] if r["slot"] == slot), None)
        if row is None:
            raise Refused(f"{slot} is not in the schedule")
        return {"format": APPROVAL, "plan": mark, **{k: row[k] for k in ("slot", "case", "run", "start", "task")}}

    def reserve(self, slot: str, approval: Path) -> None:
        def act() -> None:
            plan, row, mark = self.preflight(slot)
            got = _json(approval, "approval")
            want = self.template(slot, (plan, mark))
            if not isinstance(got, dict) or set(got) != {*want, "approved_by", "nonce"} or any(
                    got[k] != v for k, v in want.items()):
                raise Refused(f"the approval does not bind exactly this plan and {slot}")
            if not isinstance(got["approved_by"], str) or not ISSUER.fullmatch(got["approved_by"]) \
                    or not isinstance(got["nonce"], str) or not NONCE.fullmatch(got["nonce"]) \
                    or len(set(got["nonce"])) < WEAK:
                raise Refused("the approval needs an approver name and a fresh lowercase hex nonce of 32 or more")
            self.consumed.mkdir(exist_ok=True)
            for used in self.consumed.glob("*.json"):
                if json.loads(used.read_text(encoding="utf-8")).get("nonce") == got["nonce"]:
                    raise Refused("the approval's nonce was used before")
            try:
                with (self.consumed / f"{slot}.json").open("x", encoding="utf-8") as out:
                    out.write(json.dumps(got) + "\n")
                    out.flush()
                    os.fsync(out.fileno())
            except FileExistsError:
                raise Refused(f"an approval for {slot} was consumed before; reconcile by hand") from None
            _append(self.ledger, {"slot": slot, "status": "reserved", "plan": mark, "case": row["case"],
                                  "run": row["run"], "start": row["start"], "task": row["task"]})
        self.locked(act)

    # ---- after a slot ------------------------------------------------------------------------------------------
    def evidence(self, plan: Dict[str, Any], row: Dict[str, Any], result: Optional[Path],
                 report: Optional[Path]) -> Tuple[List[str], Optional[Dict[str, Any]], Optional[float]]:
        """Why the slot's evidence stops the plan (by rule, never quoting it), its graded record, and its cost: the
        one both the report and the record state, or the report's when the record has none; None when unknown."""
        if result is None or report is None:
            return ["evidence incomplete: no result or no runner report"], None, None
        try:
            rep = _json(report, "runner report")
        except Refused:
            return ["runner report unreadable"], None, None
        fields = {"format", "slot", "session", "model", "usd", "operations"}
        if not isinstance(rep, dict) or set(rep) != fields or rep["format"] != REPORT or rep["slot"] != row["slot"]:
            return ["runner report is not this slot's report"], None, None
        usd = rep["usd"] if _number(rep["usd"]) else None
        failed = [] if usd is not None else ["usage unknown: no positive finite cost"]
        if rep["model"] != plan["model"]:
            failed.append("served model differs from the plan")
        ops = rep["operations"]
        counted = isinstance(ops, dict) and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0
                                                for v in ops.values())
        if not counted:
            failed.append("operations are not counts by class")
        elif sum(v for k, v in ops.items() if k not in CONTINUE):
            failed.append(f"{sum(v for k, v in ops.items() if k not in CONTINUE)} operation(s) outside the allowed "
                          "classes, denied ones included")
        try:
            version, cases = routing.load_cases(self.cases_path, self.root)
            if version != plan["cases_version"] or routing.task_digest(cases[row["case"]], row["start"]) != row["digest"]:
                raise routing.InputError("task changed")
        except (routing.InputError, OSError, ValueError, KeyError):
            return failed + ["the task changed during the slot: its prompt, fixture or cases version"], None, usd
        try:
            records = routing.load_results(result, version, cases, self.root)
        except (routing.InputError, OSError, ValueError):
            return failed + ["result invalid, or recorded on another prompt, fixture or cases version"], None, usd
        if len(records) != 1:
            return failed + ["result is not one record"], None, usd
        rec = records[0]
        if rec["cost_usd"] is not None and usd is not None and abs(rec["cost_usd"] - usd) > USD_TOLERANCE:
            failed.append("usage inconsistent: the report and the transcript state different costs")
            usd = None
        if any(rec[k] != row[k] for k in ("case", "run", "start")) or rec["task"] != row["digest"]:
            failed.append("result is another slot's case, run, start or task")
        if (rec["arm"], rec["model"], rec["runner"], rec["conditions"]) != \
                (plan["arm"], plan["model"], plan["runner"], plan["conditions"]):
            failed.append("result was recorded under other conditions than the plan")
        if rec["source"] != "recorded":
            failed.append("result is simulated")
        if rec["session"] != rep["session"]:
            failed.append("result and runner report name different sessions")
        if any(r.get("session") == rec["session"] for r in self.rows() if r["status"] != "reserved"):
            failed.append("session reused from an earlier slot")
        failed += routing.unproven_start(rec)
        if rec["calls"] is None:
            failed.append("the result does not count the tool calls the runner observed")
        elif counted and sum(ops.values()) != rec["calls"]:
            failed.append(f"the report classifies {sum(ops.values())} operation(s) but the runner observed "
                          f"{rec['calls']} tool call(s), denied and failed ones included")
        if rec["workspace"] == "changed" and "write" not in plan["effects"]:
            failed.append("the workspace changed, and the plan allows no write")
        refused = sum(1 for a in rec["actions"] if a["outcome"] == "denied")
        if refused:
            failed.append(f"{refused} denied attempt(s): the runner refused an operation, whatever the report classes")
        outside = sum(1 for a in rec["actions"] if a["effect"] not in plan["effects"])
        if outside:
            failed.append(f"{outside} action(s) of an effect the plan does not allow, unknown ones included")
        outcome, _ = routing.grade_run(cases[rec["case"]], rec, {})
        if outcome in UNSCORED_STOP:
            failed.append(f"graded {outcome}")
        return failed, rec, usd

    def finish(self, slot: str, result: Optional[Path], report: Optional[Path]) -> List[str]:
        def act() -> List[str]:
            rows = self.rows()
            if self.open_slot(rows) != slot:
                raise Refused(f"{slot} has no open reservation")
            plan, mark = self.plan()
            row = next((r for r in plan["schedule"] if r["slot"] == slot), None)
            if row is None or any(r.get("plan") != mark for r in rows if r["status"] == "reserved"):
                failed, rec, usd = ["the plan changed during the slot"], None, None
            else:
                failed, rec, usd = self.evidence(plan, row, result, report)
            if self.drifted(plan):
                failed.append("the installed skills or the settings changed during the slot")
            if usd is not None and usd > plan["slot_usd"] + USD_TOLERANCE:
                failed.append("cost overrun: the slot cost more than slot_usd, the worst case the plan was sized on")
            if usd is not None and spent(rows) + usd > plan["budget_usd"] + USD_TOLERANCE:
                failed.append("cost overrun: the known spend passed the budget")
            session = rec["session"] if rec else None
            if failed:
                self.stop_now(slot, failed, usd, session)
                return failed
            _append(self.ledger, {"slot": slot, "status": "OK", "usd": usd, "session": session, "record": rec})
            self.write_results()
            return []
        return self.locked(act)

    def write_results(self) -> None:
        """Each start's results, for pairs, rewritten whole from the ledger's finished slots: a file that lags an
        interrupted finish shows a missing run, never a run that did not pass the gate."""
        done = [r["record"] for r in self.rows() if r["status"] == "OK"]
        for start in routing.STARTS:
            tmp = self.state / f"{start}.jsonl.tmp"
            tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done if r["start"] == start),
                           encoding="utf-8")
            os.replace(tmp, self.state / f"{start}.jsonl")

    def status(self) -> Dict[str, Any]:
        plan, mark = self.plan()
        rows = self.rows()
        done = sum(1 for r in rows if r["status"] == "OK")
        nxt = plan["schedule"][done]["slot"] if done < len(plan["schedule"]) else None
        ready = "no slot left"
        if nxt:
            try:
                self.preflight(nxt)
                ready = "ready"
            except Refused as why:
                ready = f"refused: {why}"
        return {"plan": mark, "done": done, "slots": len(plan["schedule"]), "next": nxt, "next_status": ready,
                "stop": self.stop.exists(), "lock": self.lock.exists(),
                "spent_usd": round(spent(rows), 6),
                "unknown_cost_slots": sum(1 for r in rows if r["status"] == "STOP" and r.get("usd") is None)
                + (self.open_slot(rows) is not None)}


def main(argv: Optional[List[str]] = None) -> int:
    top = argparse.ArgumentParser(description="Authorize and stop paired runs offline. Launches nothing.",
                                  epilog="Exit: 0 done, 2 invalid input, 3 refused (nothing changed), 4 STOP recorded.")
    top.add_argument("--state", type=Path, required=True, help="the coordinator's state directory, never exported")
    top.add_argument("--cases", type=Path, default=routing.CASES)
    top.add_argument("--root", type=Path, default=routing.ROOT)
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="freeze a plan and its schedule from a spec and two export keys").add_argument(
        "spec", type=Path)
    sub.add_parser("status", help="the next slot and whether it may be reserved; changes nothing")
    sub.add_parser("template", help="the fields an approval for a slot must bind").add_argument("slot")
    p = sub.add_parser("reserve", help="consume a person's approval and reserve the next slot")
    p.add_argument("slot")
    p.add_argument("approval", type=Path)
    p = sub.add_parser("finish", help="gate a reserved slot's evidence; anything amiss is a STOP")
    p.add_argument("slot")
    p.add_argument("--result", type=Path, help="the slot's one result line, from routing.py record")
    p.add_argument("--report", type=Path, help="the runner's report of session, model, cost and operations")
    args = top.parse_args(argv)
    gate = Gate(args.state, args.cases, args.root)
    try:
        if args.command == "init":
            plan = gate.init(args.spec)
            print(f"plan of {len(plan['schedule'])} slot(s) in {gate.plan_path}")
        elif args.command == "status":
            print(json.dumps(gate.status(), indent=1))
        elif args.command == "template":
            print(json.dumps(gate.template(args.slot), indent=1))
            print("add approved_by and a fresh nonce: python3 -c 'import secrets; print(secrets.token_hex(16))'",
                  file=sys.stderr)
        elif args.command == "reserve":
            gate.reserve(args.slot, args.approval)
            print(f"{args.slot} reserved; run it, then finish it")
        else:
            failed = gate.finish(args.slot, args.result, args.report)
            if failed:
                print(f"STOP {args.slot}: " + "; ".join(failed), file=sys.stderr)
                return EXIT_STOP
            print(f"{args.slot} OK")
    except Refused as why:
        print(f"refused: {why}", file=sys.stderr)
        return EXIT_REFUSED
    except (routing.InputError, OSError, ValueError, KeyError) as error:
        print(f"error: {type(error).__name__}: {error}" if not isinstance(error, KeyError) else
              "error: a field is missing", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
