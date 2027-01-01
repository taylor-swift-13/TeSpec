"""Search C inputs against the unchanged contract, isolating physical probes."""

import hashlib
import json
import re
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from . import core
from .concrete_memory import Memory
from .instance import NoInstance, check_observation, propose


def _trial(source, name, config, function, folder, deadline, *, layout=False):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "input.c"
    path.write_text(source, encoding="utf-8")
    cmd = core._qcp_command(config, path, function, name, folder / "vc")
    cmd.append("--concrete-instance")
    if layout:
        cmd.append("--spec-test-preflight")
    if time.monotonic() >= deadline:
        return {}
    try:
        out = subprocess.run(
            cmd,
            cwd=config.binary.parent.parent,
            capture_output=True,
            check=False,
            timeout=max(0.01, deadline - time.monotonic()),
        )
        if out.returncode not in (0, 1, 2, 3):
            return {}
        if layout:
            data = json.loads(out.stdout)
            if (
                out.returncode == 0
                and data.get("schema") == "sac-spec-test-preflight/v1"
                and data.get("status") == "PARSED"
                and data.get("execution") == "NOT_RUN"
                and data.get("precondition") == "NOT_CHECKED"
            ):
                return data["target_layout"]
            return {}
        (folder / "executor.json").write_bytes(out.stdout)
        text = out.stdout.decode()
        # Only recognized trace fields are used for choosing candidates. A
        # selected candidate is executed afresh by the ordinary checked driver.
        observed = json.loads(text)
        native = observed["spec_test"]
        if observed.get("functionName") != function or observed.get("fileName") != str(
            path
        ):
            return {}
        # Trials never approve VCs. Use the same trace decoder as the real
        # run, even when the provisional goal files have not been staged.
        verdict = core._executor_result(
            text,
            out.returncode,
            {"status": "trial", "residual_goals": []},
            expected_strategy="inline",
        )
        check_observation(verdict, text, True)
        record = verdict["instance"]
        return {
            "trace": record,
            "complete": record["complete"],
            "reason": native.get("limit_reason") or verdict["reason"],
            "fault": verdict["status"] in ("FAIL", "CRASH"),
            "stdout": str(folder / "executor.json"),
            "command": cmd,
            "sha256": hashlib.sha256(out.stdout).hexdigest(),
            "source_sha256": core._sha256(path),
        }
    except (
        subprocess.TimeoutExpired,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        core.JobError,
    ):
        return {}


def _c_body(source, fn):
    """Neutralize proof comments in one body for C-only diagnostics.

    Function specifications, nested-call contracts, strings and C tokens
    remain intact. Use the masked scanner's braces, not braces in comments.
    """
    definition = next(core._function_definitions(source, fn), None)
    if definition is None:
        return source
    start = definition.start("body")
    _, end = core._consume_balanced(definition.string, start, "{", "}")
    for comment in reversed(
        list(core.qcp_annotations(source[start:end], include_line=True))
    ):
        tag = start + comment.start() + 2
        source = source[:tag] + " " + source[tag + 1 :]
    return source


def project_entry(
    source,
    spec,
    fn,
    bound,
    signature_source,
    mem,
    unresolved,
    *,
    entry="__tespec_physical",
    replay_layout=None,
):
    """Specialize typed cells. Only diagnostic probes may omit logical inputs."""
    if not list(core._function_definitions(source, fn)):
        raise NoInstance("no executable body")
    # Replacing Require with cells erases information used to infer the
    # element type of With variables, especially for an empty list.
    original = core._instantiate_spec_type_variables(
        spec.body, core._with_analysis(spec.body).types, bound.types
    )
    types = core._with_analysis(
        original, core._extern_logic_signatures(signature_source)
    ).values
    if unresolved:
        # The program may need no model of a higher-order logical parameter.
        # This mode observes only C and never uses the diagnostic postcondition.
        names = " ".join(
            f"({name} : {types[name]})" if types[name] else name
            for name in bound.values
        )
        prefix = spec.body[: re.search(r"\b(With|Require)\b", spec.body).start()]
        body = (
            prefix
            + (" With " + names if names else "")
            + " Require "
            + mem.assertion()
            + " Ensure emp "
        )
    else:
        # Restore only omitted list types lost in projection. Other inferred
        # types may mention uninstantiated parameters of polymorphic predicates.
        a, b = core._require_span(original)
        prefix = original[:a]
        # Only touch top-level bare With declarations. A grouped typed
        # declaration may contain the same name as a type argument.
        keyword = re.search(r"\bWith\b", prefix)
        pos = keyword.end() if keyword else len(prefix)
        while pos < len(prefix):
            if prefix[pos] == "(":
                _, pos = core._consume_balanced(prefix, pos, "(", ")")
                continue
            token = re.match(r"[A-Za-z_]\w*", prefix[pos:])
            if not token:
                pos += 1
                continue
            name = token[0]
            if isinstance(bound.values.get(name), list) and types.get(name):
                typed = f"({name} : {types[name]})"
                prefix = prefix[:pos] + typed + prefix[pos + len(name) :]
                pos += len(typed)
            else:
                pos += len(name)
        paths = (
            mem.field_addresses(replay_layout, core._c_parameters(spec), bound.arguments)
            if replay_layout is not None
            else {}
        )
        body = prefix + " " + mem.assertion(paths) + " " + original[b:]
    replacement = source[: spec.start] + "/*@" + body + "*/" + source[spec.end :]
    replacement, values = core._logic_inputs(
        replacement, bound.values, signature_source
    )
    specialized = core.specialize_source(
        replacement,
        fn,
        values,
        bound.spec,
        type_bindings={},
        signature_source=signature_source,
        argument_bindings=bound.arguments,
    )
    model = core._find_function_spec(specialized, fn, bound.spec)
    while entry in source:
        entry += "_"
    start = re.search(r"\b(?:With|Require)\b", model.body).start()
    extra = "\n/*@ " + entry + " " + model.body[start:] + "*/\n"
    definition = next(core._function_definitions(source, fn))
    pos = (
        spec.start
        if definition.end("head") <= spec.start < definition.start("body")
        else spec.end
    )
    result, _ = core._logic_inputs(
        source[:pos] + extra + source[pos:], bound.values, signature_source
    )
    return result, entry


def _fixed_alternatives(bound, generated, memory, require):
    """Vary only inferred logical values. Never resample the recorded call."""
    if not memory or not memory.fixed:
        return
    eligible = (
        set(generated) & bound.values.keys() & set(re.findall(r"\b\w+\b", require))
    ) - bound.arguments.keys() - bound.types.keys()
    for values, sources in memory.alternate_views:
        if not values.keys() <= eligible:
            continue
        updated = replace(bound, values={**bound.values, **values})
        if updated != bound:
            view = replace(memory, bindings={**memory.bindings, **values},
                           sources={**memory.sources, **sources}, alternate_views=[])
            yield updated, generated, view
    # A single scalar that no typed read determines may denote a cell
    # value hidden behind a predicate. Try a small observed domain only.
    missing = [k for k in eligible - memory.bindings.keys() if type(bound.values[k]) is int]
    if len(missing) != 1:
        return
    name, = missing
    domain = {v for _, v in memory.cells.values() if type(v) is int}
    if len(domain) <= 4:
        for value in sorted(domain - {bound.values[name]}):
            yield replace(bound, values={**bound.values, name: value}), generated, memory


def _image_candidate(source, signature_source, path, function, config, scratch,
                     initial, bound, memory, missing):
    """Use QCP's typed binders, including its inferred postcondition type."""
    from .contract_query import _export
    from .contract_relational_entry import exact_inputs
    from .contract_terms import Terms

    annotations = [t[0] for t in core.qcp_annotations(signature_source, include_line=True)]
    for token in annotations:
        directive = " ".join(token[3:].removesuffix("*/").split())
        if ("Printing Coq" in directive
                and directive != "Printing Coq Name program := StateRelMonad.M"):
            raise ValueError("unverified Coq name mapping")
    snapshot = scratch / "image.c"
    snapshot.write_text(source, encoding="utf-8")
    data = _export(config, snapshot, function, bound.spec)
    imports = core._source_coq_imports("\n".join(annotations))
    rules = Terms(data["target_layout"], imports, path, config, {})
    added, types = exact_inputs(
        data["contract"], rules, initial, bound, missing, memory.bindings
    )
    return replace(bound, types=types, values=bound.values | added)


def needs_values(spec, signatures, case):
    """Delay proposing implicit values until the target layout is available."""
    return any(
        name not in case.values or core._is_symbolic_binding(case.values[name])
        for name in core._with_analysis(spec.body, signatures).values
    )


def search(
    source,
    signature_source,
    signatures,
    path,
    function,
    initial,
    config,
    folder,
    info,
    *,
    alternatives=None,
):
    # Use exactly the same proposal and probe strategy for both drivers.
    # Only the final execution is authoritative for the chosen strategy.
    config = replace(config, execution_strategy="inline", call_vc=False, assertion_vc=False,
                     invariant_vc=False)
    spec = core._find_function_spec(source, function, initial.spec)

    def relocate(s):
        return core._relocate_strategy_includes(s, path)

    deadline = time.monotonic() + min(config.timeout_seconds, 4)
    params = core._c_parameters(spec)
    layout = None
    original = admitted = None
    failure = None
    tried = set()
    projected = []
    attempts = info["candidates"] = []
    with TemporaryDirectory(prefix="tespec-memory-") as tmp:
        scratch = Path(tmp)
        if any("struct " in p.declaration for p in params) and (
            initial.memory is None or needs_values(spec, signatures, initial)
        ):
            layout = _trial(
                relocate(source),
                spec.name,
                config,
                function,
                scratch / "layout",
                deadline,
                layout=True,
            )
            if not layout:
                # Some implementations carry annotations scoped to a different
                # contract. Only C offsets are consumed from this second parse.
                layout = _trial(
                    relocate(_c_body(source, function)),
                    spec.name,
                    config,
                    function,
                    scratch / "c-layout",
                    deadline,
                    layout=True,
                )
        for index, sample in enumerate((None, 0, 1, 2, -1)):
            if index and time.monotonic() >= deadline:
                break
            trace = {}
            try:
                bound, generated = propose(
                    source,
                    signatures,
                    function,
                    initial,
                    config.architecture_bits,
                    layout=layout,
                    trace=trace,
                    sample=sample,
                    partial=True,
                    logic_context=(signature_source, path, config),
                )
            except NoInstance as exc:
                failure = exc
                break
            mem = trace.get("memory")
            if initial.memory is not None:
                # Each logical candidate keeps the same concrete input. Only
                # a proved Require can authorize the corresponding execution.
                if missing := trace.get("unresolved"):
                    reason = "unresolved logical inputs: " + ", ".join(missing)
                    if not mem or not re.search(r"\bsafeExec\s*\(", spec.body):
                        raise NoInstance(reason)
                    try:
                        bound = _image_candidate(
                            relocate(source), signature_source, path, function, config,
                            scratch, initial, bound, mem, missing,
                        )
                    except (ValueError, KeyError, TypeError, OSError, RecursionError,
                            IndexError, AttributeError, core.JobError) as error:
                        raise NoInstance(reason) from error
                    # An alternate heap interpretation would need a fresh image.
                    # Replay the complete Require with this binding only.
                    alternatives = None
                info["plan"] = mem.receipt()
                if alternatives is not None:
                    start, end = core._require_span(spec.body)
                    base = bound
                    if "fallback" in trace:
                        base = replace(bound, values=trace["fallback"])
                        alternatives.append((base, generated, mem))
                    alternatives.extend(
                        other
                        for other in _fixed_alternatives(base, generated, mem, spec.body[start:end])
                        if other[0] != bound
                    )
                return bound, generated, mem
            key = json.dumps(
                [
                    bound.arguments,
                    bound.values,
                    bound.types,
                    mem.snapshot() if mem else None,
                ],
                sort_keys=True,
            )
            if key in tried:
                continue
            tried.add(key)
            unresolved = trace.get("unresolved", [])
            if (
                mem is not None
                and not mem.skipped
                and (
                    mem.cells
                    or not any(
                        p.pointer_like and bound.arguments[p.name] for p in params
                    )
                )
            ):
                projected.append((bound, mem, unresolved))
            if unresolved:
                failure = NoInstance(
                    "unresolved logical inputs: " + ", ".join(unresolved)
                )
                continue
            if original is None:
                original = bound, generated, mem
            elif alternatives is not None and mem is not None and not mem.skipped:
                alternatives.append((bound, generated, mem))
            if not generated and (params or bound.values):
                break
            if not generated and mem is None and not params and not bound.values:
                projected.append((bound, Memory(config.architecture_bits), []))
            if time.monotonic() >= deadline:
                break
            specialized, name = core.specialize_entry_source(
                source,
                function,
                bound.values,
                bound.spec,
                type_bindings=bound.types,
                signature_source=signature_source,
                argument_bindings=bound.arguments,
            )
            result = _trial(
                relocate(specialized),
                name,
                config,
                function,
                scratch / str(index),
                deadline,
            )
            attempts.append(
                {"sample": index, "reason": result.get("reason", "unavailable")}
            )
            if result and result["trace"]["entry_branch"] and admitted is None:
                admitted = bound, generated, mem
            if result and (result["complete"] or result["fault"]):
                original = bound, generated, mem
                break
        else:
            original = admitted or original
            for index, (bound, mem, unresolved) in enumerate(projected):
                if time.monotonic() >= deadline:
                    break
                try:
                    probe, name = project_entry(
                        source, spec, function, bound, signature_source, mem, unresolved
                    )
                    path_out = folder / "physical" / str(index)
                    result = _trial(
                        relocate(probe), name, config, function, path_out, deadline
                    )
                    c_only = False
                    if not result.get("complete") and not result.get("fault"):
                        plain = _c_body(probe, function)
                        if plain != probe:
                            c_only = True
                            result = _trial(
                                relocate(plain),
                                name,
                                config,
                                function,
                                path_out / "c-only",
                                deadline,
                            )
                    if not result.get("complete"):
                        continue
                    trace = result.pop("trace")
                    if not mem.matches(trace["initial_memory"]):
                        continue
                    info["physical_replay"] = {
                        **result,
                        "instance": trace,
                        "arguments": bound.arguments,
                        "bindings": bound.values,
                        "memory": mem.receipt(),
                        "unresolved": unresolved,
                        "original_require": "NOT_ESTABLISHED",
                        "body_annotations": "OMITTED" if c_only else "PRESERVED",
                        "ensure": "NOT_CHECKED" if unresolved else "ORIGINAL_SUBMITTED",
                        "scope": "diagnostic-c-execution",
                    }
                    break
                except (core.JobError, NoInstance, KeyError, ValueError, TypeError):
                    continue
    if original is None:
        raise failure or NoInstance("no concrete C input")
    if (
        alternatives is not None
        and admitted is None
        and original[1]
        and original[2] is not None
    ):
        # Hard small bounds can make a nonlinear array extent decidable when
        # soft length preferences alone time out. Keep the native pick intact.
        trace = {}
        try:
            small, inputs = propose(
                source,
                signatures,
                function,
                initial,
                config.architecture_bits,
                layout=layout,
                trace=trace,
                sample=1,
                singleton=True,
            )
            heap = trace.get("memory")
            if (
                heap is not None
                and not heap.skipped
                and small != original[0]
                and all(small != candidate[0] for candidate in alternatives)
            ):
                alternatives.append((small, inputs, heap))
        except NoInstance:
            pass
    bound, generated, mem = original
    if mem is not None:
        info["plan"] = mem.receipt()
    return bound, generated, mem
