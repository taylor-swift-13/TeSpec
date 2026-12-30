"""Run untouched FormalEval specifications with the shared task input plan."""

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest import core
from tools.benchmark.formaleval_bind import bind, project
from tools.benchmark.formaleval_inputs import examples
from tools.benchmark.formaleval_sources import DEFAULT_ROOT, build_index
from tools.contract_regression import check
from tools.qcp_regression import sha


def save(path, item):
    path.write_text(
        json.dumps(item, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    )


def qcp_job(root, row, binary, runtime):
    q = row["qcp"]
    src = root / q["path"]
    lib = root / "QualifiedCProgramming/QCP_examples"
    paths = [
        src.parent,
        *(lib / s for s in ("QCP_demos_LLM", "QCP_demos_human", "stdlib")),
    ]
    if any(not p.is_dir() for p in paths) or sha(src) != q["sha256"]:
        raise ValueError(f"missing inputs for {row['task']}")
    return {
        "source": str(src),
        "function": q["function"],
        "qcp": {
            "binary": str(binary),
            "include_dirs": [str(p) for p in paths],
            "qcip_root": str(runtime),
        },
    }


def proposed(root, row, contract):
    points = examples(root, row)
    if not points or len(points) != len({p["id"] for p in points}):
        raise ValueError(row["task"])
    supplementary = ROOT / "benchmark/formaleval/witnesses.json"
    review = json.loads(supplementary.read_bytes()).get(row["task"], {})
    if not review.keys() <= {p["id"] for p in points}:
        raise ValueError("unknown witness input")
    for e in points:
        p = project(row, e)
        try:
            e["bind"] = bind(p, contract, e["id"])
        except ValueError as exc:
            if str(exc) != "no typed floating memory binding":
                raise
            e["blocked"] = str(exc)
            continue
        values = e["bind"]["values"]
        missing = {v["name"] for v in contract["with"]} - values.keys()
        if e["id"] in review:
            w = review[e["id"]]
            if (
                not missing
                or w["values"].keys() != missing
                or sha(root / w["library"]) != w["source_sha256"]
                or not w["evidence"]
            ):
                raise ValueError("stale witness")
            values.update(w["values"])
        elif missing:
            raise ValueError(f"{e['id']}: missing With values {missing}")
    return points


def prepare(task):
    root, out, row, binary, runtime = task
    key = row["task"]
    job = qcp_job(root, row, binary, runtime)
    folder = out / key
    folder.mkdir()
    source = folder / "source"
    [entry] = check(
        dict(job, query="contract", binds=[{"id": "unbound", "law": {"entry": True}}]),
        source,
    )
    export = source / "contracts/unbound/frontend.json"
    doc = json.loads(export.read_bytes())
    if doc["execution"] != "NOT_RUN" or doc["contract"]["function"] != job["function"]:
        raise ValueError("unexpected export")
    points = proposed(root, row, doc["contract"])
    record = {
        "task": key,
        "export": sha(export),
        "source": row["qcp"]["sha256"],
        "entry": entry["status"],
        "reason": entry["reason"],
        "points": points,
    }
    save(folder / "plan.json", record)
    return record


def test(task):
    root, out, row, binary, runtime, record, mode = task
    target = out / row["task"] / mode
    target.mkdir()
    job = qcp_job(root, row, binary, runtime)
    job["binds"] = [p["bind"] for p in record["points"] if "bind" in p]
    results = {}
    if job["binds"]:
        if mode == "entry":
            job["query"] = "contract"
            job["binds"] = [dict(b, law={"entry": True}) for b in job["binds"]]
            items = check(job, target / "out")
            for b in job["binds"]:
                if (
                    sha(target / "out/contracts" / b["id"] / "frontend.json")
                    != record["export"]
                ):
                    raise ValueError("export changed")
        else:
            job["qcp"].update(
                execution=mode,
                loop_unroll_limit=64,
                call_depth_limit=64,
                timeout_seconds=30,
            )
            if mode == "inline":
                job["qcp"].update(call_vc=True, assertion_vc=True)
            save(target / "job.json", job)
            report = core.run_job(target / "job.json", target / "out")
            policy = report["vc_policy"]
            if policy["execution_strategy"] != mode or not (
                policy["call_vc"] and policy["assertion_vc"]
            ):
                raise ValueError(f"wrong VC policy {policy}")
            if report["provenance"]["source_sha256"] != row["qcp"]["sha256"]:
                raise ValueError("source changed")
            items = report["results"]
        for b, t in zip(job["binds"], items, strict=True):
            if b["id"] != t["id"]:
                raise ValueError("point reordered")
            results[t["id"]] = {
                k: t[k]
                for k in (
                    "status",
                    "reason",
                    "execution_completed",
                    "precondition_result",
                    "phases",
                    "generated_source_sha256",
                    "relation",
                )
                if k in t
            }
    for p in record["points"]:
        if "blocked" in p:
            results[p["id"]] = {"status": "UNSUPPORTED_BIND", "reason": p["blocked"]}
    save(target / "actual.json", results)
    return results


def run(a, rows=None):
    start = time.monotonic()
    root = a.root.resolve()
    out = a.out.resolve()
    if not a.resume:
        out.mkdir(parents=True)
    if rows is None:
        rows = build_index(root)
    target = out / "index.json"
    if target.exists():
        if rows != json.loads(target.read_bytes()):
            raise ValueError("source changed")
    else:
        save(target, rows)
    tasks = [(root, out, r, a.binary.resolve(), a.runtime.resolve()) for r in rows]
    with ProcessPoolExecutor(a.jobs) as pool:
        records = {}
        todo = {}
        for task in tasks:
            k = task[2]["task"]
            plan = out / k / "plan.json"
            if a.resume and plan.exists():
                rec = json.loads(plan.read_bytes())
                export = plan.parent / "source/contracts/unbound/frontend.json"
                doc = json.loads(export.read_bytes())
                current = proposed(root, task[2], doc["contract"])
                if rec["export"] != sha(export) or current != rec["points"]:
                    raise ValueError("input plan changed")
                records[k] = rec
            else:
                todo[pool.submit(prepare, task)] = k
        for f in as_completed(todo):
            records[todo[f]] = f.result()
        print("Declarations", Counter(r["entry"] for r in records.values()), flush=True)
        todo = {}
        # Use elapsed times only to schedule the queue. The plan, budgets
        # and output order never depend on earlier execution results.
        prior = getattr(a, "schedule_from", None)
        if prior:
            seconds = Counter()
            for report in prior.glob("*/*/out/report.json"):
                if report.parents[1].name in a.modes:
                    summary = json.loads(report.read_bytes()).get("summary", {})
                    seconds[report.parents[2].name] += summary.get("duration_seconds", 0)
            tasks.sort(key=lambda task: -seconds[task[2]["task"]])
        for task in tasks:
            k = task[2]["task"]
            for mode in a.modes:
                dest = out / k / mode
                if a.resume and (dest / "actual.json").exists():
                    continue
                todo[pool.submit(test, (*task, records[k], mode))] = (k, mode)
        errors = []
        for n, f in enumerate(as_completed(todo), 1):
            try:
                f.result()
            except (ValueError, OSError, RuntimeError, core.JobError) as e:
                errors.append(todo[f])
                print("ERROR", todo[f], repr(e)[:304], flush=True)
            if n % 25 == 0 or n == len(todo):
                print(n, len(todo), round(time.monotonic() - start, 2), flush=True)
    if errors:
        raise ValueError(f"{len(errors)} incomplete jobs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--binary", type=Path, default=core.bundled_qcp_binary())
    parser.add_argument("--runtime", type=Path, default=core.bundled_qcip_root())
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=("entry", "inline", "modular"),
        default=["entry", "inline", "modular"],
    )
    parser.add_argument(
        "--schedule-from", type=Path, help="Start longer tasks first using a prior output directory"
    )
    parser.add_argument("--resume", action="store_true")
    run(parser.parse_args())
