"""Replay the entire previous depth cohort through the public C-main CLI."""

import argparse
import json
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest.loop_schedule import FACTOR, INITIAL_LIMIT, fits
from tools.benchmark.effect_study import check, digest, read, sha, unique

HASHES = ("source_sha256", "main_sha256", "entry_sha256")


def audit(rows, previous):
    remaining = unique(previous["inputs"], lambda r: (r["task"], r["input"]))
    for row in rows:
        key = (row["task"], row["input"])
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
    return {
        "first": Counter(r["first"] for r in rows),
        "selected": sum(r["selected"] for r in rows),
        "paired": Counter(r["paired"] for r in rows),
    }


def identity(case):
    return digest([
        case["arguments"], case["bindings"], case["type_bindings"], case["spec"],
        case["instance"]["initial_memory"],
    ])


def by_id(rows):
    return unique(rows, lambda r: r["id"])


def replay(folder, output, task, refs, binary):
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
    start = time.monotonic()
    proc = subprocess.run(cmd, check=False, cwd=ROOT, capture_output=True, text=True)
    seconds = time.monotonic() - start
    check(proc.returncode in (0, 1), proc.stderr[-800:])
    path = output / "report.json"
    final = read(path)
    check(final == json.loads(proc.stdout), task)
    plan = final.get("loop_schedule", {})
    first = read(Path(plan["first"]["report"])) if "first" in plan else final
    retry = read(Path(plan["retry"]["report"])) if "retry" in plan else None
    for report in (first, retry):
        if report:
            stamps = report["provenance"]
            check(stamps["binary_sha256"] == binary and sha(Path(report["job"])) == stamps["job_sha256"]
                  and stamps["source_sha256"] == sha(Path(job["source"])), task)
    before, after = by_id(first["results"]), by_id(final["results"])
    again = by_id(retry["results"]) if retry else {}
    binds = by_id(read(Path(first["job"]))["binds"])
    frozen = by_id(read(Path(retry["job"]))["binds"]) if retry else {}
    check(before.keys() == after.keys() == binds.keys() == inputs.keys(), task)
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
            "inline": result["inline"]["status"], "modular": result["modular"]["status"],
            "complete": result["instance"]["complete"], "report_sha256": sha(path),
        })
    return rows, round(seconds, 6)


def run(prior, cohort, output):
    previous = read(cohort)
    groups = defaultdict(list)
    for row in previous["inputs"]:
        groups[row["task"]].append(row)
    rows, times = [], {}
    for task, group in groups.items():
        batch, times[task] = replay(prior / task, output / task, task, group, previous["binary_sha256"])
        print(task, times[task], flush=True)
        rows.extend(batch)
    return {
        "cohort_sha256": sha(cohort), "binary_sha256": previous["binary_sha256"],
        "inputs": rows, "job_seconds": times, "summary": audit(rows, previous),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("prior", "cohort", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    data = run(args.prior.resolve(), args.cohort, args.out.resolve())
    (args.out / "cli.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
