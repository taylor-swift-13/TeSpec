"""Check one concrete transition against bodies and against call contracts."""

import hashlib
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import core
from .auto_job import prepare_job_layout, run_auto_job
from .auto_route import (
    DEFAULT_ROCQ_TIMEOUT_MS,
    DEFAULT_SMT_TIMEOUT_MS,
    validate_timeouts,
)
from .concrete_memory import Memory
from .errors import JobError
from .itp_schedule import guarded_return_index
from .main_export import export_driver
from .paired_entry import Admissions
from .routes import read, run_residual_itp, write
from .verdict import CASE_STATUSES


def _inputs(job, bits):
    """Separate observations before either VCG sees the entry."""
    outcomes = {}
    binds = job.get("binds", [{"id": "auto"}])
    if not isinstance(binds, list):
        raise JobError("binds must be a non-empty array")
    for index, row in enumerate(binds):
        core._require_object(row, f"binds[{index}]")
        if "outcome" not in row:
            continue
        name = core._safe_case_id(row.get("id"), index)
        post = core._require_object(row.pop("outcome"), "outcome")
        if (
            "args" not in row
            or "memory" not in row
            or post.keys() != {"return", "memory"}
            or not isinstance(post["memory"], list)
            or type(post["return"]) not in (int, str, dict, type(None))
        ):
            raise JobError(
                "a concrete execution requires args, memory and outcome {return, memory}"
            )
        if isinstance(post["return"], dict):
            from .record_values import validate_result

            validate_result(post["return"], bits)
        outcomes[name] = (post["return"], Memory.from_binding(bits, post["memory"]))
    core._job_bind_cases(job)
    return binds, outcomes


def _caller_instance(case):
    """Reattach the checked frame for replay only, outside the assertion prover."""
    obs = case.get("instance", {})
    frame = case.get("memory_search", {}).get("caller_frame")
    if not frame or "caller_frame" in obs:
        return obs
    full = dict(obs, caller_frame=frame)
    for key in ("initial_memory", "final_memory"):
        if obs.get(key) is not None:
            full[key] = Memory.observed_cells(obs[key] + frame)
    return full


def _entry(case):
    """Freeze the observed heap, preserving lvalue names needed for globals."""
    row = core.resolved_binding(case)
    before = _caller_instance(case).get("initial_memory")
    if before is not None:
        cells = Memory.observed_cells(before)
        planned = case.get("memory_search", {}).get("plan", {}).get("cells", [])
        row["memory"] = planned if Memory.observed_cells(planned) == cells else cells
    return row


def _same_entry(left, right):
    if left.get("memory_search", {}).get("caller_frame") != right.get("memory_search", {}).get("caller_frame"):
        return False
    for key in (
        "arguments",
        "type_bindings",
        "bindings",
        "spec",
        "externals",
        "target_layout",
    ):
        if left.get(key) != right.get(key):
            return False
    a = left.get("instance", {}).get("initial_memory")
    b = right.get("instance", {}).get("initial_memory")
    if a is None or b is None:
        return None
    return Memory.observed_cells(a) == Memory.observed_cells(b)


def _replay(instance, outcome):
    if outcome is None:
        return "CAPTURE"
    if not instance.get("complete"):
        return "INCOMPLETE"
    value, memory = outcome
    if value != instance["return_value"] or not memory.matches(
        instance["final_memory"]
    ):
        return "MISMATCH"
    return "MATCHED"


def _verdict(left, right, same, instance, replay):
    if same is False:
        return "ERROR", "different_entries"
    if replay == "MISMATCH":
        return "ERROR", "execution_mismatch"
    for status in ("ERROR", "CRASH", "FAIL", "INVALID", "UNKNOWN"):
        for name, arm in (("inline", left), ("modular", right)):
            if arm["status"] == status:
                return status, name + "_" + arm["reason"]
    if (
        same is not True
        or not instance.get("complete")
        or left["status"] != "PASS"
        or right["status"] != "PASS"
    ):
        return "UNKNOWN", "unconfirmed_execution"
    return "PASS", "both_passed"


def _arm(case, verdicts):
    auto = case["status"]
    itp = verdicts.get(case["id"])
    result = {
        **{
            k: case[k]
            for k in ("safety_evidence", "safety_realization", "safety_refutation", "safety_check",
                      "interpretation_evidence")
            if k in case
        },
        "auto_status": auto,
        "itp_status": itp or "NOT_RUN",
        "status": itp or auto,
        "reason": "itp_" + itp.lower() if itp and itp != auto else case["reason"],
    }
    match = case.get("entry_match", {})
    attempts = match.get("attempts", ())
    if (match.get("status") == "UNKNOWN" and attempts and attempts[0].get("candidate") == 0
            and "resource_law" in attempts[0]):
        # Conditional on the imported law and confined to this proposal.
        # The original precondition and fallback verdict remain authoritative.
        result["entry_evidence"] = {
            k: attempts[0][k]
            for k in ("candidate", "root", "goal_sha256", "compiler_sha256", "resource_law")
        }
    return result


def _prepare(path, job):
    qcp = job.setdefault("qcp", {})
    for key in ("execution", "execution_strategy"):
        if qcp.pop(key, "both") != "both":
            raise JobError("conflicting qcp.execution and qcp.execution_strategy")
    if qcp.keys() & {"call_vc", "assertion_vc", "invariant_vc"}:
        raise JobError("paired execution fixes both boundary policies")
    itp = core._require_object(job.pop("itp", {}), "itp")
    if (
        itp.keys() - {"generate", "proof_cache"}
        or type(itp.get("generate", False)) is not bool
    ):
        raise JobError("expected itp.generate (boolean) and optional itp.proof_cache")
    cache = (
        core._resolve(path.parent, itp["proof_cache"], "itp.proof_cache")
        if "proof_cache" in itp
        else None
    )
    for key in ("source", "spec_file"):
        if key == "source" or job.get(key) is not None:
            job[key] = str(core._resolve(path.parent, job.get(key), key))
    if "qcip_root" in qcp:
        qcp["qcip_root"] = str(
            core._resolve(path.parent, qcp["qcip_root"], "qcp.qcip_root")
        )
    config = core._parse_qcp_config(job, path.parent, Path(job["source"]).parent)
    binds, outcomes = _inputs(job, config.architecture_bits)
    return binds, outcomes, itp.get("generate", False), cache


def _check_pair(job, binds, work, smt_ms, rocq_ms):
    # Preflight and stage the library once. The QCP frontend embeds absolute
    # include paths, so independent staging would yield different source hashes.
    common = work / "entry.json"
    write(common, dict(job, binds=binds))
    layout = prepare_job_layout(common, work)
    prepared = read(layout["job"]) if "job" in layout else job

    admissions = Admissions()

    def check(strategy, rows):
        folder = work / strategy
        folder.mkdir()
        branch = folder / "job.json"
        policy = dict(
            prepared["qcp"],
            execution=strategy,
            call_vc=True,
            assertion_vc=strategy == "modular",
            invariant_vc=True,
        )
        write(branch, dict(prepared, qcp=policy, binds=rows, output_dir=str(folder)))
        with admissions.arm(strategy):
            return run_auto_job(branch, folder, smt_ms, rocq_ms, paired_layout=layout)

    # With a fixed heap both VCGs can start immediately. For partial requests
    # capture one entry in inline, even when checking its postcondition fails.
    if all("memory" in b for b in binds):
        with ThreadPoolExecutor(max_workers=2) as pool:
            bodies = pool.submit(check, "inline", binds)
            contracts = pool.submit(check, "modular", binds)
            inline, modular = bodies.result(), contracts.result()
    else:
        inline = check("inline", binds)
        frozen = [
            _entry(c)
            for c in inline["results"]
            if "generated_inputs" in c and c["status"] != "ERROR"
        ]
        modular = check("modular", frozen) if frozen else None

    if modular:
        for key in (
            "source_sha256",
            "spec_sha256",
            "included_source_sha256",
            "binary_sha256",
            "runtime_source_sha256",
        ):
            if inline["provenance"][key] != modular["provenance"][key]:
                raise JobError("changed input or executor between execution strategies")
    return inline, modular


def run_pair(path, raw, job, output, smt_ms, rocq_ms):
    started = time.monotonic()
    validate_timeouts(
        DEFAULT_SMT_TIMEOUT_MS if smt_ms is None else smt_ms,
        DEFAULT_ROCQ_TIMEOUT_MS if rocq_ms is None else rocq_ms,
    )
    binds, outcomes, generate, cache = _prepare(path, job)
    output.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="pair-", dir=output))
    inline, modular = _check_pair(job, binds, work, smt_ms, rocq_ms)
    by_id = {c["id"]: c for c in modular["results"]} if modular else {}
    matches, replays = {}, {}
    excluded = set()
    for case in inline["results"]:
        name = case["id"]
        matches[name] = _same_entry(case, by_id[name]) if name in by_id else None
        replays[name] = _replay(_caller_instance(case), outcomes.get(name))
        if matches[name] is False or replays[name] == "MISMATCH":
            excluded.add(name)

    arms = {}
    decisions = {}
    for name, branch in (("inline", inline), ("modular", modular)):
        if branch is None:
            continue
        stats, verdicts = run_residual_itp(
            branch,
            work / name / "fallback",
            generate=generate,
            proof_cache=cache,
            exclude=excluded,
        )
        arms[name] = {
            "report": branch["report"],
            "itp": stats,
            "vc_policy": branch["vc_policy"],
        }
        decisions[name] = verdicts

    results, executions = [], []
    for case in inline["results"]:
        name = case["id"]
        instance = _caller_instance(case)
        case = dict(case, instance=instance)
        other = by_id.get(name)
        left = _arm(case, decisions["inline"])
        right = (
            _arm(other, decisions["modular"])
            if other
            else {"status": "NOT_RUN", "reason": "no_concrete_entry"}
        )
        same, replay = matches[name], replays[name]
        if instance.get("pending_effect_vcs") and (
            left["itp_status"] == "PASS"
            or left["itp_status"] == "FAIL" and guarded_return_index(case) is not None
        ):
            instance = dict(instance, complete=True)
            instance.pop("pending_effect_vcs")
            case = dict(case, instance=instance)
            replays[name] = replay = _replay(instance, outcomes.get(name))
        status, reason = _verdict(left, right, same, instance, replay)
        driver = {}
        if status == "CRASH":
            from .auto_first_event import paired

            driver["prefix_safety"] = paired(left, right, same)
        if instance.get("complete") and status != "ERROR":
            driver["driver"] = export_driver(work / "drivers", job, case)
            executions.append(
                dict(
                    _entry(case),
                    outcome={
                        "return": instance["return_value"],
                        "memory": Memory.observed_cells(instance["final_memory"]),
                    },
                )
            )
        results.append(
            {
                "id": name,
                "status": status,
                "reason": reason,
                "inline": left,
                "modular": right,
                "same_entry": same,
                "instance": instance,
                "replay": replay,
                **driver,
                **{
                    k: case[k]
                    for k in (
                        "arguments",
                        "bindings",
                        "type_bindings",
                        "spec",
                        "generated_inputs",
                    )
                    if k in case
                },
            }
        )

    if path.read_bytes() != raw:
        raise JobError(f"run input changed during execution: {path}")
    counts = Counter(r["status"] for r in results)
    report = {
        "schema": "qcp-spectest-pair/v1",
        "job": str(path),
        "function": job["function"],
        "provenance": dict(
            inline["provenance"], job_sha256=hashlib.sha256(raw).hexdigest()
        ),
        "branches": arms,
        "results": results,
        "report": str(output / "report.json"),
        "resolved_binds": inline["resolved_binds"],
        "executions": str(work / "executions.json") if executions else None,
        "summary": {
            "total": len(results),
            **{s: counts[s] for s in CASE_STATUSES},
            "concrete_executions": len(executions),
            "replays": dict(Counter(replays.values())),
            "paired_outcomes": dict(
                Counter(
                    r["inline"]["status"] + "/" + r["modular"]["status"]
                    for r in results
                )
            ),
            "duration_seconds": round(time.monotonic() - started, 6),
        },
    }
    if executions:
        write(work / "executions.json", executions)
    write(output / "report.json", report)
    return report
