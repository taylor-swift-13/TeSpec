"""Run one complete Auto job and retain the unmodified native report."""

import json
import subprocess
import tempfile
import time
from pathlib import Path

from . import auto_route, auto_sensitivity, core
from .auto_bound_entry import admit_entries, check_logic_inputs, has_logic_inputs
from .auto_boundaries import audit_boundaries
from .auto_definitions import frozen_bytes
from .auto_owned_replay import replay_owned_entries
from .auto_safety import audit_stops
from .coq_objects import entry_dependency_cache
from .core import JobError, _coq_required_modules, _run_job
from .itp_schedule import admitted_instance
from .layout_job import prepare_auto_layout
from .predicate_imports import audit_job, missing_leaves, qualify_job
from .proof_credits import ProofCredits


def _unguarded_job(job, output):
    """Re-execute against the same bound libraries without projected rules."""
    plain = json.loads(job.read_bytes())
    for key in ("guard_projection", "auto_final_guard_check"):
        plain["field_layout_context"].pop(key, None)
    for key in ("source", "spec_file"):
        if plain.get(key):
            plain[key] = str((job.parent / plain[key]).resolve())
    output.mkdir(parents=True, exist_ok=True)
    fallback = output / "job.json"
    fallback.write_text(json.dumps(plain, indent=2) + "\n")
    return fallback


def execute_native(job, output, execute, *, guards):
    """Use one guard validation and retry policy, including measured route runs."""
    context = json.loads(job.read_bytes()).get("field_layout_context", {})
    guarded = (
        guards
        and isinstance(context, dict)
        and context.get("auto_final_guard_check") is True
    )
    directory = output / ("guarded/native" if guarded else "native")
    report, costs = execute(job, directory, "native")
    if not guarded:
        return report, costs
    failed = [
        c["id"]
        for c in report["results"]
        if c.get("reason") == "field_layout_context_mismatch"
    ]
    if not failed:
        return report, costs
    fallback = _unguarded_job(job, output / "unguarded")
    retry, new_costs = execute(fallback, fallback.parent / "native", "unguarded-native")
    new_costs["guard_fallback"] = {
        "cases": failed,
        "previous": costs,
        "unguarded": dict(new_costs),
    }
    if costs:
        new_costs["wall_seconds"] += costs["wall_seconds"]
        new_costs["max_process_rss_kib"] = max(
            costs["max_process_rss_kib"], new_costs["max_process_rss_kib"]
        )
    return retry, new_costs


def _unqualified_post(case):
    """A native execution may finish before Rocq sees the short import."""
    if (
        not has_logic_inputs(case)
        and (
            case["status"] != "UNKNOWN"
            or case["reason"] != "residual_vc_requires_proof"
        )
    ) or not admitted_instance(case):
        return False
    name = case.get("vc", {}).get("files", {}).get("goal")
    if not name or not Path(name).is_file():
        return False
    return any(
        "." not in module for module in _coq_required_modules(Path(name).read_text())
    )


def _same_execution(original, staged):
    fields = (
        "arguments",
        "bindings",
        "type_bindings",
        "spec",
        "target_layout",
        "instance",
    )
    return (
        staged.get("status") == original["status"]
        and staged.get("precondition_result")
        == original.get("precondition_result")
        == "SAT"
        and all(
            key in original and key in staged and staged[key] == original[key]
            for key in fields
        )
    )


def _entry_scope(case, audit):
    """Recognize explicit shadowing in a fixed, unmodified QCP input.

    Two owners in one Require command or a re-export have no unambiguous
    precedence here. Separate explicit imports give a proposed ordering.
    The actual reference still has to be confirmed by the compiled VC.
    """
    # Inferred With values specialize Require on an observed C entry. They
    # still need a proof, but do not change the meaning of its imports.
    # Never infer scope for sampled C arguments or generated type parameters.
    generated = case.get("generated_inputs")
    if (
        case.get("memory_search", {}).get("fixed") is not True
        or not isinstance(generated, list)
        or any(
            not isinstance(name, str)
            or name not in case.get("bindings", {})
            or name in case.get("arguments", {})
            or name in case.get("type_bindings", {})
            for name in generated
        )
    ):
        return {}
    source = frozen_bytes(case["generated_source"], case["generated_source_sha256"]).decode()
    groups = [
        core._source_coq_imports(comment[0])
        for comment in core.qcp_annotations(source, include_line=True)
    ]
    pins = {(d["module"], d["sha256"]) for d in case["vc"]["coq_dependencies"]}
    scope = {}
    for issue in audit["issues"]:
        name = issue["name"]
        paths = audit["predicates"][name]
        owners = {
            rec["module"] for rec in audit["modules"].values()
            if rec["source"] in paths and (rec["module"], rec["sha256"]) in pins
        }
        order = [group for group in groups if owners.intersection(group)]
        if (
            len(owners) != len(paths)
            or any(len(group) != 1 for group in order)
            or len(order) != len(owners)
            or {g[0] for g in order} != owners
        ):
            return {}
        scope[name] = [group[0] for group in order]
    return scope


def _resolve_predicates(job, output, native, pending, layout, native_charges=None):
    """Resolve missing imports for pending entries and concrete residual VCs."""
    if layout["status"] != "not_required":
        return native, pending
    try:
        completed = {c["id"]: c for c in native["results"] if _unqualified_post(c)}
        unresolved = {
            c["id"]
            for c in native["results"]
            if c["reason"] == "no_concrete_candidate"
            and str(c.get("error")).startswith("unresolved logical inputs")
        }
        # A fixed value may already name the omitted constructor. Let the
        # same audited inductive supply its declaration as for inferred binds.
        unresolved.update(
            c["id"] for c in native["results"]
            if c.get("reason") == "qcp_execution_error"
            and "Use of undeclared identifier" in str(c.get("executor_error"))
        )
        selected = pending.keys() | completed.keys() | unresolved
        if not selected:
            return native, pending
        audit = audit_job(job, case_ids=selected)
        layout["predicate_imports"] = audit
        if not audit["eligible"]:
            if (
                audit["issues"]
                and not audit["aliases"]
                and all(x["reason"] == "ambiguous_predicate" for x in audit["issues"])
            ):
                scoped, results = {}, []
                for case in native["results"]:
                    if case["id"] in pending and (scope := _entry_scope(case, audit)):
                        case = dict(case, entry_scope=scope)
                        scoped[case["id"]] = pending[case["id"]]
                    results.append(case)
                return dict(native, results=results), scoped
            if any(
                x["reason"]
                in {
                    "missing_module",
                    "unresolved_module",
                    "ambiguous_predicate",
                    "missing_predicate",
                }
                for x in audit["issues"]
            ):
                return native, {}
            return native, pending
        derived = any(
            c["id"] in pending and c.get("spec") and c.get("generated_source")
            and core._find_function_spec(
                Path(c["generated_source"]).read_text(), native["function"], c["spec"]
            ).derived_by for c in native["results"]
        )
        leaves = missing_leaves(job, audit) if unresolved or derived else {}
        if not leaves and (not audit["aliases"] or not (pending or completed)):
            return native, pending
        folder = Path(tempfile.mkdtemp(prefix="imports-", dir=output))
        qualified = qualify_job(job, folder, audit, leaves=leaves)
        # We already have candidates. No new native guard projection is needed.
        prepared = prepare_auto_layout(
            qualified, folder / "layout", project_guards=False
        )
        retry = {}
        staged = _run_job(
            Path(prepared.get("job", qualified)),
            folder / "native",
            backend="native",
            entry_attempts=retry,
            native_charges=native_charges,
        )
        if any(
            staged["provenance"][key] != native["provenance"][key]
            for key in ("binary_sha256", "runtime_source_sha256")
        ):
            raise JobError("execution context changed during predicate resolution")
        if audit_job(job, case_ids=selected) != audit:
            raise JobError("changed predicate resolution")
        by_id = {case["id"]: case for case in staged["results"]}
        if any(
            key not in by_id or not _same_execution(case, by_id[key])
            for key, case in completed.items()
        ):
            raise JobError("changed concrete execution after qualifying imports")
        layout.update(
            prepared,
            original_source_sha256=audit["source_sha256"],
            original_job_sha256=audit["job_sha256"],
            resolved_report=staged["report"],
        )
        recovered = {
            key
            for key in unresolved
            if leaves
            and key in by_id
            and by_id[key]["status"] != "ERROR"
            and by_id[key].get("instance")
        }
        if leaves:
            layout["imported_constructors"] = leaves
        choices = {
            key: retry[key] for key in (pending.keys() | recovered) & retry.keys()
        }
        results = [
            by_id[c["id"]]
            if c["id"] in choices or c["id"] in completed or c["id"] in recovered
            else c
            for c in native["results"]
        ]
        return dict(native, results=results), choices
    except (JobError, OSError, ValueError, subprocess.SubprocessError) as error:
        layout["predicate_error"] = str(error)
        return native, {}


@entry_dependency_cache()
def prepare_job_layout(job, output):
    try:
        return prepare_auto_layout(job, output / "layout")
    except JobError as error:
        # Keep native observations when a library cannot be safely interpreted.
        return {"status": "unavailable", "error": str(error)}


@entry_dependency_cache()
def run_auto_job(job, output, smt_timeout_ms, rocq_timeout_ms, *, paired_layout=None):
    started = time.monotonic()
    if smt_timeout_ms is None:
        smt_timeout_ms = auto_route.DEFAULT_SMT_TIMEOUT_MS
    if rocq_timeout_ms is None:
        rocq_timeout_ms = auto_route.DEFAULT_ROCQ_TIMEOUT_MS
    auto_route.validate_timeouts(smt_timeout_ms, rocq_timeout_ms)
    output.mkdir(parents=True, exist_ok=True)
    if paired_layout is None:
        layout = prepare_job_layout(job, output)
    else:
        # Both jobs already refer to the same staged headers and libraries.
        layout = dict(paired_layout)
        if "job" in layout:
            layout["job"] = str(job)
    active = Path(layout.get("job", job))

    pending = {}
    owned = {}
    from .paired_entry import native_ledger
    native_charges, _ = native_ledger()

    def execute(path, folder, stage):
        pending.clear()
        attempts = pending if layout["status"] != "unavailable" else None
        # Keep the checked strategy context for this particular entry when a
        # different entry forces a whole-job retry without projected guards.
        return _run_job(
            path, folder, backend="native", entry_attempts=attempts,
            owned_attempts=owned if attempts is not None and stage == "native" else None,
            native_charges=native_charges,
        ), {}

    native, costs = execute_native(active, output, execute, guards=True)
    if "guard_fallback" in costs:
        layout["guard_fallback"] = costs["guard_fallback"]["cases"]

    evidence = output / "auto"
    if evidence.exists():
        evidence = Path(tempfile.mkdtemp(dir=output, prefix="auto-"))
    match_started = time.monotonic()
    resolved, attempts = _resolve_predicates(job, output, native, pending, layout, native_charges)
    credits = ProofCredits(rocq_timeout_ms)
    checked = admit_entries(resolved, attempts, rocq_timeout_ms, output, credits=credits)
    if (owned and not layout.get("predicate_error") and not layout.get("resolved_report")
            and layout.get("predicate_imports", {}).get("eligible", True)):
        checked = replay_owned_entries(checked, owned, rocq_timeout_ms)
    for case in checked["results"]:
        # A failed replay can return the earlier case. Charge the attempts
        # discarded in that branch as well as the one supplying the verdict.
        if case["id"] in native_charges:
            case["native_elapsed_seconds"] = native_charges[case["id"]]
        check_logic_inputs(case, rocq_timeout_ms)
    match_seconds = time.monotonic() - match_started
    report = auto_route.run_auto(
        checked,
        evidence,
        timeout_ms=smt_timeout_ms,
        rocq_timeout_ms=rocq_timeout_ms,
        credits=credits,
        only_case_ids=set() if layout["status"] == "unavailable" else None,
    )
    # A paired run already checks the callee implementation in its inline arm.
    # Keep the contract-only verdict independent in that case.
    if paired_layout is None:
        audit_boundaries(
            report, Path(native["job"]), output, smt_timeout_ms, rocq_timeout_ms
        )
    diagnostic_deadline = time.monotonic() + rocq_timeout_ms / 1000
    audit_stops(report, rocq_timeout_ms)
    auto_sensitivity.audit(report, diagnostic_deadline)
    report["native_report"] = native["report"]
    report["layout"] = layout
    summary = report["summary"]
    summary["native_seconds"] = native["summary"]["duration_seconds"]
    summary["entry_match_seconds"] = round(match_seconds, 6)
    summary["auto_seconds"] = summary["duration_seconds"] + match_seconds
    summary["duration_seconds"] = round(time.monotonic() - started, 6)
    path = output / "report.json"
    report["report"] = str(path)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report
