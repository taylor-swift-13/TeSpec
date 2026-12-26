"""Replay the reviewed Auto matrix and publish only complete, single-build batches."""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest.auto_boundaries import _defined_calls, _refuted_boundary
from spectest.core import run_job
from tools.benchmark import organize_tespec_routes as routes
from tools.benchmark.catalog_results import check, qcp_key, receipt, records
from tools.benchmark.current_test_plan import matches_crash, sha256

RESULTS = ROOT / "benchmark/results"
INDEX = RESULTS / "auto.json"
MODES = ("inline", "modular")
read = routes.read


def matrix():
    groups = read(ROOT / "benchmark/programs/index.json")["groups"]
    names = sorted(g["program_group"] for g in groups)
    check(len(set(names)) == len(names), "duplicate group")
    return [
        (name, key, detail)
        for name in names
        for key, detail in routes.inputs(name)[0].items()
    ]


def archived_failures(group, tasks):
    """Recover only the published exceptions. A partial rerun is not a full set of outcomes."""
    data = read(RESULTS / group / "result-cost.json")
    current = data["current_evaluation"]
    if "auto_remaining" in current:
        source = receipt(current["auto_remaining"])
        rows = source["executions"]
    elif "gold_validation" in current:
        rows = receipt(current["gold_validation"])["tespec"]["executions"]
    else:
        ref = current["executions"]
        plan = ROOT / "benchmark/programs" / group / "evaluation-plan.json"
        rows = receipt(ref, sha256(plan))
        for part in ref.get("pointer", "/executions").lstrip("/").split("/"):
            rows = rows[int(part)] if isinstance(rows, list) else rows[part]
    failures = {}
    for row in rows:
        if not row["expected_match"]:
            key = qcp_key(row)
            check(key not in failures and routes.reusable_row(row, tasks[key]), key)
            failures[key] = row["effective_status"]
    latest = [o for o in data["latest_results"] if o.get("route") == "auto"]
    check(sorted(o["strategy"] for o in latest) == list(MODES), group)
    for stat in latest:
        mode = stat["strategy"]
        n = sum(k[2] == mode for k in tasks)
        matches = stat.get("expected_matches", stat.get("auto_matches"))
        check(
            stat["executions"] == n
            and n - matches == sum(k[2] == mode for k in failures),
            group,
        )
    return failures


def summary(rows):
    check(len({("before" in r) for r in rows}) <= 1, "partial baseline")

    def count(items):
        return {
            "executions": len(items),
            "matches": sum(r["expected_match"] for r in items),
            "statuses": dict(
                sorted(Counter(r["effective_status"] for r in items).items())
            ),
            "completed": sum(r["completed"] for r in items),
            "seconds": round(sum(r["seconds"] for r in items), 3),
        }

    result = count(rows)
    result["early_stops"] = dict(
        sorted(
            Counter(r["effective_status"] for r in rows if not r["completed"]).items()
        )
    )
    audits = [r["boundary_check"] for r in rows if "boundary_check" in r]
    result["boundary_checks"] = {
        "replays": len(audits),
        "refutations": sum(bool(a["refuted"]) for a in audits),
        "statuses": dict(sorted(Counter(a["inline_status"] for a in audits).items())),
    }
    result["strategies"] = {
        s: count([r for r in rows if r["strategy"] == s]) for s in MODES
    }
    prior = [r for r in rows if "archive_mismatch" in r]
    result["archive"] = {
        "matches": len(rows) - len(prior),
        "mismatches": dict(
            sorted(Counter(r["archive_mismatch"] for r in prior).items())
        ),
        "recovered": sum(r["expected_match"] for r in prior),
        "regressions": sum(
            not r["expected_match"] and "archive_mismatch" not in r for r in rows
        ),
        "transitions": {
            status: dict(
                sorted(
                    Counter(
                        r["effective_status"]
                        for r in prior
                        if r["archive_mismatch"] == status
                    ).items()
                )
            )
            for status in sorted({r["archive_mismatch"] for r in prior})
        },
    }
    if any("before" in r for r in rows):
        result["before"] = {
            "matches": sum(r["before"]["match"] for r in rows),
            "completed": sum(r["before"]["completed"] for r in rows),
            "statuses": dict(
                sorted(Counter(r["before"]["status"] for r in rows).items())
            ),
            "recovered": sum(
                not r["before"]["match"] and r["expected_match"] for r in rows
            ),
            "regressions": sum(
                r["before"]["match"] and not r["expected_match"] for r in rows
            ),
            "archive_already_matched": sum(r["before"]["match"] for r in prior),
        }
    return result


def load_snapshot(names):
    """Check coverage, provenance, historical deltas and both levels of aggregation."""
    index = read(INDEX)
    check(
        index["schema"] == "tespec-paired-auto/v1"
        and set(names) == index["groups"].keys(),
        INDEX,
    )
    # An experiment may predate the installed release. Retain its original
    # build receipt and verify today's binary independently in that case.
    installed = verified_build(ROOT / "bin/tespec-symexec")
    packaged = index["packaged"]
    if "packaged_receipt" in index:
        archived = receipt(index["packaged_receipt"])
        check(
            not archived["source_dirty"]
            and not archived["smt_source_dirty"]
            and {k: archived[k] for k in installed} == packaged,
            INDEX,
        )
    if (
        "packaged_receipt" not in index
        or installed["sac_revision"] == packaged["sac_revision"]
    ):
        check(packaged == installed, INDEX)
    check(
        all(
            index["packaged"][k] == index["executor"][k]
            for k in ("sac_revision", "smt_revision")
        ),
        INDEX,
    )
    batches, all_rows = {}, []
    for name, ref in index["groups"].items():
        batch = receipt(ref)
        plan = ROOT / "benchmark/programs" / name / "evaluation-plan.json"
        rows = batch["executions"]
        check(
            batch["group"] == name
            and batch["plan_sha256"] == sha256(plan)
            and batch["executor"] == index["executor"]
            and batch["runtime_source_sha256"] == index["runtime_source_sha256"],
            name,
        )
        check(
            batch["summary"] == summary(rows)
            and all(ref[k] == v for k, v in batch["summary"].items()),
            name,
        )
        by_key = records(ref["path"], "/executions", rows, qcp_key)
        tasks = routes.inputs(name)[0]
        check(by_key.keys() == tasks.keys(), name)
        check(
            {qcp_key(r): r["archive_mismatch"] for r in rows if "archive_mismatch" in r}
            == archived_failures(name, tasks),
            name,
        )
        for row in rows:
            check(("before" in row) == ("before_executor" in index), name)
            for dep in row.get("strategies", []):
                check(routes.reference(ROOT / dep["path"]) == dep, dep)
        batches[name] = by_key
        all_rows.extend(rows)
    check(index["summary"] == summary(all_rows), INDEX)
    return index, batches


def verified_build(path):
    meta = read(path.with_name(path.name + ".build.json"))
    check(
        not meta["source_dirty"]
        and not meta["smt_source_dirty"]
        and meta["binary_sha256"] == sha256(path),
        path,
    )
    return {
        k: meta[k]
        for k in ("sac_revision", "smt_revision", "binary_sha256", "build_type")
    }


def execute(task, folder, binary, runtime):
    routes.BINARY, routes.RUNTIME = binary, runtime
    folder.mkdir()
    job, *_ = routes.make_test_job(task, folder)
    run_job(job, folder / "out")


def verified_boundary(report, case):
    """Derive the refutation from the actual paired report before counting it."""
    audit = case.get("boundary_check")
    if not audit:
        check(
            not _defined_calls(case)
            and case["reason"] != "defined_callee_contract_refuted",
            report["report"],
        )
        return None
    path = Path(audit["report"])
    check(sha256(path) == audit["sha256"] and audit["modular_status"] == "PASS", path)
    names = _defined_calls(dict(case, status=audit["modular_status"]))
    replay = read(path)
    (inline,) = replay["results"]
    for key in (
        "source_sha256",
        "spec_sha256",
        "included_source_sha256",
        "binary_sha256",
        "runtime_source_sha256",
    ):
        check(report["provenance"][key] == replay["provenance"][key], path)
    check(
        names
        and inline["status"] == audit["inline_status"]
        and _refuted_boundary(case, inline, names) == audit["refuted"],
        path,
    )
    check(
        case["status"] == ("FAIL" if audit["refuted"] else "PASS")
        and bool(audit["refuted"])
        == (case["reason"] == "defined_callee_contract_refuted"),
        path,
    )
    return {k: v for k, v in audit.items() if k != "report"}


def checked_execution_digest(result):
    """A rejected binding has a checked job and source, but no generated C."""
    digest = result.get("generated_source_sha256")
    if (
        digest is None
        and result["status"] == "UNKNOWN"
        and result.get("reason") == "no_concrete_candidate"
        and result.get("execution_completed") is False
        and not result.get("command")
        and result.get("scope") == "NOT_REPORTED"
    ):
        return None
    check(
        bool(digest) and sha256(Path(result["generated_source"])) == digest,
        "missing or mismatched execution source",
    )
    return digest


def read_run(folder, key, detail, build, runtime, *, previous=False):
    """Verify the selected job, including derived layout jobs, before reading its verdict."""
    (function, source, bind, expected), bits, fault = detail
    job = folder / "job.json"
    plan = read(job)
    path = folder / "out/report.json"
    report = read(path)
    (result,) = report["results"]
    policy, origin = report["vc_policy"], report["provenance"]
    layout = report["layout"]
    source_path = Path(plan["source"])
    digest = sha256(source_path)
    check(origin["binary_sha256"] == build["binary_sha256"], path)
    runtime.add(origin["runtime_source_sha256"])
    check(
        len(runtime) == 1
        and policy["backend"] == "auto"
        and policy["execution_strategy"] == key[2]
        and policy["mode"] == "all-boundaries"
        and policy["smt_timeout_ms"] == 2000
        and policy["rocq_timeout_ms"] == 20000
        and report["function"] == function,
        path,
    )
    check(
        layout.get("original_job_sha256", origin["job_sha256"]) == sha256(job)
        and layout.get("original_source_sha256", origin["source_sha256"]) == digest,
        job,
    )
    check(
        plan["function"] == function
        and plan["binds"] == [dict(bind, id=result["id"])]
        and plan["qcp"]["execution"] == key[2]
        and plan["qcp"]["architecture_bits"] == bits
        and plan["qcp"]["timeout_seconds"] == 30
        and policy["loop_unroll_limit"] == policy["call_depth_limit"] == 64,
        job,
    )
    if not previous or digest != source["sha256"]:
        with TemporaryDirectory() as temp:
            check_job, deps, selected, case_id = routes.make_test_job(
                (key, detail), Path(temp)
            )
            check(result["id"] == case_id and sha256(selected) == digest, job)
            if not previous:
                check(dict(read(check_job), source=str(source_path)) == plan, job)
    status = result["status"]
    check(report["summary"]["total"] == report["summary"][status] == 1, path)
    match = status == expected and (status != "CRASH" or matches_crash(result, fault))
    if previous:
        return {
            "status": status,
            "match": match,
            "reason": result["reason"],
            "completed": result.get("execution_completed") is True,
            "report_sha256": sha256(path),
        }
    row = {
        "variant": key[0],
        "case": key[1],
        "strategy": key[2],
        "function": function,
        "source_sha256": source["sha256"],
        "input_sha256": routes.digest(bind),
        "expected": expected,
        "expected_fault_code": fault,
        "expected_match": match,
        "effective_status": status,
        "native_status": result["auto_route"]["native_status"],
        "reason": result["reason"],
        "completed": result.get("execution_completed") is True,
        "entry": result["precondition_result"],
        "seconds": report["summary"]["duration_seconds"],
        "report_sha256": sha256(path),
        "job_sha256": sha256(job),
        "executed_source_sha256": checked_execution_digest(result),
    }
    if status == "CRASH":
        row["fault_code"] = result["reason"]
        row["fault_checked"] = matches_crash(result, result["reason"])
    if "original_source_sha256" in source:
        row.update(
            original_source_sha256=source["original_source_sha256"],
            qcp_input_fixture_path=source["path"],
        )
    if deps:
        row.update(strategies=deps, relocated_sha256=digest)
    if audit := verified_boundary(report, result):
        row["boundary_check"] = audit
    return row


def save_batch(path, batch):
    """Keep one execution per line so a changed result can be reviewed independently."""
    temp = path.with_suffix(".tmp")
    metadata = {k: v for k, v in batch.items() if k != "executions"}
    header = json.dumps(metadata, indent=2, ensure_ascii=False).removesuffix("\n}")
    rows = (
        json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        for row in batch["executions"]
    )
    temp.write_text(
        header + ',\n  "executions": [\n    ' + ",\n    ".join(rows) + "\n  ]\n}\n",
        encoding="utf-8",
    )
    temp.replace(path)


def publish(tasks, work, binary, previous=None, old_binary=None):
    build = verified_build(binary)
    packaged = verified_build(ROOT / "bin/tespec-symexec")
    check(
        all(build[k] == packaged[k] for k in ("sac_revision", "smt_revision")),
        "build pair",
    )
    index = {
        "schema": "tespec-paired-auto/v1",
        "executor": build,
        "packaged": packaged,
        "groups": {},
    }
    if previous:
        index["before_executor"] = verified_build(old_binary)
    groups, runtime = defaultdict(list), set()
    for i, (group, key, detail) in enumerate(tasks):
        row = read_run(work / str(i), key, detail, build, runtime)
        if previous:
            row["before"] = read_run(
                previous / str(i),
                key,
                detail,
                index["before_executor"],
                runtime,
                previous=True,
            )
        groups[group].append(row)
    (index["runtime_source_sha256"],) = runtime
    batches = {}
    for name, rows in groups.items():
        failures = archived_failures(name, routes.inputs(name)[0])
        for row in rows:
            if qcp_key(row) in failures:
                row["archive_mismatch"] = failures[qcp_key(row)]
        plan = ROOT / "benchmark/programs" / name / "evaluation-plan.json"
        batches[name] = {
            "group": name,
            "plan_sha256": sha256(plan),
            "executor": build,
            "runtime_source_sha256": index["runtime_source_sha256"],
            "summary": summary(rows),
            "executions": rows,
        }
    index["summary"] = summary([r for batch in groups.values() for r in batch])
    for name, batch in batches.items():
        path = RESULTS / name / "auto.json"
        save_batch(path, batch)
        index["groups"][name] = {**routes.reference(path), **batch["summary"]}
    temp = INDEX.with_suffix(".tmp")
    temp.write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    temp.replace(INDEX)
    print(json.dumps(index["summary"], indent=2))


def snapshot(tasks, work, binary, output, previous=None, old_binary=None):
    """Write a standalone matrix. Optionally compare only undecided inputs."""
    build = verified_build(binary)
    old = verified_build(old_binary) if previous else None
    runtime, rows = set(), []
    for i, (group, key, detail) in enumerate(tasks):
        row = read_run(work / str(i), key, detail, build, runtime)
        item = {
            "group": group,
            "qcp_input_id": routes.digest([group, *key[:2]])[:16],
            **row,
        }
        if previous and row["effective_status"] == "UNKNOWN":
            prior = read_run(
                previous / str(i), key, detail, old, runtime, previous=True
            )
            item.update(
                {
                    "previous_" + k: prior[k]
                    for k in ("status", "reason", "report_sha256")
                }
            )
        rows.append(item)
    fields = list(dict.fromkeys(k for r in rows for k in r if k != "boundary_check"))
    with output.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("Executor", build, "runtime", runtime, "previous", old)
    print(Counter((r["strategy"], r["effective_status"]) for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "work", type=Path, help="Fresh directory outside the benchmark tree"
    )
    parser.add_argument("--binary", type=Path, default=routes.BINARY)
    parser.add_argument("--runtime", type=Path, default=routes.RUNTIME)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--collect", action="store_true", help="Validate an already completed run"
    )
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--old-binary", type=Path)
    parser.add_argument(
        "--snapshot",
        type=Path,
        help="Write a standalone CSV without replacing published results. "
        "With --previous, compare only UNKNOWN inputs.",
    )
    args = parser.parse_args()
    if bool(args.previous) != bool(args.old_binary):
        parser.error("--previous and --old-binary must be supplied together")
    tasks = matrix()
    routes.BINARY, routes.RUNTIME = args.binary.resolve(), args.runtime.resolve()
    verified_build(routes.BINARY)
    work = args.work.resolve()
    if not args.collect:
        work.mkdir(parents=True)
        order = list(range(len(tasks)))
        if args.previous and not args.snapshot:
            # Start the slowest inputs first. Scheduling has no access to verdicts.
            def duration(i):
                return read(args.previous / str(i) / "out/report.json")["summary"][
                    "duration_seconds"
                ]

            order.sort(key=duration, reverse=True)
        with ProcessPoolExecutor(args.workers) as pool:
            jobs = [
                pool.submit(
                    execute, tasks[i][1:], work / str(i), routes.BINARY, routes.RUNTIME
                )
                for i in order
            ]
            for count, job in enumerate(as_completed(jobs), 1):
                job.result()
                if count % 100 == 0 or count == len(jobs):
                    print(f"Auto {count}/{len(jobs)}", flush=True)
    if args.snapshot:
        snapshot(
            tasks, work, routes.BINARY, args.snapshot, args.previous, args.old_binary
        )
    else:
        publish(tasks, work, routes.BINARY, args.previous, args.old_binary)


if __name__ == "__main__":
    main()
