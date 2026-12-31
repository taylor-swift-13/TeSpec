"""Isolate call projections on a published post-entry timeout cohort.

Use a new Python interpreter per modular arm. For modules the ablation
disables the scalar batch. For streams it also disables the on-demand
predicate channel. Audit saved artifacts outside the timed region.
"""

import argparse
import csv
import json
import os
import resource
import sys
from collections import Counter
from contextlib import nullcontext
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest import effect_queries, effect_words
from spectest.core import run_job
from tools.benchmark.automation import checked_timeout
from tools.benchmark.effect_study import SUITES, check, digest, read, sha, unique
from tools.benchmark.main_study import save
from tools.benchmark.projection_controls import audit

ARMS = ("off", "on")
BASELINES = ("modules", "streams")
EVIDENCE = ROOT / "paper/evidence/modules-automation.json"


def sequence(index):
    return ARMS if index % 2 == 0 else ARMS[::-1]


def selected(evidence, calls):
    candidates = {}
    for row in evidence["arms"]:
        if row["arm"] != "modular" or not row.get("timeout_after_proof"):
            continue
        key = (row["suite"], row["task"], row["input"])
        if int(calls[key]["external_cohort"]):
            check(key not in candidates, "duplicate cohort row")
            candidates[key] = row["timeout_after_proof"]
    expected = evidence["summary"]["external"]["modular"]["all"]["timeout_after_proof"]
    check(len(candidates) == expected, "incomplete timeout cohort")
    return dict(sorted(candidates.items()))


def verify_runtime(validated):
    manifest = validated / "study-frozen.sha256"
    expected = {
        path: h
        for h, path in (
            line.split("  ", 1) for line in manifest.read_text().splitlines()
        )
    }
    for root in (ROOT, validated / "study"):
        actual = {
            str(p.relative_to(root)): sha(p)
            for name in ("spectest", "runtime/tespec")
            for p in (root / name).rglob("*")
            if p.suffix in (".py", ".v")
        }
        check(actual == expected, f"runtime differs from frozen study at {root}")
    return sha(manifest)


def prepare(archive, validated, baseline="modules"):
    check(baseline in BASELINES, "unknown baseline")
    runtime = verify_runtime(validated)
    cohort = EVIDENCE.with_name(f"{baseline}-automation.json")
    evidence = read(cohort)
    check(
        read(archive / "run.json")["without_hints"], "historical inputs contain hints"
    )
    check(
        read(archive / "run.json")["binary_sha256"] == evidence["binary_sha256"],
        "wrong archive",
    )
    binary = validated / "release/bin/symexec"
    build = read(binary.with_suffix(".build.json"))
    check(sha(binary) == build["binary_sha256"], "executor changed")
    tables = [ROOT / directory / f"{baseline}.csv" for directory in SUITES.values()]
    rows = []
    for path in tables:
        with path.open() as fp:
            rows.extend(csv.DictReader(fp))
    calls = unique(rows, lambda r: (r["suite"], r["task"], r["input"]))
    candidates = selected(evidence, calls)
    check(candidates, "empty timeout cohort")
    jobs = []
    for index, (key, receipt) in enumerate(candidates.items()):
        suite, task, uid = key
        published = calls[key]
        folder = archive / suite / task
        base = folder / "inputs" / uid
        branch = Path(read(folder / "report.json")["branches"]["modular"]["report"])
        original = read(branch)
        policy = branch.parent / "job.json"
        job = read(policy)
        check(sha(policy) == original["provenance"]["job_sha256"], policy)
        check(original["provenance"]["binary_sha256"] == evidence["binary_sha256"], key)
        [old] = [r for r in original["results"] if r["id"] == uid]
        check(checked_timeout(old) == receipt, key)
        [bind] = [b for b in job["binds"] if b["id"] == uid]
        opts = job["qcp"]
        check(
            opts["execution"] == "modular"
            and opts["call_vc"]
            and opts["assertion_vc"]
            and opts["invariant_vc"],
            key,
        )
        limits = {
            k: opts[k]
            for k in ("loop_unroll_limit", "call_depth_limit", "timeout_seconds")
        }
        check("/".join(map(str, limits.values())) == published["limits"], key)
        check(
            published["entry"] == "C"
            and sha(base / "main.c") == published["main_sha256"]
            and sha(base / "entry.json") == published["entry_sha256"]
            and sha(Path(job["source"])) == published["source_sha256"]
            and dict(read(base / "entry.json"), id=uid) == bind
            and digest(bind) == published["bind_sha256"],
            key,
        )
        job.pop("output_dir", None)
        job["binds"] = [bind]
        opts["binary"] = str(binary)
        point = {
            k: published[k]
            for k in (
                "suite",
                "task",
                "input",
                "source_sha256",
                "main_sha256",
                "entry_sha256",
                "bind_sha256",
                "runtime_sha256",
            )
        }
        point.update(
            order=list(sequence(index)),
            prior=receipt,
            limits=limits,
            prior_job_sha256=sha(policy),
            job_sha256=digest(job),
        )
        jobs.append((point, job))
    plan = {
        "schema": "tespec-scalar-ablation/v1",
        "binary_sha256": build["binary_sha256"],
        "sac_revision": build["sac_revision"],
        "runtime_manifest_sha256": runtime,
        "cohort_sha256": sha(cohort),
        "tables_sha256": [sha(p) for p in tables],
        "prior_binary_sha256": evidence["binary_sha256"],
        "inputs": [p for p, _ in jobs],
    }
    if baseline == "streams":
        plan.update(schema="tespec-projection-ablation/v1", baseline=baseline)
    return plan, jobs


def cpu():
    return sum(
        (r.ru_utime + r.ru_stime)
        for r in (
            resource.getrusage(resource.RUSAGE_SELF),
            resource.getrusage(resource.RUSAGE_CHILDREN),
        )
    )


def worker(folder, arm, baseline="modules"):
    gate = (
        patch.object(effect_words, "scalar_proposals", return_value={})
        if arm == "off"
        else nullcontext()
    )
    channel = (
        patch.object(effect_queries, "prepare", return_value=None)
        if baseline == "streams" and arm == "off"
        else nullcontext()
    )
    with gate as disabled, channel as blocked:
        start, initial = monotonic(), cpu()
        result = run_job(folder / "job.json", folder)
        wall, usage = monotonic() - start, cpu() - initial
    [case] = result["results"]
    save(
        folder / "measurement.json",
        {
            "pid": os.getpid(),
            "arm": arm,
            "wall_seconds": wall,
            "cpu_seconds": usage,
            "disabled_queries": disabled.call_count if disabled else 0,
            **(
                {"disabled_preparations": blocked.call_count if blocked else 0}
                if baseline == "streams"
                else {}
            ),
            "status": case["status"],
            "report_sha256": sha(folder / "report.json"),
            "job_sha256": sha(folder / "job.json"),
        },
    )


def measure(work, plan, jobs):
    work.mkdir(parents=True)
    save(work / "plan.json", plan)
    for index, (point, job) in enumerate(jobs):
        for arm in point["order"]:
            folder = work / f"{index:02d}" / arm
            folder.mkdir(parents=True)
            save(folder / "job.json", job)
            process = get_context("spawn").Process(
                target=worker, args=(folder, arm, plan.get("baseline", "modules"))
            )
            process.start()
            process.join()
            check(process.exitcode == 0, f"worker failed at {folder}")
            m = read(folder / "measurement.json")
            print(
                index,
                point["task"],
                point["input"],
                arm,
                m["status"],
                round(m["wall_seconds"], 2),
                flush=True,
            )


def entry_identity(case, point, bind):
    """A timeout can hide the replayed heap but cannot supply an entry proof."""
    from spectest.concrete_memory import Memory

    [attempt] = [a for a in case["entry_match"]["attempts"] if a.get("proof")]
    proof = attempt["proof"]
    manifest = Path(attempt["original_manifest"])
    check(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["supported"]
        and sha(manifest) == proof["manifest_sha256"]
        and sha(Path(read(manifest)["files"]["goal"])) == proof["goal_sha256"]
        and sha256(proof["proof_program"].encode()).hexdigest()
        == proof["proof_program_sha256"],
        "unbound entry receipt",
    )
    identity = {
        k: proof[k] for k in ("proof_roots", "goal_sha256", "proof_program_sha256")
    }
    check(identity == point["prior"], "changed Require or proof")
    source_hash = sha(Path(attempt["original_source"]))
    bound_hash = sha(Path(attempt["execution_source"]))
    layout_hash = digest(case["target_layout"])
    check(
        source_hash == attempt["original_source_sha256"]
        and case["generated_source_sha256"]
        == (bound_hash if case["execution_completed"] else source_hash)
        and layout_hash == attempt["target_layout_sha256"],
        "entry source or layout",
    )
    memory = Memory.observed_cells(bind["memory"])
    check(
        case["arguments"] == bind["args"]
        and case["memory_search"]["fixed"]
        and Memory.observed_cells(case["memory_search"]["plan"]["cells"]) == memory,
        "changed input",
    )
    instance = case["instance"]
    if case["execution_completed"]:
        observed = instance["initial_memory"] + case["memory_search"].get(
            "caller_frame", []
        )
        check(
            instance["entry_confirmed"]
            and case["memory_search"]["exact_memory_match"]
            and Memory.observed_cells(observed) == memory,
            "changed observed entry",
        )
    check(
        instance["entry_only"] and not instance["complete"], "not a modular observation"
    )
    return {
        "certificate": proof["certificate"],
        "entry_goal_sha256": identity["goal_sha256"],
        "assumptions_sha256": digest(proof["assumptions"]),
        "layout_sha256": layout_hash,
        "layout_premises_sha256": digest(attempt["layout_premises"]),
        "entry_source_sha256": source_hash,
        "bound_source_sha256": bound_hash,
        "logic_sha256": digest(
            [case[k] for k in ("spec", "bindings", "type_bindings")]
        ),
        "input_sha256": digest([case["arguments"], memory]),
        "compiler_sha256": proof["compiler"]["sha256"],
    }


def raw_inventory(report, case):
    """Count the returned execution inventory only, excluding Require probes."""
    from spectest.itp_schedule import bind_proof_roots
    from spectest.native_obligations import _checked_events, _obligation_artifacts
    from spectest.run_certificates import _checked_refinements

    stdout = Path(case["stdout"]).read_bytes()
    executor = json.loads(stdout)
    native = executor["spec_test"]
    vcs = native["vc_results"]
    final = case["vc_results"]
    check(
        len(vcs) == len(final)
        and all(
            all(
                orig.get(k) == new.get(k)
                for k in ("kind", "path", "goal", "line", "proof_roots")
            )
            for orig, new in zip(vcs, final)
        ),
        "changed native VCs",
    )
    pending = {i for i, v in enumerate(vcs) if v["status"] == "UNKNOWN"}
    unresolved = [v for v in final if v["status"] == "UNKNOWN"]
    counts = {
        "raw_vcs": len(vcs),
        "raw_by_kind": Counter(v["kind"] for v in vcs),
        "raw_unknown": len(pending),
        "raw_vcs_sha256": digest(vcs),
        "remaining_unknown": len(unresolved),
        "remaining_by_kind": Counter(v["kind"] for v in unresolved),
        "remaining_reasons": Counter(
            (v.get("auto_decision") or {}).get("reason", "unclassified")
            for v in unresolved
        ),
        "vc_ready": False,
        "kernel_checked_vcs": 0,
    }
    if not case["execution_completed"]:
        return counts
    check(
        case["precondition_result"] == "SAT"
        and case["phases"]["execution"] == "PASS"
        and _checked_events(case, native, report["function"]),
        "unconfirmed symbolic execution",
    )
    check(_checked_refinements(case, stdout, vcs, final), "unbound refinement")
    binding = _obligation_artifacts(case, executor, allow_automatic=True)
    owners = bind_proof_roots(report["function"], vcs, binding)
    covered = set(owners) == set(binding["interface_roots"]) and pending <= set(
        owners.values()
    )
    counts.update(
        vc_ready=covered and bool(counts["raw_by_kind"]["return"]),
        goal_sha256=binding["sha256"]["goal"],
        original_roots=len(binding["interface_roots"]),
        mapped_roots=len(owners),
        kernel_checked_vcs=sum(
            v["status"] == "VALID"
            and v.get("auto_decision", {}).get("certificate") == "KERNEL_CHECKED"
            for v in final
        ),
    )
    return counts


def outcome(folder, arm, plan, point, job):
    m = read(folder / "measurement.json")
    report = read(folder / "report.json")
    [case] = report["results"]
    prov = report["provenance"]
    check(
        m["arm"] == arm
        and case["id"] == point["input"]
        and m["report_sha256"] == sha(folder / "report.json")
        and m["job_sha256"] == prov["job_sha256"] == sha(folder / "job.json")
        and job == read(folder / "job.json"),
        "changed trial",
    )
    check(
        prov["binary_sha256"] == plan["binary_sha256"]
        and prov["source_sha256"] == point["source_sha256"]
        and prov["runtime_source_sha256"] == point["runtime_sha256"]
        and case["execution_strategy"] == "modular"
        and all(case[k] for k in ("call_vc", "assertion_vc", "invariant_vc")),
        "different treatment context",
    )
    check(
        case["status"] == m["status"] and m["disabled_queries"] == int(arm == "off"),
        "wrong treatment",
    )
    streams = plan.get("baseline") == "streams"
    if streams:
        check(
            m["disabled_preparations"] == int(arm == "off"), "wrong predicate treatment"
        )
    identity = entry_identity(case, point, job["binds"][0])
    identity["included_source_sha256"] = prov["included_source_sha256"]
    timed_out = checked_timeout(case) is not None
    if timed_out:
        check(
            case["status"] == "UNKNOWN"
            and not case["execution_completed"]
            and m["wall_seconds"] >= point["limits"]["timeout_seconds"],
            "invalid timeout",
        )
    projection = audit(case, prov)
    check(arm == "on" or not projection, "leaked projection proposals")
    guards = projection.get("guards", [])
    details = {
        "status": case["status"],
        "reason": case["reason"],
        "timeout_after_proof": timed_out,
        "execution_completed": case["execution_completed"],
        "entry_match": case["entry_match"]["status"],
        "disabled_queries": m["disabled_queries"],
        "wall_seconds": round(m["wall_seconds"], 6),
        "cpu_seconds": round(m["cpu_seconds"], 6),
        "report_sha256": m["report_sha256"],
        "guard_vcs": len(guards),
        "checked_guard_vcs": sum(
            g.get("certificate") == "KERNEL_CHECKED" for g in guards
        ),
        "guards_by_kind": Counter(g["term"][0] for g in guards),
        "guards_sha256": digest(guards),
        "recorded_proposals": projection.get("proposals", 0),
        "proposals_sha256": projection.get("proposals_sha256"),
        "recorded_query_seconds": projection.get("query_seconds"),
        **raw_inventory(report, case),
    }
    if streams:
        details.update(
            disabled_preparations=m["disabled_preparations"],
            relation_proposals=projection.get("relation_proposals", 0),
            predicate_queries=projection.get("predicate_queries", 0),
            predicate_answers=projection.get("predicate_answers", 0),
            predicate_queries_sha256=projection.get("predicate_queries_sha256"),
        )
    if details["status"] == "PASS":
        check(
            details["vc_ready"]
            and details["guard_vcs"] == details["checked_guard_vcs"]
            and not details["remaining_unknown"],
            "unverified PASS",
        )
    return identity, details, m["pid"]


def summarize(rows):
    from statistics import median

    totals = {}
    for arm in ARMS:
        data = [row[arm] for row in rows]
        totals[arm] = {
            "status": Counter(r["status"] for r in data),
            **{
                k: sum((Counter(r[k]) for r in data), Counter())
                for k in (
                    "raw_by_kind",
                    "guards_by_kind",
                    "remaining_by_kind",
                    "remaining_reasons",
                )
            },
            **{
                k: sum(r[k] for r in data)
                for k in (
                    "timeout_after_proof",
                    "execution_completed",
                    "vc_ready",
                    "raw_vcs",
                    "raw_unknown",
                    "remaining_unknown",
                    "kernel_checked_vcs",
                    "guard_vcs",
                    "checked_guard_vcs",
                )
            },
            "inputs_with_guards": sum(r["guard_vcs"] > 0 for r in data),
            "wall_seconds": round(sum(r["wall_seconds"] for r in data), 6),
            "median_wall_seconds": round(median(r["wall_seconds"] for r in data), 6),
            "cpu_seconds": round(sum(r["cpu_seconds"] for r in data), 6),
        }
        if "predicate_queries" in data[0]:
            for key in (
                "recorded_proposals",
                "relation_proposals",
                "predicate_queries",
                "predicate_answers",
            ):
                totals[arm][key] = sum(r[key] for r in data)
    pairs = [(row["off"], row["on"]) for row in rows]
    recovered = [
        on for off, on in pairs if off["timeout_after_proof"] and on["vc_ready"]
    ]
    return {
        **totals,
        "pairs": len(rows),
        "orders": Counter("-".join(r["order"]) for r in rows),
        "status_changes": Counter(
            off["status"] + "/" + on["status"] for off, on in pairs
        ),
        "both_timeout": sum(
            off["timeout_after_proof"] and on["timeout_after_proof"]
            for off, on in pairs
        ),
        "timeout_to_ready": len(recovered),
        "timeout_to_ready_status": Counter(r["status"] for r in recovered),
        "timeout_to_ready_with_checked_guards": sum(
            r["guard_vcs"] > 0 and r["guard_vcs"] == r["checked_guard_vcs"]
            for r in recovered
        ),
        "ready_to_timeout": sum(
            off["vc_ready"] and on["timeout_after_proof"] for off, on in pairs
        ),
        "wall_seconds_saved": round(
            totals["off"]["wall_seconds"] - totals["on"]["wall_seconds"], 6
        ),
    }


def analyze(work, plan, jobs):
    rows, pids = [], set()
    for index, (point, job) in enumerate(jobs):
        row = dict(point)
        for arm in point["order"]:
            identity, result, pid = outcome(
                work / f"{index:02d}" / arm, arm, plan, point, job
            )
            check(pid not in pids, "reused process")
            pids.add(pid)
            check(
                row.setdefault("entry", identity) == identity, "mismatched pair entries"
            )
            row[arm] = result
        rows.append(row)
    stats = summarize(rows)
    result = dict(
        plan,
        inputs=rows,
        summary=stats,
        processes=len(pids),
        method="One fresh process per modular call. Off returns no scalar proposals. On uses the ordinary evaluator.",
        readiness="Completed symbolic execution with a return VC and complete native-to-original root coverage.",
        timing="Elapsed time inside run_job, including entry checking, execution and Auto. CPU includes child processes.",
        query_accounting="Only proposals retained in the final report count. A timeout may discard a replay query.",
    )
    if plan.get("baseline") == "streams":
        result.update(
            method="One fresh process per modular call. Off disables scalar and relation proposals and the predicate channel. On uses the ordinary evaluator.",
            query_accounting="Counts cover retained batch proposals and answered predicate requests. Query time covers batch preparation only. A timeout may discard the replay transcript.",
        )
    save(work / "scalars.json", result)
    print(json.dumps(stats, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "archive", type=Path, help="published baseline main_study directory"
    )
    parser.add_argument("validated", type=Path, help="frozen study and release parent")
    parser.add_argument("work", type=Path, help="new trial directory")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--baseline", choices=BASELINES, default="modules")
    args = parser.parse_args()
    plan, jobs = prepare(
        args.archive.resolve(), args.validated.resolve(), args.baseline
    )
    work = args.work.resolve()
    if not args.audit_only:
        measure(work, plan, jobs)
    check(plan == read(work / "plan.json"), "trial plan changed")
    verify_runtime(args.validated.resolve())
    analyze(work, plan, jobs)


if __name__ == "__main__":
    main()
