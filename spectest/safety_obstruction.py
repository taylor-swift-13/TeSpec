"""Strengthen a false native safety root with the entry heap and a signed range failure.

The operation is supplied by the independent source replay. Its operands are
rechecked in Rocq. The normalized safety root itself contains no expression.
"""

import re

from .auto_definitions import require
from .auto_root_witnesses import root_bodies


def entry_context(case, goal, root):
    """Extract binder order as a hint. Rocq instantiates the original proposition."""
    (pre,) = case["preconditions"]
    target = pre["goal"]
    require(
        pre["status"] == "SAT"
        and case["instance"]["entry_branch"] == 1
        and target == root.rsplit("_safety_wit_", 1)[0] + "_precondition_wit_1",
        "ambiguous original entry",
    )
    args, logical = case["arguments"], case["bindings"]
    require(not args.keys() & logical.keys(), "shadowed argument")
    body = root_bodies(goal, [target])[target]
    names = re.findall(r"(?m)^exists\s+\(([A-Za-z_]\w*)\s*:\s*Z\)\s*,", body)
    return dict(precondition=dict(root=target, binders=names), bindings=args | logical)


def overflow(operation):
    operands = operation["operands"]
    op = {("-", 1): "opp", ("+", 2): "add", ("-", 2): "sub", ("*", 2): "mul"}
    key = (operation["op"], len(operands))
    require(
        operation.keys() == {"op", "operands", "bits", "signed"}
        and operation["signed"] is True
        and type(operation["bits"]) is int
        and operation["bits"] == 32
        and key in op
        and isinstance(operands, list)
        and all(type(x) is int and x.bit_length() <= 32 for x in operands),
        "unsupported signed operation",
    )
    xs = [f"({x})" for x in operands]
    result = "Z." + op[key] + " " + " ".join(xs)
    return r" /\ ".join([f"fits {x}" for x in xs] + [f"~ fits ({result})"])


# Reassociate a longer sequence of stores using pointwise memory joins.
# The library's equality-based state associativity also uses extensionality.
GROW = r"""
Lemma grow (S X Y P : model -> Prop) :
  (forall h, P h -> (S ** X) h) ->
  forall h, (P ** Y) h -> (S ** (X ** Y)) h.
Proof.
  intros H h (p & y & [J [[A B] C]] & L & R).
  destruct (H p L) as (s & x & [K [[D E] F]] & U & V).
  destruct (Mem.mem_join_assoc2 K J) as (m & G & I).
  exists s, (@ConAssertion.mk_Lstate naive_C_Rules.sts m
    (fun i => ConAssertion.s_STS x i /\ ConAssertion.s_STS y i)
    (fun i => ConAssertion.s_token x i \/ ConAssertion.s_token y i)).
  split.
  - split; [exact I|]. split; [split|].
    + cbv in A, D |- *. intro i. specialize (A i); specialize (D i). tauto.
    + cbv in B, D, E |- *. intro i. specialize (B i); specialize (D i); specialize (E i). tauto.
    + cbv in C, F |- *. intro i. specialize (C i); specialize (F i). tauto.
  - split; [exact U|]. exists x,y. split; [|now split].
    split; [exact G|]. split; [split|]; cbv in B, D |- *; intro i;
      specialize (B i); specialize (D i); tauto.
Qed.
"""


def obstruction(root, cells, layout, stores, operation, precondition, bindings):
    target, names = precondition["root"], precondition["binders"]
    require(
        target == root.rsplit("_safety_wit_", 1)[0] + "_precondition_wit_1"
        and 0 < len(names) == len(bindings) <= 64
        and set(names) == bindings.keys()
        and all(type(x) is int and x.bit_length() <= 256 for x in bindings.values()),
        "unbound original entry",
    )
    size = len(layout)
    for name, (place, _, value) in zip(layout, cells[:size], strict=True):
        require(
            name == place and value == bindings[name.rsplit("_spec_", 1)[0]],
            "unmatched entry slot",
        )
    params = " ".join(f"a{i}" for i in range(size))
    concrete = " ".join(map(str, layout.values()))
    labels = " ".join(f'(&("{n}"))' for n in layout)
    slots = " ** ".join(stores[:size])
    fixed = " ** ".join(stores[size:]) or "emp"
    count = len(stores) - size
    split = (
        "destruct (unit_join s) as [e [U J0]]. exists s, e. exact (conj J0 (conj S U))."
        if not count
        else "exact S."
        if count == 1
        else f"revert S. generalize s. unfold footprint. do {count - 1} apply grow. auto."
    )
    values = [f"({bindings[n]})" for n in names]
    args = "nil"
    for v in reversed(values):
        args = f"(cons {v} {args})"
    return (
        (GROW if count > 1 else "")
        + rf"""
Ltac tespec_at P args :=
  lazymatch args with
  | @nil Z =>
    lazymatch P with ~ (?A |-- “ False ”) => exact A end
  | cons ?x ?xs =>
    lazymatch P with @ex Z ?F =>
      let Q := eval cbv beta in (F x) in tespec_at Q xs
    end
  end.

Definition observed : model -> Prop.
Proof.
  let P := eval unfold {target} in {target} in tespec_at P {args}.
Defined.

Lemma witnessed h : observed h -> {target}.
Proof.
  intro E. unfold {target}. exists {", ".join(values)}. intro H. exact (H h E).
Qed.

Lemma fixed_entry h : ({fixed}) h -> observed h.
Proof.
  intro F. unfold observed.
  cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop].
  repeat lazymatch goal with |- _ /\ _ => split end;
    first [exact F | vm_compute; congruence].
Qed.

Definition fits z := Int.min_signed <= z <= Int.max_signed.
Definition overflow := {overflow(operation)}.

Lemma checked_0 : forall {params}, layout {params} ->
  overflow /\ {target} /\
  exists s own local, footprint {params} s /\ join local own s /\
    ({slots}) local /\ observed own.
Proof.
  intros {params} HL. unfold layout in HL.
  repeat match goal with E : _ /\ _ |- _ => destruct E end.
  assert (heap_sat : exists s, footprint {params} s).
  {{ unfold footprint. unshelve (eexists; make_heap); separate. }}
  destruct heap_sat as [s S].
  assert (P : (({slots}) ** ({fixed})) s). {{ {split} }}
  destruct P as (l & o & J & L & E). apply fixed_entry in E.
  split; [vm_compute; intuition congruence|].
  split; [exact (witnessed o E)|]. exists s, o, l. exact (conj S (conj J (conj L E))).
Qed.

Lemma checked_1 : layout {concrete} /\ ~ (footprint {concrete} |-- “ False ”).
Proof.
  assert (L:layout {concrete}) by
    (vm_compute; repeat split; first [congruence | left; congruence | right; congruence]).
  split; [exact L | intro F].
  destruct (checked_0 {concrete} L) as (_ & _ & s & o & l & H & _).
  exact (F s H).
Qed.

Lemma checked_2 : ({root} <-> (footprint {labels} |-- “ False ”)) /\
  (layout {labels} -> ~ {root}).
Proof.
  assert (D : {root} -> (footprint {labels} |-- “ False ”)).
  {{ unfold {root}. intro H. repeat destruct H as [H|H]; exact H. }}
  split.
  - split; [exact D|]. unfold {root}. intro H. repeat left. exact H.
  - intros L H. destruct (checked_0 {labels} L) as (_ & _ & s & o & l & E & _).
    exact (D H s E).
Qed.
"""
    )
