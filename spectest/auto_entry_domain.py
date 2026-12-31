"""Refute all logical inputs compatible with an observed typed array.

Refuting one candidate does not exclude another binding. Check a second,
weaker formula that drops With equalities and requires only agreement on
slots common to both spans, leaving unobserved suffixes arbitrary.
"""

import re
from string import Template

from .auto_decide import (
    _TACTICS,
    _audited_program,
    check_original_decision,
    frozen_bytes,
)
from .auto_entry_decide import _ENTRY_TACTICS, GROUND_REFUTATION
from .concrete_memory import _WIDTH
from .paired_entry import admission

_ARRAY = {"char": "Char", "short": "Short", "int": "Int", "long long": "Int64"}

_DOMAIN = r"""
Ltac observed_clause body keep drop :=
  lazymatch body with
  | naive_C_Rules.andp (naive_C_Rules.coq_prop ?P) ?tail =>
    lazymatch keep with
    | S ?n => let Q := observed_clause tail n drop in constr:(Coq.Init.Logic.and P Q)
    | O =>
      lazymatch drop with
      | S ?n => lazymatch P with
                | @Coq.Init.Logic.eq _ _ _ => observed_clause tail O n
                end
      | O => let Q := observed_clause tail O O in constr:(Coq.Init.Logic.and P Q)
      end
    end
  | naive_C_Rules.$ARRAY.full ?p ?n ?xs =>
    lazymatch keep with O =>
      lazymatch drop with O =>
        constr:(ObservedWords.compatible_span p $ADDRESS $WIDTH xs $WORD)
      end
    end
  end.

Ltac right_group p :=
  lazymatch p with
  | naive_C_Rules.andp (naive_C_Rules.andp ?x ?y) ?z =>
    right_group constr:(naive_C_Rules.andp x (naive_C_Rules.andp y z))
  | _ => constr:(p)
  end.

Ltac observed_entry r :=
  lazymatch r with
  | @Coq.Init.Logic.ex ?A ?k =>
    let v := fresh "w" in refine (@Coq.Init.Logic.ex A _); intro v;
    let t := eval cbv beta in (k v) in observed_entry t
  | Coq.Init.Logic.not (naive_C_Rules.derivable1 ?p (naive_C_Rules.coq_prop Coq.Init.Logic.False)) =>
    let q := right_group p in
    let Q := observed_clause q $KEEP%nat $DROP%nat in exact Q
  end.

Ltac recover_word H :=
  apply ObservedWords.compatible_readback in H;
  lazymatch type of H with
  | ObservedWords.read_agreement (?xs ++ ?stop :: nil)%list ?ys =>
    is_var xs; is_ground stop;
    match ys with context C [(stop :: ?tail)%list] =>
      let data := context C [(@nil Z)] in
      let E := fresh in
      assert (E : xs = data) by
        (apply (ObservedWords.delimited_readback stop _ _ tail);
          [exact H
          |eapply ObservedWords.avoid_by_index; rewrite <- Zlength_correct; eassumption
          |vm_compute; intuition discriminate]);
      subst xs
    end
  | ObservedWords.read_agreement ?xs ?ys =>
    is_var xs;
    let E := fresh in
    assert (E : xs = ys) by
      (apply ObservedWords.same_count_readback;
        [exact H|rewrite !Zlength_correct in *; cbn [List.length]; lia]);
    subst xs
  end.

Lemma checked_0 : Coq.Init.Logic.and (Coq.Init.Logic.not $ROOT)
  (Coq.Init.Logic.not ltac:(let r := eval unfold $ROOT in $ROOT in observed_entry r)).
Proof.
  split; [unfold $ROOT; timeout 4 refute_entry|].
  let h := fresh in intro h;
  repeat lazymatch type of h with ex _ => let x := fresh in destruct h as [x h] end.
  normalize_context.
  match goal with H : ObservedWords.compatible_span _ _ _ _ _ |- _ => recover_word H end.
  match goal with H : _ |- False => solve [refute_ground_atom H] end.
Qed.
"""


def _integer(value):
    """Quote data independently of the source library's notation scopes."""
    ns = "Coq.Numbers.BinNums."
    if not value:
        return ns + "Z0"
    term = ns + "xH"
    for bit in bin(abs(value))[3:]:
        term = f"({ns}{'xI' if bit == '1' else 'xO'} {term})"
    return f"({ns}{'Zpos' if value > 0 else 'Zneg'} {term})"


def _quote_word(values):
    z = "Coq.Numbers.BinNums.Z"
    term = f"(@Coq.Init.Datatypes.nil {z})"
    for value in reversed(values):
        term = f"(@Coq.Init.Datatypes.cons {z} {_integer(value)} {term})"
    return term


def _shape(case, memory):
    """Accept only a direct array view with QCP's checked binding prefix."""
    args, slots = case["arguments"], case["bindings"]
    if (
        not slots
        or not args
        or set(case["generated_inputs"]) != slots.keys()
        or case["memory_search"].get("fixed") is not True
        or args.keys() & slots.keys()
        or case.get("type_bindings")
        or case.get("entry_scope")
        or not memory
        or not memory.fixed
        or memory.bits != case["target_layout"]["architecture_bits"]
        or memory.lvalues
        or not 1 <= len(memory.cells) <= 128
        or case["memory_search"]["plan"]["cells"] != memory.snapshot()
    ):
        return
    base = min(memory.cells)
    tag = memory.cells[base][0]
    ty = tag.removeprefix("unsigned ")
    if ty not in _ARRAY or base not in args.values():
        return
    word = []
    for i, (addr, (kind, value)) in enumerate(sorted(memory.cells.items())):
        if addr != base + i * _WIDTH[ty] or kind != tag or type(value) is not int:
            return
        word.append(value)
    array = ("U" if tag != ty else "") + _ARRAY[ty] + "Array"
    (pre,) = case["preconditions"]
    root = pre["goal"]
    if pre["status"] != "UNKNOWN" or not re.fullmatch(r"[A-Za-z_]\w*", root):
        return
    vc = case["vc"]
    source = frozen_bytes(vc["files"]["goal"], vc["immutable_sha256"]["goal"]).decode()
    _, sep, clause = source.partition(f"\nDefinition {root} :=")
    if not sep:
        return
    header, sep, clause = clause.partition("~ ((")
    names = re.findall(r"(?m)^exists \((\w+): ", header)
    if (
        not sep
        or len(names) != len(args) + len(slots)
        or set(names) != args.keys() | slots.keys()
    ):
        return
    facts = [v.strip() for v in clause.split("|--", 1)[0].split("&&")]
    if len(facts) <= len(names) or not facts[-1].startswith(f"({array}.full "):
        return
    seen = set()
    for i, atom in enumerate(facts[: len(names)]):
        eq = re.fullmatch(r"“ \((\w+) = ([^“”]+)\) ”", atom)
        if not eq or eq[1] in seen or eq[1] not in (args if i < len(args) else slots):
            return
        seen.add(eq[1])
        if i < len(args) and eq[2] != str(args[eq[1]]):
            return
    return array, base, word, _WIDTH[ty]


def build_input_program(array, address, word, width, nargs, nbindings, roots):
    """Build the same two claims for admission and independent replay."""
    program = Template(_DOMAIN).substitute(
        ARRAY=array,
        ADDRESS=_integer(address),
        WIDTH=_integer(width),
        WORD=_quote_word(word),
        ROOT=roots[0],
        KEEP=nargs,
        DROP=nbindings,
    )
    tactics = (
        "\nRequire Import GroundIntervals GroundRelations ObservedWords.\n"
        + _TACTICS
        + _ENTRY_TACTICS
        + GROUND_REFUTATION
    )
    return _audited_program(tactics, [program], 1)


@admission()
def refute_input(case, memory, deadline):
    shape = _shape(case, memory)
    if shape is None:
        return
    array, address, word, width = shape
    root = case["preconditions"][0]["goal"]

    def build(roots):
        return build_input_program(
            array,
            address,
            word,
            width,
            len(case["arguments"]),
            len(case["bindings"]),
            roots,
        )

    record = {
        "check_mode": "exact",
        "layout": case["target_layout"],
        "vc": {"proof_roots": [root]},
    }
    evidence = check_original_decision(case, record, deadline, build)
    return {
        **evidence,
        "status": "UNSAT",
        "entry_decision": "UNSAT",
        "reason": "no_compatible_word",
        "targets": ["proof_of_" + root],
        "observation": {"array": array, "base": address, "count": len(memory.cells)},
    }
