"""Recover the lexical With environment of a separately specified body.

The refinement edge selects an independent entry query. It does not authorize
an entailment. Both entries must hold at the same fixed invocation. Only
closed values cross the edge, never facts, ownership or a postcondition.
"""

import re
import subprocess
import time
from dataclasses import replace
from pathlib import Path

from . import core
from .auto_bound_entry import (
    _check,
    _finite_data,
    _validate_dependencies,
    _validate_run,
)
from .auto_decide import record_inconclusive
from .auto_definitions import require


def _closed(value):
    # The body query elaborates each Rocq term out of binder scope.
    return _finite_data(value) or isinstance(value, dict) and set(value) == {"type", "rocq"}


def _scope(source, function, case, signatures):
    target = core._find_function_spec(source, function, case.spec)
    if not target.derived_by or case.types or target.name == target.derived_by:
        return
    body = core._find_function_spec(source, function, target.derived_by)
    definition = next(core._function_definitions(source, function), None)
    if not definition or not definition.end("head") <= body.start < definition.start("body"):
        return
    require(core._c_parameters(target) == core._c_parameters(body), "different_body_parameters")
    outer = core._with_analysis(target.body, signatures)
    inner = core._with_analysis(body.body, signatures)
    if outer.types or inner.types or not inner.values.keys() - outer.values.keys():
        return
    common = inner.values.keys() & outer.values.keys()
    require(outer.values.keys() == case.values.keys() and all(map(_closed, case.values.values())),
            "open_selected_value")
    require(all(inner.values[k] == outer.values[k] and k in case.values for k in common),
            "incompatible_body_parameters")
    hidden = {k: ty for k, ty in inner.values.items() if k not in common}
    require(not set(hidden).intersection(re.findall(r"\b\w+\b", target.body))
            and not set(hidden).intersection(case.arguments), "body_name_capture")
    proposal = replace(case, spec=body.name, values={k: case.values[k] for k in sorted(common)})
    return proposal, hidden


def extend(source, function, entry, witness, signature_source):
    """Constrain only the fresh execution contract. Keep the lexical body intact."""
    types, values = witness
    source, normalized = core._logic_inputs(source, values, signature_source + "\n" + source)
    target = core._find_function_spec(source, function, entry)
    require(not set(values).intersection(re.findall(r"\b\w+\b", target.body)), "body_name_capture")
    start = re.search(r"\bRequire\b", target.body).start()
    prefix = target.body[:start]
    if not re.search(r"\bWith\b", prefix):
        prefix += " With "
    declarations = " ".join(f"({name} : {ty})" if ty else name for name, ty in types.items())
    text = prefix + " " + declarations + " " + target.body[start:]
    unit = source[:target.start] + "/*@" + text + "*/" + source[target.end:]
    return core.specialize_source(unit, function, normalized, entry, signature_source=signature_source)


def replay(original, execute, folder, unit, function, signatures, candidate, timeout, **options):
    case, _, memory = candidate
    record = {"status": "UNKNOWN"}
    try:
        scope = _scope(unit, function, case, signatures)
        if not scope:
            return original
        proposal, types = scope
        record.update(spec=proposal.spec, selected_source=original["generated_source"],
                      selected_source_sha256=original["generated_source_sha256"],
                      selected_manifest=original["vc"]["manifest"])
        require(memory.matches(original["instance"]["initial_memory"]), "partial_body_memory")
        query = execute(proposal, folder / "body-entry", probe=True)
        require(query.get("status") != "ERROR" and query.get("preconditions")
                and len(query["preconditions"]) == 1
                and query["preconditions"][0]["status"] in {"SAT", "UNKNOWN"},
                query.get("error") or query["reason"])
        require(query["arguments"] == case.arguments and query["spec"] == proposal.spec
                and query["target_layout"] == original["target_layout"]
                and not query["type_bindings"] and query.get("externals") == original.get("externals")
                and set(query["bindings"]) == proposal.values.keys() | types.keys()
                and all(query["bindings"][k] == v for k, v in proposal.values.items()),
                "changed_body_context")
        hidden = {k: query["bindings"][k] for k in types}
        require(all(map(_closed, hidden.values())), "open_body_value")
        _validate_dependencies(original, query, check_imports=True)
        require(core._sha256(Path(query["generated_source"])) == query["generated_source_sha256"],
                "changed_body_entry_source")
        record.update(_check(query, memory, time.monotonic() + timeout))
        record["bindings"] = hidden
        # An inferred type may still contain parameters of a polymorphic
        # predicate. The closed image already carries its instantiated type.
        types = {k: v["type"] if isinstance(v, dict) and "rocq" in v else types[k]
                 for k, v in hidden.items()}
        result = execute(case, folder / "instantiated", candidate=candidate,
                         witness=(types, hidden), **options)
        _validate_run(original, result, memory, check_imports=True)
        record["status"] = "MATCHED"
        return dict(result, body_entry=record)
    except (core.JobError, ValueError, OSError, KeyError, TypeError, RecursionError,
            subprocess.SubprocessError) as error:
        record_inconclusive(record, error)
        return dict(original, body_entry=record)
