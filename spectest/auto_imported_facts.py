"""Index proof candidates by the symbols of the obligation, never by file or strategy.

The index is only a search heuristic. Every selected proof is compiled on
the unmodified goal, including the original hypotheses and assumption audit.
"""

import re
from functools import lru_cache

from .auto_definitions import frozen_bytes
from .auto_induction import induction_tactics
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
Ltac expand_simple :=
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


@lru_cache(maxsize=16)
def _module_index(data):
    """Share syntax only. The caller authenticates the bytes for every VC."""
    source = strip_comments(data.decode())
    # A module block needs a qualified name that a text index cannot infer.
    if re.search(r"(?m)^\s*Module\b", source):
        return {}, ()

    def symbols(text):
        return frozenset(re.findall(r"\b\w+\b", text))

    definitions = {
        name: symbols(body)
        for name, body in re.findall(
            r"(?ms)^\s*(?:Definition|Fixpoint)\s+([A-Za-z_]\w*)\b[^.]*?:=(.*?)\.(?=\s|$)",
            source,
        )
    }
    dependencies = {key: names & definitions.keys() for key, names in definitions.items()}
    lemmas = []
    for command in re.split(r"\.(?=\s|$)", source):
        match = re.fullmatch(
            r"\s*(?:Theorem|Lemma|Corollary)\s+([A-Za-z_]\w*'*)(?=\s|:)(.*)",
            command,
            re.DOTALL,
        )
        if match:
            name, statement = match.groups()
            conclusion = statement.split("->")[-1].split(",")[-1]
            lemmas.append((name, statement, symbols(statement), symbols(conclusion)))
    return dependencies, tuple(lemmas)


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
    steps = []
    for dep in manifest["coq_dependencies"] + manifest["runtime_dependencies"]:
        module = dep["module"]
        if module not in direct:
            continue
        data = frozen_bytes(dep.get("staged") or dep["source"], dep["sha256"])
        dependencies, lemmas = _module_index(data)
        # One delta step may expose another local relation in a conjunct.
        visible = set(names)
        for name in names & dependencies.keys():
            visible.update(dependencies[name])
        for name, statement, symbols, conclusion in lemmas:
            qualified = module + "." + name
            if symbols & visible:
                steps.append((qualified, statement))
            if conclusion & names:
                candidates.append(qualified)
    choices = " | ".join(
        "solve [eapply "
        + n
        + "; rewrite_lengths; first [assumption|reflexivity|lia|easy]]"
        for n in list(dict.fromkeys(candidates))[:28]
    )
    return (
        _TACTICS.replace("IMPORTS", choices or "fail")
        + induction_tactics(steps, names)
        + "Ltac expand_target := first [solve [timeout 2 induction_step] | expand_simple].\n"
    )
