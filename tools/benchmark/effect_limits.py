"""Sensitivity analysis on every C input with a reported unfolding cutoff."""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.benchmark.effect_study import ROOT, SUITES, check, measurements, read, sha
from tools.benchmark.main_study import save, tasks, trial


def selected(cases):
    return {
        (r["suite"] + "/" + r["task"], r["input"]): r
        for r in cases
        if r["entry"] == "C"
        and any(
            r[run + "_" + arm + "_reason"] in ("loop_unroll_limit", "call_depth_limit")
            for run in ("before", "after")
            for arm in ("inline", "modular")
        )
    }


def rerun(groups, inputs, out, limit):
    records = []
    seen = set()
    for key, (job, points) in groups:
        points = {i: pair for i, pair in points.items() if (key, i) in inputs}
        if not points:
            continue
        policy = job["qcp"]
        for name in ("loop_unroll_limit", "call_depth_limit"):
            policy[name] = max(limit, policy[name])
        result = trial((key, (job, points)), out=out)
        report = read(Path(result["paired"]["report"]))
        check(report["provenance"]["binary_sha256"] == sha(Path(policy["binary"])), key)
        arms = {}
        for name in ("inline", "modular"):
            branch = report["branches"][name]
            check(not branch["itp"].get("model_calls"), key)
            data = read(Path(branch["report"]))
            arms[name] = {case["id"]: case for case in data["results"]}
        for point, measured in zip(result["inputs"], report["results"], strict=True):
            tag = (key, point["id"])
            check(tag not in seen and measured["id"] == point["id"], tag)
            seen.add(tag)
            original = inputs[tag]
            for field in ("main_sha256", "source_sha256", "entry_sha256"):
                check(point[field] == original[field], tag)
            check(measured["replay"] == "CAPTURE", tag)
            observed = measurements(
                measured,
                arms["inline"][point["id"]],
                arms["modular"].get(
                    point["id"], {"status": "NOT_RUN", "reason": "no_concrete_entry"}
                ),
            )
            records.append(
                {
                    "task": key,
                    "input": point["id"],
                    "main_sha256": point["main_sha256"],
                    "primary": original["after_paired"],
                    "primary_reason": original["after_reason"],
                    "extended": observed["paired"],
                    "extended_reason": observed["reason"],
                    "inline_detail": observed["inline_detail"],
                    "modular_detail": observed["modular_detail"],
                    "inline": observed["inline"],
                    "modular": observed["modular"],
                    "complete": bool(observed["complete"]),
                }
            )
    check(seen == inputs.keys(), "missing driver")
    return sorted(records, key=lambda row: (row["task"], row["input"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--limit", type=int, default=2048)
    for name in ("binary", "runtime", "qcp", "fe"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    check(args.limit > 0 and not args.out.exists(), args.out)
    inputs = {}
    for folder in SUITES.values():
        with (ROOT / folder / "effects.csv").open() as f:
            inputs.update(selected(csv.DictReader(f)))
    groups = tasks(
        args.qcp,
        args.fe,
        args.binary.resolve(),
        args.runtime.resolve(),
        without_hints=True,
    )
    args.out.mkdir(parents=True)
    results = rerun(groups, inputs, args.out.resolve(), args.limit)
    save(
        args.out / "limits.json",
        {"binary": sha(args.binary), "limit": args.limit, "inputs": results},
    )


if __name__ == "__main__":
    main()
