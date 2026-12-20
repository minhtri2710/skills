#!/usr/bin/env python3
"""Classify paired baseline-versus-fixed runs of each test by existing-fix-verification's outcome table.

Input is a CSV with a header row and the columns test, pair, revision, result (others are ignored):
revision is baseline or fixed; result is pass, fail (the symptom reproduced), new-failure (the fixed
revision failed in another way; fixed only), or error, timeout, blocked (the pair is unusable). Every
pair needs exactly one baseline and one fixed row. Nothing is run: the file is the record of runs made.

Rates are compared with 95% Wilson score intervals over the usable pairs, which assumes the pairs are
independent, representative trials. A test named with --deterministic is one the user states always
reproduces on the baseline; one clean pair then suffices. Where rates do not separate, the pairs-to-
separate figure is illustrative: it assumes the observed rates are the true ones, a fresh sample that
size separates only about half the time, and spending runs needs the user.

Exit codes: 0 every test fixed, 1 any regression, not fixed, or only reduced, 3 otherwise inconclusive,
2 invalid input.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

Z = 1.96
RESULTS = ("pass", "fail", "new-failure", "error", "timeout", "blocked")
UNUSABLE = ("error", "timeout", "blocked")
SEARCH_LIMIT = 10_000_000
DONE, FAILED = {"fixed"}, {"regression", "not-fixed", "reduced-not-fixed"}


class InputError(Exception):
    pass


def wilson(failures: float, n: float) -> Tuple[float, float]:
    """The 95% Wilson score interval of a failure rate; failures may be fractional for planning."""
    if n <= 0:
        return 0.0, 1.0
    p = failures / n
    centre = p + Z * Z / (2 * n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return max(0.0, (centre - half) / (1 + Z * Z / n)), min(1.0, (centre + half) / (1 + Z * Z / n))


def separated(baseline: float, fixed: float, n: float) -> bool:
    return wilson(fixed, n)[1] < wilson(baseline, n)[0]


def pairs_to_separate(baseline: int, fixed: int, n: int) -> Optional[int]:
    """Pairs per side at which the observed rates, if true, would give non-overlapping intervals."""
    if n <= 0 or fixed >= baseline:
        return None
    pb, pf = baseline / n, fixed / n

    def apart(m: int) -> bool:
        return separated(pb * m, pf * m, m)

    high = max(n, 1)
    while not apart(high):
        if high >= SEARCH_LIMIT:
            return None
        high *= 2
    low = high // 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (low, middle) if apart(middle) else (middle, high)
    return high


def read_runs(path: Path) -> Dict[str, Dict[str, Dict[str, str]]]:
    with (sys.stdin if str(path) == "-" else path.open(encoding="utf-8", newline="")) as handle:
        rows = list(csv.DictReader(handle))
    missing = {"test", "pair", "revision", "result"} - set(rows[0] if rows else {})
    if not rows or missing:
        raise InputError(f"{path}: need a header and rows with test, pair, revision, result"
                         + (f"; missing {', '.join(sorted(missing))}" if rows else ""))
    runs: Dict[str, Dict[str, Dict[str, str]]] = {}
    for number, row in enumerate(rows, 2):
        test, pair, revision, result = (row[k].strip() if row[k] else "" for k in ("test", "pair", "revision", "result"))
        if not test or not pair:
            raise InputError(f"line {number}: empty test or pair")
        if revision not in ("baseline", "fixed"):
            raise InputError(f"line {number}: revision {revision!r} is not baseline or fixed")
        if result not in RESULTS:
            raise InputError(f"line {number}: result {result!r} is not one of {', '.join(RESULTS)}")
        if result == "new-failure" and revision == "baseline":
            raise InputError(f"line {number}: new-failure is a fixed-revision result")
        sides = runs.setdefault(test, {}).setdefault(pair, {})
        if revision in sides:
            raise InputError(f"line {number}: {test} pair {pair} has two {revision} rows")
        sides[revision] = result
    for test, pairs in runs.items():
        lone = sorted(pair for pair, sides in pairs.items() if len(sides) != 2)
        if lone:
            raise InputError(f"{test}: pair {', '.join(lone)} lacks a baseline or a fixed row")
    return runs


def classify(pairs: Dict[str, Dict[str, str]], deterministic: bool = False) -> dict:
    blocked = sum(1 for sides in pairs.values() if set(sides.values()) & set(UNUSABLE))
    usable = [sides for sides in pairs.values() if not set(sides.values()) & set(UNUSABLE)]
    baseline_all = sum(sides["baseline"] == "fail" for sides in pairs.values())
    fixed_all = sum(sides["fixed"] in ("fail", "new-failure") for sides in pairs.values())
    n = len(usable)
    bf = sum(sides["baseline"] == "fail" for sides in usable)
    ff = sum(sides["fixed"] == "fail" for sides in usable)
    if deterministic and bf != n:
        raise InputError(f"declared deterministic, but its baseline did not reproduce in {n - bf} of {n} usable pairs")
    apart = separated(bf, ff, n)
    if any(sides["fixed"] == "new-failure" for sides in pairs.values()):
        outcome, why = "regression", "the fixed revision fails in a new way"
    elif n and bf == 0 and ff:
        outcome, why = "regression", "the fixed revision shows the symptom the baseline never did"
    elif n and bf == 0:
        outcome, why = "baseline-does-not-reproduce", "the reproduction never reached the symptom, so it shows no fix"
    elif blocked:
        outcome, why = "blocked", f"{blocked} pair(s) errored, timed out or were blocked, which precludes fixed or reduced"
    elif deterministic and ff == 0:
        outcome, why = "fixed", "a deterministic symptom reproduced on every baseline run and on no fixed run"
    elif ff >= bf:
        outcome, why = "not-fixed", "the fixed revision fails at the same or a higher rate"
    elif ff:
        outcome, why = (("reduced-not-fixed", "the rates separate, but the fixed revision still fails") if apart else
                        ("lower-but-not-separated", "the fixed rate is lower, but the intervals overlap"))
    else:
        outcome, why = (("fixed", "no fixed failure, and the rates separate") if apart else
                        ("lower-but-not-separated", "no fixed failure, but zero failures only bound the fixed rate"))
    plan = pairs_to_separate(bf, ff, n) if outcome == "lower-but-not-separated" else None
    return {"outcome": outcome, "reason": why, "pairs": len(pairs), "blocked_pairs": blocked,
            "baseline_failures": baseline_all, "fixed_failures": fixed_all, "usable_pairs": n,
            "baseline_interval": [round(x, 4) for x in wilson(bf, n)], "fixed_interval": [round(x, 4) for x in wilson(ff, n)],
            "usable_baseline_failures": bf, "usable_fixed_failures": ff, "illustrative_pairs_to_separate": plan}


def describe(test: str, r: dict) -> str:
    (bl, bh), (fl, fh) = r["baseline_interval"], r["fixed_interval"]
    lines = [f"{test}: {r['outcome']}: {r['reason']}.",
             f"  baseline {r['baseline_failures']}/{r['pairs']} failed, fixed {r['fixed_failures']}/{r['pairs']} failed; "
             f"{r['blocked_pairs']} blocked pair(s)."]
    if r["usable_pairs"]:
        lines.append(f"  over {r['usable_pairs']} usable pairs: baseline {r['usable_baseline_failures']} "
                     f"({bl:.1%}-{bh:.1%}), fixed {r['usable_fixed_failures']} ({fl:.1%}-{fh:.1%}), 95% Wilson.")
    if r["outcome"] == "lower-but-not-separated":
        plan = r["illustrative_pairs_to_separate"]
        lines.append(f"  illustrative only: about {plan} pairs per side would separate these observed rates, if they "
                     "were the true rates; not a power guarantee. Ask before spending runs." if plan else
                     f"  these observed rates do not separate within {SEARCH_LIMIT:,} pairs.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\nExit codes")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="Exit 0 all fixed, 1 any regression, not fixed or reduced, "
                                            "3 otherwise inconclusive, 2 invalid input.")
    parser.add_argument("runs", type=Path, help="CSV of paired runs, or - for stdin")
    parser.add_argument("--deterministic", action="append", default=[], metavar="TEST",
                        help="a test whose symptom the user states always reproduces on the baseline")
    parser.add_argument("--json", action="store_true", help="print one JSON object keyed by test")
    args = parser.parse_args(argv)
    try:
        runs = read_runs(args.runs)
        unknown = sorted(set(args.deterministic) - set(runs))
        if unknown:
            raise InputError(f"--deterministic {', '.join(unknown)}: no such test in the runs")
        report = {}
        for test, pairs in runs.items():
            try:
                report[test] = classify(pairs, test in args.deterministic)
            except InputError as error:
                raise InputError(f"{test}: {error}") from None
    except (InputError, OSError, csv.Error, UnicodeDecodeError) as error:
        print(f"flaky_rates: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1) if args.json else "\n".join(describe(t, r) for t, r in report.items()))
    outcomes = {r["outcome"] for r in report.values()}
    return 0 if outcomes <= DONE else 1 if outcomes & FAILED else 3


if __name__ == "__main__":
    sys.exit(main())
