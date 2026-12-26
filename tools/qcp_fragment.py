"""Audit the directly decidable fragment on generated, fixed-input VC batches.

This classifies formulas before inspecting any decision. It never promotes a
diagnostic model to a failure or changes the denominator of a regression.
"""

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import z3

from spectest.auto_definitions import frozen_bytes
from spectest.auto_finite_roots import finite_roots
from spectest.auto_route import scoped_prelude
from spectest.auto_vc import path_record
from spectest.certificates import goal_interface, strip_comments
from spectest.coq_objects import entry_dependency_cache
from spectest.core import JobError
from spectest.heap_encoding import Unsupported, encode
from spectest.itp_schedule import bind_proof_roots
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


def _collect(case, queries):
    """The first unsupported feature, or 'finite_linear' for the entire batch."""
    instance = case.get("instance") or {}
    if case.get("precondition_result") != "SAT" or not (
        instance.get("complete") or instance.get("entry_confirmed")
    ):
        return "entry_or_trace"
    if not case.get("execution_completed") or case.get("sampling_events"):
        return "incomplete_or_sampled"
    if any(
        e["kind"].endswith("missing-invariant")
        for e in case.get("abstraction_events", [])
    ):
        return "missing_invariant"
    manifest = case.get("vc") or {}
    vcs = case.get("vc_results", [])
    if not vcs or not manifest:
        return "missing_obligations"
    source = strip_comments(
        frozen_bytes(
            manifest["files"]["goal"], manifest["immutable_sha256"]["goal"]
        ).decode()
    )
    try:
        interface = dict(goal_interface(source))
        owners = bind_proof_roots(
            manifest["function"],
            vcs,
            {"all_interface_roots": interface, "interface_roots": interface},
        )
    except (JobError, ValueError):
        return "unmapped_interface"
    required = {"proof_of_" + item["goal"] for item in case["preconditions"]}
    if interface.keys() != required | owners.keys() or any(
        key != "proof_of_" + value for key, value in interface.items()
    ):
        return "unmapped_interface"
    if not all(vc.get("proof_roots") for vc in vcs):
        return "unmapped_parent"

    with scoped_prelude(case, set(), vcs):
        reason = _direct(case, source, queries)
    if reason == "finite_linear":
        return reason
    queries.clear()
    # Fall back to complete typed parent terms only. In particular no
    # diagnostic witness proposals or selected disjuncts enter this audit.
    if not manifest.get("manifest") or manifest.get("opaque_imports"):
        return reason
    try:
        with entry_dependency_cache():
            terms = finite_roots(case)
        for query in terms:
            check_linear(query)
    except (Unsupported, OSError, JobError, subprocess.SubprocessError, RecursionError):
        return reason
    queries.extend(terms)
    return "finite_linear"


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


def audit(case, timeout_ms=2000):
    """Freeze membership first, then independently replay every admitted VC."""
    queries = []
    fragment = _collect(case, queries)
    replay = Counter()
    if fragment == "finite_linear":
        for query in queries:
            solver = z3.Solver()
            solver.set(timeout=timeout_ms)
            solver.add(z3.simplify(query))
            replay[str(solver.check())] += 1
    return fragment, replay


if __name__ == "__main__":
    # Accept report paths, including single-worker reruns selected by the caller.
    for filename in sys.argv[1:]:
        for item in json.loads(Path(filename).read_bytes())["results"]:
            group, counts = audit(item)
            print(json.dumps({"report": filename, "fragment": group, "replay": counts}))
