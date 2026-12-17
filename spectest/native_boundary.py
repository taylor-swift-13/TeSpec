"""Finalize a completed native boundary only after its full VC inventory passed."""
import json
from pathlib import Path


def finalize_native_boundary(case, function):
    """No SMT/ITP call: validate native PASS evidence behind a stale frame marker."""
    if (case.get("reason") != "modular_boundary_frame_unknown"
            or case.get("status") != "UNKNOWN" or case.get("scope") != "execution"
            or case.get("execution_completed") is not True or case.get("executor_error")
            or case.get("returncode") != 0
            or case.get("execution_semantics") != "modular-symbolic/v1"
            or case.get("execution_strategy") != "modular"
            or case.get("residual_vcs") != []
            or case.get("vc", {}).get("status") != "auto_proved"
            or case.get("precondition_result") != "SAT"
            or any(case.get("phases", {}).get(p) != "PASS"
                   for p in ("execution", "safety", "postcondition", "annotations"))):
        return False
    preconditions = case.get("preconditions", [])
    if (not isinstance(preconditions, list)
            or any(not isinstance(p, dict) or p.get("status") != "SAT" for p in preconditions)):
        return False
    records = case.get("vc_results", [])
    if (not records or any(r.get("status") != "VALID" or not r.get("proof_roots") for r in records)
            or not any(r.get("kind") == "entailment" for r in records)):
        return False
    from .itp_schedule import bind_proof_roots
    from .native_obligations import _checked_events, _obligation_artifacts
    from .verdict import _executor_result

    try:
        raw = Path(case["stdout"]).read_bytes()
        executor = json.loads(raw)
        native = executor["spec_test"]
        baseline = _executor_result(raw.decode(), case["returncode"], case["vc"],
                                    expected_strategy=case["execution_strategy"])
        for key in ("status", "reason", "vc_results", "phases", "preconditions",
                    "execution_completed", "precondition_result", "target_layout",
                    "residual_vcs", "sampling_events", "abstraction_events", "mode"):
            if baseline.get(key) != case.get(key):
                return False
        if (executor.get("functionName") != function
                or native.get("limit_reason") != case["reason"]
                or native.get("completed") is not True
                or native.get("query_semantics") != "copy-only/v1"
                or native.get("vc_semantics") != "path-vc/v1"
                or native.get("result_semantics") != "three-valued-conjunction/v1"
                or not _checked_events(case, native, function)):
            return False
        binding = _obligation_artifacts(case, executor, allow_automatic=True)
        if binding["interface_roots"]:
            return False
        # Require each reported decision to name an actual original interface root.
        owners = bind_proof_roots(function, records, dict(
            binding, interface_roots=binding["all_interface_roots"]))
        if set(owners.values()) != set(range(len(records))):
            return False
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    case["native_boundary_finalization"] = {
        "original_status": "UNKNOWN", "original_reason": case["reason"],
        "goal_sha256": binding["sha256"]["goal"],
        "proof_auto_sha256": binding["sha256"]["proof_auto"],
        "basis": "completed trace, all phases and original native VCs valid, no residual roots",
        "certificate": "NOT_CHECKED",
    }
    case.update(status="PASS", overall="PASS", satisfied=True, test_result="PASS",
                reason="native_boundary_obligations_valid")
    return True
