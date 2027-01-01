"""Decide residual path VCs and retain reproducible per-obligation Auto evidence."""

import hashlib
import json
import re
from copy import deepcopy


def solve_heap(record, timeout_ms, *, prefer_witnesses=False):
    """Use the same importer, instance search, timeout recovery and replay for every path."""
    import z3

    from .auto_heap_witnesses import check_cell_witnesses
    from .heap_encoding import Unsupported
    from .qcp_import import import_record

    ir = import_record(
        record, check_mode=record.get("check_mode"),
        local_semantics=record.get("local_semantics"),
    )
    result = None
    # For aliased typed-cell addresses, try an instance before the
    # quantified array query. Other VCs retain their ordinary schedule.
    alias_witnesses = (
        len(ir["pre"]) == 1 and any(p["exists"] and p["spatial"] for p in ir["post"])
        and any(re.fullmatch(r"[A-Za-z_]\w* == [A-Za-z_]\w*", str(fact))
                for fact in ir["pre"][0]["pure"])
    )
    # Shapes and indirect matrices introduce existential values and pointers.
    # Eliminate witnesses with the original typed stores before byte search.
    shape_witnesses = any(name.startswith(("qcp_shape_cell_", "qcp_row_ptr_"))
                          for part in ir["pre"] + ir["post"] for name in part["exists"])
    if prefer_witnesses or alias_witnesses or shape_witnesses:
        try:
            result = check_cell_witnesses(ir, timeout_ms)
        except (Unsupported, RecursionError, z3.Z3Exception):
            pass
    if result is None:
        from .auto_frame_evidence import check_auto_heap
        result = check_auto_heap(ir, timeout_ms=timeout_ms, include_smt=True, match_pre_witnesses=True)
        if (result.get("reason") == "solver_unknown:timeout" and result["status"] == "UNKNOWN"
                and not (prefer_witnesses or alias_witnesses or shape_witnesses)
                and any(part["exists"] and part["spatial"] for part in ir["post"])):
            # A quantified heap query can time out even when the typed cells determine
            # every post witness. Check the entire body with those values substituted.
            try:
                witnessed = check_cell_witnesses(ir, min(timeout_ms, 1000))
            except (Unsupported, RecursionError, z3.Z3Exception):
                witnessed = None
            if witnessed and witnessed["status"] == "VALID":
                witnessed["prior_heap_query"] = {k:result.get(k) for k in ("status","reason","wall_seconds")}
                result = witnessed

    result["normalized_vc"] = ir
    return result


def _solve_record(record: dict, timeout_ms: int) -> dict:
    from .heap_encoding import Unsupported

    try:
        return solve_heap(record, timeout_ms)
    except Unsupported as error:
        return {"status": "UNKNOWN", "supported": False, "reason": str(error)}


def _has_unmapped_local_scope(obligation: dict) -> bool:
    from .qcp_import import assertion_parts

    def names(part):
        return set(re.findall(r"(?:^|;)\s*Temp\s+([A-Za-z_]\w*)\b", part["local"]))

    pre = [names(part) for part in assertion_parts(obligation["path"])]
    post = [names(part) for part in assertion_parts(obligation["goal"])]
    return any(left - right for left in pre for right in post)


def path_record(layout, obligation):
    """Attach the native check mode before importing a path or replaying it."""
    record = {"layout": layout, "vc": obligation}
    # Modes follow the native witness solver, not an execution event or
    # whole-group count: full entailment is exact; partial matching allows
    # a frame; safety goals are pure (the importer checks their shape).
    kind = obligation.get("kind")
    modes = {
        "return": "exact", "entailment": "exact", "which_implies": "exact",
        "partial_solve": "frame", "safety": "frame",
    }
    if kind in modes:
        record.update(check_mode=modes[kind], local_semantics="same-program-environment/v1")
    return record


def _refine_records(original, layout, artifact_dir, timeout_ms, solver, info, *, discharge=None):
    """Decide copied path formulas and preserve the original per-VC evidence."""
    records = _solve_records(original, layout, timeout_ms, solver)
    if discharge is not None:
        discharge()
    return _store_records(original, artifact_dir, records, info)


def _solve_records(original, layout, timeout_ms, solver):
    records = []
    for index, obligation in enumerate(original):
        if obligation.get("status") != "UNKNOWN":
            continue
        record = path_record(layout, obligation)
        # Dependency errors, parser failures and SMT failures must never be
        # interpreted as invalid bindings or discard the existing ITP task.
        try:
            decision = solver(record, timeout_ms)
        except Exception as error:  # noqa: BLE001 - preserve unresolved VCs across backend errors
            decision = {
                "status": "UNKNOWN",
                "reason": "backend_error:" + type(error).__name__ + ":" + str(error),
            }
        records.append((index, record, decision))
    return records


def _store_records(original, artifact_dir, records, info):
    refined = deepcopy(original)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    for index, record, decision in records:
        if decision.get("status") not in {"VALID", "INVALID", "UNKNOWN"}:
            decision = {"status": "UNKNOWN", "reason": "invalid_backend_status"}
        original_refuted = (decision["status"] == "INVALID"
                            and decision.get("reason") == "original_refutation_kernel_checked")
        if not ((decision["status"] == "VALID" or original_refuted)
                and decision.get("certificate") == "KERNEL_CHECKED"):
            decision["certificate"] = "NOT_CHECKED"
        decision["vc_index"] = index
        decision["input"] = record
        smt = decision.pop("smt2", None)
        if smt is not None:
            query_path = artifact_dir / f"vc-{index:04d}.smt2"
            query_path.write_text(smt, encoding="utf-8")
            decision["query"] = str(query_path)
            decision["query_sha256"] = hashlib.sha256(
                query_path.read_bytes()
            ).hexdigest()
        path = artifact_dir / f"vc-{index:04d}.json"
        path.write_text(json.dumps(decision, indent=2) + "\n", encoding="utf-8")
        item = {k: decision[k] for k in ("vc_index", "status", "reason", "certificate")}
        if "decision_backend" in decision:
            item["decision_backend"] = decision["decision_backend"]
        item["artifact"] = str(path)
        item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        info["results"].append(item)
        refined[index]["status"] = decision["status"]
        refined[index]["original_status"] = "UNKNOWN"
        refined[index]["auto_decision"] = item
    info["attempted"] = len(info["results"])
    return refined
