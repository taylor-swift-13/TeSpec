"""Construct one concrete QCP heap invalidating a typed first access.

This module accepts a 32-bit capture after entry and lexical scope checks.
It makes no assertion about reaching the operation or the function's result.
"""

from pathlib import Path

from .auto_decide import _audited_program
from .auto_safety import RULES

THEORY = Path(__file__).with_name("AccessReplay.v")

_SPLIT = Path(__file__).with_name("AccessSplit.v")
_TYPES = {"int": "int", "unsigned int": "uint", "ptr": "ptr"}
_CAUSES = ("Foreign", "Uninitialized", "Missing")

EXTRA = r"""
Import AccessReplay.

Lemma raw_byte p : store_byte_noninit p (wrap (Mem.single_Noninit_mem p)).
Proof. split; [reflexivity|]. split; [reflexivity|]. left; reflexivity. Qed.

Lemma raw_word p : CommonAssertion.isvalidptr_int p ->
  undef_store_int p
    (wrap (Mem.merge (Mem.single_Noninit_mem p)
      (Mem.merge (Mem.single_Noninit_mem (p+1))
        (Mem.merge (Mem.single_Noninit_mem (p+2)) (Mem.single_Noninit_mem (p+3)))))).
Proof.
  intro H. split; [exact H|].
  unfold store_4byte_noninit.
  repeat first [apply raw_byte | eapply combine; [shelve | | ]].
  Unshelve. all: unfold Mem.single_Noninit_mem; separate.
Qed.

Ltac frame :=
  lazymatch goal with
  | |- naive_C_Rules.emp _ => apply ConAssertion.empty_state_is_empty
  | |- naive_C_Rules.sepcon _ _ _ => eapply combine; [shelve | frame | frame]
  | |- _ => first [apply raw_word; vm_compute; repeat split; congruence | make_heap]
  end.
Ltac confirm :=
  first [apply empty_entry | apply uninitialized_entry];
  [unfold word; auto|];
  eexists; split; [frame | vm_compute; congruence].
Ltac apart :=
  cbv beta delta [Mem.disjoint Mem.merge Mem.single_byte_mem Mem.single_Noninit_mem];
  let i := fresh in intro i;
  repeat lazymatch goal with
  | |- context [Mem.addr_eqb i ?p] =>
    let H := fresh in destruct (Mem.addr_eqb i p) eqn:H;
    [apply Mem.addr_eqb_eq in H; subst i; vm_compute; exact I |]
  | _ => exact I
  end.
"""

_TACTICS = r"""
Import AccessSplit.
Ltac build_counterexample why :=
  eapply (exhibit why); [unfold word; auto | intros; congruence | ];
  eexists;
  eapply combine; [shelve | eapply combine; [shelve | | ] | ];
  (split; [frame | vm_compute; first [exact I | congruence]]).
"""


def _check(test, message):
    if not test:
        raise ValueError(message)


def _word(item):
    _check(type(item) is dict, "expected a concrete word")
    t, p = item.get("type"), item.get("address")
    _check(type(t) is str and t in _TYPES, "unsupported QCP word")
    _check(
        type(p) is int and 0 <= p <= 2**32 - 4 and p % 4 == 0, "invalid word address"
    )
    return _TYPES[t], p


def _footprint(cells, occupied):
    terms = []
    for cell in cells:
        tag, p = _word(cell)
        _check(
            p and p not in occupied and "value" in cell, "null or overlapping storage"
        )
        value = cell["value"]
        low = -(2**31) if tag == "int" else 0
        _check(
            value is None or type(value) is int and low <= value < low + 2**32,
            "unrepresentable word",
        )
        occupied[p] = (tag, value)
        terms.append(
            f"undef_store_{tag} {p}" if value is None else f"store_{tag} {p} ({value})"
        )
    return "(" + " ** ".join(terms) + ")" if terms else "emp"


def realization_claim(private, slots, frame, operation):
    """Return a cause and a closed Rocq proposition using a fixed vocabulary."""
    t, p = _word(operation)
    op, why = operation.get("op"), operation.get("kind")
    _check(t in ("int", "uint") and op in ("read", "write"), "unsupported access")
    _check(type(why) is str and why in _CAUSES, "unknown obstruction")
    _check(
        all(type(xs) is list for xs in (private, slots, frame))
        and len(private) + len(slots) + len(frame) <= 16,
        "access layout",
    )
    occupied = {}
    own = _footprint(private, occupied)
    owned = occupied.get(p)
    stack = _footprint(slots, occupied)
    in_scope = p in occupied
    caller = _footprint(frame, occupied)
    if why == "Uninitialized":
        _check(op == "read" and owned == (t, None), "missing uninitialized byte")
    elif why == "Foreign":
        _check(
            not in_scope
            and p in occupied
            and occupied[p][0] == t
            and (op == "write" or occupied[p][1] is not None),
            "missing foreign word",
        )
    else:
        _check(p not in occupied, "supplied address")
    load = "true" if op == "read" else "false"
    return why, f"interrupted {load} FET_{t} {p} {own} {stack} {caller}"


def realization_program(cases):
    """Compile complete obligations together. Audit one root per case."""
    lemmas = []
    for i, replay in enumerate(cases):
        # Independent of JSON object ordering. Separation is commutative,
        # but the proof program and its hash must be reproducible.
        slots = sorted(replay["slots"].values(), key=lambda s: s["address"])
        why, goal = realization_claim(
            replay["private"], slots, replay["frame"], replay["operation"]
        )
        lemmas.append(
            f"Lemma checked_{i} : {goal}.\n"
            f"Proof. build_counterexample {why}. Unshelve. all: apart. Qed.\n"
        )
    _check(lemmas, "no first-access witnesses")
    theory = THEORY.read_text() + "\n" + _SPLIT.read_text() + "\n"
    return theory + _audited_program(RULES + EXTRA + _TACTICS, lemmas, len(lemmas))
