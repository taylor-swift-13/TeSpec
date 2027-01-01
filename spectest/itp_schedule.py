"""Plan per-execution decision work while retaining the full Coq inventory."""

import json
from pathlib import Path
import re


FAMILIES = {
    "return": "return", "entailment": "entail", "safety": "safety",
    "which_implies": "which_implies", "partial_solve": "partial_solve",
}


def bind_proof_roots(function, records, binding):
    """Use exact native printer identities. Multiple occurrences can share a VC."""
    interface = set(binding["all_interface_roots"])
    roots = set(binding["interface_roots"])
    owners = {}
    for index, record in enumerate(records):
        names = record.get("proof_roots", [])
        family = FAMILIES.get(record.get("kind"))
        if not isinstance(names, list) or (names and not family):
            raise ValueError("invalid_native_proof_roots")
        for name in names:
            pattern = re.escape(function) + "_" + family + r"_wit_[1-9][0-9]*(?:_\w+)?"
            if record["kind"] == "partial_solve":
                pattern += "_pure"
            if not isinstance(name, str) or not re.fullmatch(pattern, name):
                raise ValueError("native_root_family_mismatch")
            proof = "proof_of_" + name
            if proof not in interface or proof in owners:
                raise ValueError("unknown_or_duplicate_native_root")
            owners[proof] = index
    return {root: owners[root] for root in sorted(roots & owners.keys())}


def conditional_inline_exit(case):
    """A complete trace can still owe a proposed call's precondition.

    check_observation emits the pending inventory only for a usable exit.
    A body call can need the same proof without any modeled declaration.
    Such a trace must account for every pending index by a binding guard.
    """
    instance = case.get("instance") or {}
    pending = instance.get("pending_effect_vcs")
    if not (isinstance(pending, list) and pending and all(type(i) is int for i in pending)
            and instance.get("complete") is False and not instance.get("entry_only")
            and case.get("execution_strategy") == "inline"
            and case.get("scope") == "execution" and case.get("execution_completed") is True
            and case.get("precondition_result") == "SAT"):
        return False
    if case.get("result_scope") == "inline-with-concrete-models":
        return True
    if (case.get("result_scope") != "concrete-execution" or case.get("call_vc") is not True
            or "external_calls" in instance or "result_projections" in instance
            or type(instance.get("entry_branch")) is not int or instance["entry_branch"] <= 0
            or instance.get("return_count") != 1 or "return_value" not in instance
            or not isinstance(instance.get("initial_memory"), list)
            or not isinstance(instance.get("final_memory"), list)):
        return False
    records = case.get("vc_results", [])
    guards = [i for i, vc in enumerate(records) if vc.get("binding_guard") is True]
    return (pending == guards and len(guards) == instance.get("binding_proposals")
            and any(v.get("kind") == "return" for v in records)
            and all(records[i].get("kind") == "partial_solve" and records[i].get("proof_roots")
                    for i in guards))


def guarded_return_index(case, owners=None):
    """Locate a provisional native failure, never a refuted auxiliary or call guard."""
    if not (conditional_inline_exit(case) and case.get("returncode") == 0
            and case.get("status") == "UNKNOWN" and case.get("reason") == "unverified_external_call"
            and case.get("phases", {}).get("postcondition") == "FAIL"):
        return None
    records = case.get("vc_results", [])
    failures = [i for i, row in enumerate(records) if row["status"] == "INVALID"]
    if len(failures) != 1:
        return None
    i = failures[0]
    roots = records[i].get("proof_roots")
    if (records[i]["kind"] != "return" or not roots
            or (owners is not None and any(owners.get("proof_of_" + r) != i for r in roots))):
        return None
    return i


def decision_goals(case, binding, owners, *, native_negative=False):
    """A VALID raw disjunct suffices. A raw INVALID alone cannot refute an OR."""
    residual = case["residual_vcs"]
    records = case["vc_results"]
    roots = set(binding["interface_roots"])
    pending = {root for root in roots if root not in owners
               or records[owners[root]]["status"] != "VALID"}
    # Re-establish the execution first. Asking ITP to prove the refuted
    # return itself would hide the counterexample forever.
    guarded = guarded_return_index(case, owners)
    if guarded is not None:
        pending = {root for root in pending if owners.get(root) != guarded}
    # An already validated native counterexample settles the execution verdict,
    # subject to higher-priority safety failures. Require complete origin coverage
    # before concluding there are no unreported safety obligations.
    pending_safety = {i for i, record in enumerate(records)
                      if record["kind"] == "safety" and record["status"] == "UNKNOWN"}
    if native_negative and roots == owners.keys() and pending_safety <= set(owners.values()):
        if case["status"] == "CRASH":
            pending.clear()
        elif case["status"] == "FAIL":
            safety = {root for root in pending if records[owners[root]]["kind"] == "safety"}
            if safety or case["phases"].get("safety") == "PASS":
                pending = safety
    # Filter only goals with an unambiguous parent from the actual module interface.
    # No split helper is promoted to a standalone execution result.
    goals = []
    for name in residual:
        if name in roots:
            parent = name
        else:
            candidates = [root for root in roots if name.startswith(root + "_split_goal_")]
            if len(candidates) != 1:
                return list(residual)
            parent = candidates[0]
        if parent in pending:
            goals.append(name)
    return goals


def native_negative_for_test(case, original, owners):
    """Use the validated native verdict, never a countermodel of an auxiliary."""
    reason = {"FAIL": "invalid_path_vc", "CRASH": "invalid_safety_vc"}.get(case.get("status"))
    kind_filter = {"safety"} if case.get("status") == "CRASH" else {"return", "entailment"}
    return bool(
        reason and case.get("reason") == reason and case.get("scope") == "execution"
        and case.get("precondition_result") == "SAT" and case.get("execution_completed") is True
        and case.get("returncode") == 0 and not case.get("executor_error")
        and any(original[i]["status"] == "INVALID" and original[i]["kind"] in kind_filter
                for i in owners.values())
    )


def _native_decision_goals(case):
    records = case.get("vc_results", [])
    if (guarded_return_index(case) is None
            and case.get("reason") not in {"invalid_path_vc", "invalid_safety_vc"}):
        return None
    if not any(v.get("proof_roots") and v.get("status") == "INVALID" for v in records):
        return None
    from .native_obligations import _checked_events, _obligation_artifacts
    try:
        raw = json.loads(Path(case["stdout"]).read_bytes())
        native = raw["spec_test"]
        if (native.get("schema") != "sac-spec-test/v1" or native.get("vc_semantics") != "path-vc/v1"
                or native.get("result_semantics") != "three-valued-conjunction/v1"
                or native.get("vc_results") != records or native.get("limit_reason")
                or not _checked_events(case, native, raw["functionName"])):
            return None
        binding = _obligation_artifacts(case, raw)
        owners = bind_proof_roots(raw["functionName"], records, binding)
        negative = native_negative_for_test(case, records, owners)
        if negative or guarded_return_index(case, owners) is not None:
            return decision_goals(case, binding, owners, native_negative=negative)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def decision_itp_task(case, function):
    manifest = case.get("vc")
    if not isinstance(manifest, dict) or manifest.get("status") != "residual":
        return None
    residual = manifest.get("residual_goals", [])
    if not residual:
        return None
    auto = case.get("auto_route", {})
    goals = auto.get("decision_goals")
    if goals is None:
        goals = _native_decision_goals(case)
    if not isinstance(goals, list) or any(name not in residual for name in goals):
        goals = residual
    if not goals:
        return None
    return {"case_id": case["id"], "function": function, "manifest": manifest["manifest"],
            "goals": list(goals)}


def completed_boundary_residual(case):
    """A retained boundary VC is not an execution cutoff when the trace completed."""
    if (case.get("reason") != "modular_boundary_frame_unknown"
            or case.get("status") != "UNKNOWN" or case.get("scope") != "execution"
            or case.get("execution_completed") is not True or case.get("executor_error")
            or case.get("execution_semantics") != "modular-symbolic/v1"
            or case.get("execution_strategy") != "modular"
            or case.get("phases", {}).get("execution") != "PASS"
            or case.get("phases", {}).get("annotations") != "UNKNOWN"):
        return False
    manifest = case.get("vc", {})
    residual = case.get("residual_vcs")
    if (manifest.get("status") != "residual" or not isinstance(residual, list)
            or not residual or manifest.get("residual_goals") != residual):
        return False
    records = case.get("vc_results", [])
    pending = [r for r in records if r.get("status") == "UNKNOWN"]
    if not pending or not any(r.get("kind") == "entailment" for r in pending):
        return False
    names = set()
    for record in pending:
        roots = record.get("proof_roots")
        if (not isinstance(roots, list) or not roots
                or any(not isinstance(root, str) for root in roots)):
            return False
        names.update("proof_of_" + root for root in roots)
    # A split is not a new parent; the actual interface binding is checked later.
    return all(isinstance(name, str) and
               re.sub(r"_split_goal_(?:[0-9]+|spatial)$", "", name) in names
               for name in residual)


def admitted_instance(case):
    instance = case.get("instance") or {}
    if instance.get("complete") is True:
        return not instance.get("pending_effect_vcs")
    return conditional_inline_exit(case) or (
        case.get("execution_strategy") == "modular"
        and instance.get("entry_confirmed") is True
        and instance.get("entry_only") is True
        and case.get("precondition_result") == "SAT"
    )


def route_case_ids(report):
    """Select the same native executions for both decision backends."""
    from .run_certificates import _eligible

    return {
        case["id"] for case in report["results"]
        if (report.get("vc_policy", {}).get("binding") != "concrete-entry"
            or admitted_instance(case))
        and _eligible(case, decision_only=True)
        and decision_itp_task(case, report["function"]) is not None
    }
