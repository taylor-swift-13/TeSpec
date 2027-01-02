"""Independent automatic decisions for the same residuals presented to ITP."""
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time
import threading

import z3

from .core import JobError, _consume_balanced, _safe_case_id
from .itp_schedule import (
    admitted_instance, bind_proof_roots, completed_boundary_residual, decision_goals,
    decision_itp_task, guarded_return_index, native_negative_for_test, route_case_ids,
)
from .rocq_predicates import _strip_outer_parens
from .auto_vc import _has_unmapped_local_scope, _solve_records, _store_records, _solve_record
from .proof_credits import ProofCredits
from .native_obligations import _checked_events, _obligation_artifacts, native_cases
from .modes import boundary_flags
from .verdict import CASE_STATUSES, _executor_result, branch_annotation


DEFAULT_SMT_TIMEOUT_MS = 2000
DEFAULT_ROCQ_TIMEOUT_MS = 20000
# Z3's default context is shared by the path, entry and parent solvers.
_solver_lock = threading.Lock()
# Python may reclaim a cycle on the other arm while a solver call has
# released the GIL. The lock serializes explicit queries, not AST finalizers.
# Let Z3 queue concurrent decrements on its default reference-counted context.
z3.Z3_enable_concurrent_dec_ref(z3.main_ctx().ref())


@contextmanager
def _positive_proof():
    """Let the other arm use Z3 while Rocq checks a batch of original goals.

    Entered only within _auto_case under _solver_lock. Keep the whole batch
    (including waits on checked dependencies and paired compilation) outside
    the lock. Counterexample search and all SMT work require it again.
    """
    _solver_lock.release()
    try:
        yield
    finally:
        _solver_lock.acquire()


def validate_timeouts(timeout_ms, rocq_timeout_ms):
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 60000:
        raise JobError("invalid Auto solver timeout")
    if type(rocq_timeout_ms) is not int or not 1 <= rocq_timeout_ms <= 60000:
        raise JobError("invalid Auto Rocq timeout")


def _checked_c_source(case):
    source = Path(case["generated_source"]).read_bytes()
    if hashlib.sha256(source).hexdigest() != case["generated_source_sha256"]:
        raise ValueError("generated_source_changed")
    return source.decode()


def _value_aggregate_parameters(source, layout, function):
    """Identify aggregate parameters copied into the callee's private frame."""
    from .core import _c_parameters, _function_specs

    specs = _function_specs(source, function)
    aliases = {a["name"] for a in layout.get("aliases", [])
               if a.get("type", {}).get("kind") in {"struct", "union"}}
    aggregates = set()
    for spec in specs:
        for parameter in _c_parameters(spec):
            if parameter.pointer_like:
                continue
            typ = set(re.findall(r"[A-Za-z_]\w*", parameter.declaration)) - {parameter.name}
            if typ & ({"struct", "union"} | aliases):
                aggregates.add(parameter.name)
    return aggregates


def _missing_value_parameter_cells(aggregates, goal, root):
    if not aggregates:
        return []
    name = re.escape(root.removeprefix("proof_of_"))
    definition = re.search(r"(?ms)^Definition\s+" + name + r"\s*:=\s*(.*?)\.(?=\s|$)",
                           goal)
    if not definition:
        return []
    def cell_offsets(formula, param):
        result = set()
        for cell in re.finditer(r"#\s*\w+\s*\|->", formula):
            address = formula[:cell.start()].rstrip()
            if address.endswith(")"):
                balance = 0
                for index in range(len(address) - 1, -1, -1):
                    balance += (address[index] == ")") - (address[index] == "(")
                    if balance == 0:
                        address = _strip_outer_parens(address[index:]).strip()
                        break
            else:
                atom = re.search(r"[\w']+$", address)
                address = atom[0] if atom else ""
            match = re.fullmatch(re.escape(param) + r"(?:\s*\+\s*(\d+))?", address)
            if match:
                result.add(int(match[1] or 0))
        return result

    missing = set()
    for arm in re.split(r"(?m)^\)\s*\\/\s*\(\s*$", definition[1]):
        if arm.count("|--") != 1:
            continue
        lhs, rhs = arm.split("|--")
        for param in aggregates:
            # Compare printer-emitted byte offsets, not a guess about null or
            # aliasing. Only the address of the parameter object is private.
            if cell_offsets(rhs, param) - cell_offsets(lhs, param):
                missing.add(param)
    return sorted(missing)


def _partial_return_temporary(ir, source):
    """An exact-heap mismatch on a partially retained internal result object."""
    if ir.get("mode") != "exact" or len(ir.get("pre", [])) != 1 or not ir.get("post"):
        return []
    # QCP's NewRecordReturnAddr uses an anonymous "record_return" logic
    # variable. A user declaration with the same spelling is ambiguous.
    if re.search(r"\brecord_return(?:_\d+)*(?:_free)?\b", source):
        return []

    def fields(branch):
        result = {}
        for cell in branch.get("spatial", []):
            if cell.get("kind") != "cell":
                continue
            address = _strip_outer_parens(cell["address"].strip())
            m = re.fullmatch(r"(record_return_\d+_free)(?:\s*\+\s*(\d+))?", address)
            if m:
                result.setdefault(m[1], set()).add((int(m[2] or 0), cell["type"]))
        return result

    before = fields(ir["pre"][0])
    if not before:
        return []
    after = [fields(branch) for branch in ir["post"]]
    return sorted(base for base, owned in before.items()
                  if all(set() < branch.get(base, set()) < owned for branch in after))


def _same_counterexample(goal, root, nonempty, timeout_ms):
    """A negative raw disjunct need not refute the original alternative.

    For the common printer form, a raw counterexample also refutes the other
    implication when its guard is equivalent, its antecedent heap is identical and
    its post is identical or all alternatives demand an empty heap violated by the witness.
    """
    target = re.escape(root.removeprefix("proof_of_"))
    match = re.search(r"^Definition\s+" + target + r"\s*:=\s*(.*?)\.\s*$", goal, re.S | re.M)
    if not match:
        return False
    text = match[1]
    # A failed spatial alternative says nothing about a sibling over the
    # same heap. Let the original-parent checker handle these disjunctions.
    if "||" in text:
        return False
    if "\\/" not in text:
        return True
    arms = re.split(r"^\)\s*\\/\s*\(\s*$", text, flags=re.M)
    if len(arms) < 2 or any("\\/" in arm for arm in arms):
        return False
    arms[0] = arms[0].strip().removeprefix("(")
    arms[-1] = arms[-1].strip().removesuffix(")")
    if all(arm.strip() == arms[0].strip() for arm in arms[1:]):
        return True
    from .heap_encoding import Expressions, boolean, z3

    def parse_arm(arm):
        quantifiers, formula = arm.strip().removeprefix("forall ").split(",", 1)
        # Only first-order Z variables and the printer's atomic pure guards.
        rest = quantifiers.strip()
        names, guards = set(), []
        expr = Expressions()
        while rest:
            binder, end = _consume_balanced(rest, 0, "(", ")")
            rest = rest[end:].strip()
            name, typ = (part.strip() for part in binder.split(":", 1))
            if not re.fullmatch(r"\w+", name):
                raise ValueError("unsupported_parent_binder")
            if typ == "Z":
                names.add(name)
            else:
                if not name.startswith("PreH"):
                    raise ValueError("unsupported_parent_binder")
                if not re.fullmatch(r"[a-zA-Z0-9_() <>+=*-]+", typ):
                    raise ValueError("unsupported_parent_arithmetic")
                guards.append(boolean(expr.parse(re.sub(r"(?<![<>=!])=(?!=)", "==", typ.replace("<>", "!=")))))
        if set(expr.variables) - names:
            raise ValueError("unbound_parent_guard")
        pre, post = formula.split("|--")
        return names, z3.And(*guards), " ".join(pre.split()), " ".join(post.split())

    try:
        variables, base, pre, post = parse_arm(arms[0])
        for arm in arms[1:]:
            names, cond, lhs, rhs = parse_arm(arm)
            if variables != names or pre != lhs:
                return False
            empty_requirement = r"(?:(?:TT|“[^”]+”)\s*&&\s*)*emp"
            if post != rhs and not (nonempty and re.fullmatch(empty_requirement, post)
                                    and re.fullmatch(empty_requirement, rhs)):
                return False
            s = z3.Solver()
            s.set(timeout=timeout_ms)
            s.add(z3.Xor(base, cond))
            if s.check() != z3.unsat:
                return False
        return True
    except (ValueError, TypeError, RecursionError, z3.Z3Exception):
        return False


def _verified_prelude(deps, compiled_names, *, matrix=False):
    """Only assign prelude semantics to short names in their pinned namespace."""
    from .auto_original_arm import _check_runtime_prelude
    from .auto_definitions import QCP_INTEGER_PRELUDE, frozen_bytes
    from .heap_encoding import Unsupported

    if (compiled_names or deps.get("coq_dependencies") or deps.get("generated_coq_dependencies")
            or deps.get("opaque_imports") or not deps.get("qcip_root")):
        return False
    try:
        qcip = Path(deps["qcip_root"])
        _check_runtime_prelude(qcip)
        root = qcip / "SeparationLogic"
        if matrix:
            from .qcp_import import MATRIX_RUNTIME
            for name, digest in MATRIX_RUNTIME.items():
                frozen_bytes(root / "SeparationLogic" / name, digest)
        frozen_bytes(root / "SeparationLogic/IntLib.v", QCP_INTEGER_PRELUDE["IntLib.v"])
        frozen_bytes(root / "auxlibs/ListLib.v",
                     "964f34652a167d1a39665fc52b0c9501949b0daab8ca2c916e835b670e4b872f")
        frozen_bytes(root / "listlib/Base/Positional.v",
                     "e684cde823bad5406627506b51e441345ca5c296e89f5362406c9962cef80bf2")
    except (OSError, TypeError, ValueError, Unsupported):
        return False
    return True


@contextmanager
def scoped_prelude(case, compiled_names, records):
    from .finite_qcp_terms import prelude_terms

    deps = case.get("vc", {})
    matrix = any("Array2." in vc[side] for vc in records for side in ("path", "goal"))
    token = prelude_terms.set(_verified_prelude(deps, compiled_names, matrix=matrix))
    try:
        yield
    finally:
        prelude_terms.reset(token)


def _solve_auto_record(record, case, budget, compiled_names, ground_cache=None, *, finite_cases=3):
    with scoped_prelude(case, compiled_names, [record["vc"]]):
        return _solve_scoped_record(record, case, budget, compiled_names, ground_cache, finite_cases)


def _solve_scoped_record(record, case, budget, compiled_names, ground_cache, finite_cases):
    from .auto_segment_lists import materialize_segment_lists

    copied, shapes = materialize_segment_lists(record, case, excluded=compiled_names)
    result = _solve_auto_record_core(copied, case, budget, compiled_names, ground_cache,
                                     finite_cases=finite_cases)
    if shapes:
        result["array_segment_list_shapes"] = shapes
    vc = record["vc"]
    if (result["status"] == "INVALID" and vc["kind"] in {"entailment", "which_implies"}
            and _has_unmapped_local_scope(vc)):
        result.update(status="UNKNOWN", solver_status="INVALID",
                      reason="local_stack_frame_requires_original_obligation_check",
                      countermodel_scope="diagnostic_entailment_only")
    return result


def _solve_auto_record_core(record, case, budget, compiled_names, ground_cache=None, *, finite_cases=3):
    # A native scalar parser can treat a bare imported Coq constant as a
    # free integer. Consult its bound definition before that interpretation.
    vc = record["vc"]
    mentions_import = compiled_names and any(
        name in compiled_names for name in re.findall(r"[A-Za-z_][A-Za-z0-9_']*", vc["path"] + "\n" + vc["goal"])
    )
    simple_error = None
    if not mentions_import:
        decision = _solve_record(record, budget)
        simple_error = decision.get("reason")
        if decision["status"] != "UNKNOWN" or decision.get("supported") is not False:
            return decision
    from .auto_definitions import solve_path
    decision = solve_path(record, case, timeout_ms=budget, ground_cache=ground_cache)
    if decision["status"] == "UNKNOWN" and decision["reason"].startswith("unbound_definition_at_declaration:"):
        from .auto_common_frame import prove_with_common_frame

        name = decision["reason"].split(":", 1)[1]
        framed = prove_with_common_frame(
            record, case, name,
            lambda remainder: solve_path(remainder, case, timeout_ms=budget, ground_cache=ground_cache),
        )
        if framed is not None:
            decision = framed
    if decision["status"] == "UNKNOWN" and decision["reason"].startswith("ambiguous_local_name:"):
        # The diagnostic LOCAL table erases scope. Only the bound original
        # propositions can justify writing a positive result back here.
        from .auto_resource_match import prove_original_resources

        scoped = prove_original_resources(case, record, budget, allow_disjunction=True)
        if scoped is not None:
            return scoped
        # An uncancelled parent, including any pure alternatives, joins
        # the same audited proof group as the other original obligations.
    if decision.get("reason") == "unbound_computational_field_notation" and decision["status"] == "UNKNOWN":
        from .auto_resource_match import prove_original_resources
        matched = prove_original_resources(case, record, budget)
        if matched is not None:
            return matched
    pending_bounds = {"nonconcrete_finite_bound", "nonconcrete_array_length", "nonconstant_array_bound"}
    if (finite_cases > 0 and decision["status"] == "UNKNOWN"
            and (simple_error in pending_bounds or decision.get("reason") in pending_bounds)):
        from .auto_finite_cases import prove_finite_cases

        partitioned = prove_finite_cases(
            record, lambda child, remaining: _solve_auto_record(
                child, case, remaining, compiled_names, ground_cache, finite_cases=finite_cases - 1),
            budget, excluded=compiled_names)
        if partitioned is not None:
            decision = partitioned
    return decision


def _auto_case(case, function, output, timeout_ms, rocq_timeout_ms, credits):
    """Pause once, before publishing any evidence, if only interrupted proofs remain."""
    raw = Path(case["stdout"]).read_bytes()
    executor = json.loads(raw)
    native = executor["spec_test"]
    info = case["auto_route"]
    info["executor_sha256"] = hashlib.sha256(raw).hexdigest()
    original = case["vc_results"]
    original_status = case["status"]
    baseline = _executor_result(raw.decode(), case["returncode"], case["vc"],
                                expected_strategy=case.get("execution_strategy"))
    if "instance" in case:
        from .instance import check_observation
        check_observation(baseline, raw.decode(), case.get("generated_inputs"))
        if baseline.get("instance") != case["instance"] or not admitted_instance(case):
            raise ValueError("incomplete_or_unbound_instance")
    for key in ("status", "reason", "vc_results", "preconditions", "execution_completed",
                "precondition_result", "phases", "target_layout", "scope", "residual_vcs",
                "sampling_events", "abstraction_events", "execution_semantics", "mode"):
        if baseline.get(key) != case.get(key):
            raise ValueError("native_result_mismatch:" + key)
    for key in ("execution_strategy", "result_scope"):
        if key in case and baseline.get(key) != case[key]:
            raise ValueError("native_result_mismatch:" + key)
    # A legacy boundary-frame marker can coexist with a completed trace and
    # complete residual roots. It remains UNKNOWN until those original VCs pass.
    deferred_boundary = (completed_boundary_residual(case)
                         and native.get("limit_reason") == case["reason"])
    if (executor.get("functionName") != function or case.get("executor_error") or
            (native.get("limit_reason") and not deferred_boundary) or native.get("vc_semantics") != "path-vc/v1" or
            native.get("query_semantics") != "copy-only/v1" or
            native.get("result_semantics") != "three-valued-conjunction/v1" or
            case["returncode"] not in (0, 3) or
            (case["returncode"] == 3 and native.get("overall") != "UNKNOWN") or
            "--precondition-proof-negation" in case.get("command", [])):
        raise ValueError("unsupported_native_decision_context")
    execution = case["scope"] == "execution"
    if execution and (not case["execution_completed"] or not native.get("completed") or
                      case["phases"]["execution"] != "PASS" or not _checked_events(case, native, function)):
        raise ValueError("incomplete_execution_or_unbound_events")
    if not execution and case["scope"] != "specification-only":
        raise ValueError("unknown_scope")
    binding = _obligation_artifacts(case, executor)
    manifest = case["vc"]
    saved = json.loads(Path(manifest["manifest"]).read_bytes())
    if any(saved.get(key) != manifest.get(key) for key in ("coq_dependencies", "generated_coq_dependencies", "opaque_imports", "runtime_dependencies", "qcip_root")):
        raise ValueError("mismatched_definition_context")
    roots = set(binding["interface_roots"])
    # Older reports without printer identities cannot establish which raw
    # countermodel belongs to which parent, even if their line numbers match.
    owners = bind_proof_roots(function, original, binding)
    deferred = guarded_return_index(case, owners)
    if deferred is None and guarded_return_index(case) is not None:
        raise ValueError("unmapped_guarded_return")
    info["proof_root_vc_indices"] = owners
    info["result_scope"] = case.get("result_scope")
    info["original_goal_sha256"] = binding["sha256"]["goal"]
    entry_roots = {"proof_of_" + p["goal"] for p in case["preconditions"] if p.get("status") == "UNKNOWN"}
    entry = case["precondition_result"]
    if entry == "UNKNOWN" and entry_roots and entry_roots <= roots:
        from .auto_definitions import solve_entry
        result = solve_entry(case, executor, binding, timeout_ms=timeout_ms)
        if result["status"] == "UNKNOWN":
            from .auto_entry_decide import decide_entry

            diagnostic = {}
            checked = decide_entry(case, entry_roots, rocq_timeout_ms, diagnostics=diagnostic)
            if checked is not None:
                checked["prior_reason"] = result.get("reason")
                result = checked
            else:
                result["original_decision"] = diagnostic
        info["entry"] = result
        if (result.get("status") in {"SAT", "UNSAT"} and
                set(result.get("targets", [])) == entry_roots and
                (result["status"] == "SAT" or len(case["preconditions"]) == 1)):
            entry = result["status"]
            for p in case["preconditions"]:
                if p["status"] == "UNKNOWN":
                    method = "auto-decide" if result.get("certificate") == "KERNEL_CHECKED" else "auto-heap"
                    p.update(status=entry, proof=method)
            case["precondition_result"] = case["phases"]["precondition"] = entry
    from .heap_encoding import Unsupported
    from .auto_definitions import frozen_bytes
    from .opaque_imports import checked_names, original_interface
    compiled_names = set()
    complete_import_inventory = True
    for dep in manifest["coq_dependencies"]:
        name = dep["module"]
        raw = frozen_bytes(dep["staged"], dep["sha256"])
        interface = manifest.get("opaque_imports", {}).get(name)
        if interface is None and original:
            interface = original_interface(name, raw, manifest)
        if interface is not None:
            compiled_names.update(checked_names(raw, interface))
        else:
            complete_import_inventory = False

    import_error = None
    if not complete_import_inventory:
        # A domain library can export a bare integer constant or new notation.
        # Validate its definitions before the scalar backend interprets names.
        from .auto_definitions import definitions_for

        try:
            definitions, _, _ = definitions_for(case)
            compiled_names.update(definitions)
        except (JobError, OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            import_error = str(error)

    ground_cache = {}
    goal = frozen_bytes(binding["files"]["goal"], binding["sha256"]["goal"]).decode()

    from .resource_relation import Residuals
    residuals = Residuals(case, rocq_timeout_ms)
    projection_roots = {
        root for p in (case.get("instance") or {}).get("result_projections", [])
        for root in original[p["guard_vc"]]["proof_roots"]
    }
    projection_roots.update(
        root for vc in original if vc.get("binding_guard") for root in vc.get("proof_roots", [])
    )

    def solve(record, budget):
        if projection_roots.intersection(record["vc"].get("proof_roots", [])):
            # A name, the evaluator's output and an SMT interpretation of it
            # cannot justify substitution. Check the original assertion.
            return residuals.defer(record, {"status": "UNKNOWN", "reason": "result_projection"})
        if import_error is None:
            try:
                decision = _solve_auto_record(record, case, budget, compiled_names, ground_cache)
            except (Unsupported, RecursionError) as error:
                decision = {"status": "UNKNOWN", "supported": False, "reason": str(error)}
        else:
            decision = {"status": "UNKNOWN", "supported": False, "reason": import_error}
        names = record["vc"].get("proof_roots", [])
        parents = ["proof_of_" + name for name in names if "proof_of_" + name in owners]
        if decision["status"] == "VALID" or not parents:
            return decision
        if decision["status"] == "UNKNOWN" and decision.get("supported") is False:
            from .auto_projection import project_decision
            reduction = project_decision(case, record, budget, rocq_timeout_ms)
            if reduction is not None:
                reduction["prior_reason"] = decision.get("reason")
                return reduction
        if decision["status"] == "INVALID":
            # A counterexample to only one alternative can leave a valid parent.
            nonempty = bool(decision.get("countermodel", {}).get("heap"))
            if any(_same_counterexample(goal, root, nonempty, budget) for root in parents):
                return decision

        # Only the outer, unmodified obligation owns the proof roots.
        return residuals.defer(record, decision)

    records = _solve_records(original, case["target_layout"], timeout_ms, solve)
    residuals.discharge(proving=_positive_proof, credits=credits)
    resolved_entries = entry_roots if entry == "SAT" else set()
    covered = set(owners) | resolved_entries
    unknown = {i for i, vc in enumerate(original) if vc["status"] == "UNKNOWN"}
    coverage = covered == roots and unknown <= set(owners.values())
    info["parent_coverage"] = coverage
    if (entry == "SAT" and coverage and original_status == "UNKNOWN"
            and (price := residuals.interrupted(records))):
        yield price
        residuals.resume(credits, price[0], proving=_positive_proof)
    refined = _store_records(original, output, records, info)
    case["vc_results"] = refined
    phases = case["phases"]
    by_phase = {"safety": {"safety"}, "postcondition": {"return"}, "annotations": {"entailment", "which_implies", "partial_solve"}}
    states = [vc["status"] for vc in refined]
    status, reason = original_status, case["reason"]
    instance = case.get("instance") or {}
    guards = instance.get("pending_effect_vcs", [])
    if entry == "UNSAT":
        status, reason = "FAIL", "bindings_violate_require"
    elif entry == "SAT" and coverage:
        for phase, kinds in by_phase.items():
            members = [v["status"] for v in refined if v["kind"] in kinds]
            if members and all(s == "VALID" for s in members) and phases[phase] == "UNKNOWN":
                phases[phase] = "PASS"
        # Native confirmed failures retain precedence unless a mapped safety VC
        # supplies a higher-priority fault. A countermodel of a helper or just
        # one arm of the parent is diagnostic only.
        disproved = set()
        kernel_refuted = False
        frozen_bytes(binding["files"]["goal"], binding["sha256"]["goal"])
        frame_context = source = None
        checked_call = any(e["kind"] == "contract-check" for e in case.get("abstraction_events", []))
        for root, i in owners.items():
            if i not in unknown or refined[i]["status"] != "INVALID":
                continue
            # The extra entry assertion and its abstraction may introduce
            # unreachable countermodels. Only a complete proof transfers.
            if case.get("entry_cut"):
                continue
            decision = json.loads(Path(refined[i]["auto_decision"]["artifact"]).read_bytes())
            kind = refined[i]["kind"]
            failure = "annotation" if branch_annotation(refined[i]) else kind
            if kind in {"return", "entailment", "which_implies"} and _has_unmapped_local_scope(original[i]):
                continue
            if kind == "return" or (kind == "entailment" and checked_call):
                if source is None:
                    source = _checked_c_source(case)
            if kind == "entailment" and checked_call:
                partial = _partial_return_temporary(decision.get("normalized_vc", {}), source)
                if partial:
                    info.setdefault("writeback_diagnostics", []).append({
                        "root": root, "vc_index": i, "temporaries": partial,
                        "reason": "partial_internal_return_temporary",
                    })
                    continue
            if kind == "return":
                if frame_context is None:
                    from .certificates import strip_comments
                    params = _value_aggregate_parameters(source, case["target_layout"], function)
                    frame_context = (params, strip_comments(goal) if params else "")
                missing = _missing_value_parameter_cells(*frame_context, root)
                if missing:
                    info.setdefault("writeback_diagnostics", []).append({
                        "root": root, "vc_index": i, "parameters": missing,
                        "reason": "missing_by_value_parameter_frame",
                    })
                    continue
            if decision.get("reason") == "original_refutation_kernel_checked":
                if (decision.get("certificate") == "KERNEL_CHECKED"
                        and decision.get("goal_sha256") == binding["sha256"]["goal"]
                        and root.removeprefix("proof_of_") in decision.get("proof_roots", [])):
                    disproved.add(failure)
                    info.setdefault("refuted_roots", {})[root] = i
                    kernel_refuted = True
                continue
            if _same_counterexample(goal, root, bool(decision.get("countermodel", {}).get("heap")), timeout_ms):
                disproved.add(failure)
                info.setdefault("refuted_roots", {})[root] = i
            else:
                from .auto_parent_evidence import refute_parent_by_footprint
                witness = refute_parent_by_footprint(case, function, goal, root, kind, timeout_ms)
                if witness is None:
                    from .auto_parent_model import refute_original_parent
                    witness = refute_original_parent(case, function, goal, root, kind, timeout_ms)
                if witness is not None:
                    info.setdefault("parent_counterexamples", []).append({"vc_index": i, **witness})
                    disproved.add(failure)
                    info.setdefault("refuted_roots", {})[root] = i
        if "safety" in disproved:
            status, reason = "CRASH", "invalid_safety_vc"
            phases["safety"] = "FAIL"
        elif ("annotation" in disproved or
              (disproved & {"return", "entailment", "which_implies"} and phases.get("safety") == "PASS")):
            status = "FAIL"
            reason = "auto_original_parent_refuted" if kernel_refuted else "auto_spatial_invalid_parent"
            if "return" in disproved:
                phases["postcondition"] = "FAIL"
            if disproved & {"entailment", "which_implies", "annotation"}:
                phases["annotations"] = "FAIL"
        elif (original_status == "UNKNOWN" and all(s == "VALID" for s in states)
              and (not execution or (
                  phases["execution"] == phases["safety"] == phases["postcondition"] == "PASS"
                  and (phases["annotations"] == "PASS" or
                       (not any(boundary_flags(case)) and phases["annotations"] == "NOT_RUN"))))):
            status, reason = "PASS", "auto_original_obligations_valid"
    if guards and coverage and entry == "SAT" and all(states[i] == "VALID" for i in guards):
        # Native has already refuted the return on this exact candidate.
        # It becomes a counterexample only after all path prerequisites hold.
        replay = (deferred is not None and phases["safety"] == phases["annotations"] == "PASS"
                  and all(s == "VALID" for i, s in enumerate(states) if i != deferred))
        if replay:
            status, reason = "FAIL", "invalid_path_vc"
            info["replayed_return_vc"] = deferred
        if deferred is None or replay:
            instance.pop("pending_effect_vcs")
            if not instance.get("entry_only"):
                instance["complete"] = True
    if instance.get("pending_effect_vcs"):
        status, reason = "UNKNOWN", "unverified_external_call"
        info["pending_effect_vcs"] = guards
    if status != original_status:
        attempts = info["results"] + ([info["entry"]] if "entry" in info else [])
        backends = {d.get("decision_backend", "auto-heap") for d in attempts
                    if d.get("status") in {"SAT", "UNSAT", "VALID", "INVALID"}}
        backend = "+".join(sorted(backends)) or "auto-heap"
        case.update(status=status, overall=status, reason=reason, satisfied=status == "PASS",
                    test_result="FAIL" if status == "CRASH" else status,
                    evidence={"decision_backend": backend, "certificate": "NOT_CHECKED"})
    if status == "UNKNOWN":
        # Preserve the proof task if the only counterexample is diagnostic.
        for i in unknown:
            if refined[i]["status"] == "INVALID":
                refined[i]["status"] = "UNKNOWN"
    # A diagnostic INVALID for one arm alone cannot suppress the parent task.
    # Keep the immutable VC inventory intact even when no decision task remains.
    if status in {"PASS", "CRASH"} or (status == "FAIL" and status != original_status):
        info["decision_goals"] = []
    elif unknown <= set(owners.values()) and roots - covered <= entry_roots:
        info["decision_goals"] = decision_goals(
            case, binding, owners, native_negative=native_negative_for_test(case, original, owners)
        )
    info["status"] = status


def run_auto(native_report: dict, output: Path, *, timeout_ms: int = DEFAULT_SMT_TIMEOUT_MS,
             rocq_timeout_ms: int = DEFAULT_ROCQ_TIMEOUT_MS, only_case_ids=None, credits=None) -> dict:
    """Run automatic decisions on a fresh copy. Never dispatch proof tasks."""
    native_cases(native_report)
    validate_timeouts(timeout_ms, rocq_timeout_ms)
    if credits is None:
        credits = ProofCredits(rocq_timeout_ms)
    if credits.limit_ms != rocq_timeout_ms:
        raise JobError("inconsistent Auto proof limit")
    output = Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise JobError("Auto output must be fresh")
    output.mkdir(parents=True, exist_ok=True)
    selected = set(route_case_ids(native_report))
    if only_case_ids is not None:
        only_case_ids = set(only_case_ids)
        if only_case_ids - selected:
            raise JobError("ineligible Auto case")
        selected = only_case_ids
    started = time.monotonic()
    report = deepcopy(native_report)
    report["schema"] = "qcp-spectest-auto-route/v1"
    report["report"] = str(output / "report.json")
    report["vc_policy"] = dict(report.get("vc_policy", {}), backend="auto",
                               smt_timeout_ms=timeout_ms, rocq_timeout_ms=rocq_timeout_ms)
    report["itp_vcs"] = []

    def advance(i, steps):
        info = report["results"][i]["auto_route"]
        tick = time.monotonic()
        try:
            with _solver_lock:
                return next(steps, None)
        except (OSError, KeyError, ValueError, TypeError, AttributeError, ImportError,
                RecursionError) as error:
            # Discard all writeback on malformed evidence, even after entry solving.
            case = report["results"][i] = deepcopy(native_report["results"][i])
            case["auto_route"] = info
            info.pop("decision_goals", None)
            info.update(status=case["status"], error=str(error))
        finally:
            info["wall_seconds"] = info.get("wall_seconds", 0) + (time.monotonic() - tick)

    waiting = []
    for i, case in enumerate(report["results"]):
        key = _safe_case_id(case["id"], i)
        info = {"status": "NOT_RUN", "native_status": case["status"], "attempted": 0, "results": []}
        if case.get("entry_match", {}).get("status") in ("MATCHED", "REJECTED"):
            info["native_status"] = "UNKNOWN"
        case["auto_route"] = info
        if key in selected:
            steps = _auto_case(case, report["function"], output / key, timeout_ms, rocq_timeout_ms, credits)
            if price := advance(i, steps):
                waiting.append((price, i, steps))
    # No retry can spend the first-pass allowance of an unvisited input.
    # Count groups, then distinct roots. Break ties in driver order.
    for _, i, steps in sorted(waiting):
        advance(i, steps)
    report["proof_credits"] = credits.receipt()
    for i, case in enumerate(report["results"]):
        key = _safe_case_id(case["id"], i)
        info = case["auto_route"]
        # Classify every batch, including native successes with no residuals.
        # Scope membership and query replay are independent of the verdict.
        from .auto_support import assess
        with _solver_lock:
            case["support"] = assess(case, timeout_ms, min(12, rocq_timeout_ms / 1000))
        admitted = report["vc_policy"].get("binding") != "concrete-entry" or admitted_instance(case)
        task = decision_itp_task(case, report["function"]) if admitted else None
        info["itp_required"] = task is not None
        if task:
            report["itp_vcs"].append(task)
        if key in selected:
            folder = output / key
            folder.mkdir(exist_ok=True)
            summary = folder / "summary.json"
            info["summary"] = str(summary)
            summary.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    counts = Counter(c["status"] for c in report["results"])
    report["summary"] = {
        **native_report.get("summary", {}), "total": len(report["results"]),
        **{s: counts[s] for s in CASE_STATUSES}, "attempted": len(selected),
        "duration_seconds": time.monotonic() - started,
        # A pending call becomes a concrete exit only after its guards close.
        "concrete_executions": sum(
            (c.get("instance") or {}).get("complete") is True for c in report["results"]
        ),
        "support": dict(Counter(c["support"]["status"] for c in report["results"])),
        "support_seconds": sum(c["support"]["wall_seconds"] for c in report["results"]),
    }
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report
