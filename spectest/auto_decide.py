"""Decide positive original QCP obligations by constructive Rocq computation."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

from .heap_encoding import Unsupported

from .auto_definitions import frozen_bytes, require
from .auto_original_arm import _compile_original
from .auto_list_cuts import LIST_CUT_TACTICS
from .certificates import (
    ASSUMPTION_IDENTITIES,
    IDENT,
    assumption_audit_from_output,
    goal_interface,
)
from .core import JobError


# Only the proof program selects branches. The compiler checks its completed
# proof against the unmodified original proposition, including its quantifiers.
_TACTICS = (
    r"""
From Coq Require Import Classes.DecidableClass.
From SimpleC.SL Require Import SeparationLogic.
Module TeSpecAutoDecide.
"""
    + LIST_CUT_TACTICS
    + r"""
Ltac reflected :=
  match goal with |- ?P =>
    let d := constr:(_ : DecidableClass.Decidable P) in
    apply (@DecidableClass.Decidable_sound P d); vm_compute; reflexivity
  end.
Ltac normalize_context :=
  repeat match goal with
  | H : _ /\ _ |- _ => destruct H
  | H : ?x = _ |- _ => is_var x; subst x
  | H : _ = ?x |- _ => is_var x; subst x
  end.
Ltac certify :=
  first [ solve [assumption | reflexivity | exact I | discriminate]
        | solve [reflected]
        | lazymatch goal with
          | |- _ /\ _ => split; certify
          | |- _ \/ _ => first [solve [right; certify] | solve [left; certify]]
          | |- _ <-> _ => split; certify
          | |- exists _, _ => first [solve [prove_list_cut certify] | solve [unshelve (eexists; certify)]]
          | |- forall _, _ => intro; normalize_context; certify
          | H : False |- _ => destruct H
          | H : _ \/ _ |- _ => destruct H; normalize_context; certify
          | _ => progress hnf; certify
          end ].
Ltac original :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.impp];
  certify.
"""
)


_ASSUMPTIONS = {
    alias: identity
    for name, identity in ASSUMPTION_IDENTITIES.items()
    for alias in (name.rsplit(".", 1)[-1], name, identity)
}


def _audited_program(tactics, lemmas, count):
    parts = [tactics, *lemmas]
    parts.append("Set Printing Width 1000000.\n")
    parts.append('Goal True. idtac "TESPEC_DECIDE_ASSUMPTIONS". exact I. Qed.\n')
    for index in range(count):
        parts.append(
            f'Goal True. idtac "TESPEC_DECIDE_ROOT {index}". exact I. Qed.\n'
            f"Print Assumptions checked_{index}.\n"
        )
    for name in sorted(_ASSUMPTIONS):
        parts.append(
            f'Goal True. idtac "TESPEC_LOCATE {name}". exact I. Qed.\nLocate {name}.\n'
        )
    parts.append("End TeSpecAutoDecide.\n")
    return "".join(parts)


def _proof_program(roots):
    lemmas = [
        f"Lemma checked_{index} : {root}.\nProof. unfold {root}. original. Qed.\n"
        for index, root in enumerate(roots)
    ]
    return _audited_program(_TACTICS, lemmas, len(roots))


def _verified_assumptions(log, count):
    # The original module can import domain axioms. Check every proof's
    # transitive dependencies, including the actual path of each allowed axiom.
    _, audit = log.split("TESPEC_DECIDE_ASSUMPTIONS\n")
    blocks = audit.split("TESPEC_LOCATE ")
    preamble, *reports = blocks[0].split("TESPEC_DECIDE_ROOT ")
    require(
        not preamble.strip() and len(reports) == count, "missing_original_decide_audit"
    )
    observed = set()
    for index, report in enumerate(reports):
        marker, body = report.strip().split("\n", 1)
        require(marker == str(index), "original_decide_audit_order")
        if body == "Closed under the global context":
            continue
        names, unsupported = assumption_audit_from_output(body)
        require(
            body.startswith("Axioms:\n")
            and body.count("Axioms:") == 1
            and names
            and not unsupported
            and names <= _ASSUMPTIONS.keys(),
            "original_decide_assumptions",
        )
        observed.update(names)
    identities = {}
    for block in blocks[1:]:
        name, bindings = block.split("\n", 1)
        if name in observed:
            expected = _ASSUMPTIONS[name]
            require(
                re.fullmatch(
                    "Constant "
                    + re.escape(expected)
                    + r"(?:\n\s+\(shorter name to refer to it in current context is [\w.]+\))?",
                    bindings.strip(),
                ),
                "original_decide_assumption_identity",
            )
            identities[name] = expected
    require(identities.keys() == observed, "original_decide_missing_identity")
    return sorted(identities.values())


def check_original_decision(
    case,
    record,
    deadline,
    program_builder,
    *,
    entry_decision=False,
    full_interface=False,
):
    """Bind the checker to the exact goal, layout, imports and original proof roots."""
    roots = record["vc"]["proof_roots"]
    require(
        record.get("check_mode") in {"exact", "frame"}
        and isinstance(roots, list)
        and 0 < len(roots)
        and (full_interface or len(roots) <= 8)
        and all(isinstance(r, str) and re.fullmatch(IDENT, r) for r in roots)
        and len(set(roots)) == len(roots),
        "original_decide_roots",
    )
    manifest = case["vc"]
    manifest_bytes = Path(manifest["manifest"]).read_bytes()
    frozen = json.loads(manifest_bytes)
    keys = (
        "files",
        "immutable_sha256",
        "target_layout",
        "qcip_root",
        "coq_dependencies",
        "generated_coq_dependencies",
        "runtime_dependencies",
        "opaque_imports",
    )
    require(
        all(frozen.get(k) == manifest.get(k) for k in keys)
        and record["layout"] == manifest["target_layout"],
        "original_decide_manifest",
    )
    sha = manifest["immutable_sha256"]["goal"]
    raw = frozen_bytes(manifest["files"]["goal"], sha)
    interface = dict(goal_interface(raw.decode()))
    require(
        all(interface.get("proof_of_" + root) == root for root in roots)
        and (not full_interface or len(interface) == len(roots)),
        "original_decide_interface",
    )
    program = program_builder(roots)
    compiler = {}
    log = _compile_original(
        manifest,
        case.get("auto_guard_recheck"),
        raw,
        program,
        deadline,
        compiler_evidence=compiler,
    )
    assumptions = _verified_assumptions(log, len(roots))
    evidence = {
        "certificate": "KERNEL_CHECKED",
        "decision_backend": "auto-decide",
        "supported": True,
        "proof_roots": list(roots),
        "goal_sha256": sha,
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "proof_program": program,
        "proof_program_sha256": hashlib.sha256(program.encode()).hexdigest(),
        "assumptions": assumptions,
        "compiler": compiler,
    }
    if entry_decision:
        # The trusted entry builder prints the sign of its checked sum before
        # the audit. Reject ambiguous output (including text from earlier goals).
        signs = re.findall(r"(?m)^TESPEC_ENTRY_(SAT|UNSAT)$", log)
        require(
            len(roots) == 1
            and len(signs) == 1
            and re.search(
                rf"(?m)^TESPEC_ENTRY_{signs[0]}\nTESPEC_DECIDE_ASSUMPTIONS$", log
            ),
            "missing_or_ambiguous_entry_decision",
        )
        evidence.update(entry_decision=signs[0], status=signs[0])
    return evidence


def record_inconclusive(diagnostics, error):
    if diagnostics is None:
        return
    if (
        isinstance(error, subprocess.TimeoutExpired)
        or str(error) == "original_proof_timeout"
    ):
        reason = "timeout"
    elif isinstance(error, subprocess.CalledProcessError):
        reason = "compiler_rejected"
        message = error.stderr
        if isinstance(message, bytes):
            message = message.decode(errors="replace")
        if message:
            diagnostics["compiler_message"] = message.strip()[-600:]
    else:
        reason = str(error) or type(error).__name__
    diagnostics["reason"] = reason


def prove_original_decide(case, record, timeout_ms, *, diagnostics=None):
    """Return a positive certificate only if all original roots check in budget."""
    try:
        deadline = time.monotonic() + timeout_ms / 1000
        evidence = check_original_decision(case, record, deadline, _proof_program)
        return {
            **evidence,
            "status": "VALID",
            "reason": "original_decide_kernel_checked",
        }
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        Unsupported,
        JobError,
        subprocess.SubprocessError,
    ) as error:
        record_inconclusive(diagnostics, error)
        return None
