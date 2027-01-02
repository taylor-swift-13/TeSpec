"""Check a conjunction against the local premises of one QCP branch.

The printer may give a second entailment after cancelling the common heap.
Only the shape selects this attempt. The proof still introduces that branch's
binders and checks every conjunct and the empty heap against the original VC.
"""
import re


_PURE = re.compile(r"\bTT\s*&&\s*emp\s*\|--\s*(?:“[^”]*”\s*&&\s*){2,}emp\s*\)*\s*$")


def eligible(body):
    """Prefer branches with several pure facts under a shared context."""
    if "TT" not in body:
        return False
    tail = body.rpartition(r"\/")[2]
    return "forall " in tail and bool(_PURE.search(tail))


TACTICS = r"""
Ltac fiber_atom :=
 first [eassumption | reflexivity | solve [lia]
       | solve [match goal with H : forall k:Z, _ -> _ |- _ => eapply H; lia end]
       | solve [progress repeat first [rewrite Zlength_app | rewrite Zlength_cons
                                      | rewrite Zlength_nil]; lia]].

(* Read a bounded hypothesis at the actual index, only after its domain
   proof succeeds. A singleton append contributes exactly one new index. *)
Ltac fiber_bound :=
 first [fiber_atom | instantiate_bounds].
Ltac fiber_list :=
 repeat match goal with H : Zlength ?xs = ?m |- context[Zlength ?xs] =>
   is_var m; progress rewrite H end;
 try solve [fiber_atom];
 intros; repeat match goal with H : _ /\ _ |- _ => destruct H end;
 repeat rewrite Z.sub_0_r;
 first [fiber_bound |
   lazymatch goal with |- context [Znth ?i (?xs ++ (?v::nil)) ?d] =>
      destruct (Z_lt_dec i (Zlength xs));
      [repeat rewrite app_Znth1 by lia; fiber_bound
      |repeat rewrite app_Znth2 by lia;
       replace (i - Zlength xs)%Z with 0%Z by lia;
       change (Znth 0 (v::nil) d) with v; fiber_bound]
   end].

(* Delay unfolding relations until a single missing consequence needs it.
   The other conjuncts retain the original relation for visible lemmas. *)
Ltac fiber_check side :=
 first [fiber_atom
       | solve [lazymatch goal with
          | |- context [Znth _ _ _] => fiber_list
          | |- context [Zlength _] => fiber_list
          end]
       | solve [apply_visible side]
       | solve [open_conjunctions_to 64%nat; first [assumption|lia]]].
Ltac fiber_fact := fiber_check fiber_atom.
Ltac compact_entail := pure_tail_with ltac:(idtac) ltac:(fiber_fact).
"""
