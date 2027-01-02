"""Recover an abstract modular entry as a checked zero-step assertion.

The concrete Require is unchanged. QCP must prove the new assertion as well
as the continuation. A countermodel after abstraction need not be reachable
from the fixed heap, so this second run can transfer only a complete proof.
"""

import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import auto_bound_entry as entry
from . import core
from .auto_definitions import frozen_bytes, require
from .auto_owned_replay import _continuation, _roots, _source
from .itp_schedule import admitted_instance


@dataclass(frozen=True)
class EntryCut:
    physical: str
    source: str
    lines: range
    deadline: float


def _prepare(original, physical, proof, deadline):
    vc = original["vc"]
    require(
        proof["certificate"] == "KERNEL_CHECKED"
        and proof["proof_roots"] == [original["preconditions"][0]["goal"]]
        and proof["goal_sha256"] == vc["immutable_sha256"]["goal"],
        "unverified_entry_cut",
    )
    frozen_bytes(vc["manifest"], proof["manifest_sha256"])
    require(_continuation(original) == _continuation(physical), "changed_cut_continuation")
    command = original["command"]
    name = command[command.index("--spec") + 1]
    function = vc["function"]
    spec = core._find_function_spec(_source(original), function, name)
    start, stop = core._require_span(spec.body)
    assertion = spec.body[start:stop]
    # A nested contract, selector, snapshot or fresh witness can have a
    # different scope in a body annotation. Keep line-sensitive C unchanged.
    require(not re.search(r"\b(?:Require|exists|__return)\b|\|\||[@$#]|/\*|\*/|//",
                          assertion), "unsupported_cut_scope")
    base = _source(physical)
    require("__LINE__" not in base, "line_sensitive_entry_cut")
    definition, = core._function_definitions(base, function)
    pos = definition.end("body")
    cut = "\n  /*@ Assert " + assertion + "*/\n"
    first = base.count("\n", 0, pos) + 2
    return EntryCut(base, base[:pos] + cut + base[pos:],
                    range(first, first + cut.count("\n") - 1), deadline)


def _command(case):
    cmd = case["command"].copy()
    cmd[cmd.index("--input-file=" + case["generated_source"])] = "--input-file"
    cmd[cmd.index("--coq-output-dir") + 1] = ""
    return cmd


def _blocked_entry(case):
    """Return the entry snapshot before an unproved speculative split.

    A complete symbolic traversal can still be conditional on a call
    permission. Only strip the obligations if *all* are binding guards.
    They belong to the abandoned derivation, never to its replacement.
    """
    obs = case.get("instance") or {}
    if (case.get("reason") == "unresolved_call_permission"
            and case.get("execution_completed") is False):
        return obs
    if (case.get("reason") != "residual_vc_requires_proof"
            or case.get("execution_completed") is not True
            or obs.get("entry_only") is not True or obs.get("complete") is not False
            or case.get("executor_error") or case.get("sampling_events")):
        return None
    records = case.get("vc_results", [])
    guards = [i for i, r in enumerate(records) if r.get("binding_guard") is True]
    if (not guards or obs.get("pending_effect_vcs") != guards
            or obs.get("binding_proposals") != len(guards)
            or any(r["status"] not in ("VALID", "UNKNOWN") for r in records)
            or any(records[i]["kind"] != "partial_solve" or records[i]["status"] != "UNKNOWN"
                   or not records[i].get("proof_roots") for i in guards)):
        return None
    return {k: v for k, v in obs.items() if k not in ("pending_effect_vcs", "binding_proposals")}


def _validate(original, physical, replay, cut, heap):
    records = replay.get("vc_results", [])
    require(
        replay.get("execution_completed") is True
        and replay["status"] in {"UNKNOWN", "PASS"}
        and (replay["status"] == "PASS" or replay["reason"] == "residual_vc_requires_proof")
        and not replay.get("executor_error")
        and not replay["vc"].get("counterexample_goals")
        and records and all(r["status"] in {"VALID", "UNKNOWN"} for r in records)
        and any(r["kind"] == "return" for r in records),
        "inconclusive_entry_cut",
    )
    entry._validate_run(original, replay, heap, check_imports=True)
    # The interrupted physical run may not have emitted a goal file.
    entry._validate_dependencies(physical, replay)
    require(_source(physical) == cut.physical and _source(replay) == cut.source
            and _command(physical) == _command(replay), "changed_cut_execution")
    for key in ("function", "qcip_root", "opaque_imports"):
        require(original["vc"].get(key) == physical["vc"].get(key) == replay["vc"].get(key),
                "changed_cut_context:" + key)
    for key in ("id", "scope", "result_scope", "execution_strategy", "execution_semantics",
                "call_vc", "assertion_vc", "invariant_vc", "declaration_call_policy",
                "annotation_policy", "preconditions", "generated_inputs", "sampling_events",
                "memory_search"):
        require(physical[key] == replay[key], "changed_cut_entry:" + key)
    require(_blocked_entry(physical) == replay["instance"], "changed_cut_entry:instance")
    owners = _roots(replay)
    first = records[0]
    require(
        first["kind"] == "entailment" and first["line"] in cut.lines
        and first.get("proof_roots")
        and (first["status"] == "VALID" or all(
            owners.get("proof_of_" + root) == 0 for root in first["proof_roots"]
        ))
        and (replay["status"] != "PASS" or (
            not owners and not replay["residual_vcs"]
            and all(r["status"] == "VALID" for r in records)
        )),
        "unmapped_entry_cut",
    )
    return first["proof_roots"]


def retry_cut(original, physical, execute, folder, candidate, owned, attempt, deadline):
    obs = physical.get("instance") or {}
    if not (entry._eligible(original) and admitted_instance(physical)
            and physical.get("execution_strategy") == "modular"
            and physical.get("status") == "UNKNOWN"
            and _blocked_entry(physical) is not None
            and physical.get("memory_search", {}).get("fixed") is True
            and all(physical.get(k) is True for k in ("call_vc", "assertion_vc", "invariant_vc"))
            and obs.get("entry_confirmed") is True and obs.get("entry_only") is True
            and obs.get("entry_branch") == 1
            and obs.get("predicate_view") is False and obs.get("initial_memory")
            and time.monotonic() < deadline):
        return physical
    note = {}
    elapsed = physical.get("native_elapsed_seconds")
    try:
        cut = _prepare(original, physical, attempt["proof"], deadline)
        physical_sha = core._sha256(Path(physical["stdout"]))
        require(time.monotonic() < deadline, "entry_cut_timeout")
        replay = execute(
            candidate[0], folder / "cut", candidate=candidate, entry_cut=cut,
            replay_layout=original["target_layout"], replay_vc=original["vc"], replay_owned=owned,
        )
        elapsed = replay.get("native_elapsed_seconds", elapsed)
        note.update(source=replay.get("generated_source"), stdout=replay.get("stdout"),
                    execution_reason=replay.get("reason"))
        roots = _validate(original, physical, replay, cut, owned or candidate[2])
        frozen_bytes(original["vc"]["manifest"], attempt["proof"]["manifest_sha256"])
        frozen_bytes(physical["stdout"], physical_sha)
        require(time.monotonic() < deadline, "entry_cut_timeout")
        replay["entry_cut"] = {
            "proof_roots": roots, "vc_index": 0,
            "goal_sha256": replay["vc"]["immutable_sha256"]["goal"],
            "entry_goal_sha256": attempt["proof"]["goal_sha256"],
            "physical_stdout_sha256": physical_sha,
            "physical": {k: physical[k] for k in (
                "status", "reason", "generated_source", "generated_source_sha256",
                "command", "stdout", "stderr", "native_elapsed_seconds",
            )},
        }
        attempt["execution_source"] = replay["generated_source"]
        return replay
    except (core.JobError, OSError, ValueError, TypeError, KeyError, IndexError,
            RecursionError, subprocess.SubprocessError) as error:
        entry.record_inconclusive(note, error)
        attempt["cut_attempt"] = note
        # Even a discarded replay consumes the same native allowance.
        return physical if elapsed is None else {**physical, "native_elapsed_seconds": elapsed}
