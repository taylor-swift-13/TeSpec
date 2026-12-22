"""Index proof candidates by the symbols of the obligation, never by file or strategy.

The index is only a search heuristic. Every selected proof is compiled on
the unmodified goal, including the original hypotheses and assumption audit.
"""

import re

from .auto_definitions import frozen_bytes
from .certificates import strip_comments

_TACTICS = r"""
Lemma tespec_empty_interval {A: Type} (l: list A) i j :
 (j <= i)%Z -> sublist i j l = nil.
Proof.
 intro H. unfold sublist. apply skipn_all2.
 rewrite firstn_length. lia.
Qed.
Ltac open_conjunctions :=
 let rec step fuel :=
   lazymatch fuel with
   | O => idtac
   | S ?n => try match goal with
     | H : ?P |- _ =>
       let Q := eval hnf in P in
       lazymatch Q with
       | _ /\ _ => change Q in H; destruct H; step n
       end
     end
   end in step 24%nat.
Ltac rewrite_lengths :=
 repeat match goal with
 | H : Zlength ?xs = Zlength ?ys |- context[Zlength ?ys] =>
    is_var ys; is_ground xs; progress rewrite <- H; clear H
 | H : Zlength ?xs = Zlength ?ys |- context[Zlength ?xs] =>
    is_var xs; is_ground ys; progress rewrite H; clear H
 end.
Ltac use_imports := first [ assumption | reflexivity | lia | IMPORTS | fail ].
Ltac finish_leaf :=
 first [
        solve [repeat split; repeat rewrite tespec_empty_interval by lia;
               first [assumption|lia|reflexivity|constructor]] |
        solve [use_imports] | solve [split_index; first [reflexivity|lia|vm_compute; easy]]].
Ltac expand_target :=
 try left; intros; normalize_context;
 try solve [lazymatch goal with
   | |- naive_C_Rules.derivable1 _ (naive_C_Rules.andp (naive_C_Rules.coq_prop _) (naive_C_Rules.coq_prop _)) =>
     entailer!; split_index; vm_compute; easy
   end];
 open_conjunctions; normalize_context; repeat fixed_integer;
 repeat rewrite replace_Znth_Znth;
 try match goal with
 | |- naive_C_Rules.derivable1 (?F ?v) (@naive_C_Rules.exp ?T _) =>
     let t:=type of v in unify t T; Exists v
 end;
 entailer!; try solve [finish_leaf].
"""


def imported_tactics(manifest, raw, vc):
    """Only suggest lemmas from modules directly in scope in the frozen goal."""
    header = strip_comments(raw.decode()).split("Definition ", 1)[0]
    if "From SimpleC.Verification Require Import VCPrelude." not in header:
        return ""
    if not re.search(r"(?m)^Import naive_C_Rules\.\s*$", header):
        return ""
    direct = set(re.findall(r"(?m)^Require Import ([A-Za-z_][\w.]*)\.\s*$", header))
    if not direct:
        return ""
    names = set(
        re.findall(
            r"\b([a-zA-Z_]\w*)\s*[(]", vc.get("path", "") + " " + vc.get("goal", "")
        )
    )
    candidates = []
    for dep in manifest["coq_dependencies"] + manifest["runtime_dependencies"]:
        module = dep["module"]
        if module not in direct:
            continue
        data = frozen_bytes(dep.get("staged") or dep["source"], dep["sha256"])
        source = strip_comments(data.decode())
        # A module block needs a qualified name that a text index cannot infer.
        if re.search(r"(?m)^\s*Module\b", source):
            continue
        for command in re.split(r"\.(?=\s|$)", source):
            match = re.fullmatch(
                r"\s*(?:Theorem|Lemma|Corollary)\s+([A-Za-z_]\w*)\b(.*)",
                command,
                re.DOTALL,
            )
            if not match:
                continue
            conclusion = match[2].split("->")[-1].split(",")[-1]
            if set(re.findall(r"\b\w+\b", conclusion)) & names:
                candidates.append(module + "." + match[1])
    choices = " | ".join(
        "solve [eapply "
        + n
        + "; rewrite_lengths; first [assumption|reflexivity|lia|easy]]"
        for n in list(dict.fromkeys(candidates))[:28]
    )
    return _TACTICS.replace("IMPORTS", choices or "fail")
