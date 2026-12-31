"""Audit call projection receipts, then perturb one used Z and one used bool.

Read the completed main_study archive without editing it. Only a fresh Auto
replay sees the changed proposal. Positive checks audit the archived kernel
receipts and their original roots; they do not rerun the proof compiler.
"""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import effect_words
from spectest.core import run_job
from spectest.itp_schedule import bind_proof_roots
from spectest.native_obligations import _obligation_artifacts
from spectest.run_certificates import _checked_kernel_refinement
from tools.benchmark.effect_study import (
    check,
    check_policies,
    collect,
    digest,
    read,
    sha,
    unique,
)
from tools.benchmark.main_study import save
from tools.benchmark.vc_transitions import context

MODES = ("inline", "modular")


def guard_receipt(case, native, owners, projection):
    """Check the proof for this occurrence, never credit another batch member."""
    i = projection["guard_vc"]
    check(type(i) is int and 0 <= i < len(native), "missing guard")
    old, result = native[i], case["vc_results"][i]
    roots = old.get("proof_roots", [])
    check(old["status"] == "UNKNOWN" and old["kind"] == "partial_solve", i)
    check(
        all(
            old.get(k) == result.get(k)
            for k in ("kind", "line", "goal", "path", "proof_roots")
        ),
        i,
    )
    row = dict(projection, roots=roots, status=result["status"])
    if result["status"] != "VALID":
        check(
            case["status"] == case["test_result"] == "UNKNOWN"
            and not case["instance"]["complete"],
            "unverified projection determined a result",
        )
        if decision := result.get("auto_decision"):
            artifact = Path(decision["artifact"])
            check(sha(artifact) == decision["sha256"], artifact)
            body = read(artifact)
            check(body["vc_index"] == i and body["input"]["vc"] == old, artifact)
            row.update(receipt_sha256=decision["sha256"], reason=body["reason"])
        return row
    check(
        roots and all(owners.get("proof_of_" + r) == i for r in roots), "foreign root"
    )
    decision = result["auto_decision"]
    check(
        decision in case["auto_route"]["results"]
        and decision["vc_index"] == i
        and decision["status"] == "VALID"
        and decision["certificate"] == "KERNEL_CHECKED",
        "unverified guard",
    )
    artifact = Path(decision["artifact"])
    check(sha(artifact) == decision["sha256"], artifact)
    proof = read(artifact)
    check(
        proof["vc_index"] == i
        and proof["certificate"] == "KERNEL_CHECKED"
        and proof.get("prior_reason") == "result_projection"
        and _checked_kernel_refinement(case, proof, native, i),
        artifact,
    )
    return dict(
        row,
        certificate=proof["certificate"],
        proof_sha256=proof["proof_program_sha256"],
        receipt_sha256=decision["sha256"],
        compiler_sha256=proof["compiler"]["sha256"],
    )


def audit(case, provenance):
    query = case.get("projection_query")
    projections = (case.get("instance") or {}).get("result_projections", [])
    if case.get("instance") and case.get("stdout"):
        path = Path(case["stdout"])
        executor = read(path)
        native = executor["spec_test"]
        check(
            native["instance"].get("result_projections", []) == projections,
            "changed native projections",
        )
    else:
        check(not projections, "missing native observations")
    if not query:
        check(not projections, "missing proposal query")
        return {"query_error": True} if "projection_query_error" in case else {}
    proposals, seconds = query["proposals"], query["duration_seconds"]
    check(
        proposals and math.isfinite(seconds) and seconds >= 0, "invalid proposal query"
    )
    command = case["command"]
    check(command.count("--effect-values") == 1, "missing proposal argument")
    encoded = command[command.index("--effect-values") + 1].split(";")
    check(
        all(encoded.count(f"{k}={v}") == 1 for k, v in proposals.items()),
        "unsubmitted proposal",
    )
    row = {
        "query_seconds": seconds,
        "proposals": len(proposals),
        "proposals_sha256": digest(proposals),
        "query_manifest_sha256": sha(Path(query["manifest"])),
    }
    if not projections:
        return row
    check(len(native["vc_results"]) == len(case["vc_results"]), "changed VC count")
    unique(projections, lambda p: p["guard_vc"])
    for p in projections:
        check(
            p["term"][:2] in ("Z:", "B:") and proposals.get(p["term"]) == p["value"], p
        )
    owners = {}
    row["executor_sha256"] = sha(path)
    if case["execution_completed"]:
        goal, identity = context(provenance, case)
        owners = bind_proof_roots(
            executor["functionName"],
            native["vc_results"],
            _obligation_artifacts(case, executor),
        )
        row.update(goal_sha256=goal, context_sha256=identity)
    row["guards"] = [
        guard_receipt(case, native["vc_results"], owners, p) for p in projections
    ]
    if any("receipt_sha256" in g for g in row["guards"]):
        check(case["auto_route"]["executor_sha256"] == row["executor_sha256"], path)
    return row


def inventory(folder):
    policies = {}
    run, points = collect(folder, policies=policies)
    check_policies(policies, policies)
    rows = []
    for group in read(folder / "manifest.json"):
        task = group["task"]
        work = (folder if "paired" in group else folder / "fallback") / task
        pair = read(work / "report.json")
        for mode in MODES:
            branch = pair["branches"].get(mode)
            data = read(Path(branch["report"])) if branch else {}
            cases = unique(data.get("results", []), lambda c: c["id"])
            if branch:
                branch_hash = sha(Path(branch["report"]))
            for point in group["inputs"]:
                uid = point["id"]
                facts, values = points[(*task.split("/"), uid)]
                row = {
                    "task": task,
                    "input": uid,
                    "mode": mode,
                    "entry": facts["entry"],
                    "status": values[mode],
                    "bind_sha256": facts["bind_sha256"],
                }
                case = cases.get(uid)
                if case is not None:
                    check(case["status"] == row["status"], uid)
                    row.update(audit(case, data["provenance"]))
                    if "guards" in row:
                        row.update(
                            report_sha256=branch_hash,
                            main_sha256=facts["main_sha256"],
                            entry_sha256=facts["entry_sha256"],
                            original_vcs=len(case["vc_results"]),
                        )
                else:
                    check(row["status"] == "NOT_RUN", uid)
                rows.append(row)
    check(len(rows) == len(points) * len(MODES), "incomplete inventory")
    return run, rows


def summary(rows):
    guards = [g for row in rows for g in row.get("guards", ())]
    audited = [g for g in guards if g.get("certificate") == "KERNEL_CHECKED"]
    return {
        "inputs": len(rows),
        "entry": Counter(r["entry"] for r in rows),
        "statuses": Counter(r["status"] for r in rows),
        "query_inputs": sum("query_seconds" in r for r in rows),
        "query_errors": sum("query_error" in r for r in rows),
        "query_seconds": round(math.fsum(r.get("query_seconds", 0) for r in rows), 6),
        "proposals": sum(r.get("proposals", 0) for r in rows),
        "projected_inputs": sum(bool(r.get("guards")) for r in rows),
        "projected_statuses": Counter(r["status"] for r in rows if r.get("guards")),
        "guard_vcs": len(guards),
        "kinds": Counter(g["term"][0] for g in guards),
        "kernel_checked_guard_vcs": len(audited),
        "kernel_checked_guard_roots": sum(len(g["roots"]) for g in audited),
    }


def select(rows, kind):
    """Smallest passing C input by guard count, VC count, then lexical order."""
    choices = []
    for row in rows:
        if row["status"] != "PASS" or row["entry"] != "C":
            continue
        for guard in row.get("guards", ()):
            if (
                guard["term"].startswith(kind + ":")
                and guard.get("certificate") == "KERNEL_CHECKED"
            ):
                rank = (
                    len(row["guards"]),
                    row["original_vcs"],
                    row["task"],
                    row["input"],
                    row["mode"],
                    guard["term"],
                    guard["guard_vc"],
                )
                choices.append((rank, row, guard))
    check(choices, f"no accepted {kind} guard")
    _, row, guard = min(choices, key=lambda x: x[0])
    return row, guard


def verify_rejection(case, key, value):
    used = [
        p["guard_vc"]
        for p in case["instance"].get("result_projections", ())
        if p["term"] == key and p["value"] == value
    ]
    check(
        used and case["execution_completed"], "mutant was not exercised to completion"
    )
    pending = case["instance"].get("pending_effect_vcs", [])
    check(
        all(
            i in pending
            and case["vc_results"][i]["status"] == "UNKNOWN"
            and case["vc_results"][i]["kind"] == "partial_solve"
            and case["vc_results"][i].get("proof_roots")
            for i in used
        ),
        "mutant lacks an unresolved guard",
    )
    check(
        not case["instance"]["complete"]
        and case["status"] == case["overall"] == case["test_result"] == "UNKNOWN"
        and case["satisfied"] is None,
        "mutant leaked a verdict",
    )
    return used


def challenge(folder, work, row, guard):
    task, uid, mode = row["task"], row["input"], row["mode"]
    path = Path(read(folder / task / "report.json")["branches"][mode]["report"])
    check(sha(path) == row["report_sha256"], path)
    branch = read(path)
    [original] = [c for c in branch["results"] if c["id"] == uid]
    policy = path.parent / "job.json"
    check(sha(policy) == branch["provenance"]["job_sha256"], policy)
    job = read(policy)
    [binding] = [b for b in job["binds"] if b["id"] == uid]
    check(digest(binding) == row["bind_sha256"], "changed input")
    check(
        sha(Path(job["qcp"]["binary"])) == branch["provenance"]["binary_sha256"],
        "executor",
    )
    job.pop("output_dir", None)
    job["binds"] = [binding]
    work.mkdir(parents=True)
    save(work / "job.json", job)
    key, old = guard["term"], int(guard["value"])
    new = str(old - 1 if old > 0 else old + 1)
    compute = effect_words.scalar_proposals

    def change(*args):
        proposals = compute(*args)
        check(digest(proposals) == row["proposals_sha256"], "changed control batch")
        return {**proposals, key: new}

    with patch.object(effect_words, "scalar_proposals", change):
        replay = run_job(work / "job.json", work)
    for name in (
        "binary_sha256",
        "source_sha256",
        "runtime_source_sha256",
        "included_source_sha256",
    ):
        check(replay["provenance"][name] == branch["provenance"][name], name)
    [changed] = replay["results"]
    for field in (
        "arguments",
        "bindings",
        "type_bindings",
        "spec",
        "target_layout",
        "execution_strategy",
        "call_vc",
        "assertion_vc",
        "invariant_vc",
    ):
        check(original[field] == changed[field], field)
    check(
        changed["instance"]["initial_memory"] == original["instance"]["initial_memory"],
        "changed entry memory",
    )
    check(
        changed["projection_query"]["proposals"]
        == {**original["projection_query"]["proposals"], key: new},
        "different mutation",
    )
    used = verify_rejection(changed, key, new)
    return {
        "task": task,
        "input": uid,
        "mode": mode,
        "main_sha256": row["main_sha256"],
        "entry_sha256": row["entry_sha256"],
        "bind_sha256": row["bind_sha256"],
        "term": key,
        "original": str(old),
        "replacement": new,
        "mutated_guard_vcs": used,
        "report_sha256": sha(work / "report.json"),
        "status": changed["status"],
        "test_result": changed["test_result"],
        "reason": changed["reason"],
        "complete": changed["instance"]["complete"],
        "pending": changed["instance"]["pending_effect_vcs"],
        "mutant": audit(changed, replay["provenance"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="completed main_study archive")
    parser.add_argument("work", type=Path, help="fresh output directory")
    parser.add_argument(
        "--audit-only", action="store_true", help="skip negative replays"
    )
    args = parser.parse_args()
    folder, work = args.folder.resolve(), args.work.resolve()
    work.mkdir(parents=True)
    run, rows = inventory(folder)
    stats = {mode: summary([r for r in rows if r["mode"] == mode]) for mode in MODES}
    result = {
        "schema": "tespec-projection-controls/v1",
        "binary_sha256": run["binary_sha256"],
        "script_sha256": sha(Path(__file__)),
        "run_sha256": sha(folder / "run.json"),
        "manifest_sha256": sha(folder / "manifest.json"),
        "selection": select.__doc__,
        "timing": "Sum of recorded projection_query durations in seconds. Overlapping workers count separately.",
        "summary": stats,
        "c_main": {
            mode: summary([r for r in rows if r["mode"] == mode and r["entry"] == "C"])
            for mode in MODES
        },
        "inputs": rows,
        "controls": {},
    }
    print(json.dumps(stats, indent=2), flush=True)
    if not args.audit_only:
        for kind in ("B", "Z"):
            control = challenge(folder, work / kind, *select(rows, kind))
            result["controls"][kind] = control
            print(
                kind, control["task"], control["input"], control["status"], flush=True
            )
    save(work / "projections.json", result)


if __name__ == "__main__":
    main()
