"""Check reachable, defined callees independently of modular state transfer."""

import json
import tempfile
from pathlib import Path

from . import auto_route
from .modes import boundary_flags
from .core import JobError, _function_definitions, _run_job, _sha256, resolved_binding


def _defined_calls(case):
    if (
        case.get("execution_strategy") != "modular"
        or case.get("status") != "PASS"
        or not all(boundary_flags(case))
        or not case.get("execution_completed")
    ):
        return set()
    functions = {
        e["function"]
        for e in case["abstraction_events"]
        if e["kind"] == "contract-use" and e.get("function")
    }
    if not functions:
        return set()
    source = auto_route._checked_c_source(case)
    return {name for name in functions if any(_function_definitions(source, name))}


def _refuted_boundary(case, replay, functions):
    if not (
        replay.get("execution_strategy") == "inline"
        and boundary_flags(replay)[0]
        and replay.get("status") == "FAIL"
        and replay.get("execution_completed")
        and replay.get("precondition_result") == "SAT"
        and replay.get("returncode") == 0
        and not replay.get("executor_error")
        and not replay.get("limit_reason")
        and replay["phases"].get("safety") == "PASS"
        and replay["phases"].get("annotations") in {"FAIL", "UNKNOWN"}
    ):
        return []
    fields = (
        "id",
        "arguments",
        "bindings",
        "type_bindings",
        "spec",
        "generated_source_sha256",
        "target_layout",
    )
    if any(k not in replay or replay[k] != case[k] for k in fields):
        return []
    checked = {
        e["function"]
        for e in replay["abstraction_events"]
        if e["kind"] == "contract-check"
    } & functions
    if not checked:
        return []
    source = auto_route._checked_c_source(replay)
    # The inline executor attributes its return entailment to the callee
    # declarator. A different assertion, loop or entry return cannot qualify.
    lines = {}
    for name in checked:
        for decl in _function_definitions(source, name):
            line = source.count("\n", 0, decl.start()) + 1
            lines[line] = name if line not in lines else None
    roots = replay.get("auto_route", {}).get("refuted_roots", {})
    # A native invalid path can leave the aggregate annotations phase UNKNOWN.
    # For a VC refined by Auto require the exact original parent and VC index.
    native_failure = (
        replay.get("executor_reported_status") == "FAIL"
        and replay.get("reason") == "invalid_path_vc"
    )
    refuted = []
    for i, v in enumerate(replay["vc_results"]):
        if (
            v["kind"] != "entailment"
            or v["status"] != "INVALID"
            or not lines.get(v.get("line"))
            or not v.get("proof_roots")
        ):
            continue
        if v.get("original_status", "INVALID") == "INVALID":
            if not native_failure:
                continue
        elif replay["phases"]["annotations"] != "FAIL" or not any(
            roots.get("proof_of_" + name) == i for name in v["proof_roots"]
        ):
            continue
        refuted.append({"function": lines[v["line"]], "vc_index": i, "line": v["line"]})
    return refuted


def audit_boundaries(report, job, output, timeout_ms, rocq_timeout_ms):
    """A refuted callee contract defeats an all-boundaries success.

    Keep both native executions and the modular obligations intact. A timeout,
    missing body, unmatched instance or inconclusive replay is never a refutation.
    """
    candidates = {
        c["id"]: names for c in report["results"] if (names := _defined_calls(c))
    }
    if not candidates:
        return
    folder = Path(tempfile.mkdtemp(dir=output, prefix="boundary-"))
    plain = json.loads(job.read_bytes())
    # Replay just the selected entries. Running another search could choose
    # a different input and silently miss a refutation of this call.
    plain["binds"] = [resolved_binding(c) for c in report["results"] if c["id"] in candidates]
    for key in ("source", "spec_file"):
        if plain.get(key):
            plain[key] = str((job.parent / plain[key]).resolve())
    config = plain["qcp"]
    if "qcip_root" in config:
        config["qcip_root"] = str((job.parent / config["qcip_root"]).resolve())
    config.pop("execution_strategy", None)
    # Modular has already checked the caller's assertions. This extra run
    # tests defined callees against the contracts used at the calls.
    config.update(execution="inline", call_vc=True, assertion_vc=False, invariant_vc=False)
    path = folder / "job.json"
    path.write_text(json.dumps(plain) + "\n")
    native = _run_job(path, folder / "native", backend="native")
    for key in (
        "source_sha256",
        "spec_sha256",
        "included_source_sha256",
        "binary_sha256",
        "runtime_source_sha256",
    ):
        if report["provenance"][key] != native["provenance"][key]:
            raise JobError("changed input or executor during boundary check")
    checked = auto_route.run_auto(
        native, folder / "auto", timeout_ms=timeout_ms, rocq_timeout_ms=rocq_timeout_ms
    )
    replayed = {c["id"]: c for c in checked["results"]}
    digest = _sha256(Path(checked["report"]))
    for case in report["results"]:
        key = case["id"]
        if key not in candidates:
            continue
        replay = replayed[key]
        refuted = _refuted_boundary(case, replay, candidates[key])
        case["boundary_check"] = {
            "modular_status": case["status"],
            "inline_status": replay["status"],
            "report": checked["report"],
            "sha256": digest,
            "refuted": refuted,
        }
        if not refuted:
            continue
        case.update(
            status="FAIL",
            overall="FAIL",
            satisfied=False,
            test_result="FAIL",
            reason="defined_callee_contract_refuted",
            evidence=replay["evidence"],
        )
        case["phases"]["annotations"] = "FAIL"
        report["summary"]["PASS"] -= 1
        report["summary"]["FAIL"] += 1
