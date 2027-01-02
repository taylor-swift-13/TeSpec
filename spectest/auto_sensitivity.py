"""Find a missing semantic dependency of an open batch of original VCs.

Search for one total interpretation validating every root and, for each
root, a neighbour changing one symbol that falsifies it. SMT proposes
integers only. Rocq must validate both directions on the original roots,
including all disjuncts, heaps and existential binders. No verdict credit.
"""

import operator
import re
import subprocess
import time
from hashlib import sha256

import z3

from . import auto_safety as safety
from .auto_abstract_context import prepare
from .auto_decide import _audited_program
from .auto_definitions import ID, require, split_operator, unparen
from .auto_projection import frozen_goal
from .core import JobError
from .goal_module import root_bodies
from .heap_encoding import CONSTANTS
from .rocq_predicates import _application_parts

_SLOT = re.compile(r'&\s*\(\s*"([A-Za-z_]\w*)"\s*\)', re.ASCII)
_OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul,
        "=": operator.eq, "<>": operator.ne, "<": operator.lt, ">": operator.gt,
        "<=": operator.le, ">=": operator.ge}


def _term(text, env, functions):
    text = unparen(text)
    if text in env:
        return env[text]
    if text in CONSTANTS or re.fullmatch(r"-?\d{1,40}", text):
        return z3.IntVal(CONSTANTS.get(text, text), ctx=next(iter(functions.values())).ctx)
    parts = _application_parts(text)
    if parts and parts[0] in functions:
        # All applications share the SAME result, even across different VCs.
        return functions[parts[0]]
    a, op, b = parts
    x, y = _term(a, env, functions), _term(b, env, functions)
    if op in ("÷", "%"):
        require(z3.is_int_value(y) and y.as_long() > 0, "symbolic divisor")
        div = z3.If(x >= 0, x / y, -((-x) / y))
        return div if op == "÷" else x - div * y
    return _OPS[op](x, y)


def _branch(text, functions, tag, positive):
    head, conclusion = unparen(text).split("|--")
    if head.startswith("forall "):
        header, heap = split_operator(head[7:], ",")
    else:
        header, heap = "", head
    env, guards = {}, []
    ctx = next(iter(functions.values())).ctx
    for binder in _application_parts(header) if header else ():
        key, value = map(str.strip, unparen(binder).split(":", 1))
        if value == "Z":
            require(not guards and key not in env, "binder order")
            env[key] = z3.Int(tag + key, ctx=ctx)
        else:
            guards.append(_term(value, env, functions))
    rhs = conclusion.strip()
    ex = {}
    if rhs.startswith("EX "):
        binders, rhs = split_operator(rhs[3:], ",")
        for binder in _application_parts(binders):
            key, value = map(str.strip, unparen(binder).split(":", 1))
            require(value == "Z" and key not in env, "witness type")
            ex[key] = z3.Int(tag + key, ctx=ctx)
    clauses = re.findall("“([^”]+)”", rhs)
    require(clauses and "||" not in rhs, "nonconjunctive conclusion")
    post = z3.And(*(_term(c, env | ex, functions) for c in clauses))
    if ex:
        post = z3.Exists(list(ex.values()), post)
    if positive:
        # A sufficient condition independent of the antecedent heap.
        claim = z3.Implies(z3.And(*guards), post) if guards else post
        return z3.ForAll(list(env.values()), claim) if env else claim
    for payload in re.findall(r"# Int\s*\|->\s*([^\n]+)\)\s*$", heap, re.M):
        n = _term(payload, env, functions)
        guards += [n >= CONSTANTS["INT_MIN"], n <= CONSTANTS["INT_MAX"]]
    return z3.And(*guards, z3.Not(post)), env


def propose(bodies, signatures, timeout_ms):
    """Jointly select a baseline, changed coordinates and universal instances."""
    require(0 < len(bodies) <= 32 and 0 < len(signatures) <= 8
            and all(set(t.split(" -> ")) == {"Coq.Numbers.BinNums.Z"}
                    for t in signatures.values()), "integer signatures only")
    # Keep the two arms independent of each other's allocation order.
    ctx = z3.Context()
    solver = z3.Solver(ctx=ctx)
    solver.set(timeout=timeout_ms)
    base = {key: z3.Int("base:" + key, ctx=ctx) for key in signatures}
    samples = {}
    for i, (name, body) in enumerate(bodies.items()):
        require(len(body) < 32768 and body.count(r"\/") < 8, "root size")
        neg = {key: z3.Int(f"other:{i}:" + key, ctx=ctx) for key in signatures}
        solver.add(z3.PbEq([(neg[k] != v, 1) for k, v in base.items()], 1))
        alternatives, instances = [], []
        arms = unparen(body).split(r"\/")
        if len(arms) == 2 and arms[0].strip() == arms[1].strip():
            arms = arms[:1]
        for j, arm in enumerate(arms):
            tag = f"{i}:{j}:"
            alternatives.append(_branch(arm, base, tag, True))
            bad, env = _branch(arm, neg, tag, False)
            solver.add(bad)
            instances.append(env)
        solver.add(z3.Or(*alternatives))
        samples[name] = neg, instances
    # Prefer a single coordinate for the whole batch. With independent
    # obligations different symbols may be indispensable.
    shared = z3.Or(*(z3.And(*(other[k] != base[k] for other, _ in samples.values()))
                     for k in signatures))
    if solver.check(shared) != z3.sat:
        require(solver.check() == z3.sat, "no joint interpretation")
    model = solver.model()

    def values(symbols):
        return {k: model.eval(v, model_completion=True).as_long() for k, v in symbols.items()}

    baseline = values(base)
    results = {}
    for name, (other, args) in samples.items():
        change, = [(k, v) for k, v in values(other).items() if v != baseline[k]]
        results[name] = {"change": dict([change]), "instances": list(map(values, args))}
    return baseline, results


_RULES = r"""
Lemma reject_duplicate (P:Prop) : ~ P -> ~ (P \/ P).
Proof. intuition. Qed.

Ltac model_holds :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.exp];
  repeat (intros; subst; repeat match goal with H : _ /\ _ |- _ => destruct H end;
    first [assumption | reflexivity | exact I | solve [congruence] | lia |
           left | split | exists 0%Z]).

Ltac violated H :=
  cbv beta iota zeta delta
    [naive_C_Rules.andp naive_C_Rules.exp naive_C_Rules.coq_prop] in H;
  let rec visit E :=
    lazymatch type of E with
    | exists _, _ => let k := fresh in destruct E as [k E]; visit E
    | _ /\ _ => let J := fresh in destruct E as [J E]; first [visit J | visit E]
    | _ => vm_compute in E; congruence
    end in first [solve [visit H] | lia].

Ltac reject H :=
  repeat lazymatch type of H with
  | forall _ : _, _ => specialize (H ltac:(first [reflexivity | vm_compute; congruence | lia]))
  end;
  lazymatch type of H with
  | naive_C_Rules.derivable1 (naive_C_Rules.andp naive_C_Rules.truep _) _ =>
    specialize (H (@SimpleC.SL.ConAssertion.empty_state naive_C_Rules.sts)
        (Coq.Init.Logic.conj Coq.Init.Logic.I
        (@SimpleC.SL.ConAssertion.empty_state_is_empty naive_C_Rules.sts)));
    violated H
  | naive_C_Rules.derivable1 ?A _ =>
    let K := fresh in
    assert (K: ~ (A |-- “ False ”)) by
      (let J := fresh in intro J; unshelve (eapply J; make_heap); separate);
    apply K; intros s P; specialize (H s P); violated H
  end.
"""


def _refute(args):
    first, *rest = args
    values = " ".join(f"({n})%Z" for n in first.values())
    step = (f"specialize (HH {values}); " if values else "") + "reject HH"
    if rest:
        return f"destruct HH as [HH|HH]; [{step} | {_refute(rest)}]"
    return step


def program(bodies, signatures, baseline, results):
    """Abstract stack labels in the actual terms, then check conversion back."""
    names = sorted(set(_SLOT.findall(" ".join(bodies.values()))))
    require(len(names) <= 12, "stack budget")
    params, labels, witness, concrete, bounds = safety.stack_layout(names)
    rules = "End TeSpecAbstract.\n" + safety.RULES.split("Module TeSpecAutoDecide.")[1] + _RULES
    definitions, proofs, views, goals = [], [], [], []
    if names:
        definitions.append(f"Definition layout ({params} : Z) := {bounds}.")
    for i, (root, body) in enumerate(bodies.items()):
        require(re.fullmatch(ID, root), "root identifier")
        used = [k for k in signatures if re.search(rf"\b{k}\b", body)]
        require(used, "no external binder")

        def instance(env):
            args = [f"(fun {'_ ' * signatures[k].count(' -> ')}=> ({env[k]})%Z)" for k in used]
            return f"(@{root} {' '.join(args)})"

        sample = results[root]
        good, bad = instance(baseline), instance(baseline | sample["change"])
        goal = rf"({good} /\ ~ {bad})"
        goals.append(goal)
        if names:
            # No reconstruction of the heap formula. The kernel checks the
            # resulting lambda at the printer's own address expressions.
            definitions.append(f"""Definition view{i} ({params} : Z) : Prop := ltac:(
  let p := eval unfold {root} in {goal} in
  let q := eval pattern {', '.join(labels.split())} in p in
  lazymatch q with ?F {'_ ' * len(names)}=> exact (F {params}) end).""")
            views.append(f"view{i} {params}")
            unfold = f"view{i}"
        else:
            unfold = root
        reduce = "apply reject_duplicate; " if (
            len(sample["instances"]) == 1 and r"\/" in body) else ""
        proofs.append(f"unfold {unfold}; cbv beta; split; [model_holds | {reduce}intro HH; "
                      + _refute(sample["instances"]) + "]")
    join = r" /\ ".join
    proof = proofs[-1]
    for step in reversed(proofs[:-1]):
        proof = f"split; [{step} | {proof}]"
    if names:
        statements = rf"""
Lemma checked_0 : layout {concrete} /\
  (forall {params}, layout {params} -> {join(views)}).
Proof.
  split; [vm_compute; repeat split; first [congruence | left; congruence | right; congruence]|].
  intros {params} HL. unfold layout in HL.
  repeat match goal with E : _ /\ _ |- _ => destruct E end.
  {proof}.
Qed.
Lemma checked_1 : layout {labels} -> {join(goals)}.
Proof. exact ((proj2 checked_0) {labels}). Qed.
"""
    else:
        statements = f"\nLemma checked_0 : {join(goals)}.\nProof. {proof}. Qed.\n"
    count = 2 if names else 1
    source = _audited_program(rules, ["\n".join(definitions), statements], count)
    return source, count, [safety.PARAMETER] if names else [], witness


def diagnose(case, deadline):
    """Attach evidence only to the exact still-open parent roots of this run."""
    route = case["auto_route"]
    owners = route["proof_root_vc_indices"]
    roots = {}
    for index, record in enumerate(case["vc_results"]):
        if record["status"] != "UNKNOWN":
            continue
        require(record.get("proof_roots"), "unmapped obligation")
        for name in record["proof_roots"]:
            require(name not in roots and owners["proof_of_" + name] == index, "root owner")
            roots[name] = index
    require(roots and len(roots) <= 32, "root count")
    raw = frozen_goal(case, case["target_layout"])
    digest = sha256(raw).hexdigest()
    require(route["original_goal_sha256"] == digest, "goal identity")
    prefix, context = prepare(case, raw, roots)
    bodies = root_bodies(raw, roots)
    require(bodies.keys() == roots.keys(), "incomplete parent batch")
    budget = min(500, int(450 * (deadline - time.monotonic())))
    require(budget > 0, "diagnostic timeout")
    signatures = context["signatures"]
    base, samples = propose(bodies, signatures, budget)
    suffix, count, assumptions, layout = program(bodies, signatures, base, samples)
    proof = safety._verify(case["vc"], prefix, suffix, count, assumptions, deadline)
    return dict(schema="tespec-interpretation-pairs/v1", original_goal_sha256=digest,
                context=context, owners=roots, constant_results=base, alternatives=samples,
                disjoint_stack_words=layout, proof=proof)


def audit(report, deadline):
    """Use remaining diagnostic time. A failed search says nothing about independence."""
    for case in report["results"]:
        case.pop("interpretation_evidence", None)
        if (case["status"] != "UNKNOWN" or not case.get("auto_route", {}).get("original_goal_sha256")
                or time.monotonic() >= deadline):
            continue
        try:
            case["interpretation_evidence"] = diagnose(case, deadline)
        except (JobError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError,
                RecursionError, OverflowError, subprocess.SubprocessError, z3.Z3Exception):
            continue
