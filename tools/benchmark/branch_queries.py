"""Pair branch solver counts by the exact final native report on each C entry.

Keep every driver arm, even if it did not run. Only compare work on arms
whose entire native spec_test object (except its counters) and original
goal digest agree. This measures the last executor invocation in the
receipt, excluding candidate attempts and capture. A separate census
records downstream Auto time and return fan-out, including arms where
the native outcomes changed. Equal conclusions do not imply equal VCs.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import (
    REVERSE_SERIES,
    SUITES,
    check,
    digest,
    read,
    rows_at,
    sha,
    unique,
)
from tools.benchmark.vc_transitions import cases

COUNTS = ("pure_queries", "evaluated_true", "evaluated_false", "smt_fallback")
SIDES = ("before", "after")


def outcome(key, case):
    if not case.get("stdout"):
        return dict(native="", goal="", **dict.fromkeys(COUNTS, ""))
    native = read(Path(case["stdout"]))["spec_test"]
    check(native["execution_strategy"] == key[3], key)
    stats = native.pop("branch_evaluation")
    check(stats["schema"] == "instance-first-branch-query/v1", key)
    manifest = case.get("vc") or {}
    goal = manifest.get("immutable_sha256", {}).get("goal", "")
    if goal:
        check(sha(Path(manifest["files"]["goal"])) == goal, key)
    return dict(native=digest(native), goal=goal, **{k: str(stats[k]) for k in COUNTS})


def fanout(case):
    route = case.get("auto_route") or {}
    elapsed = route.get("wall_seconds")
    vcs = case.get("vc_results", [])
    returns = [v for v in vcs if v["kind"] == "return"]
    return {
        "auto_ms": "" if elapsed is None else str(round(elapsed * 1000)),
        "vcs": str(len(vcs)),
        "returns": str(len(returns)),
        "return_paths": str(len({digest(v.get("path")) for v in returns})),
        "return_goals": str(len({digest(v.get("goal")) for v in returns})),
    }


def capture(folder):
    return {key: outcome(key, case) | fanout(case) for key, _, case in cases(folder)}


def pairs(before, after):
    check(before.keys() == after.keys(), "driver arm population")
    for key in sorted(before):
        row = dict(zip(("suite", "task", "input", "arm"), key, strict=True))
        for side, source in zip(SIDES, (before, after), strict=True):
            row.update({f"{side}_{k}": v for k, v in source[key].items()})
        yield row


def summarize(rows, calls):
    expected = {
        (*key, arm) for key, call in calls.items() if call["entry"] == "C"
        for arm in ("inline", "modular")
    }
    summary = {}
    measured = None
    for row in rows:
        key = tuple(row[k] for k in ("suite", "task", "input", "arm"))
        check(key in expected, key)
        expected.remove(key)
        if measured is None:
            measured = "after_auto_ms" in row
        available = []
        for side in SIDES:
            prefix = side + "_"
            check(measured == (prefix + "auto_ms" in row), key)
            if measured:
                totals = summary.setdefault("downstream", Counter())
                n, r, paths, goals = (int(row[prefix + k]) for k in (
                    "vcs", "returns", "return_paths", "return_goals"))
                check(0 <= paths <= r <= n and 0 <= goals <= r
                      and bool(paths) == bool(goals) == bool(r), key)
                totals[prefix + "vcs"] += n
                totals[prefix + "returns"] += r
                totals[prefix + "return_goals"] += goals
                if row[prefix + "auto_ms"] != "":
                    elapsed = int(row[prefix + "auto_ms"])
                    check(elapsed >= 0, key)
                    totals[prefix + "timed_arms"] += 1
                    totals[prefix + "auto_ms"] += elapsed
                    totals[prefix + "max_ms"] = max(totals[prefix + "max_ms"], elapsed)
            status = row[prefix + "native"]
            if status:
                available.append(side)
                check(len(status) == 64 and len(row[prefix + "goal"]) in (0, 64), key)
                values = [int(row[prefix + k]) for k in COUNTS]
                check(min(values) >= 0 and sum(values[1:]) == values[0], key)
            else:
                check(not any(row[prefix + k] for k in ("goal", *COUNTS)), key)
        if len(available) < 2:
            label = (available[0] + "_only") if available else "no_report"
        elif any(row["before_" + k] != row["after_" + k] for k in ("native", "goal")):
            label = "changed"
        else:
            label = "identical"
        groups = ["all", key[0], key[3]]
        if int(calls[key[:-1]]["external_cohort"]):
            groups.append("external")
        for group in groups:
            part = summary.setdefault(group, Counter())
            part["arms"] += 1
            part[label] += 1
            if label != "identical":
                continue
            part["with_goal"] += bool(row["after_goal"])
            for side in SIDES:
                for k in COUNTS:
                    part[side + "_" + k] += int(row[side + "_" + k])
            delta = int(row["after_pure_queries"]) - int(row["before_pure_queries"])
            part["fewer" if delta < 0 else "more" if delta > 0 else "same"] += 1
    check(not expected, "incomplete native reports")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("--series", choices=REVERSE_SERIES, default="relations")
    args = parser.parse_args()
    evidence = args.data / "paper/evidence"
    binaries = [read(d / "run.json")["binary_sha256"] for d in (args.before, args.after)]
    check(read(evidence / f"{args.series}.json")["binary_sha256"] == binaries, "executors")
    calls = unique(
        (row for d in SUITES.values() for row in rows_at(args.data / d / f"{args.series}.csv")),
        lambda r: (r["suite"], r["task"], r["input"]),
    )
    rows = list(pairs(capture(args.before), capture(args.after)))
    result = summarize(rows, calls)
    output = evidence / f"{args.series}-queries.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    info = {"binary_sha256": binaries, "csv_sha256": sha(output), "summary": result}
    output.with_suffix(".json").write_text(json.dumps(info, indent=2) + "\n")
    print(result["all"])


if __name__ == "__main__":
    main()
