"""Audit the directly decidable fragment on generated, fixed-input VC batches.

This classifies formulas before inspecting any decision. It never promotes a
diagnostic model to a failure or changes the denominator of a regression.
"""

import json
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

import z3

from spectest.auto_definitions import frozen_bytes
from spectest.auto_finite_roots import finite_roots
from spectest.auto_vc import path_record
from spectest.certificates import goal_interface, strip_comments
from spectest.coq_objects import entry_dependency_cache
from spectest.core import JobError
from spectest.heap_encoding import Unsupported, encode
from spectest.itp_schedule import bind_proof_roots
from spectest.paired_entry import Unquotable
from spectest.native_obligations import _obligation_artifacts
from spectest.qcp_import import import_record


def check_linear(query):
    """Only inspect the DAG produced by heap_encoding, after witness elimination."""
    seen = set()
    todo = [query]
    while todo:
        term = todo.pop()
        if term.get_id() in seen:
            continue
        seen.add(term.get_id())
        if z3.is_quantifier(term):
            raise Unsupported("residual_quantifier")
        op = term.decl().kind()
        args = term.children()
        if (
            op == z3.Z3_OP_MUL
            and sum(not z3.is_int_value(z3.simplify(x)) for x in args) > 1
        ):
            raise Unsupported("nonlinear_product")
        if op in (z3.Z3_OP_IDIV, z3.Z3_OP_MOD, z3.Z3_OP_REM):
            divisor = z3.simplify(args[1])
            if not z3.is_int_value(divisor) or divisor.as_long() <= 0:
                raise Unsupported("symbolic_divisor")
        todo.extend(args)


def map_obligations(case, source):
    """Partition the exact interface into entry, path and native spatial goals.

    A spatial goal with no diagnostic owns its own query. For a wrapper
    P -> A the interface also requires P. Thus P and A can be checked
    separately, but a proof of P alone can never stand in for A.
    """
    manifest = case["vc"]
    function = manifest["function"]
    roots = goal_interface(source)
    interface = dict(roots)
    if len(roots) != len(interface) or any(
        k != "proof_of_" + v for k, v in interface.items()
    ):
        raise ValueError("invalid_interface")
    records = case["vc_results"]
    owners = bind_proof_roots(
        function,
        records,
        {
            "all_interface_roots": interface,
            "interface_roots": interface,
        },
    )
    entry = ["proof_of_" + p["goal"] for p in case["preconditions"]]
    if (
        len(set(entry)) != len(entry)
        or not set(entry) <= interface.keys() - owners.keys()
    ):
        raise ValueError("invalid_entry_roots")
    missing = interface.keys() - owners.keys() - set(entry)
    spatial = []
    if missing:
        # Recheck automatic vs manual declarations, generated source, and
        # immutable hashes. A name suffix alone does not establish origin.
        binding = _obligation_artifacts(
            case, json.loads(Path(case["stdout"]).read_bytes()), allow_automatic=True
        )
        if set(binding["all_interface_roots"]) != interface.keys():
            raise ValueError("interface_changed")
        defs = dict(
            re.findall(r"(?ms)^Definition\s+(\w+)\s*:=\s*(.*?)\.(?=\s|$)", source)
        )
        for key in sorted(missing):
            name = interface[key]
            if key in binding["interface_roots"] or not re.fullmatch(
                re.escape(function) + r"_partial_solve_wit_[1-9]\d*(?:_\w+)?", name
            ):
                raise ValueError("unowned_root:" + key)
            pure, aux = name + "_pure", name + "_aux"
            item = {"root": name, "target": name}
            body = defs[name]
            if pure in defs or aux in defs:
                proof = "proof_of_" + pure
                if (
                    proof not in owners
                    or aux not in defs
                    or records[owners[proof]]["kind"] != "partial_solve"
                    or body.split() != [pure, "->", aux]
                ):
                    raise ValueError("invalid_spatial_wrapper:" + name)
                item.update(target=aux, pure=pure, pure_vc=owners[proof])
            if "|--" not in defs[item["target"]]:
                raise ValueError("missing_spatial_entailment:" + name)
            spatial.append(item)
    return {
        "entry": entry,
        "paths": owners,
        "spatial": spatial,
        "interface_count": len(interface),
    }


def _eligibility(case):
    instance = case.get("instance") or {}
    if case.get("precondition_result") != "SAT" or not (
        instance.get("complete") or instance.get("entry_confirmed")
    ):
        return "entry_or_trace"
    if not case.get("execution_completed"):
        return "incomplete_execution"
    if case.get("sampling_events"):
        return "sampled_execution"
    if any(
        e["kind"].endswith("missing-invariant")
        for e in case.get("abstraction_events", [])
    ):
        return "missing_invariant"
    if not case.get("vc") or not case.get("vc_results"):
        return "missing_obligations"
    return None


def _projection_error(exc, names):
    def decode(value):
        return (
            value.decode(errors="replace") if isinstance(value, bytes) else value or ""
        )

    marks = re.findall(r"(?m)^ROOT_(\d+)$", decode(exc.stdout))
    root = names[int(marks[-1])] if marks and int(marks[-1]) < len(names) else None
    if isinstance(exc, subprocess.TimeoutExpired):
        return "RESOURCE_LIMIT", "projection_timeout", root, ""
    message = decode(exc.stderr)
    detail = " ".join(message.rsplit("Error:", 1)[-1].split())[-300:]
    if root:
        reason = "unsupported_rocq_term"
        if "unsupported scalar" in detail:
            reason = "unsupported_scalar"
        elif "unsupported proposition" in detail:
            reason = "unsupported_proposition"
        elif "unsupported spatial" in detail:
            reason = "unsupported_spatial_predicate"
        elif "Unable to unify" in detail:
            reason = "unsupported_binder_type"
        return "UNSUPPORTED", reason, root, detail
    return "INCOMPLETE", "original_goal_not_loadable", None, detail


def _prepare(case, info, seconds):
    from .auto_route import scoped_prelude

    def reject(status, reason, detail="", root=None):
        info.update(status=status, reason=reason)
        if detail:
            info["detail"] = detail
        if root:
            info["root"] = root
        return []

    reason = _eligibility(case)
    if reason:
        return reject("INCOMPLETE", reason, case.get("reason", ""))
    manifest = case["vc"]
    vcs = case["vc_results"]
    if case.get("auto_route", {}).get("error"):
        return reject(
            "INCOMPLETE", "native_evidence_rejected", case["auto_route"]["error"]
        )
    info["stage"] = "mapping"
    source = strip_comments(
        frozen_bytes(
            manifest["files"]["goal"], manifest["immutable_sha256"]["goal"]
        ).decode()
    )
    try:
        mapping = map_obligations(case, source)
    except (JobError, ValueError, KeyError) as exc:
        return reject("INCOMPLETE", "unmapped_interface", str(exc))
    info["mapping"] = mapping
    for i, vc in enumerate(vcs):
        if not vc.get("proof_roots"):
            info["vc_index"] = i
            return reject("INCOMPLETE", "unmapped_parent", vc["kind"])
    groups = [v["proof_roots"] for v in vcs]
    spatial = [[item["target"]] for item in mapping["spatial"]]
    queries = []
    info["stage"] = "path"
    with scoped_prelude(case, set(), vcs):
        reason = _direct(case, source, queries)
    if reason != "finite_linear":
        info["direct_reason"] = reason
        queries.clear()
        if manifest.get("opaque_imports"):
            return reject(
                "UNSUPPORTED",
                "opaque_import",
                ", ".join(sorted(manifest["opaque_imports"])),
            )
        if not manifest.get("manifest"):
            return reject("INCOMPLETE", "missing_manifest", reason)
        spatial = groups + spatial
    if spatial:
        info["stage"] = "projection"
        names = [n for group in spatial for n in group]
        try:
            with entry_dependency_cache():
                compiler = {}
                terms = finite_roots(case, seconds, groups=spatial, evidence=compiler)
                if "paired_projection" in compiler:
                    info["paired_projection"] = compiler["paired_projection"]
        except Unquotable as exc:
            (refusal,) = exc.args
            reason = ("unsupported_binder_type" if "Unable to unify" in refusal.detail
                      else "unsupported_rocq_term")
            return reject("UNSUPPORTED", reason, refusal.detail, names[refusal.index])
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            status, reason, root, detail = _projection_error(exc, names)
            return reject(status, reason, detail, root)
        for group, term in zip(spatial, terms, strict=True):
            info["root"] = group[0]
            check_linear(term)
            queries.append(term)
        info.pop("root", None)
    if len(queries) != len(groups) + len(mapping["spatial"]):
        raise ValueError("incomplete_query_batch")
    info.update(
        status="SUPPORTED",
        reason="finite_linear",
        stage="solver",
        fragment="finite_linear",
        path_queries=len(groups),
        spatial_queries=len(mapping["spatial"]),
    )
    return queries


def _direct(case, source, queries):
    manifest = case["vc"]
    vcs = case["vc_results"]
    if any(
        manifest.get(key)
        for key in (
            "coq_dependencies",
            "generated_coq_dependencies",
            "runtime_dependencies",
            "opaque_imports",
        )
    ):
        return "imported_theory"
    if r"\/" in source:
        return "disjunctive_parent"
    # Multiple occurrences can share one native safety record. Only merge
    # them when each corresponding parent has the universal conclusion TT.
    trivial = {
        name
        for name, body in re.findall(
            r"(?ms)^Definition\s+(\w+)\s*:=\s*(.*?)\.(?=\s|$)", source
        )
        if body.count("|--") == 1 and body.split("|--")[1].strip() == "TT"
    }
    for vc in vcs:
        if (
            vc["kind"] == "safety"
            and set(vc["proof_roots"]) <= trivial
            and "".join(vc["goal"].split()) == "PROP[]LOCAL[]SEP[]"
        ):
            # For every heap P, the negation of P |-- TT is false.
            # No address expansion is needed even for a large footprint.
            queries.append(z3.BoolVal(False))
            continue
        if len(vc["proof_roots"]) > 1:
            return "unmapped_parent"
        try:
            record = path_record(case["target_layout"], vc)
            ir = import_record(
                record,
                check_mode=record.get("check_mode"),
                local_semantics=record.get("local_semantics"),
            )
            query = encode(ir).query
            check_linear(query)
            queries.append(query)
        except Unsupported as exc:
            return str(exc).split(":", 1)[0]
    return "finite_linear"


def assess(case, timeout_ms=2000, projection_seconds=12):
    """Classify the full batch before solving. Never promote a replay to a verdict."""
    start = time.monotonic()
    info = {
        "schema": "qcp-auto-support/v1",
        "stage": "execution",
        "replay": {},
        "fragment": None,
        "smt_timeout_ms": timeout_ms,
        "projection_seconds": projection_seconds,
    }
    try:
        queries = _prepare(case, info, projection_seconds)
        counts = Counter()
        decisions = []
        for i, query in enumerate(queries):
            solver = z3.Solver()
            solver.set(timeout=timeout_ms)
            solver.add(z3.simplify(query))
            result = str(solver.check())
            counts[result] += 1
            decisions.append(result)
            if result == "unknown":
                info.setdefault("unresolved", []).append(
                    {"query": i, "reason": solver.reason_unknown()}
                )
        info["replay"] = dict(counts)
        if queries:
            info["decisions"] = decisions
        if counts["unknown"]:
            info.update(
                status="RESOURCE_LIMIT"
                if all("timeout" in d["reason"] for d in info["unresolved"])
                else "INCOMPLETE",
                reason="solver_unknown",
            )
        elif queries:
            info["stage"] = "complete"
    except Unsupported as exc:
        reason, _, detail = str(exc).partition(":")
        limit = reason.endswith(("_budget", "_timeout", "_depth"))
        info.update(
            status="RESOURCE_LIMIT" if limit else "UNSUPPORTED",
            reason=reason,
            detail=detail,
        )
    except RecursionError:
        info.update(status="RESOURCE_LIMIT", reason="reduction_depth")
    except (
        OSError,
        JobError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        z3.Z3Exception,
        subprocess.SubprocessError,
    ) as exc:
        info.update(
            status="INCOMPLETE",
            reason="invalid_or_missing_evidence",
            detail=str(exc)[:260],
        )
    info["wall_seconds"] = round(time.monotonic() - start, 6)
    return info
