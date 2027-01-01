"""Replay the depth cohort through the public C-main CLI.

--audit COHORT CLI_JSON recomputes the plan, debit and spending from receipts.
--verify PRIOR COHORT OUT re-extracts the receipts from the original reports.
"""

import argparse
import json
import math
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest.execution_pair import _caller_instance, _same_entry, _verdict
from spectest.loop_schedule import FACTOR, INITIAL_LIMIT, _dependencies, fits
from tools.benchmark.effect_study import check, digest, read, sha, unique

HASHES = ("source_sha256", "main_sha256", "entry_sha256")
ARMS = ("inline", "modular")
MEASURED = ("status", "reason", "duration_seconds", "native_elapsed_seconds")


def _native_groups(rows):
    """Rebuild the two-stage filter without trusting eligibility or batch reserves."""
    groups = defaultdict(list)
    totals = {m: {"first": [], "retry": []} for m in ARMS}
    overruns = []
    for row in rows:
        groups[row["task"]].append(row)
    for task, batch in groups.items():
        limit = batch[0]["timeout_seconds"]
        shared = {}
        projected, eligible = {}, []
        for row in batch:
            first = row.get("native", {}).get("first", {})
            check(row["timeout_seconds"] == limit and set(first) == set(ARMS)
                  and row["first"] == "UNKNOWN" and type(row["complete"]) is bool
                  and any(a["reason"] == "loop_unroll_limit" for a in first.values()), task)
            arms = projected[row["input"]] = {
                mode: {k: first[mode][k] for k in MEASURED} for mode in ARMS
            }
            if fits(arms, FACTOR, limit):
                eligible.append(arms)
        if len(eligible) > 1:
            reserve = max(arm["native_elapsed_seconds"] for a in eligible for arm in a.values())
            for a in eligible:
                for arm in a.values():
                    arm["batch_elapsed_seconds"] = reserve
        selected = [a for a in projected.values() if fits(a, FACTOR, limit)]
        remaining = None
        if selected:
            remaining = limit - max(arm["native_elapsed_seconds"] for a in selected for arm in a.values())
            check(0 < remaining <= limit, task)
        for row in batch:
            k = task, row["input"]
            data = row["native"]
            first, retry = data["first"], data["retry"]
            chosen = retry or first
            verdict, _ = _verdict(chosen["inline"], chosen["modular"], True,
                                  {"complete": row["complete"]}, "CAPTURE")
            check(verdict == row["paired"] and row["arms"] == projected[row["input"]]
                  and row["selected"] is fits(row["arms"], FACTOR, limit)
                  and data["retry_timeout_seconds"] == remaining
                  and set(retry) == (set(ARMS) if row["selected"] else set()), k)
            for mode in ARMS:
                spent = {}
                for stage, reports, budget, loops in (
                    ("first", first, limit, INITIAL_LIMIT),
                    ("retry", retry, remaining, INITIAL_LIMIT * FACTOR),
                ):
                    if not reports:
                        continue
                    item = reports[mode]
                    receipts = (item["report_sha256"], item["job_sha256"])
                    elapsed, cost = item["duration_seconds"], item["native_elapsed_seconds"]
                    check(all(type(v) in (int, float) and math.isfinite(v) for v in (elapsed, cost))
                          and 0 <= elapsed <= cost and item["timeout_seconds"] == budget
                          and shared.setdefault((mode, stage), receipts) == receipts
                          and item["loop_unroll_limit"] == loops
                          and item["call_depth_limit"] == row["call_depth_limit"]
                          and item["entry"] == row["first_entry"]
                          and item["context"] == first[mode]["context"]
                          and all(re.fullmatch("[a-f0-9]{64}", item[f])
                                  for f in ("report_sha256", "job_sha256", "context", "entry")), (k, mode, stage))
                    totals[mode][stage].append(cost)
                    spent[stage] = cost
                check(chosen[mode]["status"] == row[mode], (k, mode))
                # A process can return after its deadline. Do not clip measured
                # time, discard the input or infer a different verdict.
                extra = sum(spent.values()) - limit
                tail = spent.get("retry", 0) - (remaining or 0)
                if extra > 0 or tail > 0:
                    overruns.append(dict(task=task, input=k[1], arm=mode,
                                        total_excess=max(0, extra), retry_excess=max(0, tail)))
    return {mode: {s: round(math.fsum(v), 6) for s, v in costs.items()}
            for mode, costs in totals.items()} | {"overruns": overruns}


def audit(rows, previous):
    remaining = unique(previous["inputs"], lambda r: (r["task"], r["input"]))
    for row in rows:
        key = (row["task"], row["input"])
        check(key in remaining, key)
        ref = remaining.pop(key)
        check(all(ref[k] == row[k] for k in HASHES)
              and ref["original_limit"] == INITIAL_LIMIT
              and ref["timeout_seconds"] == row["timeout_seconds"]
              and ref["call_depth_limit"] == row["call_depth_limit"], key)
        check(row["first_entry"] == row["final_entry"] and row["same_entry"] is True, key)
        check(row["selected"] == fits(row["arms"], FACTOR, row["timeout_seconds"]), key)
        if not row["selected"]:
            check(row["first"] == row["paired"], key)
        if row["paired"] == "PASS":
            check(row["complete"] and row["inline"] == row["modular"] == "PASS", key)
    check(not remaining, "missing CLI input")
    summary = {
        "first": Counter(r["first"] for r in rows),
        "selected": sum(r["selected"] for r in rows),
        "paired": Counter(r["paired"] for r in rows),
    }
    if any("native" in r or any("native_elapsed_seconds" in arm for arm in r["arms"].values())
           for r in rows):
        summary["native_seconds"] = _native_groups(rows)
    return summary


def identity(case):
    return digest([
        case["arguments"], case["bindings"], case["type_bindings"], case["spec"],
        case["instance"]["initial_memory"],
    ])


def by_id(rows):
    return unique(rows, lambda r: r["id"])


def _empty_replay(arm, itp, name):
    """An unanswered replay may leave an Auto UNKNOWN entirely unchanged."""
    return (arm["itp_status"] == arm["status"] == arm["auto_status"] == "UNKNOWN"
            and itp.get("candidate_policy") == "replay_only" and itp.get("model_calls") == 0
            and itp.get("decided_executions") == 0 and name in itp.get("missing_candidates", ()))


def _receipts(pair, settings, *, allow_empty_replay=False, allow_expired_retry=False):
    """Take costs from each Auto report, not its copy in the scheduler plan."""
    merged = by_id(pair["results"])
    records = {name: {} for name in merged}
    cases = {}
    for mode in ARMS:
        branch = pair["branches"][mode]
        path = Path(branch["report"])
        data = read(path)
        job = Path(data["job"])
        config = read(job)["qcp"]
        stamps = data["provenance"]
        policy = data["vc_policy"]
        fields = ("loop_unroll_limit", "call_depth_limit", "timeout_seconds")
        check(stamps["job_sha256"] == sha(job)
              and all(stamps[k] == v for k, v in pair["provenance"].items() if k != "job_sha256")
              and all(config[f] == settings[f] for f in fields)
              and config["execution"] == mode == policy["execution_strategy"]
              and policy == branch["vc_policy"] and policy["backend"] == "auto"
              and policy["call_vc"] is True and policy["invariant_vc"] is True
              and policy["assertion_vc"] is (mode == "modular")
              and all(config[k] == policy[k] for k in fields[:2]), (path, mode))
        cases[mode] = by_id(data["results"])
        check(cases[mode].keys() == merged.keys(), path)
        report_hash = sha(path)
        for name, case in cases[mode].items():
            row = merged[name]
            arm = row[mode]
            unconfirmed = (allow_expired_retry and row["same_entry"] is None and row["status"] == "UNKNOWN")
            check((row["same_entry"] is True or unconfirmed) and (
                      arm["itp_status"] == "NOT_RUN"
                      or allow_empty_replay and _empty_replay(arm, branch["itp"], name))
                  and case["status"] == arm["status"] == arm["auto_status"]
                  and case["reason"] == arm["reason"], (name, mode))
            receipt = records[name][mode] = {
                **{k: case[k] for k in MEASURED}, **{k: config[k] for k in fields},
                "report_sha256": report_hash, "job_sha256": stamps["job_sha256"],
            }
            if unconfirmed and case.get("instance", {}).get("initial_memory") is None:
                # A timed-out readback never supplied a checked heap or an entry branch.
                attempts = case.get("entry_match", {}).get("attempts", [])
                check(arm["status"] == "UNKNOWN" and (
                    arm["reason"] == "qcp_timeout" or (
                        arm["reason"] == "execution_timeout_after_entry_proof" and attempts
                        and attempts[-1].get("reason") == "qcp_timeout"
                        and attempts[-1].get("proof", {}).get("certificate") == "KERNEL_CHECKED")),
                    (name, mode, "missing entry"))
                receipt.update(entry=None, context=None)
                continue
            entry = identity(dict(case, instance=_caller_instance(case)))
            if mode == "inline" or not unconfirmed:
                check(entry == identity(row), (name, mode, "caller heap"))
            receipt.update(entry=entry, context=digest([
                case["target_layout"], case["instance"]["entry_branch"],
                case["memory_search"].get("caller_frame"), case.get("externals"),
                case["generated_source_sha256"], _dependencies(case),
            ]))
    for name, row in merged.items():
        check(_same_entry(cases["inline"][name], cases["modular"][name]) is row["same_entry"], name)
    return records


def replay(folder, output, task, refs, binary, *, verify=False):
    job = read(folder / "job.json")
    q = job["qcp"]
    check(q["execution"] == "both" and q["memory_scope"] == "caller"
          and q["loop_unroll_limit"] == INITIAL_LIMIT and sha(Path(q["binary"])) == binary, task)
    cmd = [
        sys.executable, "-m", "spectest", "run", job["source"], "--function", job["function"],
        "--qcp-binary", q["binary"], "--qcip-root", q["qcip_root"], "--compact",
        "--output-dir", str(output), "--call-depth-limit", str(q["call_depth_limit"]),
        "--timeout", str(q["timeout_seconds"]),
    ]
    for inc in q["include_dirs"]:
        cmd.extend(["-I", inc])
    inputs = {}
    for i, ref in enumerate(refs, 1):
        base = folder / "inputs" / ref["input"]
        main, entry = base / "main.c", base / "entry.json"
        check([sha(Path(job["source"])), sha(main), sha(entry)] == [ref[k] for k in HASHES], task)
        cmd.extend(["--main", str(main)])
        inputs[f"main_{i}"] = ref, read(entry)
    path = output / "report.json"
    seconds = None
    if not verify:
        start = time.monotonic()
        proc = subprocess.run(cmd, check=False, cwd=ROOT, capture_output=True, text=True)
        seconds = round(time.monotonic() - start, 6)
        check(proc.returncode in (0, 1), proc.stderr[-800:])
        check(read(path) == json.loads(proc.stdout), task)
    final = read(path)
    plan = final.get("loop_schedule", {})
    first = read(Path(plan["first"]["report"])) if "first" in plan else final
    retry = read(Path(plan["retry"]["report"])) if "retry" in plan else None
    check(plan["factor"] == FACTOR and plan["initial_limit"] == INITIAL_LIMIT
          and plan["timeout_seconds"] == q["timeout_seconds"], task)
    settings = read(Path(first["job"]))["qcp"]
    check(all(settings[k] == q[k] for k in q), task)
    retry_timeout = plan.get("retry_timeout_seconds")
    if retry:
        check(all(retry["provenance"][k] == v for k, v in first["provenance"].items()
                  if k != "job_sha256"), task)
        check(read(Path(retry["job"]))["qcp"] == dict(
            settings, loop_unroll_limit=INITIAL_LIMIT * FACTOR, timeout_seconds=retry_timeout
        ), task)
    first_costs = _receipts(first, settings)
    retry_costs = _receipts(retry, read(Path(retry["job"]))["qcp"]) if retry else {}
    for report in (first, retry):
        if report:
            stamps = report["provenance"]
            check(stamps["binary_sha256"] == binary and sha(Path(report["job"])) == stamps["job_sha256"]
                  and stamps["source_sha256"] == sha(Path(job["source"])), task)
    before, after = by_id(first["results"]), by_id(final["results"])
    again = by_id(retry["results"]) if retry else {}
    binds = by_id(read(Path(first["job"]))["binds"])
    frozen = by_id(read(Path(retry["job"]))["binds"]) if retry else {}
    check(before.keys() == after.keys() == binds.keys() == inputs.keys() == plan["plan"].keys(), task)
    check(again.keys() == frozen.keys() == {k for k, v in plan.get("plan", {}).items()
                                             if v["selected"]}, task)
    rows = []
    for name, (ref, entry) in inputs.items():
        old, result = before[name], after[name]
        check(binds[name] == dict(entry, id=name), name)
        check(all(result[k] == v for k, v in again.get(name, old).items()), name)
        if name in again:
            check(frozen[name] == dict(binds[name], values=old["bindings"],
                                       types=old["type_bindings"], spec=old["spec"]), name)
        for mode in ("inline", "modular"):
            arm = result[mode]
            check(arm["itp_status"] == "NOT_RUN" and arm["status"] == arm["auto_status"], name)
        rows.append({
            "task": task, "input": ref["input"], **{k: ref[k] for k in HASHES},
            "timeout_seconds": q["timeout_seconds"], "call_depth_limit": q["call_depth_limit"],
            "first_entry": identity(old), "final_entry": identity(result),
            "first": old["status"], "paired": result["status"], "selected": name in again,
            "arms": plan["plan"][name]["arms"], "same_entry": result["same_entry"],
            "native": {"first": first_costs[name], "retry": retry_costs.get(name, {}),
                       "retry_timeout_seconds": retry_timeout},
            "inline": result["inline"]["status"], "modular": result["modular"]["status"],
            "complete": result["instance"]["complete"], "report_sha256": sha(path),
        })
    return rows, seconds


def run(prior, cohort, output, *, verify=False):
    previous = read(cohort)
    groups = defaultdict(list)
    for row in previous["inputs"]:
        groups[row["task"]].append(row)
    rows, times = [], {}
    for task, group in groups.items():
        batch, times[task] = replay(prior / task, output / task, task, group, previous["binary_sha256"],
                                    verify=verify)
        if not verify:
            print(task, times[task], flush=True)
        rows.extend(batch)
    return {
        "cohort_sha256": sha(cohort), "binary_sha256": previous["binary_sha256"],
        "inputs": rows, "job_seconds": times, "summary": audit(rows, previous),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--audit", action="store_true")
    parser.add_argument("prior", type=Path, nargs="?")
    for field in ("cohort", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.audit != (args.prior is None):
        parser.error("expected --audit COHORT CLI_JSON or [--verify] PRIOR COHORT OUT")
    if args.audit or args.verify:
        data = read(args.out if args.audit else args.out / "cli.json")
        prev = read(args.cohort)
        check(data["cohort_sha256"] == sha(args.cohort)
              and data["binary_sha256"] == prev["binary_sha256"]
              and set(data["job_seconds"]) == {r["task"] for r in data["inputs"]}
              and all(0 < t < math.inf for t in data["job_seconds"].values())
              and audit(data["inputs"], prev) == data["summary"], "CLI evidence")
        if args.verify:
            again = run(args.prior.resolve(), args.cohort, args.out.resolve(), verify=True)
            check(dict(again, job_seconds=data["job_seconds"]) == data, "CLI raw reports")
    else:
        args.out.mkdir(parents=True)
        data = run(args.prior.resolve(), args.cohort, args.out.resolve())
        (args.out / "cli.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(json.dumps(data["summary"], sort_keys=True))
