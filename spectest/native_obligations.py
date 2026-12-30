"""Validate execution events and bind original QCP obligations for Auto and ITP."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from .errors import JobError
from .modes import EXECUTION_SEMANTICS, boundary_flags, vc_label


def native_cases(report):
    if (
        report.get("schema") != "qcp-spectest-report/v1"
        or "proof_completion" in report
        or "spatial_smt" in report.get("vc_policy", {})
        or any(
            "spatial_smt" in case or "auto_route" in case or "automatic_status" in case
            for case in report.get("results", [])
        )
    ):
        raise JobError("expected an unrefined native report")
    cases = {case["id"]: case for case in report["results"]}
    if not cases or len(cases) != len(report["results"]):
        raise JobError("empty or duplicate native case IDs")
    return cases


def _checked_contract_samples(case: dict, native: dict) -> bool:
    """Admit completed contract samples, with the native validation provenance.

    This does not certify the external implementation or generate new samples.
    Loop/assertion sampling has separate obligation coverage and remains outside
    this adapter. Every accepted finite VC retains its contract-model scope.
    """
    strategy = native.get("execution_strategy")
    semantics = native.get("execution_semantics")
    if (
        strategy != "inline"
        or case.get("execution_strategy") != strategy
        or semantics != EXECUTION_SEMANTICS["inline"]
        or case.get("execution_semantics") != semantics
        or native.get("result_scope") != "contract-and-invariant-model"
        or case.get("result_scope") != "contract-and-invariant-model"
        or native.get("declaration_call_policy") != "contract-sample/v1"
        or case.get("declaration_call_policy") != "contract-sample/v1"
        or native.get("completed") is not True
        or native.get("scope") != "execution"
        or native.get("annotation_policy") != case.get("annotation_policy")
    ):
        return False
    try:
        if vc_label(*boundary_flags(native)[:2]) != case.get("mode"):
            return False
    except (KeyError, ValueError):
        return False
    samples = native.get("sampling_events")
    events = native.get("abstraction_events")
    if (
        not isinstance(samples, list) or not samples
        or samples != case.get("sampling_events")
        or not isinstance(events, list) or not events
        or events != case.get("abstraction_events")
    ):
        return False
    sampled_counts = Counter()
    for sample in samples:
        if (
            not isinstance(sample, dict)
            or not isinstance(sample.get("kind"), str)
            or sample["kind"] not in {"contract-prestate", "contract"}
            or sample.get("status") != "SAMPLED"
            or sample.get("policy") != "deterministic-bounds-v1"
            or type(sample.get("attempt")) is not int or sample["attempt"] <= 0
            or any(not isinstance(sample.get(key), str) or not sample[key].strip()
                   for key in ("constraint_state", "selected_state"))
        ):
            return False
        sampled_counts[sample["kind"]] += 1
    if sampled_counts["contract"] == 0:
        return False
    counts = Counter()
    calls = 0
    seen = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"kind", "function", "count"}:
            return False
        kind, function, count = event["kind"], event["function"], event["count"]
        if (
            not isinstance(kind, str) or not isinstance(function, str) or not function
            or type(count) is not int or count <= 0
            or (kind, function) in seen
        ):
            return False
        seen.add((kind, function))
        if kind == "contract-sample":
            calls += count
        elif kind == "contract_state_sampled" and function in {"contract-prestate", "contract"}:
            counts[function] += count
        elif kind == "infeasible-call-input":
            # Native emits this only when AssertionSatisfiability proves the
            # incoming state UNSAT, before applying the callee's contract.
            # This branch has no sampled successor and contributes no VC.
            continue
        else:
            return False
    return counts == sampled_counts and calls == sampled_counts["contract"]


def _checked_annotation(kind, fn, function, native, events):
    """Only the root and an actually inlined callee can contribute observations."""
    _, assertions, invariants = boundary_flags(native)
    if kind == "loop-invariant" and "invariant_vc" in native:
        if not invariants:
            return False
    elif not assertions or native.get("annotation_policy") != "check-preserve":
        return False
    return fn == function or (
        native.get("execution_strategy") == "inline" and any(
            isinstance(e, dict) and e.get("kind") == "inline-call" and e.get("function") == fn
            for e in events
        )
    )


def _checked_symbolic_boundaries(case: dict, native: dict, function: str) -> bool:
    """Validate symbolic boundary provenance for the execution verdict only."""
    strategy = native.get("execution_strategy")
    if not isinstance(strategy, str) or strategy not in EXECUTION_SEMANTICS:
        return False
    scope = ("inline-with-symbolic-contracts" if strategy == "inline"
             else "contract-and-invariant-symbolic")
    for key, value in (("execution_strategy", strategy),
                       ("execution_semantics", EXECUTION_SEMANTICS[strategy]),
                       ("result_scope", scope),
                       ("declaration_call_policy", "contract-symbolic/v1")):
        if native.get(key) != value or case.get(key) != value:
            return False
    if native.get("completed") is not True or native.get("scope") != "execution":
        return False
    if native.get("sampling_events") != [] or case.get("sampling_events") != []:
        return False
    if native.get("annotation_policy") != case.get("annotation_policy"):
        return False
    try:
        if vc_label(*boundary_flags(native)[:2]) != case.get("mode"):
            return False
    except (KeyError, ValueError):
        return False
    events = native.get("abstraction_events")
    if not isinstance(events, list) or events != case.get("abstraction_events"):
        return False
    calls, states = Counter(), 0
    inline_calls, inline_contracts = Counter(), Counter()
    seen = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"kind", "function", "count"}:
            return False
        kind, fn, count = event["kind"], event["function"], event["count"]
        if not isinstance(fn, str) or not fn or type(count) is not int or count <= 0:
            return False
        if (kind, fn) in seen:
            return False
        seen.add((kind, fn))
        if kind == "contract-use":
            calls[fn] += count
        elif kind == "contract_state_symbolic" and fn == "contract":
            states += count
        elif strategy == "inline" and "call_vc" in native and kind in {"inline-call", "contract-check"}:
            (inline_calls if kind == "inline-call" else inline_contracts)[fn] += count
        elif kind in {"annotation-check", "loop-invariant"}:
            if not _checked_annotation(kind, fn, function, native, events):
                return False
        elif kind == "modular-assertion" and fn == function:
            if strategy != "modular":
                return False
            # Historical entry-only runs transferred the assertion's symbolic
            # state, without evidence that they checked the boundary.
            if (case.get("mode") == "entry-exit" and case.get("annotation_policy") == "ignore"
                    and case.get("phases", {}).get("annotations") == "NOT_RUN"
                    and case.get("instance", {}).get("entry_confirmed") is True
                    and native.get("instance", {}).get("entry_only") is True):
                continue
            if not boundary_flags(native)[1] or case.get("annotation_policy") != "check-preserve":
                return False
        elif kind in {"modular-loop-invariant", "modular-loop-frontier"} and fn == function:
            if strategy != "modular":
                return False
            continue
        elif kind == "infeasible-call-input":
            continue
        else:
            return False
    if "resource_transfers" in native or "resource_transfers" in case:
        from .resource_relation import valid_transfers
        if ("resource_transfers" not in native or "resource_transfers" not in case
                or not valid_transfers(calls, states, native["resource_transfers"])
                or not valid_transfers(calls, states, case["resource_transfers"])
                or native["resource_transfers"] != case["resource_transfers"]):
            return False
    elif sum(calls.values()) != states:
        # Old reports can certify only a single successor per invocation.
        return False
    return ((inline_calls if boundary_flags(native)[0] else Counter()) == inline_contracts
            and (strategy != "inline" or bool(calls)))


def _checked_events(case: dict, native: dict, function: str) -> bool:
    """Admit concrete traces, validated samples or checked symbolic boundaries."""
    try:
        flags = boundary_flags(native)
        check_calls, check_assertions, _ = flags
        if ("invariant_vc" in native) != ("invariant_vc" in case):
            return False
        if ("invariant_vc" in native and native.get("execution_strategy") == "modular"
                and not all(flags)):
            return False
        if "call_vc" in native and (
            boundary_flags(case) != flags
            or case.get("mode") != vc_label(check_calls, check_assertions)
            or case.get("annotation_policy") != native.get("annotation_policy")
            or native.get("annotation_policy") != ("check-preserve" if check_assertions else "ignore")
        ):
            return False
    except (KeyError, ValueError):
        return False
    if (native.get("execution_semantics") == "modular-symbolic/v1"
            or native.get("result_scope") == "inline-with-symbolic-contracts"):
        return _checked_symbolic_boundaries(case, native, function)
    if (
        native.get("execution_strategy") == "modular"
        or native.get("sampling_events") or case.get("sampling_events")
        or native.get("result_scope") == "contract-and-invariant-model"
    ):
        return _checked_contract_samples(case, native)
    events = case.get("abstraction_events", [])
    modeled = native.get("result_scope") == "inline-with-concrete-models"
    effects = (case.get("instance") or {}).get("external_calls")
    if modeled and not (
        effects and (case["instance"].get("complete") is True
                     or case["instance"].get("pending_effect_vcs"))
        and native.get("instance", {}).get("external_calls") == effects
        and native.get("declaration_call_policy") == "checked-effects/v2"
    ):
        return False
    if not events:
        return not modeled and not native.get("abstraction_events")
    if (
        not isinstance(events, list)
        or native.get("abstraction_events") != events
        or native.get("completed") is not True
        or native.get("scope") != "execution"
        or native.get("execution_strategy") != "inline"
        or case.get("execution_strategy") != "inline"
        or native.get("execution_semantics") != EXECUTION_SEMANTICS["inline"]
        or case.get("execution_semantics") != EXECUTION_SEMANTICS["inline"]
        or native.get("result_scope") != case.get("result_scope")
        or (not modeled and native.get("result_scope") != "concrete-execution")
    ):
        return False
    models = Counter()
    calls = Counter()
    contracts = Counter()
    seen = set()
    for event in events:
        if not isinstance(event, dict) or set(event) != {"kind", "function", "count"}:
            return False
        kind, fn, count = event["kind"], event["function"], event["count"]
        if (
            kind not in {"annotation-check", "inline-call", "contract-check", "loop-invariant", "concrete-model"}
            or not isinstance(fn, str) or not fn
            or type(count) is not int or count <= 0
            or (kind, fn) in seen
        ):
            return False
        seen.add((kind, fn))
        if kind in {"annotation-check", "loop-invariant"} and (
            case.get("annotation_policy") != native.get("annotation_policy")
            or not _checked_annotation(kind, fn, function, native, events)
        ):
            return False
        if kind == "inline-call":
            calls[fn] += count
        elif kind == "contract-check":
            contracts[fn] += count
        elif kind == "concrete-model":
            models[fn] += count
    return (contracts == (calls if check_calls else Counter())
            and models == (Counter(e["function"] for e in effects) if modeled else Counter()))


def _obligation_artifacts(case: dict, executor: dict, *, allow_automatic=False) -> dict:
    """Bind group coverage to generated declarations, without proving Coq lemmas."""
    manifest = case.get("vc", {})
    statuses = {"residual", "auto_proved"} if allow_automatic else {"residual"}
    if (manifest.get("schema") != "qcp-spectest-vc-manifest/v1"
            or manifest.get("status") not in statuses or manifest.get("missing_files")
            or manifest.get("function") != executor.get("functionName")
            or not case.get("id") or manifest.get("case_id") != case.get("id")
            or executor.get("spec_test", {}).get("target_layout") != case.get("target_layout")
            or manifest.get("target_layout") != case.get("target_layout")
            or manifest.get("residual_goals") != case.get("residual_vcs")):
        raise ValueError("missing_or_mismatched_residual_manifest")
    source = case.get("generated_source")
    if (not source or manifest.get("source") != source or executor.get("fileName") != source
            or hashlib.sha256(Path(source).read_bytes()).hexdigest() != case.get("generated_source_sha256")):
        raise ValueError("generated_source_binding_mismatch")
    saved = json.loads(Path(manifest["manifest"]).read_text())
    for key in ("files", "immutable_sha256", "residual_goals", "function", "case_id", "source", "target_layout"):
        if saved.get(key) != manifest.get(key):
            raise ValueError("residual_manifest_changed:" + key)
    files, texts, hashes = manifest["files"], {}, {}
    for kind in ("goal", "proof_auto", "proof_manual", "goal_check"):
        data = Path(files[kind]).read_bytes()
        texts[kind] = data.decode("utf-8")
        hashes[kind] = hashlib.sha256(data).hexdigest()
        if kind != "proof_manual" and hashes[kind] != manifest["immutable_sha256"].get(kind):
            raise ValueError("original_coq_file_changed:" + kind)
    declarations = re.findall(r"^Definition\s+(\w+)\s*:=", texts["goal"], re.M)
    if len(set(declarations)) != len(declarations):
        raise ValueError("duplicate_goal_definition")
    def proofs(kind):
        found = re.findall(r"^(?:Lemma|Theorem)\s+(proof_of_\w+)\s*:\s*(\w+)\s*\.", texts[kind], re.M)
        names = [name for name, _ in found]
        if len(set(names)) != len(names):
            raise ValueError("duplicate_proof_declaration")
        if any(name != "proof_of_" + target or target not in declarations for name, target in found):
            raise ValueError("proof_target_definition_mismatch")
        return set(names)
    manual, automatic = proofs("proof_manual"), proofs("proof_auto")
    if (len(manual) != len(case["residual_vcs"])
            or manual != set(case["residual_vcs"]) or manual & automatic):
        raise ValueError("manual_residual_inventory_mismatch")
    interfaces = re.findall(r"^Axiom\s+(proof_of_\w+)\s*:\s*(\w+)\s*\.", texts["goal"], re.M)
    interface_names = [name for name, _ in interfaces]
    if len(set(interface_names)) != len(interface_names):
        raise ValueError("duplicate_interface_root")
    if any(name != "proof_of_" + target or target not in declarations for name, target in interfaces):
        raise ValueError("interface_target_mismatch")
    roots = {name for name in manual if "_split_goal_" not in name}
    if not roots <= set(interface_names) or set(interface_names) - automatic != roots:
        raise ValueError("uncovered_interface_root")
    goal_module = Path(files["goal"]).stem
    auto_module, manual_module = Path(files["proof_auto"]).stem, Path(files["proof_manual"]).stem
    expected = (f"Require Import {goal_module} {auto_module} {manual_module}. "
                f"Module VC_Correctness : VC_Correct. Include {auto_module}. "
                f"Include {manual_module}. End VC_Correctness.")
    if " ".join(texts["goal_check"].split()) != expected:
        raise ValueError("unsupported_goal_check_interface")
    return {"scope": "original-obligation-group/v1", "files": files,
            "sha256": hashes, "interface_roots": sorted(roots),
            "all_interface_roots": sorted(interface_names),
            "auxiliary_split_lemmas_individually_proved": False,
            "certificate": "NOT_CHECKED"}
