"""Check whether an imported resource law rules out a proposed entry.

A successful check proves an implication universally quantified over the
uninterpreted vocabulary. A second term checks its specialization to the
actual imported rule and Require. Only the former passes the ordinary Auto
audit. Neither term is an admission decision.
"""
import re
import subprocess
import time
from hashlib import sha256

from . import auto_decide as ad, paired_entry
from .auto_definitions import frozen_bytes, require
from .auto_root_witnesses import root_bodies
from .certificates import QUALIFIED, assumption_audit_from_output, goal_interface
from .core import JobError
from .heap_encoding import Unsupported


def _digest(text):
    return sha256(text.encode()).hexdigest()


def heads(body, outside):
    """Heuristic only. Let Rocq resolve every identifier, including shadowing."""
    return sorted(name for name in outside if re.fullmatch(QUALIFIED, name) and re.search(
        rf"(?<![\w.]){re.escape(name)}(?=\s|\))", body
    ))


def offers(text, names):
    """Find a direct split with a residual on either side of the new piece."""
    for line in text.splitlines():
        found = re.fullmatch(rf"({QUALIFIED}): (forall .+?, .+?) \|-- (.+)", line)
        if not found:
            continue
        rule, domain, rhs = found.groups()
        lhs = domain.rsplit(", ", 1)[-1].split()
        if not lhs or lhs[0] not in names or not all(re.fullmatch(QUALIFIED, t) for t in lhs):
            continue
        parts = rhs.split(" ** ")
        if len(parts) != 2:
            continue
        for part in parts:
            residual = re.match(QUALIFIED, part.lstrip("( "))
            if residual and residual[0] not in names:
                yield rule, (residual[0], *names)
        yield rule, tuple(names)


# Abstract in the elaborated term rather than editing text under binders.
# Applying checked_0 below also checks the order and types of all parameters.
_TACTICS = r"""
Module TeSpecAutoDecide.
Set Printing Width 1000000.
Ltac abstract_over x p :=
 let T := type of x in
 let e := eval pattern x in p in
 lazymatch e with ?f x => constr:(forall y:T, f y) end.
Ltac deny_guard h fuel :=
 lazymatch fuel with S ?rest =>
   let t := type of h in let u := eval hnf in t in
   lazymatch u with
   | _ /\ _ => let x:=fresh in let y:=fresh in destruct h as [x y];
       first [deny_guard x rest | deny_guard y rest]
   | exists _, _ => let x:=fresh in let y:=fresh in destruct h as [x y]; deny_guard y rest
   | List.Forall ?p ?xs => inversion h; subst;
      match goal with A: p _ |- _ => deny_guard A rest end
   | _ => solve [contradiction | discriminate h | apply h; reflexivity |
          change u in h; lia | vm_compute in h; intuition discriminate]
   end
 end.
Ltac challenge law h make_key :=
 let rec supply t :=
   lazymatch t with
   | ?f ?x => let prev := supply f in constr:(prev x)
   | _ => constr:(law)
   end in
 lazymatch type of h with ?lhs ?m =>
   let step := supply lhs in
   lazymatch type of step with forall _ : ?T, _ =>
     let k := constr:(ltac:(make_key) : T) in
     let result := constr:(step k m h) in
     let E := fresh in pose proof result as E; clear - E;
     solve [deny_guard E 12%nat]
   end
 end.
Ltac expose_resource G law :=
 lazymatch type of G with
 | naive_C_Rules.andp _ _ _ => let a:=fresh in let b:=fresh in destruct G as [a b];
     first [expose_resource b law|expose_resource a law]
 | naive_C_Rules.sepcon _ _ _ => let a:=fresh in let b:=fresh in destruct G as (? & ? & _ & a & b);
     first [expose_resource b law|expose_resource a law]
 | _ => first [challenge law G ltac:(exact 0%Z) |
               challenge law G ltac:(constructor 2; do 16 try first [exact false | constructor]) |
               challenge law G ltac:(constructor; do 16 try first [exact false | constructor])]
 end.
"""


def program(root, rule, parameters):
    require(all(re.fullmatch(QUALIFIED, n) for n in (root, rule, *parameters)), "invalid_law_name")
    bind = "".join(f"let p := abstract_over {n} p in\n" for n in reversed(parameters))
    lemma = f"""
Definition law_test : Prop :=
  ltac:(let t := type of {rule} in
        let u := eval unfold {root} in {root} in
        let p := constr:(t -> ~ u) in
        {bind}exact p).
Lemma checked_0 : law_test.
Proof.
 unfold law_test; cbv beta.
 do {len(parameters)} intro. intros L F.
 repeat lazymatch type of F with ex _ => destruct F as [? F] end.
 apply F; intros m G. timeout 1 (expose_resource G L).
Qed.
Lemma specialization : ~ {root}.
Proof. exact (checked_0 {' '.join(parameters)} {rule}). Qed.
Goal True. idtac "TESPEC_CONDITIONAL_INSTANCE". exact I. Qed.
Print Assumptions specialization.
"""
    return ad._audited_program(_TACTICS, [lemma], 1)


def audit(log, rule, parameters):
    assumptions = ad._verified_assumptions(log, 1)
    _, instance = log.split("TESPEC_CONDITIONAL_INSTANCE\n")
    deps, flags = assumption_audit_from_output(instance.split("TESPEC_DECIDE_ASSUMPTIONS\n")[0])
    require(not flags and rule in deps and deps <= set(parameters) | {rule} | ad._ASSUMPTIONS.keys(),
            "untracked_specialization_dependency")
    return dict(universal_assumptions=assumptions, specialized_assumptions=sorted(deps))


def _scope(manifest, raw, attempt, names):
    """Only select hints from entries with the same declaration prefix."""
    prefix, _, _ = raw.partition(("Definition " + attempt["root"] + " ").encode())
    dependencies = tuple(
        (group, d["module"], d["sha256"], d.get("compiled_sha256"))
        for group in ("coq_dependencies", "generated_coq_dependencies", "runtime_dependencies")
        for d in manifest.get(group, ())
    )
    return (tuple(names), attempt["compiler_sha256"], manifest.get("qcip_root"),
            dependencies, sha256(prefix).digest())


def _candidates(manifest, raw, attempt, names, deadline, hint):
    if hint:
        yield hint
    compiler = {}
    index = paired_entry.Inspection(names=tuple(names)).compile(manifest, raw, deadline, compiler)
    require(compiler["sha256"] == attempt["compiler_sha256"], "changed_law_compiler")
    for proposal in list(dict.fromkeys(offers(index, names)))[:4]:
        if proposal != hint:
            yield proposal


def diagnose(case, attempt, deadline, *, hints=None):
    """Spend only unused time after all candidate entry checks have failed."""
    root = attempt["root"]
    manifest = case["vc"]
    require(ad._valid_roots([root]) and root == case["preconditions"][0]["goal"]
            and manifest["immutable_sha256"]["goal"] == attempt["goal_sha256"],
            "changed_law_context")
    raw = frozen_bytes(manifest["files"]["goal"], attempt["goal_sha256"])
    require(dict(goal_interface(raw.decode())).get("proof_of_" + root) == root,
            "unknown_entry_interface")
    names = heads(root_bodies(raw, [root])[root], attempt["outside"])
    if not names or len(names) > 6 or any(not re.fullmatch(QUALIFIED, n) for n in names):
        return
    if hints is None:
        hints = {}
    scope = _scope(manifest, raw, attempt, names)
    hint = hints.get(scope)
    for rule, parameters in _candidates(manifest, raw, attempt, names, deadline, hint):
        script = program(root, rule, parameters)
        compiler = {}
        try:
            log = ad._compile_original(
                manifest, None, raw, script, deadline, compiler_evidence=compiler,
                request=paired_entry.Original((root,), ()),
            )
            proof = audit(log, rule, parameters)
        except (subprocess.CalledProcessError, Unsupported):
            continue
        require(compiler["sha256"] == attempt["compiler_sha256"], "changed_law_compiler")
        if time.monotonic() > deadline:
            return
        hints[scope] = (rule, parameters)
        return dict(schema="tespec-resource-law/v1", conclusion="incompatible_under_imported_law",
                    rule=rule, parameters=list(parameters), program_sha256=_digest(script),
                    audit_sha256=_digest(log), **proof)


def explain(case, attempts, deadline, *, hints=None):
    if not attempts or attempts[0].get("candidate") != 0 or "preflight" not in attempts[0]:
        return
    # Allow for both the rule lookup and the checked application. All
    # diagnostics share the original admission deadline and earn no credit.
    end = min(time.monotonic() + 6, deadline)
    if end - time.monotonic() < 1:
        return
    try:
        result = diagnose(case, attempts[0], end, hints=hints)
        if result and time.monotonic() <= end:
            attempts[0]["resource_law"] = result
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, JobError,
            subprocess.SubprocessError):
        return
