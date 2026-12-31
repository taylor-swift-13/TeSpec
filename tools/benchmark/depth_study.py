"""Sensitivity of joint Auto outcomes to a uniform increase in the loop bound.

Select the cohort from an earlier study, before observing the new verdicts.
Run both arms again from each original C main, with all other limits fixed.
"""

import argparse
import csv
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.benchmark.effect_study import MODES, SUITES, check, collect, read, sha
from tools.benchmark.main_study import tasks, trial


def cohort():
    selected = {}
    for directory in SUITES.values():
        with (ROOT / directory / "instantiation.csv").open() as source:
            for r in csv.DictReader(source):
                if r["entry"] == "C" and any(
                    r[f"after_{arm}_reason"] == "loop_unroll_limit" for arm in MODES[:2]
                ):
                    selected[r["suite"] + "/" + r["task"], r["input"]] = r
    return selected


def limited(values, prefix=""):
    return values[prefix + "paired"] == "UNKNOWN" and any(
        values[prefix + mode + "_reason"] == "loop_unroll_limit" for mode in MODES[:2]
    )


def retry_cohort(folder, binary):
    """Retry only open C calls with a bound failure, keeping both arms together."""
    run, inputs = collect(folder)
    check(run["binary_sha256"] == sha(binary), "changed retry binary")
    return {
        (suite + "/" + task, uid): facts
        for (suite, task, uid), (facts, values) in inputs.items()
        if facts["entry"] == "C" and limited(values)
    }


def fits(arms, factor, timeout):
    """Estimate the cost of a deeper path using only the first run.

    Only an unfolding stop can motivate this retry. A timeout or proof
    failure in the other arm needs a different intervention. This estimate
    affects scheduling only. Every selected input gets a fresh paired run.
    """
    check(factor > 1 and timeout > 0 and set(arms) == set(MODES[:2]), "retry policy")
    limited_arm = False
    for arm in arms.values():
        elapsed = arm["duration_seconds"]
        check(type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0,
              "invalid measured duration")
        if arm["status"] == "PASS":
            continue
        if arm["status"] != "UNKNOWN" or arm["reason"] != "loop_unroll_limit":
            return False
        limited_arm = True
        if elapsed * factor > timeout:
            return False
    return limited_arm


def schedule(folder, selected, factor):
    from tools.benchmark.vc_transitions import cases

    samples = {}
    for (suite, task, uid, arm), _, case in cases(folder):
        key = suite + "/" + task, uid
        if key in selected:
            sample = samples.setdefault(key, {})
            check(arm not in sample, (key, arm))
            sample[arm] = {k: case[k] for k in ("status", "reason", "duration_seconds")}
    plan = []
    for key, point in sorted(selected.items()):
        timeout = int(point["limits"].split("/")[-1])
        plan.append({
            "task": key[0], "input": key[1], "entry_sha256": point["entry_sha256"],
            "timeout_seconds": timeout, "arms": samples[key],
            "selected": fits(samples[key], factor, timeout),
        })
    return plan


def describe(out, rows, factor, binary):
    """Keep native timeouts visible even when a failed entry hides their cause."""
    reports = {}
    for row in rows:
        task, uid = row["task"], row["input"]
        if task not in reports:
            reports[task] = {}
            paired = read(out / task / "report.json")
            for mode in MODES[:2]:
                path = Path(paired["branches"][mode]["report"])
                result = read(path)
                job = path.parent / "job.json"
                provenance = result["provenance"]
                check(sha(job) == provenance["job_sha256"], job)
                check(provenance["binary_sha256"] == binary, path)
                qcp = read(job)["qcp"]
                cases = {c["id"]: c for c in result["results"]}
                reports[task][mode] = qcp, cases, sha(path)
        row["entry_errors"] = {}
        row["checks"] = {}
        for mode, (qcp, cases, report_sha) in reports[task].items():
            case = cases[uid]
            check(row[mode] == case["status"], (task, uid, mode))
            vcs = case.get("vc_results", [])
            row["checks"][mode] = {
                "report_sha256": report_sha,
                "vcs": Counter(v["kind"] + "/" + v["status"] for v in vcs),
                "return_value": (case.get("instance") or {}).get("return_value"),
            }
            check(row["trial_limit"] == qcp["loop_unroll_limit"], task)
            for key in ("call_depth_limit", "timeout_seconds"):
                check(row.setdefault(key, qcp[key]) == qcp[key], task)
            attempts = (case.get("entry_match") or {}).get("attempts", [])
            messages = [
                a["execution_error"] for a in attempts if a.get("execution_error")
            ]
            for attempt in attempts:
                if attempt.get("reason") == "qcp_execution_error":
                    executor = Path(attempt["execution_source"]).with_name("executor.json")
                    error = read(executor).get("errormessage") if executor.is_file() else None
                    messages.append((error or {}).get("Main Error Message", "qcp_execution_error"))
            if messages:
                row["entry_errors"][mode] = messages
    return {
        "factor": factor,
        "binary_sha256": binary,
        "paired": Counter(r["paired"] for r in rows),
        "inputs": rows,
    }


def run(args):
    selected = retry_cohort(args.retry_from, args.binary) if args.retry_from else cohort()
    check(args.factor > 1, "retry factor must increase the bound")
    if args.fit_timeout:
        plan = schedule(args.retry_from, selected, args.factor)
        # Freeze the decision before observing any result at greater depth.
        (args.out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        for row in plan:
            if not row["selected"]:
                selected.pop((row["task"], row["input"]))
    groups = tasks(
        args.qcp,
        args.fe,
        args.binary.resolve(),
        args.runtime.resolve(),
        without_hints=True,
    )
    records = []
    for task, (job, points) in groups:
        inputs = {i: p for i, p in points.items() if (task, i) in selected}
        if not inputs:
            continue
        old = job["qcp"]["loop_unroll_limit"]
        for uid in inputs:
            settings = job["qcp"]
            limits = (old, settings["call_depth_limit"], settings["timeout_seconds"])
            check(selected[task, uid]["limits"] == "/".join(map(str, limits)), "changed retry limits")
        job["qcp"]["loop_unroll_limit"] = old * args.factor
        started = time.monotonic()
        result = trial((task, (job, inputs)), out=args.out)
        elapsed = time.monotonic() - started
        report = read(Path(result["paired"]["report"]))
        cases = {c["id"]: c for c in report["results"]}
        check(cases.keys() == inputs.keys(), "incomplete paired execution")
        for point in result["inputs"]:
            i = point["id"]
            case = cases[i]
            ref = selected.pop((task, i))
            hashes = {
                k: point[k] for k in ("main_sha256", "source_sha256", "entry_sha256")
            }
            check(
                all(ref[k] == value for k, value in hashes.items()),
                "changed fixed entry",
            )
            row = dict(
                task=task,
                input=i,
                **hashes,
                original_limit=old,
                trial_limit=old * args.factor,
                paired=case["status"],
                reason=case["reason"],
                complete=bool(case["instance"].get("complete")),
                inline=case["inline"]["status"],
                modular=case["modular"]["status"],
                job_seconds=round(elapsed, 6) if i == next(iter(inputs)) else None,
            )
            records.append(row)
            print(task, i, row["paired"], row["reason"], row["complete"], flush=True)
    check(not selected, "missing inputs")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    for field in ("qcp", "fe", "binary", "runtime"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--factor", type=int, default=32)
    parser.add_argument("--retry-from", type=Path, help="select all current unfolding failures from a main study")
    parser.add_argument("--fit-timeout", action="store_true",
                        help="retry if extrapolated arm times fit the original per-arm timeout")
    args = parser.parse_args()
    if args.fit_timeout and not args.retry_from:
        parser.error("--fit-timeout requires --retry-from")
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    rows = run(args)
    data = describe(args.out, rows, args.factor, sha(args.binary))
    if args.fit_timeout:
        data["plan"] = read(args.out / "plan.json")
    (args.out / "depth.json").write_text(json.dumps(data, indent=2) + "\n")
