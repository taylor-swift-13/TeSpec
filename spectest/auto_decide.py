"""Decide positive original QCP obligations by constructive Rocq computation."""

import hashlib
import json
import math
import re
import subprocess
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from . import goal_module, paired_entry
from .auto_definitions import frozen_bytes, require
from .auto_list_cuts import LIST_CUT_TACTICS
from .auto_original_arm import _arm_term, _compile_original
from .certificates import (
    ASSUMPTION_IDENTITIES,
    IDENT,
    assumption_audit_from_output,
    goal_interface,
)
from .core import JobError
from .heap_encoding import Unsupported

# Only the proof program selects branches. The compiler checks its completed
# proof against the unmodified original proposition, including its quantifiers.
_COMMON_TACTICS = (
    r"""
From Coq Require Import Classes.DecidableClass micromega.Lia.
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
Ltac ordered_context := idtac.
Ltac normalize_context :=
  repeat match goal with
  | H : _ /\ _ |- _ => destruct H
  | H : ?x = _ |- _ => is_var x; subst x
  | H : _ = ?x |- _ => is_var x; subst x
  end; ordered_context.
Ltac fixed_integer :=
  match goal with
  | H : (?lo <= ?x)%Z |- _ =>
    is_var x; let E := fresh in assert (E : x = lo) by lia; progress subst x
  | H : (?x <= ?hi)%Z |- _ =>
    is_var x; let E := fresh in assert (E : x = hi) by lia; progress subst x
  end.
(* Enumerate at most eight indices. The interval is an obligation, not
   an assumption about the C input or the range of logical integers. *)
Ltac split_index_upto top :=
  let rec cases x fuel :=
    lazymatch fuel with
    | O => constr:(x = 0%Z)
    | S ?n => let rest := cases x n in
              let i := eval vm_compute in (Z.of_nat fuel) in
              constr:(x = i \/ rest)
    end in
  let rec eliminate x H :=
    lazymatch type of H with
    | _ \/ _ => destruct H as [H|H]; [subst x | eliminate x H]
    | _ => subst x
    end in
  match goal with
  | x : Z |- ?G =>
    lazymatch G with context [x] => idtac end;
    let cover := cases x top in let H := fresh in
    assert (H : cover) by
      first [lia | match goal with
              | K : (x < ?hi)%Z |- _ =>
                is_ground hi; let top := eval vm_compute in hi in
                change hi with top in K; lia
              | K : (x <= ?hi)%Z |- _ =>
                is_ground hi; let top := eval vm_compute in hi in
                change hi with top in K; lia
              end];
    eliminate x H; try solve [lia]
  end.
Ltac split_index := split_index_upto 7%nat.
Ltac compute_list_argument :=
  lazymatch goal with
  | |- ?p ?xs ?n =>
    let t := type of xs in constr_eq t (list Z); is_ground xs;
    let l := (eval vm_compute in xs) in cut_target l;
    progress change xs with l
  end.
(* The whole list is one candidate for an existential slice. *)
Ltac whole_range :=
  lazymatch goal with
  | |- exists p : (Z * Z)%type, ?P =>
    match goal with
    | |- context [@cons Z ?a ?l] =>
      let xs := constr:(@cons Z a l) in
      let n := (eval vm_compute in (Z.of_nat (List.length xs))) in
      exists (0%Z, n)
    end
  end.
Ltac introduce :=
  let H := fresh in intro H;
  try lazymatch type of H with
      | naive_C_Rules.IntArray.full _ _ _ _ => idtac
      | (Z * Z)%type => destruct H
      | ?P => let Q := eval hnf in P in
              lazymatch Q with _ /\ _ => change Q in H end
      end;
  normalize_context.
(* Remove one matching occurrence per step, preserving multiplicities. *)
Ltac finite_permutation :=
  let rec perm :=
    first [reflexivity |
    lazymatch goal with
    | |- @Coq.Sorting.Permutation.Permutation ?A (@cons _ ?x ?xs) ?ys =>
      let rec scan pre rest :=
        lazymatch rest with
        | @cons _ ?a ?tl =>
          first [constr_eq a x; apply (@Coq.Sorting.Permutation.Permutation_cons_app A xs pre tl x);
                 cbn [app]; perm
                | let next := (eval cbv [app] in (app pre (@cons A a (@nil A)))) in
                  scan next tl]
        end in scan (@nil A) ys
    end] in
  lazymatch goal with
  | |- @Coq.Sorting.Permutation.Permutation ?A ?xs ?ys =>
    let l := eval vm_compute in xs in let r := eval vm_compute in ys in
    cut_target l; cut_target r;
    change (@Coq.Sorting.Permutation.Permutation A l r); perm
  end.
(* A list in the antecedent is only a witness proposal. The remaining
   postcondition must still hold for the exact same state. *)
Ltac array_witness :=
  lazymatch goal with
  | |- exists w : list Z, _ =>
    match goal with
    | H : naive_C_Rules.IntArray.full _ _ ?xs _ |- _ =>
      let l := eval vm_compute in xs in cut_target l; exists l
    end
  end.
(* Invert one inductive step and recover a predecessor from its index. *)
Ltac invert_transition :=
  match goal with
  | H : ?R ?n |- _ =>
    is_var n; inversion H; subst; normalize_context;
    first [ lia
          | match goal with
            | K : (?i + ?d = ?k)%Z |- _ =>
              is_var i; let E := fresh in assert (E : i = (k - d)%Z) by lia;
              subst i; first [lia | match goal with
                | B : (?x <= ?y)%Z |- _ => exfalso; exact (B eq_refl)
                end]
            end ]
  end.
Ltac certify :=
  first [ solve [assumption | reflexivity | exact I | discriminate]
        | solve [reflected]
        | solve [finite_permutation]
        | solve [match goal with
                 | |- (?x <= ?y)%Z => split_index; certify
                 | |- (?x >= ?y)%Z => split_index; certify
                 | |- (?x < ?y)%Z => invert_transition
                 end]
        | solve [match goal with
                 | |- ~ _ => let H := fresh in intro H; inversion H; lia
                 | |- List.Forall _ _ => constructor; certify
                 end]
        | lazymatch goal with
          | |- _ /\ _ => split; certify
          | |- _ \/ _ => first [solve [right; certify] | solve [left; certify]]
          | |- _ <-> _ => split; certify
          | |- exists _, _ => first [solve [prove_list_cut certify]
              | solve [array_witness; certify]
              | solve [whole_range; certify] | solve [exists 0%Z; certify]
              | solve [unshelve (eexists; certify)]]
          | |- forall _, _ => introduce; certify
          | H : False |- _ => destruct H
          | H : _ \/ _ |- _ => destruct H; normalize_context; certify
          | _ => first [ compute_list_argument; certify
                       | progress hnf; certify
                       | fixed_integer; certify
                       | solve [constructor 1; first [assumption | reflexivity | reflected | lia]]
                       | lia
                       | split_index; certify ]
          end ].
(* Normalize list equations after a constructor step. On exit, split one
   still-symbolic list in an assertion at a fixed base. Each branch must
   close against the original heap, including its empty-list requirement. *)
Ltac list_equations :=
  normalize_context; cbn [List.rev List.app] in *;
  repeat rewrite <- List.app_assoc in *;
  cbn [List.app] in *; normalize_context;
  solve [repeat match goal with |- _ /\ _ => split end;
         first [assumption | reflexivity | exact I | congruence | lia]].
Ltac list_step :=
  first [solve [list_equations] |
    match goal with
    | H : ?P ?p ?xs ?heap |- _ =>
      lazymatch type of xs with
      | list Z =>
        is_var xs; destruct xs; hnf in H; normalize_context;
        first [solve [list_equations] | solve [exfalso; apply H; reflexivity] | contradiction | congruence]
      end
    end].
"""
)

# entailer! and Intros are tactic notations. Standalone Rocq propositions
# can use the pure decider without importing QCP's separation-logic syntax.
_STRUCTURAL = r"""(* Constructor injectivity identifies the payload of a frozen input. At
   a null root, try both list constructors. The nonempty branch must
   actually produce a contradiction in the imported predicate. *)
Ltac structural_entailment :=
  try left; intros; normalize_context;
  let peel u := match goal with
  | H : _ = _ |- _ => progress (injection H as ?); normalize_context
  end in
  try (peel tt; repeat (peel tt); try solve [entailer!; try reflexivity]);
  first [reflexivity |
    match goal with
    | |- context [?p 0%Z ?l] =>
       is_var l; let t := type of l in constr_eq t (list Z);
       destruct l;
       [ rewrite ?List.app_nil_r in *; rewrite ?List.rev_involutive;
         cbn [p]; entailer!; apply store_ptr_undef_store_ptr
       | cbn [p]; let y := fresh in Intros y; contradiction ]
    end ].
"""
_ORIGINAL = r"""Ltac original :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.impp];
  first [solve [right; intros; normalize_context; list_step] | certify].
"""
_TACTICS = _COMMON_TACTICS + _STRUCTURAL + _ORIGINAL


_ASSUMPTIONS = {
    alias: identity
    for name, identity in ASSUMPTION_IDENTITIES.items()
    for alias in (name.rsplit(".", 1)[-1], name, identity)
}


def _audited_program(tactics, lemmas, count, *, extra_names=()):
    parts = [tactics, *lemmas]
    parts.append("Set Printing Width 1000000.\n")
    parts.append('Goal True. idtac "TESPEC_DECIDE_ASSUMPTIONS". exact I. Qed.\n')
    for index in range(count):
        parts.append(
            f'Goal True. idtac "TESPEC_DECIDE_ROOT {index}". exact I. Qed.\n'
            f"Print Assumptions checked_{index}.\n"
        )
    for name in sorted(_ASSUMPTIONS.keys() | set(extra_names)):
        parts.append(
            f'Goal True. idtac "TESPEC_LOCATE {name}". exact I. Qed.\nLocate {name}.\n'
        )
    parts.append("End TeSpecAutoDecide.\n")
    return "".join(parts)


_last_attempt = ContextVar("last_proof_attempt", default=False)


@contextmanager
def last_attempt(enabled=True):
    """Distinguish the final use of unspent time from a first checkpoint."""
    token = _last_attempt.set(enabled)
    try:
        yield
    finally:
        _last_attempt.reset(token)


def _batch_seconds(remaining):
    """Quantize local Ltac limits without changing the compiler deadline."""
    return math.ceil(remaining) if _last_attempt.get() else math.floor(remaining)


def _root_seconds(roots, batch_seconds):
    if batch_seconds is None or len(roots) < 2:
        return None
    # Ltac only accepts whole seconds. Round down while a productive
    # checkpoint can fund another pass. On the last pass let a search use
    # the next second instead of repeating the same truncated attempt.
    # The outer compiler deadline still includes every search and audit.
    share, remainder = divmod(batch_seconds, len(roots) + 1)
    return max(1, share + int(_last_attempt.get() and bool(remainder)))


def proof_search(
    *, structural, imported, observed=False, symbolic=False, guided=False,
    roots=(), batch_seconds=None, prefer_cells=False,
):
    """One schedule for the original obligation, regardless of the caller."""
    steps = []
    if guided:
        steps.append((9, "guided_return"))
    if observed:
        steps.append((8, "observed_return"))
    if symbolic:
        steps.append((3, "symbolic_goal"))
    if imported:
        steps.append((3, "expand_target"))
    if structural:
        steps.append((2, "structural_entailment"))
    if symbolic:
        # If the same concrete cells have already witnessed the entry,
        # try that matcher first. The new VC still needs its own proof.
        steps.insert(0 if prefer_cells else len(steps), (4, "bound_post"))
    # The last recursive search can otherwise spend the entire compiler
    # budget re-enumerating the same finite candidates on one root.
    steps.append((3, "original"))
    # Cap competing tactics inside the root's own deadline. A failed first
    # attempt must leave a chance for a different witness construction.
    # The last alternative may consume whatever remains of its usual cap.
    share = _root_seconds(roots, batch_seconds)
    if share is not None:
        quantum = max(1, share // len(steps))
        steps[:-1] = [(min(cap, quantum), name) for cap, name in steps[:-1]]
    calls = (f"solve [timeout {cap} {name}]" for cap, name in steps)
    return "first [" + " | ".join(calls) + "]"


def fair_search(search, roots, batch_seconds, *, body="", imported="", preferred="", preferred_seconds=1):
    """Limit *all* alternatives of a root together, reserving one audit share."""
    if "Ltac compact_entail " in imported:
        from .auto_fibers import eligible
        from .auto_guard_views import propose

        if "Ltac aligned_guards " in imported and "EX " in body and "Znth " in body:
            # Use the remainder of this same second to align after substituting
            # forced equalities. Broader search can exhaust a short root budget
            # before it even reaches this existing cancellation rule.
            aligned = "unshelve aligned_guards fiber_fact"
            if "Ltac close_aligned " in imported:
                aligned = f"first [solve [{aligned}] | unshelve close_aligned]"
            search = f"first [solve [timeout 1 ({aligned})] | {search}]"
        # The guarded cancellation already checks every original fiber.
        # A second pass can consume the whole root deadline on the same fact.
        # A direct proof of a guarded disjunction fixes the indexed reads
        # before choosing an arm. Try that cheaper rule before constructing
        # a new heap witness, within the same per-root time slice.
        if preferred and "||" in body.rpartition("|--")[2]:
            search = f"first [solve [timeout {preferred_seconds} ({preferred})] | {search}]"
            preferred = ""
        proposal = propose(search, body, imported)
        if proposal == search and eligible(body):
            proposal = f"first [solve [timeout 1 compact_entail] | {search}]"
        search = proposal
    # A cancelled disjunct has a cheap candidate proof. Check the term
    # inside this root's ordinary kernel and assumption audit, with the
    # same dependency cache and deadline as every other alternative.
    if "emp" in body and "TT" in body:
        try:
            term = _arm_term(body)
        except (ValueError, TypeError, IndexError, RecursionError, JobError):
            term = None
        if term:
            search = f"first [solve [timeout 1 (exact {term})] | {search}]"
    if preferred:
        # A complete projected proof competes inside the root's existing share.
        search = f"first [solve [timeout {preferred_seconds} ({preferred})] | {search}]"
    share = _root_seconds(roots, batch_seconds)
    if share is None:
        return search
    return f"timeout {share} ({search})"


def _proof_program(roots, *, structural=False, imported="", raw=b"", batch_seconds=None):
    from .auto_finite_views import finite_views, try_finite
    from .auto_root_witnesses import root_bodies
    from .auto_spatial_folding import frame_rules, with_frame

    tactics = (_TACTICS if structural else _COMMON_TACTICS + _ORIGINAL) + imported
    proof = proof_search(
        structural=structural, imported=imported, roots=roots, batch_seconds=batch_seconds
    )
    extra, finite = finite_views(raw, roots) if structural else ("", set())
    frames = frame_rules(raw) if structural else ""
    bodies = root_bodies(raw, roots) if frames or b"TT" in raw else {}
    lemmas = []
    for index, root in enumerate(roots):
        search = try_finite(proof) if root in finite else proof
        search = with_frame(search, bodies.get(root, ""), imported)
        lemmas.append(
            f"Lemma checked_{index} : {root}.\nProof. unfold {root}. "
            f"{fair_search(search, roots, batch_seconds, body=bodies.get(root, ''), imported=imported)}. Qed.\n"
        )
    return _audited_program(tactics + extra + frames, lemmas, len(roots))


def _verified_assumptions(log, count, *, sizes=None):
    allowed = dict(_ASSUMPTIONS)
    for name, (identity, _, _) in (sizes or {}).items():
        require(name not in allowed, "ambiguous_size_declaration")
        allowed[name] = identity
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
            and names <= allowed.keys(),
            "original_decide_assumptions",
        )
        observed.update(names)
    identities = {}
    for block in blocks[1:]:
        name, bindings = block.split("\n", 1)
        if name in observed:
            expected = allowed[name]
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


def _exit_hints(instance):
    """An exit awaiting effect VCs may propose terms, never premises."""
    pending = instance.get("pending_effect_vcs")
    return isinstance(instance.get("final_memory"), list) and (
        instance.get("complete") is True or (isinstance(pending, list) and bool(pending))
    )


def _prefix_length(instance, raw, *, is_return):
    """Use the return integer only as a possible length for list suggestions."""
    # With an unchanged heap and no explicit spatial witness, guessing
    # prefixes from a scalar result needlessly specializes the proof script.
    # Keep the complete cell runs and the original return VC in every case.
    if (is_return and instance.get("complete") is True and not instance.get("pending_effect_vcs")
            and isinstance(instance.get("initial_memory"), list)
            and instance.get("initial_memory") == instance.get("final_memory")
            and not re.search(rb"\b(?:EX|exp)\b", raw)):
        return None
    return instance.get("return_value")


def _use_post_views(case, raw, *, is_return):
    instance = case.get("instance") or {}
    observed = _exit_hints(instance) or instance.get("entry_confirmed") is True
    if not observed:
        return False
    if case.get("entry_match", {}).get("status") == "MATCHED":
        return True
    return case.get("target_layout", {}).get("memory_rules") == "naive_C_Rules" and (
        bool(re.search(rb"\bEX\b", raw))
        or (is_return and bool(re.search(rb"(?m)^Import naive_C_Rules\.\s*$", raw)))
    )


# Bound a compilation unit independently of how QCP partitions a query.
_ROOT_LIMIT = 256


def _valid_roots(roots):
    return (
        isinstance(roots, list)
        and 0 < len(roots) <= _ROOT_LIMIT
        and all(isinstance(r, str) and re.fullmatch(IDENT, r) for r in roots)
        and len(set(roots)) == len(roots)
    )


def check_original_decision(
    case, record, deadline, program_builder=None, *, entry_decision=False, batch=False,
    budget=None,
):
    """Bind the checker to the exact goal, layout, imports and original proof roots."""
    roots = record["vc"]["proof_roots"]
    require(
        record.get("check_mode") in {"exact", "frame"}
        and _valid_roots(roots),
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
        all(interface.get("proof_of_" + root) == root for root in roots),
        "original_decide_interface",
    )
    from .auto_imported_facts import imported_tactics

    imported = imported_tactics(manifest, raw, record["vc"]) if program_builder is None else ""
    sizes = {}
    instance = case.get("instance") or {}
    is_return = record["vc"].get("kind") == "return"
    guided = is_return or record["vc"].get("kind") == "partial_solve"
    seconds = _batch_seconds(deadline - time.monotonic()) if batch else None
    module, names = None, roots
    if seconds is not None and budget is not None and budget.pending > len(roots):
        # All checkpoints share the original deadline. A short first unit
        # must not absorb the time reserved for the rest of the queue.
        seconds = min(seconds, max(1, seconds // (budget.pending + 1)) * (len(roots) + 1))
    if (program_builder is None and budget is not None
            and goal_module.worth_sharing(len(raw), budget.consumers)):
        module = goal_module.eligible(raw, Path(manifest["files"]["goal"]).stem, roots)
    if program_builder is not None:
        program = program_builder(roots)
    elif _use_post_views(case, raw, is_return=guided):
        from .auto_bound_entry import bound_post_program
        from .auto_post_views import checked_sizes

        sizes = checked_sizes(case)
        # Each suggestion must prove its own original root. Only the caller
        # can mark the trace complete after discharging all effect obligations.
        use_exit = _exit_hints(instance)
        program = bound_post_program(
            roots,
            instance.get("final_memory" if use_exit else "initial_memory") or [],
            case.get("bindings", {}),
            sizes,
            imported=imported,
            returned=_prefix_length(instance, raw, is_return=is_return) if use_exit else None,
            check_return=is_return,
            raw=raw,
            guided=guided,
            entry=case.get("entry_match"),
            manifest=manifest,
            refolds=(case.get("entry_cut") or {}).get("proof_roots", ()),
            batch_seconds=seconds,
            namespace=module.name + "." if module else "",
        )
    else:
        program = _proof_program(
            roots, imported=imported, raw=raw, batch_seconds=seconds,
            structural=bool(re.search(rb"(?m)^Import naive_C_Rules\.\s*$", raw))
        )
    if module:
        program, names = module.qualify(program)
    if batch:
        program = _batch_program(program, names)
    compiler = {}
    # A successful non-batch program proves every requested root. A batch
    # may also compile after giving up and returning tt at one of its roots.
    request = None
    if program_builder is None and not batch and module is None:
        if len(roots) == 1 and not sizes:
            from .retry_policy import preflight

            preflight(case, record, deadline, raw=raw)
        request = paired_entry.Original(tuple(roots), tuple(sorted(sizes.items())))
    try:
        log = _compile_original(
            manifest,
            case.get("auto_guard_recheck"),
            raw,
            program,
            deadline,
            compiler_evidence=compiler,
            goal_module=module,
            budget=budget,
            request=request,
        )
    except subprocess.CalledProcessError as error:
        if program_builder is not None or entry_decision or sizes:
            raise
        from .auto_abstract_context import retry

        trial = retry(case, raw, roots, error, batch=batch)
        if trial is None:
            raise
        prefix, program, context = trial
        compiler = {"abstract_context": context}
        log = _compile_original(manifest, None, prefix, program, deadline,
                                compiler_evidence=compiler)
    assumptions = _verified_assumptions(log, len(roots), sizes=sizes)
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
    if batch:
        evidence["batch_roots"] = list(roots)
        evidence["proof_roots"] = _batch_roots(log, roots)
    if sizes:
        evidence["checked_layout_sizes"] = [
            {"identity": identity, "alias": tag, "bytes": width}
            for identity, tag, width in sizes.values()
            if identity in assumptions
        ]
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
    from .retry_policy import StatementOutsidePolicy

    if isinstance(error, StatementOutsidePolicy):
        diagnostics.update(error.evidence)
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


def _batch_program(program, roots):
    """Store a checked proof or a data value for each independent attempt.

    The type read back by the kernel must equal the original proposition.
    An unsuccessful search yields tt : unit and cannot authorize any VC.
    """
    index = 0

    def emit(match):
        nonlocal index
        i = index
        require(
            i < len(roots) and match[1] == str(i) and match[2] == roots[i],
            "missing_batch_lemma",
        )
        index += 1
        root = roots[i]
        return (
            f"Definition checked_{i} := ltac:(first ["
            f"let t := constr:(ltac:({match[3].replace('. ', '; ')}) : {root}) in exact t"
            " | exact Coq.Init.Datatypes.tt]).\n"
            f"Goal True. let t := type of checked_{i} in tryif constr_eq t {root} "
            f'then idtac "TESPEC_BATCH {i} CHECKED" else idtac "TESPEC_BATCH {i} OPEN". '
            "exact I. Qed.\n"
        )

    program = re.sub(
        r"(?m)^Lemma checked_(\d+) : (\S+)\.\nProof\. (.+)\. Qed\.\n",
        emit,
        program,
    )
    require(index == len(roots), "missing_batch_lemma")
    return program


def _batch_roots(log, roots):
    tags = re.findall(r"(?m)^TESPEC_BATCH (\d+) (CHECKED|OPEN)$", log)
    require([i for i, _ in tags] == [str(i) for i in range(len(roots))], "batch_audit")
    return [roots[int(i)] for i, state in tags if state == "CHECKED"]


def _checkpoint_plan(case, records, indices, width):
    """Keep related roots together. Otherwise run cancelled branches first."""
    from .auto_fibers import eligible
    from .auto_parametric import compact
    from .auto_root_witnesses import root_bodies
    from .auto_segments import package_roots

    roots = {name for i in indices for name in records[i]["vc"]["proof_roots"]}
    if not width <= len(roots) <= _ROOT_LIMIT:
        return indices, width
    try:
        manifest = case["vc"]
        raw = frozen_bytes(manifest["files"]["goal"], manifest["immutable_sha256"]["goal"])
        bodies = root_bodies(raw, roots)
        if bodies.keys() == roots:
            if b"EX " in raw and _use_post_views(case, raw, is_return=False):
                # Only roots compiled in the same object can import a
                # continuation established by an earlier observation.
                if (b"safeExec" in raw and len(package_roots(roots, bodies)) >= 2
                        or compact(bodies, width)):
                    return indices, _ROOT_LIMIT
                if b"||" in raw:
                    from .auto_branches import checkpoint

                    if plan := checkpoint(bodies, records, indices, width):
                        return plan
            # Schedule whole VCs, never individual conjuncts. The same
            # deadline and the original result positions survive the sort.
            cancelled = {name for name, body in bodies.items() if eligible(body)}
            if cancelled:
                # A heterogeneous batch has two competing costs. With a
                # reusable declaration module, checkpoint halfway through
                # the affordable attempts so a slow frame cannot erase
                # every checked cancellation in the compiler process.
                if len(cancelled) < len(roots) and goal_module.worth_sharing(len(raw), 2):
                    from .auto_segments import eligible as readback

                    directed = cancelled | {r for r, body in bodies.items() if readback(body)}

                    def cost(i):
                        names = records[i]["vc"]["proof_roots"]
                        return not directed.issuperset(names), sum(len(bodies[r]) for r in names)

                    return sorted(indices, key=cost), max(2, width // 2)

                def needs_frame(i):
                    return not cancelled.issuperset(records[i]["vc"]["proof_roots"])
                return sorted(indices, key=needs_frame), width
    except (KeyError, OSError, TypeError, ValueError, Unsupported, JobError):
        pass
    return indices, width


def _proof_units(records, groups, timeout_ms, budget=None, *, checkpoint=None, case=None):
    """Share repeated roots. Keep each VC intact under one deadline per kind."""
    for index, indices in enumerate(groups):
        if budget is not None:
            budget.index = index
        deadline = time.monotonic() + timeout_ms / 1000
        limit = min(_ROOT_LIMIT, checkpoint or _ROOT_LIMIT)
        if case:
            indices, limit = _checkpoint_plan(case, records, indices, limit)
        units = []
        group, roots = [], {}
        for i in indices:
            current = records[i]["vc"]["proof_roots"]
            extra = sum(r not in roots for r in current)
            if group and extra and len(roots) + extra > limit:
                units.append((group, list(roots)))
                group, roots = [], {}
            group.append(i)
            roots.update(dict.fromkeys(current))
        if group:
            units.append((group, list(roots)))
        if budget is not None:
            budget.pending = sum(len(names) for _, names in units)
            budget.checkpoints += max(0, len(units) - 1)
        for group, names in units:
            yield group, names, deadline
            if budget is not None:
                budget.pending -= len(names)


def checkpoint_width(timeout_ms):
    """Use up to four fifths of a deadline for one-second root attempts.

    The rest is for compilation and the final dependency audit. If fewer
    than two attempts fit, keep a single object and its hard deadline.
    """
    width = (timeout_ms * 4) // (5 * 1000)
    return width if width >= 2 else None


def proof_group(record):
    if _valid_roots(record["vc"].get("proof_roots")):
        return record.get("check_mode"), record["vc"].get("kind")
    return None


def prove_original_batch(case, records, timeout_ms, *, diagnostics=None, declarations=()):
    """Compile independent roots in one frozen namespace, preserving VC order."""
    results = [None] * len(records)
    notes = diagnostics if diagnostics is not None else [{} for _ in records]
    groups = {}
    for i, row in enumerate(records):
        key = proof_group(row)
        if key is None:
            notes[i]["reason"] = "original_decide_roots"
            continue
        groups.setdefault(key, []).append(i)
    requested = tuple(dict.fromkeys(
        root for ids in groups.values() for i in ids for root in records[i]["vc"]["proof_roots"]
    ))
    # Retrying fewer statements must not change the projection of the
    # declaration module. Only current groups receive proof time. The
    # original file, environment, layout and retained closure are audited
    # again by the normal compiler path, also on a cache hit.
    consumers = 0
    if declarations:
        scope = {}
        for row in declarations:
            if (key := proof_group(row)) is not None:
                scope.setdefault(key, []).extend(row["vc"]["proof_roots"])
        initial = tuple(dict.fromkeys(root for names in scope.values() for root in names))
        require(set(requested) <= set(initial), "unbound_retry_roots")
        requested, consumers = initial, len(scope)
    budget = goal_module.GroupBudget(len(groups), roots=requested, declaration_groups=consumers)
    # Ltac timeouts are integral seconds. Save an independently audited
    # object before even one second per root could exhaust the whole group.
    # A single VC is indivisible. Checkpoints never reset the deadline.
    for group, unit, deadline in _proof_units(
        records, groups.values(), timeout_ms, budget, checkpoint=checkpoint_width(timeout_ms), case=case
    ):
        deadline += budget.adjustment()
        if time.monotonic() >= deadline:
            for i in group:
                notes[i]["reason"] = "group_budget_exhausted_before_start"
            continue
        try:
            rows = [records[i] for i in group]
            row = rows[0]
            require(all(x["layout"] == row["layout"] for x in rows), "batch_layout")
            vc = dict(row["vc"])
            vc["proof_roots"] = unit
            for field in ("path", "goal"):
                vc[field] = "\n".join(x["vc"].get(field, "") for x in rows)
            proof = check_original_decision(
                case, dict(row, vc=vc), deadline, batch=len(group) > 1, budget=budget
            )
            checked = set(proof["proof_roots"])
            for i in group:
                roots = records[i]["vc"]["proof_roots"]
                if set(roots) <= checked:
                    results[i] = dict(
                        proof, proof_roots=list(roots), status="VALID",
                        reason="original_decide_kernel_checked",
                    )
                else:
                    notes[i]["reason"] = "batch_open_root"
                    if context := proof.get("compiler", {}).get("abstract_context"):
                        notes[i]["abstract_context"] = context
        except (OSError, ValueError, TypeError, KeyError, RecursionError,
                Unsupported, JobError, subprocess.SubprocessError) as exc:
            for i in group:
                record_inconclusive(notes[i], exc)
    return results


def prove_original_decide(case, record, timeout_ms, *, diagnostics=None):
    """Return a positive certificate only if all original roots check in budget."""
    try:
        deadline = time.monotonic() + timeout_ms / 1000
        evidence = check_original_decision(case, record, deadline)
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
