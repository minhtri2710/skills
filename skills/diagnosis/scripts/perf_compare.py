#!/usr/bin/env python3
"""Decide whether each recorded old-versus-new timing compares the same completed work, then whether it beats noise.

Input is a JSON object mapping each comparison name to {"old": SIDE, "new": SIDE}. A SIDE records what one
measured side did, counted by the harness after the timed interval consumed every result:

  "samples_ms": [..]            or "median_ms" with "spread_ms" (max - min), the timing
  "expected": int               units of work the workload asks for
  "completed": int              units whose result was consumed and checked
  "errors": int, "retries": int
  "output": str                 optional digest of the checked results; both sides must match when given

Nothing is run: the file is the record of a measurement made. A side with a missing count is unverified,
never assumed complete. A pair is not comparable when either side completed less than expected, errored,
retried, or the sides' outputs differ: fast failures and skipped work are not wins. A comparable pair is
faster or slower when the medians differ by more than both spreads; otherwise it is within noise.

Exit codes: 0 every pair faster, 1 any pair slower, not comparable or unverified, 3 otherwise (within
noise), 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import List, Optional, Tuple

COUNTS = ("expected", "completed", "errors", "retries")


class InputError(Exception):
    pass


def _count(side: dict, key: str, where: str) -> Optional[int]:
    value = side.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InputError(f"{where}.{key} must be a non-negative integer")
    return value


def timing(side: dict, where: str) -> Tuple[float, float, int]:
    if "samples_ms" in side:
        samples = side["samples_ms"]
        if "median_ms" in side or "spread_ms" in side:
            raise InputError(f"{where}: give samples_ms or median_ms with spread_ms, not both")
        if not isinstance(samples, list) or not samples or not all(
                isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0 for x in samples):
            raise InputError(f"{where}.samples_ms must be a non-empty list of non-negative numbers")
        return statistics.median(samples), max(samples) - min(samples), len(samples)
    try:
        median, spread = float(side["median_ms"]), float(side["spread_ms"])
    except (KeyError, TypeError, ValueError):
        raise InputError(f"{where}: give samples_ms, or median_ms and spread_ms") from None
    if median < 0 or spread < 0:
        raise InputError(f"{where}: timings must be non-negative")
    return median, spread, 0


def compare(name: str, pair: object) -> dict:
    if not isinstance(pair, dict) or set(pair) != {"old", "new"} or not all(isinstance(pair[s], dict) for s in pair):
        raise InputError(f"{name}: give exactly an old and a new side, each an object")
    sides, problems, unverified = {}, [], []
    for label in ("old", "new"):
        side, where = pair[label], f"{name}.{label}"
        median, spread, runs = timing(side, where)
        counts = {key: _count(side, key, where) for key in COUNTS}
        output = side.get("output")
        if output is not None and not isinstance(output, str):
            raise InputError(f"{where}.output must be a string digest")
        sides[label] = {"median_ms": median, "spread_ms": spread, "runs": runs, **counts, "output": output}
        missing = [key for key in COUNTS if counts[key] is None]
        if missing:
            unverified.append(f"{label} records no {', '.join(missing)}")
            continue
        if counts["completed"] > counts["expected"]:
            raise InputError(f"{where}: completed exceeds expected")
        if counts["completed"] < counts["expected"]:
            problems.append(f"{label} completed {counts['completed']} of {counts['expected']}")
        if counts["errors"]:
            problems.append(f"{label} had {counts['errors']} error(s)")
        if counts["retries"]:
            problems.append(f"{label} retried {counts['retries']} time(s)")
    old, new = sides["old"], sides["new"]
    if None not in (old["expected"], new["expected"]) and old["expected"] != new["expected"]:
        problems.append(f"the sides ask for different work ({old['expected']} vs {new['expected']})")
    if (old["output"] is None) != (new["output"] is None):
        unverified.append("only one side records an output digest")
    elif old["output"] != new["output"]:
        problems.append("the sides' checked outputs differ")
    gap = old["median_ms"] - new["median_ms"]
    noise = old["spread_ms"] + new["spread_ms"]
    if problems:
        verdict, why = "not-comparable", "; ".join(problems)
    elif unverified:
        verdict, why = "unverified-work", "; ".join(unverified)
    elif abs(gap) > noise:
        verdict = "faster" if gap > 0 else "slower"
        why = f"new is {verdict} by {abs(gap):.3g} ms, beyond spreads {noise:.3g} ms"
    else:
        verdict, why = "within-noise", f"a {abs(gap):.3g} ms difference inside spreads {noise:.3g} ms"
    return {"verdict": verdict, "reason": why, "old": old, "new": new}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\nExit codes")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="Exit 0 all faster, 1 any slower, not comparable or unverified, "
                                            "3 within noise, 2 invalid input.")
    parser.add_argument("record", type=Path, help="JSON record of the measured pairs, or - for stdin")
    parser.add_argument("--json", action="store_true", help="print one JSON object keyed by pair")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if str(args.record) == "-" else args.record.read_text(encoding="utf-8")
        data = json.loads(text)
        if not isinstance(data, dict) or not data:
            raise InputError("the record must be a non-empty object of named pairs")
        report = {name: compare(name, pair) for name, pair in data.items()}
    except (InputError, OSError, ValueError) as error:
        print(f"perf_compare: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        for name, r in report.items():
            old, new = r["old"], r["new"]
            print(f"{name}: {r['verdict']}: {r['reason']}.\n  old median {old['median_ms']:.3g} ms "
                  f"(spread {old['spread_ms']:.3g}), new median {new['median_ms']:.3g} ms (spread {new['spread_ms']:.3g}).")
    verdicts = {r["verdict"] for r in report.values()}
    return 0 if verdicts == {"faster"} else 1 if verdicts & {"slower", "not-comparable", "unverified-work"} else 3


if __name__ == "__main__":
    sys.exit(main())
