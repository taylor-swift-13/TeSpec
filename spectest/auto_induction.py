"""Bounded one-step reasoning over symbolic lists and heap predicates.

All suggestions use the original entailment and frozen, directly imported
lemmas. No successful rewrite or witness proposal alone decides a VC.
"""

_SUM = r"""
Lemma tespec_sum_repeat (x:Z) (n m:nat) :
  sum (firstn m (repeat x n)) = Z.of_nat (Nat.min m n) * x.
Proof.
  revert n; induction m; intros [|n]; try reflexivity.
  change (x + sum (firstn m (repeat x n)) = Z.of_nat (S (Nat.min m n)) * x).
  rewrite IHm, Nat2Z.inj_succ; ring.
Qed.
Ltac const_prefix :=
 match goal with
 | |- context [sum (sublist 0 _ (?x :: ?xs))] =>
   let l := constr:((x :: xs)%list) in is_ground l;
   let n := eval vm_compute in (List.length l) in
   change l with (repeat x n);
   unfold sublist; cbn [Z.to_nat skipn];
   rewrite !tespec_sum_repeat, ?Znth_repeat;
   try rewrite Znth_repeat_lt by (cbn; lia); lia
 end.
"""

_RULES = r"""
(* Recover arithmetic invariants even when one side of a list split
   still contains symbolic elements. *)
Ltac list_context :=
 repeat match goal with
 | H : ?x = ?x |- _ => clear H
 | H : ?P, K : ?P |- _ => clear K
 end;
 repeat match goal with
 | H : ?a = ?b ++ ?c |- _ => is_ground a; symmetry in H
 end;
 try match goal with
 | H : ?a ++ ?b = ?c |- _ =>
   is_ground c;
   let L := fresh in pose proof (f_equal (@Zlength _) H) as L;
   rewrite Zlength_app in L; let n := eval vm_compute in (Zlength c) in
   change (Zlength c) with n in L;
   pose proof (Zlength_nonneg a); pose proof (Zlength_nonneg b)
 end.
Ltac instantiate_bounds :=
 match goal with
 | |- context [Znth ?i ?l ?d] =>
   match goal with
   | H : forall k : Z, _ -> _ |- _ =>
     let R := fresh in pose proof (H i ltac:(lia)) as R;
     lazymatch type of R with context [Znth i l d] => idtac end; lia
   end
 end.
SUM_RULES
Ltac finite_read :=
 match goal with
 | |- context [Znth ?i ?l ?d] =>
   is_ground l; is_var i; split_index;
   match goal with
   | |- context [Znth ?k l d] =>
     is_ground k; let v := eval vm_compute in (Znth k l d) in
     change (Znth k l d) with v; lia
   end
 end.
Ltac simple_step :=
 first [eassumption | reflexivity | solve [lia] | solve [const_prefix] | solve [instantiate_bounds]
       | solve [finite_read]
       | solve [intros; instantiate_bounds]
       | solve [rewrite <-List.app_assoc; cbn [List.app]; first [reflexivity|assumption|symmetry;assumption]]
       | solve [rewrite Zlength_app; cbn; lia]
       | solve [apply store_ptr_undef_store_ptr | apply store_int_undef_store_int]].
(* Instantiate hidden parameters before arithmetic, so that e.g. the
   predecessor witness of a relation comes from an actual hypothesis. *)
Ltac step_premises :=
 rewrite_lengths;
 try solve [match goal with |- ?n <= Zlength _ => is_evar n; apply Z.le_refl end];
 try solve [eassumption]; try solve [apply Z.le_refl]; simple_step.
Ltac imported_step :=
 first [simple_step | LEMMAS | fail].
Ltac import_bound :=
 match goal with
 | H : ?rel ?xs ?i ?v |- ?term <= _ =>
   lazymatch term with context[v] => idtac end;
   let R := fresh in assert (R : rel xs (i+1) term) by imported_step;
   imported_step
 end.
Ltac extremum :=
 first [import_bound | lazymatch goal with
 | |- ?lo <= ?f ?a ?b =>
    change (lo <= Z.max a b); apply Z.le_trans with a;
    first [simple_step|apply Z.le_max_l]
 | |- ?f ?a ?b <= ?hi =>
    change (Z.max a b <= hi); apply Z.max_lub; first [simple_step|import_bound]
 end].
Ltac solve_fact :=
 first [imported_step | solve [extremum]
       | solve [match goal with H : Coq.Sorting.Permutation.Permutation ?a ?b |- _ =>
           rewrite H; imported_step end]
       | solve [hnf; repeat split; first [imported_step | solve [extremum]|left;split;reflexivity]]
       | solve [intros; try lia; hnf; repeat lazymatch goal with |- ex _ => eexists end; split; [eassumption | lia]]].
(* Prove each conjunct for the SAME memory. The pure branch must
   stand alone; the spatial branch must account for the entire heap. *)
Ltac solve_split :=
 lazymatch goal with
 | |- ?lhs |-- ?rhs =>
     let state := fresh in let mem := fresh in intros state mem;
     let rec check :=
       lazymatch goal with
       | |- naive_C_Rules.orp _ _ state => first [solve [left;check]|right;check]
       | |- naive_C_Rules.andp _ _ state => split;check
       | |- naive_C_Rules.coq_prop ?P state => change P; clear mem state; solve_fact
       | |- ?q state => first [exact mem | let K := fresh in assert (K : lhs |-- q) by
             (clear mem state; entailer!; simple_step); exact (K state mem)]
       end in check
 end.
Ltac list_step_vc :=
 first [solve [solve_split]
       | solve [match goal with
         | H : ?prefix ++ ?x :: ?xs = _ |- ?lhs |-- _ =>
           match lhs with context [?pred ?addr (?f x ?ys)] =>
              Exists (f x ys) (prefix ++ x :: nil)%list xs;solve_split
           end end]
       | solve [match goal with
         | |- ?lhs |-- _ => match lhs with context [?pred 0%Z ?xs] =>
            is_var xs; NULL_RULES; Intros; subst; rewrite ?List.app_nil_r in *; normalize_context;
            first [solve [imported_step] | solve [entailer!;imported_step] |
                  match goal with |- ?residual |-- @naive_C_Rules.exp ?T _ =>
                    match residual with context [?f ?addr ?ys] =>
                       let U := type of ys in unify U T; Exists ys; solve_split
                    end end]
           end end]
       | solve [match goal with
         | H : ?prefix ++ ?x :: ?xs = _, NZ : ?p <> 0%Z |- ?lhs |-- _ =>
           match lhs with context [?seg ?a p prefix] =>
             match lhs with context [naive_C_Rules.store_ptr (p + ?off) ?y] =>
              match lhs with context [?cell (p + ?field) x] =>
               Exists (prefix ++ x::nil)%list xs;
               let K := fresh in
               assert (K : cell (p+field) x ** (p+off) # Ptr |-> y |--
                          seg p y (x::nil)%list) by (SPATIAL_RULES);
               sep_apply K;
               let C := fresh in
               assert (C : seg a p prefix ** seg p y (x::nil)%list |--
                          seg a y (prefix ++ x::nil)%list) by (SPATIAL_RULES);
               sep_apply C; solve_split
             end end end end]].
Ltac induction_step :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [left; induction_step] | right; induction_step]
 | _ => intros; normalize_context; list_context; repeat fixed_integer; list_step_vc
 end.
"""


def induction_tactics(lemmas, names):
    spatial, null, pure = [], [], []
    for name, statement in lemmas:
        if "|--" in statement:
            spatial.append(f"solve [apply {name}; assumption]")
            if "nil" in statement and "NULL" in statement:
                null.append(f"sep_apply ({name} 0 xs eq_refl)")
        else:
            pure.append(f"solve [eapply {name}; step_premises]")

    def choices(arms):
        return "first [" + " | ".join([*arms[:28], "fail"]) + "]"

    return (
        _RULES.replace("SUM_RULES", _SUM if "sum" in names else "Ltac const_prefix := fail.")
        .replace("LEMMAS", choices(pure))
        .replace("NULL_RULES", choices(null))
        .replace("SPATIAL_RULES", choices(spatial))
    )
