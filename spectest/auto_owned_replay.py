"""Replay a fixed execution at its proved, owned footprint.

A predicate view may forget concrete aliases at later program points. The
entry lemma relates the original Require to the exact observed cells. A new
VCG run then checks the implementation under those cells, with the same
contracts and policy. It does not discharge the old abstract proof roots.
"""

import json
import re
import subprocess
import time
from pathlib import Path

from . import auto_bound_entry as entry
from . import core
from .auto_definitions import frozen_bytes, require
from .concrete_memory import Memory
from .itp_schedule import admitted_instance, bind_proof_roots, native_negative_for_test
from .native_obligations import _checked_events, _obligation_artifacts


def _eligible(case):
    obs = case.get("instance") or {}
    roots = case.get("preconditions", [])
    return (
        case.get("status") == "UNKNOWN"
        and case.get("reason") == "residual_vc_requires_proof"
        and case.get("scope") == "execution"
        and case.get("execution_completed") is True
        and case.get("precondition_result") == "SAT"
        and len(roots) == 1
        and roots[0].get("status") == "SAT"
        and case.get("memory_search", {}).get("fixed") is True
        and admitted_instance(case)
        and obs.get("predicate_view") is True
        and (not obs.get("entry_only") or obs.get("entry_confirmed") is True)
        and obs.get("entry_branch") == 1
        and bool(obs.get("initial_memory"))
        and not obs.get("pending_effect_vcs")
        and not obs.get("external_calls")
        and case.get("sampling_events") == []
        and not case.get("entry_match")
        and not case.get("entry_scope")
        and not case.get("executor_error")
        and not case.get("vc", {}).get("counterexample_goals")
        and bool(case.get("residual_vcs"))
        and any(v.get("status") == "UNKNOWN" for v in case.get("vc_results", []))
        and all(v.get("status") in {"VALID", "UNKNOWN"} for v in case["vc_results"])
    )


def _witnesses(case):
    """Read only binder order. The kernel must check the entire bound assertion."""
    vc = case["vc"]
    raw = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"]).decode()
    root = case["preconditions"][0]["goal"]
    (start,) = re.finditer(r"(?m)^Definition\s+" + re.escape(root) + r"\s*:=\s*", raw)
    args, values = case["arguments"], case["bindings"]
    require(not args.keys() & values.keys(), "ambiguous_entry_witness")
    remaining = {**args, **values}
    terms = []
    binder = re.compile(r"exists\s+\(([a-zA-Z_]\w*)\s*:\s*(Z|\(@list Z\))\)\s*,\s*")
    pos = start.end()
    while match := binder.match(raw, pos):
        name, ty = match.groups()
        require(name in remaining, "unbound_entry_witness")
        value = remaining.pop(name)
        require(type(value) is (int if ty == "Z" else list), "wrong_entry_witness_type")
        terms.append(value)
        pos = match.end()
    require(not remaining and raw.startswith("~", pos), "unsupported_entry_prefix")
    return terms


def _footprint(case, full):
    search, obs = case["memory_search"], case["instance"]
    require(
        full.fixed
        and not full.lvalues
        and search.get("fixed") is True
        and search["plan"] == full.receipt(),
        "changed_caller_memory",
    )
    cells = Memory.observed_cells(obs["initial_memory"])
    owned = Memory.from_binding(full.bits, cells)
    require(cells and all(type(c["value"]) is int for c in cells), "incomplete_owned_heap")
    if search.get("exact_memory_match") is True:
        require(
            full.matches(obs["initial_memory"]) and not search.get("caller_frame"),
            "unexpected_caller_frame",
        )
    else:
        require(full.check_frame(obs) == search["caller_frame"], "changed_caller_frame")
    require(
        all(set(addresses) <= owned.cells.keys() for addresses in full.sources.values()),
        "binding_reads_caller_frame",
    )
    return owned


def _source(case):
    return frozen_bytes(case["generated_source"], case["generated_source_sha256"]).decode()


def _continuation(case):
    """Compare the complete C unit outside the selected entry and retain its Ensure."""
    source = _source(case)
    cmd = case["command"]
    name = cmd[cmd.index("--spec") + 1]
    spec = core._find_function_spec(source, case["vc"]["function"], name)
    start, end = core._require_span(spec.body)
    prefix = spec.body[:start].lstrip()
    require(prefix.startswith(name + " "), "unidentified_execution_entry")
    return source[: spec.start], prefix[len(name) :], spec.body[end:], source[spec.end :]


def _roots(case):
    """Keep each inventory in its own namespace, including the abstract run."""
    executor = json.loads(Path(case["stdout"]).read_bytes())
    native, function = executor["spec_test"], executor["functionName"]
    require(
        native["vc_results"] == case["vc_results"]
        and not native.get("limit_reason")
        and _checked_events(case, native, function),
        "unverified_replay_events",
    )
    binding = _obligation_artifacts(case, executor, allow_automatic=True)
    owners = bind_proof_roots(function, case["vc_results"], binding)
    require(
        owners.keys() == set(binding["interface_roots"])
        and all(
            vc["status"] != "UNKNOWN" or i in owners.values()
            for i, vc in enumerate(case["vc_results"])
        ),
        "unmapped_execution_obligation",
    )
    return owners


def _same_run(original, replay, owned):
    entry._validate_run(original, replay, owned, check_imports=True)
    require(
        owned.matches(original["instance"]["initial_memory"])
        and original["memory_search"].get("caller_frame")
        == replay["memory_search"].get("caller_frame"),
        "changed_ownership_partition",
    )
    for key in ("function", "qcip_root", "opaque_imports"):
        require(original["vc"].get(key) == replay["vc"].get(key), "changed_replay_context:" + key)
    for key in (
        "id",
        "execution_strategy",
        "execution_semantics",
        "scope",
        "result_scope",
        "call_vc",
        "assertion_vc",
        "invariant_vc",
        "annotation_policy",
        "generated_inputs",
        "sampling_events",
        "abstraction_events",
        "execution_completed",
        "declaration_call_policy",
    ):
        require(original[key] == replay[key], "changed_execution_context:" + key)
    require(
        original.get("resource_transfers") == replay.get("resource_transfers"),
        "changed_call_resources",
    )

    # Only the representation of the same confirmed cells may differ.
    def observation(case):
        return {
            k: v
            for k, v in case["instance"].items()
            if k not in {"predicate_unfolds", "predicate_view", "initial_memory"}
        }

    require(observation(original) == observation(replay), "changed_execution_observation")


def _replay(case, pending, provenance, timeout_ms):
    execute, folder, candidate, first, origin, annotation = pending
    bound, _, full = candidate
    attempt = {
        "candidate": 0,
        "kind": "owned-heap-replay",
        "original_residual_vcs": case["residual_vcs"],
        "strategy_manifest": first["vc"]["manifest"],
    }
    try:
        deadline = time.monotonic() + timeout_ms / 1000
        require(_eligible(first), "unconfirmed_strategy_entry")
        for key in (
            "binary_sha256",
            "runtime_source_sha256",
            "source_sha256",
            "included_source_sha256",
            "spec_sha256",
        ):
            require(origin[key] == provenance[key], "changed_replay_provenance")
        require(
            Memory.from_binding(full.bits, bound.memory).snapshot() == full.snapshot(),
            "different_fixed_input",
        )
        owned = _footprint(case, full)
        attempt["original_roots"] = _roots(case)
        if first is not case:
            # A retry may remove only the checked strategies. Require the same
            # selected precondition, ownership, dependencies and execution.
            require(
                annotation
                and _source(first) == _source(case) + annotation
                and first["preconditions"] == case["preconditions"],
                "different_guarded_source",
            )
            _same_run(case, first, owned)
            _footprint(first, full)
            attempt["strategy_roots"] = _roots(first)

        attempt.update(entry._check(case, owned, deadline, bound_witnesses=_witnesses(case)))
        proof = attempt["proof"]
        require(
            proof["certificate"] == "KERNEL_CHECKED"
            and proof["proof_roots"] == [case["preconditions"][0]["goal"]]
            and proof["goal_sha256"] == case["vc"]["immutable_sha256"]["goal"],
            "unverified_owned_heap",
        )
        attempt.update(
            owned_cells=owned.snapshot(), caller_frame=case["memory_search"].get("caller_frame", [])
        )
        result = execute(
            bound,
            folder / "owned",
            candidate=candidate,
            replay_layout=case["target_layout"],
            replay_owned=owned,
        )
        attempt.update(
            execution_source=result.get("generated_source"),
            execution_status=result.get("status"),
            execution_reason=result.get("reason"),
        )
        _same_run(case, result, owned)
        require(_continuation(first) == _continuation(result), "changed_replay_continuation")
        _footprint(result, full)
        roots = _roots(result)
        records = result["vc_results"]
        positive = (
            result["status"] == "PASS"
            and not roots
            and not result["residual_vcs"]
            and all(v["status"] == "VALID" for v in records)
        )
        require(
            admitted_instance(result)
            and result["instance"]["predicate_view"] is False
            and records
            and all(vc["status"] != "UNKNOWN" for vc in records)
            and (positive or native_negative_for_test(result, records, roots)),
            "inconclusive_owned_replay",
        )
        frozen_bytes(case["vc"]["manifest"], proof["manifest_sha256"])
        attempt["execution_goal_sha256"] = result["vc"]["immutable_sha256"]["goal"]
        attempt["reason"] = "exact_owned_heap"
        return {**result, "entry_match": {"status": "MATCHED", "attempts": [attempt]}}
    except (
        core.JobError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        subprocess.SubprocessError,
    ) as error:
        entry.record_inconclusive(attempt, error)
        return {**case, "owned_replay": {"status": "INCONCLUSIVE", **attempt}}


def replay_owned_entries(report, pending, timeout_ms):
    """Stay within this execution arm and retain every native report unchanged."""
    results = [
        _replay(case, pending[case["id"]], report["provenance"], timeout_ms)
        if case["id"] in pending and _eligible(case)
        else case
        for case in report["results"]
    ]
    return {**report, "results": results}
