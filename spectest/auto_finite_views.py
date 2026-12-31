"""Reduce quantified index relations over lists of known extent.

Keep the elements symbolic. Only the index domain is enumerated. A missed
specialization loses a proof candidate, while a case split in a conclusion
must prove coverage in the current context.
"""

import re

from .auto_root_witnesses import root_bodies

# Trigger the extra search for relations between two quantified indices.
# Unary guards and ground accesses already have cheaper proof routes.
_INTEGER_LIST = re.compile(r":\s*\(?@?list\s+Z\b")
_INDEX_PAIR = re.compile(
    r"\bforall\s+\(\s*\w+\s*:\s*Z\s*\)\s*,\s*forall\s+\(\s*\w+\s*:\s*Z\s*\)"
    r"|\bforall\s+\(?\s*\w+\s+\w+\s*:\s*Z\s*\)?\s*,"
)


def finite_views(raw, roots, bodies=None):
    if b"VCPrelude" not in raw or b"Znth" not in raw or b"Zlength" not in raw:
        return "", set()
    candidates = set()
    for name, body in (bodies or root_bodies(raw, roots)).items():
        _, _, target = body.partition("|--")
        if "EX " not in target and "Znth" not in target:
            continue
        if ("Zlength" in body and "Znth" in body
                and _INTEGER_LIST.search(body) and _INDEX_PAIR.search(body)):
            candidates.add(name)
    return (_TACTICS if candidates else ""), candidates


def try_finite(search):
    return f"first [solve [timeout 4 finite_view] | {search}]"


_TACTICS = r"""
Lemma finite_right (P Q R : model -> Prop) : (P |-- R) -> (P |-- Q || R).
Proof. intros H m Hp. right. exact (H m Hp). Qed.

(* Prefer ground equalities to symbolic aliases. The payload of a resource
   and the initial binders are candidate witnesses for preserved views. *)
Ltac finite_frame :=
  try lazymatch goal with |- _ \/ _ => right end;
  intros;
  repeat match goal with
  | H : ?x = ?v |- _ => is_var x; is_ground v; rewrite H in *; clear H x
  end;
  normalize_context; try apply finite_right;
  repeat lazymatch goal with
  | |- naive_C_Rules.derivable1 ?L (@naive_C_Rules.exp ?T _) =>
    first [ match L with context[?p ?a ?b ?xs] =>
              let t := type of xs in constr_eq t T; Exists xs
            end
          | match reverse goal with x : T |- _ => Exists x end ]
  end;
  entailer!.

(* Exact length rules out both a short prefix and a nonempty tail. *)
Ltac finite_spine l H n :=
  let x := fresh in let xs := fresh in
  lazymatch n with
  | O => destruct l as [ | x xs ];
      [ idtac
      | pose proof (Zlength_nonneg xs); repeat rewrite Zlength_cons in H; lia ]
  | S ?prev => destruct l as [ | x xs ];
      [ repeat rewrite Zlength_cons in H; rewrite Zlength_nil in H; lia
      | finite_spine xs H prev ]
  end.

Ltac each_index n k :=
  let rec go r :=
    lazymatch r with
    | O => idtac
    | S ?prev => let z := eval vm_compute in (Z.of_nat prev) in k z; go prev
    end in go n.

Ltac specialize_indices n :=
  let step t := try (let U := fresh in
    pose proof (t ltac:(repeat split; reflected)) as U) in
  repeat match goal with
  | H : forall _ _ : Z, _ -> _ |- _ =>
    each_index n ltac:(fun i => each_index n ltac:(fun j => step (H i j)));
    clear H
  | H : forall _ : Z, _ -> _ |- _ =>
    each_index n ltac:(fun i => step (H i)); clear H
  end.

Ltac reduce_access i l d :=
  is_ground i; let u := eval vm_compute in l in cut_target u;
  let t := eval vm_compute in (Znth i l d) in
  progress change (Znth i l d) with t in *.

Ltac finite_index_relation l H n :=
  let top := eval cbv in (Nat.pred n) in
  repeat fixed_integer; repeat split_index_upto top;
  intros; repeat match goal with K : _ /\ _ |- _ => destruct K end;
  repeat fixed_integer; repeat split_index_upto top;
  finite_spine l H n; specialize_indices n; simpl in *;
  repeat match goal with
  | K : context [Znth ?i ?ys ?d] |- _ => reduce_access i ys d
  | |- context [Znth ?i ?ys ?d] => reduce_access i ys d
  end;
  first [solve [repeat split; lia]
        | match goal with
          | K : Permutation ?x _ |- Permutation ?x _ =>
            eapply Permutation_trans; [exact K | finite_permutation]
          end].

Ltac finite_view :=
  finite_frame; try solve [apply store_int_undef_store_int | apply store_ptr_undef_store_ptr];
  match goal with
  | H : Zlength ?l = ?k |- context[?l] =>
    is_var l; is_ground k;
    let small := eval vm_compute in (Z.leb k 8) in constr_eq small true;
    let n := eval vm_compute in (Z.to_nat k) in
    solve [finite_index_relation l H n]
  end.
"""
