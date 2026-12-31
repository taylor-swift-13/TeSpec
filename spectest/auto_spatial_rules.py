"""Compose checked entailments from the goal's imported separation-logic library.

Rule text ranks suggestions. Matching and proofs use the actual theorem types.
Only qualified identifiers from the frozen import index enter the tactic.
"""

import re


def _head(expression):
    match = re.match(r"\s*([A-Za-z_]\w*)\b", expression)
    return match[1] if match else None


def _candidates(lemmas, source, target):
    """Look for a source view to expose, or compatible packing and join laws."""
    opening, packing, joining = [], [], []
    for name, statement in lemmas:
        if statement.count("|--") != 1 or "||" in statement or len(statement) > 8192:
            continue
        pre, post = statement.split("|--")
        # Avoid splitting QCP field selectors written with an arrow.
        pre = re.split(r"\s+->\s+", pre.partition(",")[2])[-1].strip()
        pred, result = _head(pre), _head(post)
        if result == "EX" and pred in source & target and "**" not in pre:
            opening.append(name)
        if result not in source or "**" in post or "**" not in pre:
            continue
        if "|->" in pre:
            packing.append(name)
        elif pre.count("**") == 1 and pred == result == _head(pre.split("**")[1]):
            joining.append(name)
    return opening, packing, joining


_COMMON = r"""
(* Propose witnesses from matching subterms and recheck the full frame. *)
Ltac resource_close :=
  repeat lazymatch goal with
  | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
  end;
  repeat match goal with
  | |- ?src |-- ?rhs =>
    match rhs with context [?p ?a ?x] =>
      is_evar x; is_ground a;
      let T := type of (p a x) in unify T Assertion;
      match src with context [p a ?v] => is_ground v; unify x v end
    end
  end;
  entailer!; first [eassumption | reflexivity | lia].
Ltac resource_open law :=
  lazymatch goal with |- _ |-- @naive_C_Rules.exp _ _ => idtac end;
  eapply derivable1_trans; [apply law; first [assumption | discriminate | lia]|];
  repeat lazymatch goal with
  | |- @naive_C_Rules.exp _ _ |-- _ => let u := fresh in Intros u
  end;
  resource_close.
"""

_JOIN = r"""
(* Try both atoms with one set of metavariables before asking sep_apply
   to rearrange the heap. No permutation or remainder is assumed. *)
Ltac resource_join law :=
  let rec specialize_rule t :=
    lazymatch type of t with
    | forall _, _ => let next := open_constr:(t _) in specialize_rule next
    | ?p ** ?q |-- _ =>
      match goal with |- ?src |-- _ =>
        match src with context [?f ?a] =>
          unify p (f a);
          match src with context [?g ?b] =>
            unify q (g b); is_ground t; sep_apply t
          end
        end
      end
    end in specialize_rule law.
Ltac resource_pack law :=
  sep_apply law;
  first [lazymatch goal with |- _ |-- _ => idtac end |
         solve [assumption | reflexivity | discriminate | lia]].
Ltac resource_steps action :=
  let rec go fuel :=
    lazymatch fuel with
    | S ?n => try (action; go n)
    | O => idtac
    end in go 8%nat.
Ltac resource_compose :=
  resource_steps ltac:(PACK);
  resource_steps ltac:(JOIN);
  repeat rewrite List.app_assoc;
  (* Delay the match until the bounded step. A missing list equation
     leaves the spatial composition available for the closing search. *)
  resource_steps ltac:(idtac; match goal with
  | H : _ = _ ++ _ |- _ => progress rewrite <- H
  end);
  first [solve [resource_close] |
         lazymatch goal with |- ?src |-- ?p =>
           let q := eval red in p in change (src |-- q)
         end; resource_close].
"""


def resource_tactics(lemmas, vc, hidden_model):
    """Select only rules that can consume visible predicates in the antecedent."""
    def symbols(field):
        return set(re.findall(r"\b([a-zA-Z_]\w*)\s*\(", vc.get(field, "")))

    source, target = symbols("path"), symbols("goal")
    opening, packing, joining = _candidates(lemmas, source, target)
    actions, support = [], ""
    if re.search(r"\bEX\s", vc.get("goal", "")):
        actions.extend(f"solve [resource_open {name}]" for name in opening[:4])
    if hidden_model and packing and joining and "store" in source:

        def choose(op, names):
            return "first [" + " | ".join(f"{op} {n}" for n in names[:4]) + "]"

        support = _JOIN.replace("PACK", choose("resource_pack", packing)).replace(
            "JOIN", choose("resource_join", joining)
        )
        actions.append("solve [resource_compose]")
    if not actions:
        return ""
    choices = " | ".join(actions)
    return _COMMON + support + r"""
Ltac imported_resource :=
  let attempt dummy := intros; normalize_context; first [ACTIONS] in
  lazymatch goal with
  | |- _ \/ _ => first [solve [right; attempt true] | left; attempt true]
  | _ => attempt true
  end.
""".replace("ACTIONS", choices)
