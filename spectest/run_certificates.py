"""Controller-owned reconciliation of automatic runs and complete VC proofs."""

from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import re

from .certificates import ASSUMPTION_IDENTITIES, check_certificate, digest, prepare_certificate
from .core import JobError
from .itp_schedule import (
    admitted_instance, bind_proof_roots, completed_boundary_residual,
    decision_itp_task, guarded_return_index,
)
from .modes import EXECUTION_SEMANTICS
from .kernel_replay import KernelReplayCache
from .verdict import CASE_STATUSES


def _eligible(case: dict, *, decision_only=False) -> bool:
    if "instance" in case and not admitted_instance(case):
        return False
    # A known functional failure may still have a higher-priority safety VC.
    pending_safety = (
        decision_only and case.get("status") == "FAIL"
        and case.get("precondition_result") == "SAT"
        and any(v.get("kind") == "safety" and v.get("status") == "UNKNOWN"
                for v in case.get("vc_results", []))
    )
    guarded = decision_only and guarded_return_index(case) is not None
    if (
        (not (guarded or pending_safety) and (
            any(v.get("status") == "INVALID" for v in case.get("vc_results", [])) or
            case.get("status") != "UNKNOWN" or (
                case.get("reason") not in {"precondition_requires_proof", "residual_vc_requires_proof"}
                and not completed_boundary_residual(case))
        ))
        or case.get("executor_error")
        or case.get("execution_semantics") not in EXECUTION_SEMANTICS.values()
    ):
        return False
    phases = case.get("phases", {})
    if phases.get("precondition") not in {"SAT", "UNKNOWN"}:
        return False
    if case.get("scope") == "specification-only":
        return all(
            phases.get(k) == "NOT_RUN" for k in ("safety", "postcondition", "execution")
        )
    return (
        case.get("scope") == "execution"
        and case.get("execution_completed") is True
        and phases.get("execution") == "PASS"
        and (pending_safety or all(
            phases.get(k) in {"PASS", "UNKNOWN", "NOT_CHECKED", "NOT_RUN"}
            for k in ("safety", "annotations")
        ))
        and phases.get("safety") in {"PASS", "UNKNOWN"}
        and (guarded or pending_safety or phases.get("postcondition") in {"PASS", "UNKNOWN"})
    )


def _residual_covered(name: str, proofs: set[str]) -> bool:
    """QCP splits are covered by proving their original complete obligation."""
    if name in proofs:
        return True
    parent = re.sub(r"_split_goal_(?:[0-9]+|spatial)$", "", name)
    return parent != name and parent in proofs


def _precondition_refutation_goal(case: dict) -> str:
    """Only a single whole-Require satisfiability goal has this verdict scope.

    Disjuncts of one Require are already inside that original goal. Multiple
    specification entries need separate domain accounting, not an arbitrary
    choice of a branch whose refutation invalidates the whole case.
    """
    preconditions = case.get("preconditions", [])
    if (
        len(preconditions) != 1
        or preconditions[0].get("status") != "UNKNOWN"
        or case.get("phases", {}).get("precondition") != "UNKNOWN"
        or not isinstance(preconditions[0].get("goal"), str)
        or "--precondition-proof-negation" in case.get("command", [])
    ):
        raise JobError("refutation requires one unresolved positive Require SAT VC")
    return "proof_of_" + preconditions[0]["goal"]


def _checked_kernel_refinement(case, receipt, native, index):
    """Bind a trusted Auto proof receipt to exactly the parents it discharged."""
    from .auto_vc import path_record

    roots = native[index].get("proof_roots")
    program = receipt.get("proof_program")
    manifest = case["vc"]
    if (receipt.get("decision_backend") != "auto-decide"
            or receipt.get("reason") != "original_decide_kernel_checked"
            or receipt.get("status") != "VALID" or receipt.get("supported") is not True
            or "solver_result" in receipt
            or receipt.get("input") != path_record(case["target_layout"], native[index])
            or not roots or receipt.get("proof_roots") != roots
            or receipt.get("goal_sha256") != manifest["immutable_sha256"]["goal"]
            or receipt.get("manifest_sha256") != digest(Path(manifest["manifest"]))
            or not isinstance(program, str) or not program.strip()
            or receipt.get("proof_program_sha256") != hashlib.sha256(program.encode()).hexdigest()
            or not re.fullmatch(r"[0-9a-f]{64}", receipt.get("compiler", {}).get("sha256", ""))):
        return False
    # batch_roots includes failed attempts. Only the per-VC proof_roots
    # recorded after Rocq's type check may discharge this obligation.
    if "batch_roots" in receipt:
        batch = receipt["batch_roots"]
        candidates = {
            r for row in native
            if row["kind"] == native[index]["kind"] and row["status"] == "UNKNOWN"
            for r in row.get("proof_roots", [])
        }
        if (not isinstance(batch, list) or len(batch) != len(set(batch))
                or not set(roots) <= set(batch) <= candidates):
            return False
    allowed = set(ASSUMPTION_IDENTITIES.values())
    if receipt.get("checked_layout_sizes"):
        from .auto_post_views import checked_sizes

        sizes = checked_sizes(case)
        expected = [
            {"identity": identity, "alias": tag, "bytes": size}
            for identity, tag, size in sizes.values() if identity in receipt["assumptions"]
        ]
        if expected != receipt["checked_layout_sizes"]:
            return False
        allowed.update(item["identity"] for item in expected)
    assumptions = receipt.get("assumptions")
    return isinstance(assumptions, list) and set(assumptions) <= allowed


def _checked_refinements(case, stdout, native, records):
    """A partial kernel check may rely only on Auto decisions from this run."""
    changed = [i for i, (old, new) in enumerate(zip(native, records))
               if old["status"] != new["status"]]
    if not changed:
        return True
    info = case.get("auto_route", {})
    folder = Path(info["summary"]).parent
    summary = json.loads((folder / "summary.json").read_bytes())
    executor_hash = hashlib.sha256(stdout).hexdigest()
    if (info.get("executor_sha256") != executor_hash
            or summary.get("executor_sha256") != executor_hash):
        return False
    summary_items = {item["vc_index"]: item for item in summary["results"]}
    if len(summary_items) != len(summary["results"]):
        return False
    for i in changed:
        new_status = records[i]["status"]
        if native[i]["status"] != "UNKNOWN" or new_status not in {"VALID", "INVALID"}:
            return False
        receipt_path = folder / f"vc-{i:04d}.json"
        item = records[i].get("auto_decision")
        if (not isinstance(item, dict) or item.get("vc_index") != i
                or item.get("status") != new_status or item.get("artifact") != str(receipt_path)
                or summary_items.get(i) != item):
            return False
        data = receipt_path.read_bytes()
        if item.get("sha256") != hashlib.sha256(data).hexdigest():
            return False
        receipt = json.loads(data)
        if (receipt.get("status") != new_status or receipt.get("vc_index") != i
                or any(receipt.get(k) != item.get(k) for k in ("reason", "certificate", "decision_backend"))
                or receipt["input"].get("layout") != case["target_layout"]
                or receipt["input"].get("vc") != native[i]):
            return False
        if receipt.get("certificate") == "KERNEL_CHECKED":
            if not _checked_kernel_refinement(case, receipt, native, i):
                return False
        elif receipt.get("solver_result") != ("unsat" if new_status == "VALID" else "sat"):
            return False
    return True


def _pending_inline(case):
    return (case.get("execution_strategy") == "inline"
            and bool((case.get("instance") or {}).get("pending_effect_vcs")))


def _decision_binding(case):
    """Bind original diagnostic formulas to parent names printed by this executor."""
    from .native_obligations import _obligation_artifacts

    try:
        stdout_path = Path(case["stdout"])
        stdout = stdout_path.read_bytes()
        executor = json.loads(stdout)
        binding = _obligation_artifacts(case, executor)
        native = executor["spec_test"]["vc_results"]
        # Status may have been refined; identity and formulas must be the
        # original native ones, including all coalesced occurrences.
        records = case.get("vc_results", [])
        if records and not any(vc.get("proof_roots") for vc in native):
            return None
        if len(native) != len(records) or any(
            any(old.get(key) != new.get(key)
                for key in ("kind", "line", "path", "goal", "proof_roots", "binding_guard"))
            for old, new in zip(native, records)
        ):
            return None
        if not _checked_refinements(case, stdout, native, records):
            return None
        owners = bind_proof_roots(case["vc"]["function"], native, binding)
        if executor.get("preconditions") != case.get("preconditions"):
            return None
        if _pending_inline(case):
            from .instance import check_observation
            from .native_obligations import _checked_events
            from .verdict import _executor_result

            baseline = _executor_result(stdout.decode(), case["returncode"], case["vc"],
                                        expected_strategy="inline")
            check_observation(baseline, stdout.decode(), case.get("generated_inputs"))
            if (baseline.get("instance") != case["instance"]
                    or baseline.get("result_scope") != case.get("result_scope")
                    or baseline.get("call_vc") != case.get("call_vc")
                    or any(owners.get("proof_of_" + root) != i
                           for i in case["instance"]["pending_effect_vcs"]
                           for root in native[i]["proof_roots"])
                    or not _checked_events(case, executor["spec_test"], executor["functionName"])):
                return None
            if guarded_return_index(case) is not None:
                failure = guarded_return_index(case, owners)
                if (failure is None or native[failure]["status"] != "INVALID"
                        or baseline.get("reason") != case["reason"]):
                    return None
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        # Older executors and synthetic reports keep full-group checking.
        return None
    return binding, owners


def _decision_roots(case, goals, origin):
    """Select original interface lemmas only for an audited native inventory."""
    if origin is None:
        return None
    binding, owners = origin
    records = case["vc_results"]
    if not isinstance(case.get("preconditions"), list) or any(
        not isinstance(p, dict) or not isinstance(p.get("goal"), str)
        or p.get("status") not in {"SAT", "UNKNOWN"} for p in case["preconditions"]
    ):
        return None
    roots = {"proof_of_" + p["goal"] for p in case["preconditions"]
             if p["status"] == "UNKNOWN"}
    interface = set(binding["interface_roots"])
    for name in goals:
        parent = re.sub(r"_split_goal_(?:[0-9]+|spatial)$", "", name)
        roots.add(name if name in interface else parent)
    if not roots or not roots <= interface:
        return None
    deferred = guarded_return_index(case, owners)
    # Every omitted manual root must have an independent automatic decision.
    # For an established functional failure, only safety can change its class.
    for omitted in interface - roots:
        if omitted not in owners:
            return None
        if owners[omitted] == deferred:
            continue
        row = records[owners[omitted]]
        if row["status"] != "VALID" and not (case["status"] == "FAIL" and row["kind"] != "safety"):
            return None
    # An unmapped path VC cannot be discharged merely by proving some roots.
    for vc in case.get("vc_results", []):
        if vc["status"] != "UNKNOWN":
            continue
        if case["status"] == "FAIL" and vc["kind"] != "safety":
            continue
        refs = vc.get("proof_roots")
        if not refs or any("proof_of_" + ref not in roots for ref in refs):
            return None
    phase_kinds = {"safety": {"safety"}, "postcondition": {"return"},
                   "annotations": {"entailment", "which_implies", "partial_solve"}}
    for phase, kinds in phase_kinds.items():
        if case["phases"].get(phase) == "UNKNOWN" and not any(
            v["kind"] in kinds and v.get("proof_roots") for v in records
        ):
            return None
    return roots


def prepare_run_certificates(
    report_path: Path, output: Path, *, refute_preconditions: set[str] | None = None,
    refute_vcs: dict[str, str] | None = None, decision_only: bool = False,
    only_case_ids: set[str] | None = None,
) -> dict:
    """Freeze a trusted automatic report before handing proof files to an agent."""
    report = json.loads(report_path.read_text())
    if report.get("schema") not in {"qcp-spectest-report/v1", "qcp-spectest-auto-route/v1"}:
        raise JobError("expected an automatic spec-test report")
    results = report["results"]
    if not isinstance(results, list) or not results:
        raise JobError("automatic report must contain at least one test case")
    ids = [case["id"] for case in results]
    if len(set(ids)) != len(ids):
        raise JobError("duplicate automatic case id")
    refute_preconditions = set(refute_preconditions or ())
    refute_vcs = dict(refute_vcs or {})
    if refute_preconditions & set(refute_vcs):
        raise JobError("choose one refutation target per case")
    if set(refute_vcs) - set(ids):
        raise JobError("VC refutation names an unknown case")
    if refute_preconditions - set(ids):
        raise JobError("precondition refutation names an unknown case")
    if only_case_ids is not None and (only_case_ids - set(ids) or
                                      (refute_preconditions | refute_vcs.keys()) - only_case_ids):
        raise JobError("invalid selected execution IDs")
    for case in results:
        if case["id"] in refute_vcs and not _eligible(case, decision_only=decision_only):
            raise JobError("case is not eligible for VC refutation")
        if case["id"] in refute_preconditions:
            if not _eligible(case, decision_only=decision_only) or not case.get("residual_vcs"):
                raise JobError("case is not eligible for precondition refutation")
            if not case.get("vc", {}).get("manifest"):
                raise JobError(
                    "precondition refutation requires an original VC manifest"
                )
            _precondition_refutation_goal(case)
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        raise JobError("run certificate output must be empty")
    output.mkdir(parents=True, exist_ok=True)
    frozen = output / "automatic.json"
    frozen.write_text(json.dumps(report, indent=2) + "\n")
    entries = []
    for index, case in enumerate(results):
        if only_case_ids is not None and case["id"] not in only_case_ids:
            continue
        if not _eligible(case, decision_only=decision_only):
            continue
        vc = case.get("vc", {})
        if not vc.get("manifest") or not case.get("residual_vcs"):
            continue
        task = decision_itp_task(case, report["function"]) if decision_only else None
        explicit_refutation = case["id"] in refute_vcs or case["id"] in refute_preconditions
        if decision_only and task is None and not explicit_refutation:
            continue
        original = Path(vc["manifest"])
        manifest = json.loads(original.read_text())
        if (
            manifest.get("case_id") != case["id"]
            or manifest.get("function") != report["function"]
            or manifest.get("immutable_sha256") != vc.get("immutable_sha256")
            or manifest.get("residual_goals") != case["residual_vcs"]
            or manifest.get("coq_dependencies") != vc.get("coq_dependencies")
            or manifest.get("target_layout") != vc.get("target_layout")
            or manifest.get("target_layout") != case.get("target_layout")
            or manifest.get("qcip_root") != vc.get("qcip_root")
        ):
            raise JobError("VC manifest does not match automatic case")
        refute_entry = (
            _precondition_refutation_goal(case)
            if case["id"] in refute_preconditions
            else None
        )
        refute_vc = refute_vcs.get(case["id"])
        if refute_vc is not None and any(
            refute_vc == "proof_of_" + p.get("goal", "")
            for p in case.get("preconditions", [])
        ):
            raise JobError("use precondition refutation for an entry goal")
        refute = refute_entry or refute_vc
        # Proving the entire group cannot establish that an edited observation
        # is the one for which QCP generated that group.
        conditional = _pending_inline(case)
        origin = _decision_binding(case) if conditional or (task and not refute) else None
        if conditional and origin is None:
            continue
        selected = _decision_roots(case, task["goals"], origin) if task and not refute else None
        # A full-group fallback would try to prove the failed Ensure.
        # Only accept the exact mapped prerequisites of this execution.
        deferred = guarded_return_index(case)
        if (not refute and deferred is not None
                and (not selected or any(origin[1].get(root) == deferred for root in selected))):
            continue
        prepared = prepare_certificate(
            original, output / f"case_{index:04d}", refute=refute,
            only={refute} if refute is not None else selected,
        )
        bundle = json.loads(Path(prepared["manifest"]).read_text())
        statements = {g["statement"] for g in bundle["goals"]}
        proofs = {g["proof"] for g in bundle["goals"]}
        preconditions = case.get("preconditions", [])
        if refute is None and (
            not preconditions
            or any(
                p.get("status") not in {"SAT", "UNKNOWN"}
                or ((selected is None or p["status"] == "UNKNOWN") and p.get("goal") not in statements)
                for p in preconditions
            )
            # QCP may also report strategy-generated split goals. The complete
            # original interface contains their unsplit parent obligation.
            or any(not _residual_covered(name, proofs) for name in (task["goals"] if selected else case["residual_vcs"]))
        ):
            raise JobError(
                "certificate does not cover initial satisfiability and residual VCs"
            )
        entries.append(
            {
                "case_index": index,
                "selected_decision_roots": sorted(selected) if selected else None,
                "decision_parent_owners": {
                    root: owner for root, owner in origin[1].items()
                    if selected is None or root in selected
                } if origin is not None else {},
                "case_id": case["id"],
                "refute_precondition": refute_entry,
                "refute_vc": refute_vc,
                **prepared,
            }
        )
    request = {
        "schema": "qcp-spectest-run-certificate/v1",
        "automatic_sha256": digest(frozen),
        "decision_only": decision_only,
        "certificates": entries,
    }
    manifest_path = output / "run-manifest.json"
    manifest_path.write_text(json.dumps(request, indent=2) + "\n")
    return {
        "manifest": str(manifest_path),
        "manifest_sha256": digest(manifest_path),
        "proof_required": bool(entries),
        "editable": [e["editable"] for e in entries],
        "vc_groups": len(entries),
    }


def check_run_certificates(
    path: Path, expected_digest: str, *, switch="qcp-8.20", timeout=120, candidate_attempts=None, allow_missing_candidate=False
) -> dict:
    """Replay proofs ourselves; never merge agent-supplied certificate verdicts."""
    path = path.resolve()
    final_path = path.parent / "report.json"
    final_path.unlink(missing_ok=True)
    if digest(path) != expected_digest:
        raise JobError("run manifest differs from controller digest")
    request = json.loads(path.read_text())
    if request.get("schema") != "qcp-spectest-run-certificate/v1":
        raise JobError("unsupported run certificate manifest")
    frozen = path.parent / "automatic.json"
    if digest(frozen) != request["automatic_sha256"]:
        raise JobError("frozen automatic report changed")
    automatic = json.loads(frozen.read_text())
    result = copy.deepcopy(automatic)
    audits = []
    missing_candidates = []
    decision_only = request.get("decision_only", False)
    kernel_cache = KernelReplayCache() if candidate_attempts is None else None
    seen = set()
    for entry in request["certificates"]:
        index = entry["case_index"]
        if (
            type(index) is not int
            or index < 0
            or index >= len(result["results"])
            or index in seen
        ):
            raise JobError("invalid or duplicate certificate case")
        seen.add(index)
        case = result["results"][index]
        if case["id"] != entry["case_id"] or not _eligible(case, decision_only=decision_only):
            raise JobError("certificate target is not eligible for proof completion")
        refute = entry.get("refute_precondition")
        if refute is not None and refute != _precondition_refutation_goal(case):
            raise JobError("refutation target is not the original Require SAT VC")
        certificate = None
        attempts = candidate_attempts(entry) if candidate_attempts is not None else (None,)
        for record in attempts:
            certificate = check_certificate(
                Path(entry["manifest"]), entry["manifest_sha256"],
                switch=switch, timeout=timeout, kernel_cache=kernel_cache,
                measure_candidate_precheck=candidate_attempts is not None,
            )
            audits.append({"case_id": case["id"], "certificate": certificate})
            if record is not None:
                record(copy.deepcopy(certificate))
            if certificate.get("status") == "PASS" or (
                certificate.get("proof_status") == "VALID" and certificate.get("polarity") == "negative"
            ):
                break
        if certificate is None and allow_missing_candidate:
            missing_candidates.append(case["id"])
            continue
        if certificate is None:
            raise JobError("proof controller provided no candidate")
        case.setdefault("original_residual_vcs", list(case["residual_vcs"]))
        refute_vc = entry.get("refute_vc")
        if refute_vc is not None:
            if refute is not None:
                raise JobError("conflicting certificate refutation targets")
            proved_invalid = (
                certificate.get("proof_status") == "VALID"
                and certificate.get("polarity") == "negative"
                and certificate.get("refuted_goal") == refute_vc
            )
            if not proved_invalid:
                continue
            case["automatic_status"] = case["status"]
            # A strategy may weaken a symbolic state. Refuting its VC proves
            # an invalid entailment, not reachability from the original Require.
            # Keep the execution verdict until a reachability certificate exists.
            case["reason"] = "vc_refuted_reachability_not_established"
            obligations = case.setdefault("vc_results", [])
            target = next((v for v in obligations if v.get("name") in {
                refute_vc, refute_vc.removeprefix("proof_of_")
            }), None)
            if target is None:
                target = {"kind": "original-vc", "name": refute_vc}
                obligations.append(target)
            target.update(status="INVALID", backend="rocq")
            case["residual_vcs"] = [
                name for name in case["residual_vcs"]
                if not _residual_covered(name, {refute_vc})
            ]
            case["vc"]["residual_goals"] = list(case["residual_vcs"])
            case["evidence"] = {
                "decision_backend": "qcp-smt+rocq",
                "certificate": "CHECKED_VC_REFUTATION",
                "vc_judgement": "VC_REFUTED",
                "execution_counterexample": "NOT_ESTABLISHED",
                "manifest_sha256": entry["manifest_sha256"],
                "refuted_goal": refute_vc,
            }
            continue
        proved_unsat = (
            refute is not None
            and certificate.get("proof_status") == "VALID"
            and certificate.get("polarity") == "negative"
            and certificate.get("refuted_goal") == refute
        )
        if not proved_unsat and (refute is not None or certificate["status"] != "PASS"):
            continue
        selected = entry.get("selected_decision_roots")
        deferred = guarded_return_index(case)
        instance = case.get("instance") or {}
        guards = instance.get("pending_effect_vcs", [])
        if guards and not proved_unsat:
            if selected:
                owners = entry.get("decision_parent_owners", {})
                if any(case["vc_results"][i]["status"] != "VALID"
                       and not any(owners.get(root) == i for root in selected) for i in guards):
                    raise JobError("certificate does not cover every external effect")
            instance.pop("pending_effect_vcs")
            if not instance.get("entry_only"):
                instance["complete"] = True
        previous_fail = case["status"] == "FAIL"
        case["automatic_status"] = case["status"]
        status = "FAIL" if proved_unsat or previous_fail or deferred is not None else "PASS"
        if proved_unsat:
            reason = "precondition_refutation_checked"
            label = "CHECKED_PRECONDITION_REFUTATION"
        elif deferred is not None:
            reason = "invalid_path_vc"
            label = "CHECKED_RETURN_PREREQUISITES"
        elif selected:
            reason = "decision_vcs_checked"
            label = "CHECKED_DECISION_VCS"
        else:
            reason = "complete_vc_certificate_checked"
            label = "CHECKED_COMPLETE_VC_GROUP"
        case.update(
            status=status,
            overall=status,
            satisfied=status == "PASS",
            reason=case["reason"] if previous_fail else reason,
        )
        case["phases"]["precondition"] = "UNSAT" if proved_unsat else "SAT"
        case["precondition_result"] = "UNSAT" if proved_unsat else "SAT"
        case["test_result"] = case["status"]
        if case["scope"] == "execution" and not proved_unsat:
            for phase in ("safety", "postcondition", "annotations"):
                if case["phases"][phase] == "UNKNOWN" and (not previous_fail or phase == "safety"):
                    case["phases"][phase] = "PASS"
        for precondition in case["preconditions"]:
            if selected and precondition["status"] != "UNKNOWN":
                continue
            precondition.update(
                status="UNSAT" if proved_unsat else "SAT", proof="kernel"
            )
        for i, obligation in enumerate(case.get("vc_results", [])):
            if proved_unsat:
                continue
            if decision_only:
                # Even a full-interface fallback proves parents, not every raw
                # diagnostic disjunct. Use only the audited printer associations.
                checked = [name for name, owner in entry.get("decision_parent_owners", {}).items()
                           if owner == i]
                if checked:
                    obligation["kernel_checked_parents"] = checked
            elif obligation["status"] != "INVALID":
                obligation.update(status="VALID", backend="rocq")
        case["residual_vcs"] = []
        if not selected:
            case["vc"]["automatic_status"] = case["vc"].get("status")
            case["vc"]["status"] = "certificate_refuted" if proved_unsat else "certificate_proved"
            case["vc"]["residual_goals"] = []
        case["evidence"] = {
            "decision_backend": "qcp-smt+rocq",
            "certificate": label,
            "manifest_sha256": entry["manifest_sha256"],
        }
        if selected:
            case["evidence"]["kernel_checked_goals"] = selected
        if deferred is not None and not proved_unsat:
            case["evidence"]["replayed_return_vc"] = deferred
        if proved_unsat:
            case["evidence"]["refuted_goal"] = refute
            case["evidence"]["initial_domain"] = "EMPTY"
    counts = Counter(c["status"] for c in result["results"])
    for status in CASE_STATUSES:
        result["summary"][status] = counts[status]
    pending = {c["id"]: c["residual_vcs"] for c in result["results"]
               if c.get("residual_vcs")}
    # A selected refutation can leave other goals pending in the same case.
    # Keep the original manifest as evidence, but dispatch only current goals.
    result["itp_vcs"] = [
        dict(v, goals=[g for g in v.get("goals", pending[v["case_id"]]) if g in pending[v["case_id"]]])
        for v in result.get("itp_vcs", []) if v["case_id"] in pending
    ]
    result["itp_vcs"] = [v for v in result["itp_vcs"] if v["goals"]]
    result["proof_completion"] = {
        "run_manifest_sha256": expected_digest,
        "automatic_report_sha256": request["automatic_sha256"],
        "status": "CHECKED" if audits else "SKIPPED_NO_ELIGIBLE_VCS",
        "certificates": audits,
        "wall_seconds": sum(a["certificate"]["duration_seconds"] for a in audits),
    }
    if missing_candidates:
        result["proof_completion"]["missing_candidates"] = missing_candidates
        result["proof_completion"]["status"] = "PARTIAL_REPLAY" if audits else "NO_MATCHING_PROOF"
    result["summary"]["proof_wall_seconds"] = result["proof_completion"]["wall_seconds"]
    result["report"] = str(final_path)
    final_path.write_text(json.dumps(result, indent=2) + "\n")
    return result
