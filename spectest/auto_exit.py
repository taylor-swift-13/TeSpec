"""Recover witnesses from the symbolic stores of a return obligation.

A completed path can retain symbolic allocation bases and unknown contents.
Read its *left* assertion directly, so neither a concrete host address nor a
guess from the input heap is needed. The resulting terms instantiate the
original right assertion. Only the audited proof of that entailment counts.
"""

from string import Template

from .auto_cell_permutation import CELL_PERMUTATION
from .qcp_import import ARRAYS

SUPPORT = "Require Import GroundIntervals GroundRelations OutputWitnesses.\n"


def exit_tactics(stores, *, large_block=True):
    """Instantiate the same array laws for every scalar memory sort in QCP."""
    views = " ".join(f"{a}.full {a}.seg" for a in ARRAYS)
    return CELL_PERMUTATION + _EXIT.substitute(
        block=_BLOCK.substitute(views=views) if large_block else "Ltac exit_read_block := fail.",
        stores=stores,
        views=views,
        segments=" ".join(f"{a}.undef_seg" for a in ARRAYS),
        arrays="\n".join(
            f"      | {name}.{kind} =>\n"
            f"          lazymatch type of sizeof_{name.removesuffix('Array').lower()} with _ = ?stride =>\n"
            f"            slot_sequence heap naive_C_Rules.store_{name.removesuffix('Array').lower()}"
            " base start stride (@nil Z) next end"
            for name in ARRAYS
            for kind in ("full", "seg", "missing_i")
        ),
        segments_base="\n".join(
            f"      | {sort}.undef_seg =>\n"
            f"        lazymatch type of sizeof_{sort.removesuffix('Array').lower()} with _ = ?stride =>\n"
            f"          find_base naive_C_Rules.undef_store_{sort.removesuffix('Array').lower()} stride end"
            for sort in ARRAYS
        ),
        scalar_rows="\n".join(
            f"    | naive_C_Rules.store_{sort} =>\n"
            f"       lazymatch type of sizeof_{sort} with _ = ?stride =>\n"
            "         slot_sequence heap cell p 0%Z stride (@nil Z) next end"
            for sort in (name.removesuffix("Array").lower() for name in ARRAYS)
        ),
        written="\n".join(
            f"  | |- context [{a}.full ?p ?n (replace_Znth _ _ _)] =>\n"
            f"      prop_apply ({a}.full_Zlength p n); Intros"
            for a in ARRAYS
        ),
    )


_BLOCK = Template(r"""
(* A descending stream of stores folds into a segment without searching
   the heap again at every index. Conversion of the left assertion checks
   every address and store, including the stride of the original type. *)
Fixpoint exit_block (put : Z -> Z -> Assertion) (lo : Z) (xs : list Z) :=
  match xs with
  | nil => emp
  | v :: nil => put lo v
  | v :: more => exit_block put (lo+1) more ** put lo v
  end.
Lemma exit_block_valid store base hi xs : forall lo, lo + Zlength xs = hi ->
  exit_block (store base) lo xs |-- naive_C_Rules.store_array_rec store base lo hi xs.
Proof.
  induction xs as [|v ys IH]; intros lo H.
  - cbn [exit_block naive_C_Rules.store_array_rec]. intros m h.
    cbv beta iota zeta delta [naive_C_Rules.andp naive_C_Rules.coq_prop].
    rewrite Zlength_nil in H. repeat first [assumption | reflexivity | split | lia].
  - rewrite Zlength_cons in H. specialize (IH (lo+1) ltac:(lia)).
    cbn [exit_block naive_C_Rules.store_array_rec].
    destruct ys; eapply derivable1_trans;
      [apply derivable1_sepcon_emp_r | apply prepend_cell; exact IH
      |apply derivable1_sepcon_comm | apply prepend_cell; exact IH].
Qed.

(* Use this path beyond the ordinary short list proposals. Only the
   original store_array_rec can certify the binding and consume the heap. *)
Ltac exit_read_block :=
  lazymatch goal with
  | |- ?src |-- ?rhs =>
    lazymatch src with (_ ** _) ** _ => idtac end;
    let rec tail t :=
      lazymatch t with
      | naive_C_Rules.andp _ ?rest => tail rest
      | _ => constr:(t)
      end in
    let dst := tail rhs in
    lazymatch dst with _ ?content => is_evar content end;
    let array := eval cbv beta delta [$views naive_C_Rules.store_array] in dst in
    lazymatch array with
    | @naive_C_Rules.store_array_rec _ ?s ?base ?lo ?hi ?xs =>
      is_evar xs; is_ground base; is_ground lo; is_ground hi;
      let wide := eval vm_compute in (Z.ltb 64 (hi-lo)) in constr_eq wide true;
      let rec read t :=
        lazymatch t with
        | ?rest ** (?cell _ ?v) =>
          let more := read rest in uconstr:(@cons Z v more)
        | ?cell _ ?v => uconstr:(@cons Z v (@nil Z))
        end in
      let spine := read src in let values := constr:(spine : list Z) in
      unify xs values;
      let H := fresh in assert (H : src |-- dst) by
        (refine (exit_block_valid s base hi values lo _); vm_compute; reflexivity)
    end
  end.
""")


_EXIT = Template(r"""
Ltac exit_list heap array base lo xs :=
  let slots start next :=
    lazymatch array with
$arrays
    end in
  let finish values :=
    let prefix payload tail :=
      is_evar payload; is_ground tail;
      let part := eval vm_compute in
        (List.firstn (List.length values - List.length tail)%nat values) in
      unify payload part in
    lazymatch xs with
    | @app _ ?payload ?tail => prefix payload tail
    (* A transparent encoder may hide a fixed suffix. Its empty image
       proposes a width only. Check the image at the inferred prefix. *)
    | ?encode ?payload =>
      first [is_evar payload; let t := type of encode in unify t (list Z -> list Z);
             prefix payload (encode (@nil Z)); unify xs values
            | has_evar xs; unify xs values]
    (* Unification can bind several scalars in a constructor pattern. *)
    | _ => has_evar xs; unify xs values
    end in
  (* The fixed suffix may occupy separate scalar cells just beyond an
     intact region. Read at its endpoint before cutting the region itself. *)
  let extend values :=
    lazymatch xs with
    | @app _ ?payload ?tail =>
      is_evar payload; is_ground values; is_ground tail;
      let start := eval vm_compute in (lo + Zlength values) in
      let check extra :=
        let observed := eval vm_compute in (List.firstn (List.length tail) extra) in
        let expected := eval vm_compute in tail in
        constr_eq observed expected; unify payload values in
      slots start check
    end in
  first [match heap with
         | context [?arr base ?size ?values] =>
            let t := type of values in constr_eq t (list Z);
            constr_eq lo 0%Z; first [extend values | finish values]
         | context [?arr base lo ?size ?values] =>
            let t := type of values in constr_eq t (list Z);
            first [extend values | finish values]
         end
        | slots lo finish].

(* A vector of addresses can expose a parallel sequence of logical
   payloads. Follow the addresses on the left, preserving their order,
   multiplicity and element sort. Only whole runs are suggested. *)
Ltac exit_indirect heap ptrs rows :=
  let rec read ps accum :=
    lazymatch ps with
    | nil =>
      let values := eval cbv [List.rev List.app] in (List.rev accum) in
      unify rows values
    | ?p :: ?more =>
      let next xs := read more (xs :: accum) in
      let follow cell :=
        lazymatch cell with
$scalar_rows
        end in
      match heap with
      | context [?arr p _ ?values] =>
        let kind := type of values in constr_eq kind (list Z); next values
      | context [?cell p _] => follow cell
      | context [?cell (p + _)%Z _] => follow cell
      end
    end in
  let ps := eval vm_compute in ptrs in
  read ps (@nil (list Z)).

(* Infer an unknown affine base from an endpoint of an uninitialized
   interval. Both endpoints have to match the sort and stride. *)
Ltac exit_region heap seg ptr lo hi :=
  let find_base cell stride :=
    let last := eval vm_compute in ((hi - 1) * stride)%Z in
    let firstoff := eval vm_compute in (lo * stride)%Z in
    match heap with
    | context [cell ?addr] =>
      is_ground addr;
      let base := eval vm_compute in (addr - last)%Z in
      let start := eval vm_compute in (base + firstoff)%Z in
      lazymatch heap with context [cell start] => unify ptr base end
    end in
  lazymatch seg with
$segments_base
  end.

(* Instantiate fields and pure equalities before reading dependent regions.
   Check the result sort to avoid interpreting the arguments of a user
   relation as a spatial assertion. *)
(* Orient a definitional equation only after one side has a complete
   value. The enclosing assertion is checked again after instantiation. *)
Ltac exit_equation u v :=
  first [is_evar u; tryif has_evar v then fail else unify u v
        |is_evar v; tryif has_evar u then fail else unify v u].

(* A caller can index a pointer that was already advanced by a callee.
   Collect just the offsets in store addresses before reading a run. *)
Ltac exit_offsets :=
  repeat match goal with
  | |- ?cells |-- _ =>
    match cells with
    | context [?put ((?p + ?i) + ?j)%Z ?v] =>
      let t := type of (put (p + i + j) v) in unify t Assertion;
      rewrite <- (Z.add_assoc p i j)
    end
  end.

Ltac exit_binding :=
  match goal with |- ?heap |-- ?rhs =>
    match rhs with
    (* A segment with fixed bounds proposes its actual base, including
       scratch regions that no longer have a visible pointer. *)
    | context [?seg ?ptr ?lo ?hi] =>
       is_evar ptr; is_ground lo; is_ground hi;
       let h := type of heap in let q := type of (seg ptr lo hi) in unify h q;
       first [match heap with context [seg ?base ?start ?stop] =>
                unify lo start; unify hi stop; unify ptr base
              end | exit_region heap seg ptr lo hi]
    | context [?cell ?addr ?value] =>
       is_evar value;
       let t := type of value in constr_eq t Z;
       match heap with context [cell addr ?v] => unify value v end
    | context [@eq _ ?u ?v] => exit_equation u v
    (* A size field may have been substituted by a length before an
       existential slice is read. Break the cycle using that field's value.
       The original size equation and slice equation are both checked. *)
    | context [sublist ?lo (Zlength ?xs) ?payload = ?xs] =>
       is_evar xs;
       match rhs with
       | context [?n = Zlength xs] => is_ground n; unify xs (sublist lo n payload)
       | context [Zlength xs = ?n] => is_ground n; unify xs (sublist lo n payload)
       end
    | context [Zlength ?rows = Zlength ?ptrs] =>
       is_evar rows; let rowtype := type of rows in constr_eq rowtype (list (list Z));
       let ptype := type of ptrs in constr_eq ptype (list Z);
       tryif has_evar ptrs then fail else exit_indirect heap ptrs rows
    | context [?rel ?ptrs ?rows] =>
       is_evar rows; let rowtype := type of rows in constr_eq rowtype (list (list Z));
       let ptype := type of ptrs in constr_eq ptype (list Z);
       tryif has_evar ptrs then fail else exit_indirect heap ptrs rows
    | context [?array ?base ?size ?xs] =>
       has_evar xs; let t := type of xs in constr_eq t (list Z);
       let h := type of heap in let q := type of (array base size xs) in unify h q;
       let b := type of base in unify b Z;
       lazymatch array with
       | ?seg ?ptr =>
          tryif has_evar ptr then fail else
          is_ground base; let lo := eval vm_compute in base in exit_list heap seg ptr lo xs
       | _ => tryif has_evar base then fail else exit_list heap array base 0%Z xs
       end
    (* Prefer the value read from a typed region to an unevaluated model
       term. The defining equation remains a proof obligation either way. *)
    | context [naive_C_Rules.coq_prop ?P] =>
       has_evar P; let q := eval hnf in P in
       lazymatch q with @eq _ ?u ?v => exit_equation u v end
    end
  end.

(* One associativity and one commutativity step per removed head.
   This also handles regions emitted in descending address order. *)
Lemma exit_rotate : forall a b c d,
   b ** (a ** c) |-- d -> (a ** b) ** c |-- d.
Proof.
  intros a b c d H; eapply derivable1_trans.
  - apply derivable1_sepcon_mono; [apply derivable1_sepcon_comm | reflexivity].
  - apply tespec_l; exact H.
Qed.
Ltac exit_rotate_cells :=
  repeat lazymatch goal with |- (_ ** _) ** _ |-- _ => apply tespec_l end;
  eapply derivable1_trans; [apply derivable1_sepcon_comm | ];
  (* A descending prefix can precede an intact ascending frame. Stop
     moving cells once the head of that frame matches the target. *)
  first [solve [repeat lazymatch goal with |- (_ ** _) ** _ |-- _ => apply exit_rotate end; apply tespec_suffix; consume_cells]
        | let rec head q := lazymatch q with
            | ?a ** _ => head a
            | _ => constr:(q)
            end in
          repeat (lazymatch goal with
          | |- (?x ** _) ** _ |-- ?rhs =>
             let y := head rhs in tryif constr_eq x y then fail else apply exit_rotate
          end);
          apply tespec_suffix; consume_cells].

(* The stream checker handles a single monotone run without constructing
   a route. Mixed runs may require a permutation across multiple regions. *)
Ltac exit_descending :=
  first [solve [exit_permute] | exit_rotate_cells].

(* First expose the index arithmetic. The next reduction uses the
   simplified indices to unfold ranges while preserving symbolic bases. *)
Ltac exit_reduce :=
  cbv beta iota zeta delta
    -[$segments Z.add naive_C_Rules.derivable1 naive_C_Rules.sepcon naive_C_Rules.emp
      naive_C_Rules.andp naive_C_Rules.orp naive_C_Rules.truep naive_C_Rules.exp naive_C_Rules.coq_prop $stores];
  cbn [Z.add Z.pos_sub Z.double Z.succ_double Z.pred_double Pos.sub Pos.add Pos.mul Pos.succ Pos.pred_double].
(* Preserve unchanged allocation tails as atoms. First try the common
   reverse-write order, then allow arbitrary permutations. Expand a tail
   only if its representation changed across the boundary. *)
Ltac exit_match :=
  first [reflexivity | solve [exit_descending]
        | solve [apply tespec_suffix; consume_cells]].

(* A view under a separating conjunction can hide its own sequence.
   Use an array in the body to propose its contents, then prove the
   whole instantiated body against the original heap in one permutation.
   In particular, the array and the resources it indexes cannot spend
   the same cell twice. *)
Ltac exit_nested cells :=
  lazymatch goal with
  | |- _ |-- _ ** _ => eapply derivable1_sepcon_mono; exit_nested cells
  | |- _ |-- ?atom =>
    first [let rhs := eval red in atom in
           lazymatch rhs with
           | @naive_C_Rules.exp (list Z) ?k =>
             let v := open_constr:(_ : list Z) in
             let body := eval cbv beta in (k v) in
             match body with
             | context [?arr ?base ?index ?lo ?hi v] =>
                exit_list cells arr base lo v;
                apply naive_C_Rules.exp_exp_right; exists v; apply derivable1_refl
             | context [?arr ?base ?size v] =>
                exit_list cells arr base 0%Z v;
                apply naive_C_Rules.exp_exp_right; exists v; apply derivable1_refl
             end
           end
          | apply derivable1_refl]
  end.

Ltac exit_nested_view :=
  lazymatch goal with
  | |- ?cells |-- ?target =>
    (* Avoid building an identity derivation for an ordinary cell stream. *)
    match target with
    | context [?f ?p ?n ?values] =>
      let T := type of values in lazymatch T with list _ => idtac end;
      let view := eval red in (f p n values) in
      lazymatch view with @naive_C_Rules.exp (list Z) _ => idtac end
    end;
    eapply derivable1_trans; [ | exit_nested cells]
  end.

Ltac exit_cells :=
  exit_reduce; exit_reduce; try rewrite !Z.add_0_r;
  first [solve [progress cbv beta iota zeta delta [$segments];
                exit_reduce; exit_reduce; try rewrite !Z.add_0_r;
                exit_permute]
        | solve [exit_match]
        | progress cbv beta iota zeta delta [$segments];
          exit_reduce; exit_reduce; try rewrite !Z.add_0_r;
          solve [exit_match]
        | solve [entailer!; forget_contents]].


Lemma exit_enumerated (xs : list Z) (a b : Z) (P : Z -> Prop) :
  (forall i, List.In i xs -> a <= i <= b /\ P i) ->
  (forall i, a <= i <= b -> P i -> List.In i xs) ->
  forall i, List.In i xs <-> a <= i <= b /\ P i.
Proof. firstorder. Qed.
(* Preserve multiplicity when constructing a candidate for an unknown
   permutation suffix. Subtraction is never an assumption: the original
   permutation and every predicate on the residual must be proved. *)
Ltac exit_difference xs ys :=
  let rec erase x rest :=
    lazymatch rest with
    | x :: ?more => constr:(more)
    | ?y :: ?more =>
      let tail := erase x more in constr:(y :: tail)
    end in
  lazymatch xs with
  | nil => constr:(ys)
  | ?x :: ?tail => let rem := erase x ys in exit_difference tail rem
  end.

Ltac exit_residual :=
  lazymatch goal with
  | |- exists rest : list ?A,
       Coq.Sorting.Permutation.Permutation (?part ++ rest)%list ?all /\ _ =>
      let xs := eval vm_compute in part in let ys := eval vm_compute in all in
      cut_target xs; cut_target ys;
      let remainder := exit_difference xs ys in
      exists remainder; split; [finite_permutation|]
  end.

(* An element of a finite output may determine an existential in a
   relation, even when the universal quantifiers are not adjacent to
   their guards. Reorder only independent binders, retaining all guards. *)
Lemma exit_members {A B} (xs : list A) (ys : list B) (P : A -> B -> Prop) :
  (forall x, List.In x xs -> forall y, List.In y ys -> P x y) ->
  forall x y, List.In x xs -> List.In y ys -> P x y.
Proof. intros H x y hx hy; exact (H x hx y hy). Qed.

Lemma exit_support {A} (xs ys : list A) (P : A -> Prop) :
  (forall x, List.In x xs -> List.In x ys /\ P x) ->
  (forall x, List.In x ys -> P x -> List.In x xs) ->
  forall x, List.In x xs <-> List.In x ys /\ P x.
Proof. intros f g x; split; [apply f|intros [H K]; exact (g x H K)]. Qed.

Lemma exit_index {A} n (P : nat -> A -> Prop) :
  check_nat n (fun i => forall x, P i x) ->
  forall i x, (i < n)%nat -> P i x.
Proof. rewrite check_nat_exact; intros H i x hi; exact (H i hi x). Qed.

(* Constructor equations and bounds can be separated from their
   existential binders by other facts. Use unification only to propose
   fields. Verify all conjuncts under the same assignment. *)
Ltac exit_fields finish :=
  (* Once a choice fixes an equality, discard incompatible indices before
     opening independent later products. Acceptance still checks every leaf. *)
  let rec consistent p :=
    lazymatch p with
    | ?u /\ ?v => consistent u; consistent v
    | ?u = ?v => first [has_evar u | has_evar v | unify u v]
    | _ => idtac
    end in
  let rec fill :=
    let between i lo hi :=
      is_evar i; is_ground lo; is_ground hi; small_width lo hi;
      try_numbers lo hi ltac:(fun j =>
        unify i j; lazymatch goal with |- ?p => consistent p end; fill) in
    lazymatch goal with
    | |- ?body =>
      tryif has_evar body then
        match body with
        | context [@eq _ ?u ?v] =>
           first [has_evar u; is_ground v | has_evar v; is_ground u];
           progress unify u v; fill
        | context [(?i < ?n)%nat] =>
           is_evar i; is_ground n;
           let k := eval vm_compute in (Z.of_nat n) in small_width 0 k;
           try_numbers 0 (k - 1) ltac:(fun j => unify i (Z.to_nat j); fill)
        | context [(?lo < ?i < ?hi)%Z] => between i (lo + 1) (hi - 1)
        | context [(?lo <= ?i < ?hi)%Z] => between i lo (hi - 1)
        | context [(?lo <= ?i <= ?hi)%Z] => between i lo hi
        | context [?x /\ ?y] =>
           let expose t := has_evar t; let q := eval hnf in t in
             progress change t with q; fill in
           first [expose x | expose y]
        end
      else finish
    end in
  lazymatch goal with
  | |- exists _, _ => repeat (lazymatch goal with |- exists _, _ => eexists end); fill
  end.

Ltac exit_relation :=
  first [ground_leaf | solve [ordered_spine ltac:(ground_leaf)]
        | lazymatch goal with
          | |- _ /\ _ => split; exit_relation
          | |- _ \/ _ => first [solve [left; exit_relation] | right; exit_relation]
          | |- List.NoDup _ => vm_compute; relation_closure
          | |- List.Forall2 _ _ _ => constructor; exit_relation
          | |- exists i : Z, ?lo <= i < ?hi /\ _ =>
             small_width lo hi;
             try_numbers lo (hi-1) ltac:(fun i => exists i; exit_relation)
          | |- exists _ : list _, Coq.Sorting.Permutation.Permutation _ _ /\ _ =>
             exit_residual; exit_relation
          | |- forall x y, List.In x ?xs -> List.In y ?ys -> @?P x y =>
             refine (exit_members xs ys P _); prove_observation
          | |- ~ (exists x y, List.In x _ /\ List.In y _ /\ _) =>
             intros [? [? [? [? ?]]]]; cbn [List.In] in *; intuition congruence
          | |- forall i x, (i < ?n)%nat -> @?P i x =>
             let k := eval vm_compute in n in
             let ok := eval vm_compute in (Nat.leb k 128) in constr_eq ok true;
             refine (exit_index k P _); cbn [check_nat]; exit_relation
          | |- forall x, ?v = ?f x -> _ =>
             let H := fresh in intros ? H; vm_compute in H; inversion H; subst;
             vm_compute; intuition (try discriminate; try lia)
          | |- exists i : nat, ?a = (?b + Z.of_nat i)%Z /\ _ =>
            let ix := eval vm_compute in (Z.to_nat (a - b)) in exists ix; exit_relation
          | |- forall j : nat, (j < ?k)%nat -> _ =>
             let n := eval vm_compute in k in
             let ok := eval vm_compute in (Nat.leb n 128) in constr_eq ok true;
             refine (proj1 (check_nat_exact n _) _); cbn [check_nat]; exit_relation
          | |- forall i, List.In i ?xs <-> ?a <= i <= ?b /\ @?P i =>
             refine (exit_enumerated xs a b P _ _);
             [prove_observation | small_width a (b+1);
              refine (proj1 (interval_points_closed a b _) _);
              expose_points a (b+1); prove_observation]
          | |- forall i, List.In i ?xs <-> List.In i ?ys /\ @?P i =>
             refine (exit_support xs ys P _ _); prove_observation
          | |- forall i : Z, _ <-> _ => intros; split; cbn [Z.min Z.max List.In]; intros; lia
          | _ => first [solve [exit_fields ltac:(exit_relation)] |
                        solve [prove_observation | finite_closure | observed_fact] |
                        solve [vm_compute; intuition (try discriminate; try lia)] |
                        solve [constructor] | progress hnf; exit_relation]
          end].

(* Expose natural upper bounds that are packaged with a positive lower
   bound. The zero branch still needs a proof if the guard admits it. *)
Lemma exit_bounded_guard (n : nat) (P : nat -> Prop) :
  check_nat n (fun i => i <> O -> P i) -> forall i, (0 < i < n)%nat -> P i.
Proof. rewrite check_nat_exact; intros f i [a b]; apply f; lia. Qed.
(* Decide nested existential products by computation. Every interval
   needs its own coverage proof. The decision procedure on the body is
   built under a universally quantified index, once per binder. *)
Lemma exit_sound_answer P (d : {P}+{~P}) : (if d then true else false) = true -> P.
Proof. destruct d; [auto|discriminate]. Qed.

Fixpoint exit_search_index (P : Z -> Prop) (d : forall x, {P x}+{~P x})
  (lo : Z) (n : nat) :
  {exists x, lo <= x < lo + Z.of_nat n /\ P x} +
  {~ exists x, lo <= x < lo + Z.of_nat n /\ P x}.
Proof.
  destruct n as [|n].
  - right; intros [x [T _]]; lia.
  - destruct (d lo).
    + left; exists lo; split; [lia|assumption].
    + destruct (exit_search_index P d (lo+1) n) as [W|N].
      * left; destruct W as [x [B V]]; exists x; split; [lia|exact V].
      * right; intros [x [B V]]. destruct (Z.eq_dec x lo) as [->|]; [contradiction|].
        apply N; exists x; split; [lia|exact V].
Defined.
Definition exit_bounded_ex (P : Z -> Prop) (lo hi : Z)
  (cover : forall x, P x -> lo <= x < hi)
  (d : forall x, {P x}+{~P x}) : {exists x, P x}+{~exists x, P x}.
Proof.
  destruct (exit_search_index P d lo (Z.to_nat (hi-lo))) as [W|N].
  - left. destruct W as [x [_ K]]; now exists x.
  - right. intros [x K]. apply N; exists x; pose proof (cover x K); split; [lia|exact K].
Defined.
(* Use the same finite domain for a universal nested inside a witness.
   The equivalence includes the empty interval. *)
Fixpoint exit_decide_points (n : nat) (lo : Z) (P : Z -> Prop)
  (d : forall x, {P x}+{~P x}) {struct n} :
  {check_points n lo P}+{~check_points n lo P}.
Proof.
  destruct n as [|n].
  - left; exact I.
  - exact (decide_and _ _ (d lo) (exit_decide_points n (lo+1) P d)).
Defined.
Definition exit_bounded_all (lo hi : Z) (P : Z -> Prop)
  (d : forall x, {P x}+{~P x}) :
  {forall x, lo <= x < hi -> P x}+{~forall x, lo <= x < hi -> P x}.
Proof.
  destruct (exit_decide_points (Z.to_nat (hi-lo)) lo P d) as [Y|N].
  - left; now apply interval_points.
  - right; intro H; apply N; now apply interval_points.
Defined.
Ltac exit_cover :=
  let x := fresh "i" in intro x; intros;
  repeat match goal with
    | H : _ /\ _ |- _ => destruct H
    | H : exists _, _ |- _ => destruct H
    | H : ?P |- _ =>
        lazymatch P with context [x] =>
          let q := eval hnf in P in
          lazymatch q with
          | _ /\ _ => change q in H; destruct H
          | exists _, _ => change q in H; destruct H
          end
        end
    end;
  (* Evaluate the upper guard at zero to propose the offset in an affine
     expression. Even for a non-affine guard, the original inequalities
     must imply the proposed cover before the search can use it. *)
  let cover lo lhs upper :=
    lazymatch lhs with context E[x] =>
      let offset := context E[0%Z] in
      let hi := constr:(upper - offset) in
      is_ground lo; is_ground hi; small_width lo hi;
      refine (conj (_ : lo <= x) (_ : x < hi)); lia
    end in
  match goal with
  | L : ?lo <= x, U : x < ?hi |- _ =>
     is_ground lo; is_ground hi; small_width lo hi; split; [exact L | exact U]
  | L : ?lo <= x, M : x < ?y, U : ?y < ?hi |- _ =>
     small_width lo hi; refine (conj (_ : lo <= x) (_ : x < hi)); lia
  | L : ?lo <= ?y, M : ?y < x, U : x < ?hi |- _ =>
     small_width lo hi; refine (conj (_ : lo <= x) (_ : x < hi)); lia
  | L : ?lo <= x, U : ?lhs < ?hi |- _ => cover lo lhs hi
  | L : ?lo <= x, U : ?lhs <= ?hi |- _ => cover lo lhs (hi+1)
  end.
Ltac exit_decide_bounded :=
  first [apply Bool.bool_dec | solve [decide_guard]
    | apply decide_and; exit_decide_bounded | apply decide_arrow; exit_decide_bounded
    | eapply exit_bounded_ex; [exit_cover | intro; exit_decide_bounded]
    | lazymatch goal with
      | |- {forall x : Z, ?lo <= x < ?hi -> @?P x}+{_} =>
        small_width lo hi; apply (exit_bounded_all lo hi P); intro; exit_decide_bounded
      end
    | progress unfold iff; exit_decide_bounded
    | unfold not; apply decide_arrow; [exit_decide_bounded|right; tauto]
    | lazymatch goal with |- {?P}+{~?P} =>
        let q := eval hnf in P in progress change ({q}+{~q}); exit_decide_bounded
      end].
Ltac exit_reflect_formula :=
  lazymatch goal with |- ?P =>
    let d := constr:(ltac:(exit_decide_bounded) : {P}+{~P}) in
    apply (exit_sound_answer P d); vm_compute; reflexivity
  end.

Ltac exit_reflect_bounded :=
  lazymatch goal with |- context [@ex Z _] => exit_reflect_formula end.

(* Expensive search remains restricted to closed, residual propositions.
   Descend into dependent intervals only after proving the outer cover. *)
(* Evidence for either polarity of a computed proposition. Stop at an
   unsupported atom instead of distributing all possible disjunctions. *)
Ltac exit_yes :=
  lazymatch goal with
  | |- _ = _ => reflexivity
  | |- _ /\ _ => split; exit_yes
  | |- _ \/ _ => first [left; exit_yes | right; exit_yes]
  | |- ?P -> False => change (~P); exit_no
  | |- True => exact I
  end
with exit_no :=
  lazymatch goal with
  | |- ~ (_ = _) => discriminate
  | |- ~ (_ /\ _) => first [apply reject_left; exit_no | apply reject_right; exit_no]
  | |- ~ (_ \/ _) => apply reject_sum; exit_no
  | |- ~ (?P -> False) => intro; match goal with H : P -> False |- _ => apply H; exit_yes end
  | |- ~ False => tauto
  end.
(* All ways to insert each element into a permutation of the suffix.
   The positions distinguish repeated elements without an equality test. *)
Fixpoint exit_arrangements {A} (xs : list A) (P : list A -> Prop) : Prop :=
  match xs with
  | nil => P nil
  | x :: tail =>
      exit_arrangements tail (fun ys =>
        GroundRelations.check_splits ys (fun l r => P (l ++ x :: r)%list))
  end.
Lemma exit_arrangements_cover {A} (xs : list A) (P : list A -> Prop) :
  exit_arrangements xs P ->
  forall ys, Coq.Sorting.Permutation.Permutation ys xs -> P ys.
Proof.
  revert P; induction xs as [|x xs IH]; intros P K ys E.
  - symmetry in E. apply Coq.Sorting.Permutation.Permutation_nil in E. now subst.
  - destruct (Coq.Sorting.Permutation.Permutation_vs_cons_inv E) as [l [r ->]].
    symmetry in E. apply Coq.Sorting.Permutation.Permutation_cons_app_inv in E.
    symmetry in E. cbn [exit_arrangements] in K.
    specialize (IH _ K _ E).
    exact (proj1 (GroundRelations.check_splits_exact (l ++ r)%list _) IH l r eq_refl).
Qed.

Ltac exit_closed :=
  first [ground_leaf | solve [vm_compute; exit_yes] |
    lazymatch goal with
    | |- forall ys, Coq.Sorting.Permutation.Permutation ys ?xs -> @?P ys =>
      (* Bound factorial expansion to 120 leaves, without restricting the goal. *)
      let ok := eval vm_compute in (Nat.leb (List.length xs) 5) in
      constr_eq ok true; apply (exit_arrangements_cover xs P); vm_compute; exit_yes
    | |- forall ys, Coq.Sorting.Permutation.Permutation ?xs ys -> @?P ys =>
      let K := fresh in
      assert (K : forall ys, Coq.Sorting.Permutation.Permutation ys xs -> P ys)
        by exit_closed; intros; apply K; symmetry; assumption
    | |- _ /\ _ => split; exit_closed
    | |- _ \/ _ => first [left; exit_closed | right; exit_closed]
    | |- forall i : Z, ?lo < i < ?hi -> _ =>
      small_width (lo+1) hi; refine (proj1 (strict_points lo hi _) _);
      expose_points (lo+1) hi; exit_closed
    | |- forall i : Z, ?lo <= i < ?hi -> _ =>
      small_width lo hi; refine (proj1 (interval_points lo hi _) _);
      expose_points lo hi; exit_closed
    | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
      small_width lo (hi+1); refine (proj1 (interval_points_closed lo hi _) _);
      expose_points lo (hi+1); exit_closed
    | |- exists i : Z, @?G i /\ _ =>
      (* A transparent first conjunct can hide the interval. Probing it at
         zero proposes candidates only. Recheck the entire original body. *)
      let rec search term :=
        let q := eval hnf in term in
        lazymatch q with
        | ?lo <= 0 < ?hi =>
          small_width lo hi; try_numbers lo (hi-1) ltac:(fun i => exists i; exit_closed)
        | ?lo <= 0 <= ?hi =>
          small_width lo (hi+1); try_numbers lo hi ltac:(fun i => exists i; exit_closed)
        | ?a /\ _ => search a
        end in search (G 0)
    | |- ~ _ => deny_observation
    | _ => progress hnf; exit_closed
    end].
(* Reorder a triangular quantifier domain so that each inner guard has
   known endpoints. The empty triangle also satisfies the equivalence. *)
Lemma exit_triangle lo hi (P : Z -> Z -> Prop) :
  (forall j, lo <= j < hi -> forall i, lo <= i < j -> P i j) ->
  forall i j, lo <= i < j -> j < hi -> P i j.
Proof. intros H i j B U; apply H; lia. Qed.

(* Prove a lower bound by covering exactly the shorter constructor
   spines. Each exposed successor decreases the remaining demand by one.
   A zero rank must contradict the guards for every payload. *)
Ltac exit_short_conflict :=
  repeat match goal with
  | H : ?p |- _ =>
    let q := eval hnf in p in
    lazymatch q with
    | _ /\ _ => change q in H; destruct H
    | _ = _ => progress change q in H
    end
  end;
  let rec consume :=
    first [solve [discriminate]
          | match goal with
            | H : ?b = ?v |- _ =>
              let q := eval hnf in b in
              lazymatch q with
              | if ?d then _ else ?denied =>
                let ty := type of d in
                lazymatch ty with {_ = _}+{_} =>
                  let E := fresh in assert (E : denied <> v) by discriminate;
                  change (q = v) in H; destruct d;
                  [clear E; subst; consume | exact (E H)]
                end
              end
            | H : _ = _ |- _ => injection H; clear H; intros; subst; consume
            end] in consume.

Ltac exit_rank_cover T :=
  lazymatch goal with
  | |- (O <= _)%nat => apply Nat.le_0_l
  | |- (S ?k <= ?n)%nat =>
    let step _ :=
      lazymatch goal with |- (_ <= ?m)%nat =>
        let view := eval hnf in m in
        lazymatch view with
        | O => exfalso; exit_short_conflict
        | S ?tail => change (S k <= S tail)%nat; apply le_n_S; exit_rank_cover T
        end
      end in
    first [step true |
      match goal with
      | x : T |- _ =>
        let view := eval hnf in n in
        lazymatch view with context [x] => destruct x; step false end
      end]
  end.

Ltac exit_lower_bound :=
  lazymatch goal with
  | |- forall x : ?T, _ -> _ =>
    let x := fresh in let H := fresh in intros x H;
    lazymatch goal with
    | |- (_ <= Zlength ?xs)%Z => rewrite (Zlength_correct xs)
    | _ => idtac
    end;
    lazymatch goal with
    | |- (?lo <= Z.of_nat ?m)%Z =>
      small_width 0 lo;
      let n := eval vm_compute in (Z.to_nat lo) in
      change (Z.of_nat n <= Z.of_nat m); apply Nat2Z.inj_le
    | |- (?lo <= ?m)%nat =>
      small_width 0 (Z.of_nat lo);
      let n := eval vm_compute in lo in change (n <= m)%nat
    end;
    exit_rank_cover T
  end.

Ltac exit_finite fuel :=
  lazymatch fuel with
  | S ?k =>
    first [ground_leaf | solve [exit_reflect_bounded] | solve [intros; apply Zlength_nonneg]
      | solve [exit_lower_bound]
      | lazymatch goal with
        | |- forall i : nat, (0 < i < ?n)%nat -> @?P i =>
          let limit := eval vm_compute in n in
          let ok := eval vm_compute in (Nat.leb limit 128) in constr_eq ok true;
          refine (exit_bounded_guard limit P _); cbn [check_nat]; repeat split; vm_compute; intuition lia
        | |- _ \/ _ => first [solve [left; exit_finite k] | right; exit_finite k]
        | |- forall i j : Z, ?lo <= i < j -> j < ?hi -> @?P i j =>
          small_width lo hi; apply (exit_triangle lo hi P); exit_finite k
        | |- forall i : Z, ?lo < i < ?hi -> _ =>
          small_width (lo+1) hi; refine (proj1 (strict_points lo hi _) _);
          expose_points (lo+1) hi; first [solve [vm_compute; exit_yes] | exit_finite k]
        | |- forall i : Z, ?lo <= i < ?hi -> _ =>
          small_width lo hi; refine (proj1 (interval_points lo hi _) _);
          expose_points lo hi; exit_finite k
        | |- forall i : Z, ?lo <= i <= ?hi -> _ =>
          small_width lo (hi+1); refine (proj1 (interval_points_closed lo hi _) _);
          expose_points lo (hi+1); exit_finite k
        | |- exists i : Z, ?lo <= i <= ?hi /\ _ =>
          small_width lo (hi+1); try_numbers lo hi ltac:(fun i => exists i; exit_finite k)
        | |- exists i : Z, _ => exit_closed
        | |- ~ _ => vm_compute; exit_yes
        | |- _ /\ _ => first [solve [observed_arithmetic] | split; exit_finite k]
        | |- forall i, List.In i ?xs <-> _ => exit_relation
        | |- forall i, List.In i ?xs -> _ => prove_observation
        | |- _ -> _ => prove_observation
        | _ => progress hnf; exit_finite k
        end
      | solve [relation_closure]
      | solve [constructor; exit_finite k]]
  end.

(* A closed relation may expose the existential only after unfolding its
   head. Do this under negation too, preserving the original polarity. *)
Ltac exit_quantified :=
  lazymatch goal with
  | |- ~ ?A => let q := eval hnf in A in change (~q)
  | _ => hnf
  end; exit_reflect_bounded.

(* Invert a closed sequence equation through transparent definitions.
   Narrow the first argument blocking reduction by one constructor, then
   unify each emitted head with the actual observation. Reject incompatible
   guard prefixes early. Neither pruning nor exhaustion proves anything. *)
Ltac exit_clash p :=
  let rec check r :=
    let v := eval hnf in r in
    lazymatch v with
    | ?p /\ ?q => first [check p | check q]
    | List.Forall ?f ?xs =>
      let l := eval hnf in xs in
      lazymatch l with
      | ?x :: ?more => first [check (f x) | check (List.Forall f more)]
      end
    | ?x = ?y => first [is_ground x; is_ground y; tryif unify x y then fail else idtac
                       | let a := eval hnf in x in let b := eval hnf in y in
                         lazymatch constr:((a,b)) with (O,S _) => idtac | (S _,O) => idtac end]
    | ?x = ?y -> False => is_ground x; is_ground y; unify x y
    end in check p.
Ltac exit_narrow target term guards fuel finish :=
  lazymatch fuel with S ?k =>
  let t := eval hnf in term in
  first [is_evar t; unify t target; tryif exit_clash guards then fail else finish
        | lazymatch t with
          | ?x :: ?xs => lazymatch target with
            | ?y :: ?ys =>
              unify x y; tryif exit_clash guards then fail else
              exit_narrow ys xs guards k finish end
          | nil => unify t target; tryif exit_clash guards then fail else finish
          | _ =>
            let rec blocked u :=
              tryif is_evar u then
                let ty := type of u in lazymatch ty with
                | list ?A =>
                  let recurse _ :=
                    tryif exit_clash guards then fail else exit_narrow target term guards k finish in
                  first [unify u (@nil A); recurse true
                        | let v := open_constr:(@cons A _ _) in unify u v; recurse true]
                end
              else lazymatch u with
              | match ?x with _ => _ end => blocked x
              | ?f ?arg =>
                let v := eval hnf in arg in
                tryif has_evar f then blocked f else blocked v
              end in blocked t
          end]
  end.

Ltac exit_sequence :=
  let finish dummy :=
    (* A non-injective operator can leave an ignored suffix. Empty is
       just a proposal, checked with all equalities and guards. *)
    (* Traverse only the still-open frontier. Scanning every application of
       every closed input at each candidate is quadratic in the input size. *)
    let rec close t :=
      tryif has_evar t then
        first [is_evar t; let ty := type of t in
                 lazymatch ty with list ?A => unify t (@nil A) end
              | lazymatch t with
                | @eq _ ?l ?r => first [exit_equation l r | close l; close r]
                | ?f ?x => close f; close x
                end]
      else idtac in
    match goal with |- ?p => close p end;
    match goal with |- ?p => is_ground p end;
    repeat lazymatch goal with |- _ /\ _ => split end;
    first [reflexivity | solve [vm_compute; repeat constructor; try discriminate]] in
  hnf; lazymatch goal with
  | |- exists _ : list _, _ => eexists; exit_sequence
  | |- _ \/ _ => first [solve [left; exit_sequence] | right; exit_sequence]
  | |- ?pre /\ _ =>
    (* Solve an explicit decomposition before inverting an observation of
       its result. Non-injective observations may admit arbitrarily many
       invisible pieces. The same existential is shared by both proofs. *)
    let shape := eval hnf in pre in
    lazymatch shape with
    | exists _ : list _, _ => split; exit_sequence
    | _ \/ (exists _ : list _, _) => split; exit_sequence
    | _ => first [match goal with |- ?guards =>
           match guards with
           | context [@eq (list ?A) ?s ?t] =>
             let orient x y := is_ground x; has_evar y;
               let src := eval vm_compute in x in
               exit_narrow src y guards 64%nat ltac:(finish true) in
             first [orient s t | orient t s]
           end end
          | split; exit_sequence]
    end
  | _ => reflexivity
  end.

(* A transparent relation can describe its witness as the output of an
   indexed computation. Enumerate the natural index, never the output
   type. Backtrack over the guard and all uses of the same result. The
   bound limits proposals only, so exhaustion proves neither polarity. *)
Ltac exit_generated :=
  hnf; lazymatch goal with
  | |- @ex ?A _ =>
    let x := open_constr:(_ : A) in exists x;
    lazymatch goal with |- ?image /\ _ =>
      let q := eval hnf in image in
      lazymatch q with
      | exists _ : nat, _ = _ /\ _ =>
        let assign a b :=
          is_evar a; constr_eq a x; is_ground b;
          let value := eval vm_compute in b in unify a value in
        let rec attempt n steps :=
          first [solve [split;
            [exists n;
             lazymatch goal with
             | |- ?a = ?b /\ _ =>
               first [assign a b | assign b a]; split; [reflexivity | exit_relation]
             end
            | exit_relation]]
            | lazymatch steps with S ?k => attempt (S n) k end] in
        attempt O 32%nat
      end
    end
  end.

(* For a guarded natural, the general arithmetic search can enumerate the
   same range repeatedly. Try it briefly before using the explicit cover.
   Retain the original unrestricted tactic if the cover cannot be used. *)
Ltac exit_proposal P := fail.

(* Invert the output equation first. A second relation can certify that
   element by splitting a closed sequence around its occurrence. Different
   occurrences of the same value may have different prefix/suffix guards. *)
Ltac exit_pivot :=
  let rec choose A prefix rest :=
    lazymatch rest with
    | @cons _ ?h ?t =>
      first [solve [exists prefix, t; split; [reflexivity | exit_finite 48%nat]]
            |let next := eval cbv [app] in (app prefix (@cons A h (@nil A))) in
             choose A next t]
    end in
  hnf;
  lazymatch goal with
  | |- exists _, _ /\ _ = _ => eexists; split; [hnf | reflexivity]
  end;
  lazymatch goal with
  | |- exists l r, ?xs = @app ?A l (?x :: r) /\ _ =>
    is_ground x; is_ground xs;
    let values := eval vm_compute in xs in choose A (@nil A) values
  end.

(* Keep choices open until all sibling constraints have closed. A bound
   with a known endpoint proposes finite positions, while an equation can
   determine a different witness at each position. *)
Ltac exit_positions x n :=
  is_evar x; is_ground n;
  let size := eval vm_compute in n in
  let ok := eval vm_compute in (Nat.leb size 128) in constr_eq ok true;
  let rec propose z fuel :=
    lazymatch fuel with
    | S ?rest => unify x z + propose (S z) rest
    end in propose O size.
Ltac exit_naturals :=
  lazymatch goal with
  | |- exists _ : nat, _ => eexists; exit_naturals
  | |- _ /\ _ => split; exit_naturals
  | |- _ \/ _ => (left + right); exit_naturals
  | |- (?x < ?hi)%nat =>
      tryif is_evar x then (exit_positions x hi; vm_compute; lia)
      else (vm_compute; lia)
  | |- @eq _ _ _ => reflexivity
  | |- List.Forall _ _ => relation_closure
  | |- forall i : nat, _ => relation_closure
  | |- _ -> _ => intros; vm_compute in *; lia
  | _ => solve [lia] + (progress hnf; exit_naturals)
  end.
Ltac exit_nat_witness P :=
  let rec find t fuel :=
    lazymatch fuel with S ?k =>
      let body := eval hnf in t in
      lazymatch body with
      | exists _ : nat, _ => idtac
      | ?a /\ ?b => first [find a k | find b k]
      end
    end in
  find P 6%nat; exit_naturals.

Ltac exit_fact P :=
  first [is_ground P; solve [exit_proposal P]
        | is_ground P; solve [timeout 2 (unshelve exit_nat_witness P)]
        | is_ground P; solve [exit_pivot]
        | is_ground P; solve [exit_quantified]
        | is_ground P; solve [timeout 1 exit_generated]
        | is_ground P;
         let q := eval hnf in P in
         lazymatch q with
         | forall ys, Coq.Sorting.Permutation.Permutation _ _ -> _ => change q; exit_closed
         | exists _ : list _, _ => solve [timeout 3 (unshelve exit_sequence)]
         | exists i : Z, _ => change q; first [exit_closed | exit_fields ltac:(first [solve [exit_closed] | exit_relation])]
         | (exists i : Z, _) \/ _ =>
            (* Prefer a closed certificate to enumerating integer witnesses. *)
            change q; first [solve [right; exit_closed] | solve [exit_closed] | solve [left; exit_finite 48%nat]]
         | context [forall i, List.In i _ <-> _] => change q; solve [exit_finite 48%nat]
         | context [forall i x, (i < _)%nat -> _] => change q; solve [exit_relation]
         | context [forall i : nat, (0 < i < _)%nat -> _] =>
            first [solve [timeout 1 exit_relation] | solve [timeout 3 (exit_finite 48%nat)]]
         end
        | solve [exit_relation]
        | is_ground P; solve [timeout 3 (exit_finite 48%nat)]].

(* is_ground excludes metavariables but permits local parameters. *)
Ltac exit_local t :=
  match goal with x : _ |- _ => lazymatch t with context [x] => idtac end end.
Ltac exit_constant t :=
  is_ground t; tryif exit_local t then fail else idtac.

(* Use the actual antecedent as the guard proof. Conversion must identify
   the instantiated conclusion with the requested proposition. *)
Ltac exit_instance :=
  match goal with
  | law : ?p |- _ =>
    let q := eval hnf in p in
    lazymatch q with
    | forall x, ?R x ?b -> _ =>
        match goal with F : R ?a b |- _ => exact (law a F) end
    | forall x, ?R ?a x -> _ =>
        match goal with F : R a ?b |- _ => exact (law b F) end
    | forall x, ?R x -> _ =>
        match goal with F : R ?a |- _ => exact (law a F) end
    end
  end.

(* The index range is only a source of counterexamples. Failure to find
   one never discharges a universal or removes a possible witness. *)
Ltac exit_counter hi fuel :=
  lazymatch goal with
  | |- ~ (forall i : Z, _) =>
      lazymatch fuel with S ?k =>
        try_numbers 0 hi ltac:(fun i =>
          refine (counter_forall _ i _); exit_counter hi k)
      end
  | |- ~ (_ -> _) => apply refute_arrow; [exit_closed | exit_counter hi fuel]
  | _ => vm_compute; exit_yes
  end.

(* A single metavariable is shared by ALL leaves of the proved cover.
   Each leaf must refute its guard or equal that same value. *)
Ltac exit_determine source ys guard perm :=
  let xs := eval vm_compute in source in
  let size := eval vm_compute in (List.length xs) in
  let small := eval vm_compute in (Nat.leb size 4) in constr_eq small true;
  let hi := eval vm_compute in (Z.of_nat size - 1) in
  let T := type of ys in let result := open_constr:(_ : T) in
  let K := fresh in
  assert (K : forall zs, Coq.Sorting.Permutation.Permutation zs xs -> guard zs -> zs = result) by
    (refine (exit_arrangements_cover xs (fun zs => guard zs -> zs = result) _);
     cbn [exit_arrangements GroundRelations.check_splits List.app];
     repeat lazymatch goal with |- _ /\ _ => split end;
     first [exact I | lazymatch goal with |- ?P -> _ =>
       first [let q := eval hnf in P in
              let F := fresh in assert (F : ~q) by (exit_counter hi 2%nat);
              intro; exfalso; apply F; assumption
             | intro; reflexivity]
     end]);
  is_ground result;
  let E := fresh in
  assert (E : ys = result) by (apply K; [exact perm | assumption]);
  clear K; try rewrite E.

Ltac exit_restrict :=
  let derive xs ys perm :=
    exit_constant xs; exit_local ys;
    match goal with
    | H : ?guard ys |- _ =>
      let q := eval hnf in (guard ys) in
      lazymatch q with
      | forall i : Z, _ => exit_determine xs ys guard perm
      end
    end in
  match goal with
  | E : Coq.Sorting.Permutation.Permutation ?xs ?ys |- _ =>
    first [derive xs ys (Coq.Sorting.Permutation.Permutation_sym E) | derive ys xs E]
  end.

(* A slice equality determines only the reads within its bounds. *)
Ltac exit_project :=
  repeat match goal with
  | E : sublist ?lo ?hi ?items = ?values |- context [Znth ?i ?items ?d] =>
    exit_constant i; exit_local items; exit_constant values;
    let Q := fresh in
    assert (Q : Znth i items d = Znth (i-lo) values d) by
      (rewrite <- E; rewrite Znth_sublist by exit_closed; now rewrite Z.sub_add);
    rewrite Q; clear Q
  end.

$block

(* Keep all witnesses fixed across every conjunct on the same heap. *)
Ltac exit_check m h :=
  lazymatch goal with
  | |- naive_C_Rules.andp _ _ m => split; exit_check m h
  | |- naive_C_Rules.coq_prop ?P m =>
    change P; first [assumption | reflexivity | solve [symmetry; assumption]
                    | exit_local P; solve [exit_instance]
                    | clear; exit_fact P]
  | |- ?q m =>
      let H := fresh in let T := type of h in
      lazymatch T with ?p m =>
        first [match goal with K : p |-- q |- _ => exact (K m h) end
              | lazymatch p with
               | naive_C_Rules.andp _ q => exact (proj2 h)
               end
              | assert (H : p |-- q) by
                  (clear; first [solve [progress exit_nested_view; exit_reduce; exit_reduce;
                                        try rewrite !Z.add_0_r; exit_permute]
                               | exit_cells]);
                exact (H m h)]
      end
  end.

(* Use the existing sorted-permutation uniqueness theorem also for a
   symbolic projection. Generalization keeps its defining equation until
   the order proof is complete. It gives no information about the frame. *)
Ltac exit_order_views :=
  let canonical xs :=
    exit_local xs; tryif is_var xs then fail else idtac;
    lazymatch goal with |- context [xs] => idtac end;
    let v := fresh "view" in let E := fresh in
    remember xs as v eqn:E in *; revert E;
    progress normalize_order; intro E in
  repeat match goal with
  | H : Coq.Sorting.Permutation.Permutation ?xs ?ys |- _ =>
    first [canonical xs | canonical ys]
  end.

(* A demanded store can locate an index even when the range is large.
   A payload is not a key. Backtrack to other locations with that payload
   unless the whole continuation, including its pure guards, is proved. *)
Ltac exit_locate heap rhs finish :=
  match rhs with
  | context [?store (?base + ?x * ?stride)%Z ?v] =>
      is_evar x; is_ground base; is_ground stride; is_ground v;
      let t := type of (store (base + x * stride) v) in unify t Assertion;
      let ok := eval vm_compute in (Z.ltb 0 stride) in constr_eq ok true;
      match heap with
      | context [store ?a ?w] =>
          is_ground w; is_ground a; unify w v;
          let i := eval vm_compute in ((a - base) / stride)%Z in
          let exact_slot := eval vm_compute in (Z.eqb (base + i * stride) a) in
          constr_eq exact_slot true; unify x i; solve [finish tt]
      end
  end.

Ltac exit_ranges :=
  lazymatch goal with |- ?heap |-- ?rhs =>
    tryif has_evar rhs then
      first [solve [exit_locate heap rhs ltac:(fun _ => exit_ranges)] |
      match rhs with
      | context [(?lo <= ?x)%Z] =>
         is_evar x; is_ground lo;
         match rhs with
         | context [(x < ?hi)%Z] =>
            is_ground hi; small_width lo hi;
            try_numbers lo (hi - 1)%Z ltac:(fun k => unify x k; exit_ranges)
         | context [(x <= ?hi)%Z] =>
            is_ground hi; small_width lo (hi + 1)%Z;
            try_numbers lo hi ltac:(fun k => unify x k; exit_ranges)
         end
      end]
    else
      exit_order_views;
      let m := fresh in let h := fresh in intros m h; exit_check m h
  end.

Ltac exit_subst :=
  repeat match goal with H : ?P |- _ =>
    let q := eval hnf in P in
    lazymatch q with
    | ?x = _ => is_var x; change q in H; subst x
    | _ = ?x => is_var x; change q in H; subst x
    end
  end;
  (* Substitution can leave a known size expressed as a symbolic length. *)
  repeat match goal with
  | E : Zlength ?xs = ?n |- context [Zlength ?xs] =>
    exit_constant n; exit_local xs; rewrite E in *
  | E : ?n = Zlength ?xs |- context [Zlength ?xs] =>
    exit_constant n; exit_local xs; rewrite <- E in *
  end.

(* A call contract may hide a defining list equation in a conjunction.
   Project just that equation, including reducible identities such as an
   empty prefix, and substitute only a variable determined by its RHS. *)
Ltac exit_definitions :=
  let rec project t :=
    let p := type of t in let q := eval hnf in p in
    lazymatch q with
    | _ /\ _ => first [project (proj1 t) | project (proj2 t)]
    | @eq (list _) ?a ?b =>
      let assign x y :=
        let xs := eval hnf in x in is_var xs;
        let E := fresh in assert (E : xs = y) by (first [exact t | symmetry; exact t]);
        progress subst xs in
      first [assign a b | assign b a]
    end in
  repeat match goal with xs : list _, H : ?p |- _ =>
    lazymatch p with context [xs] => project H end
  end.

(* A write changes a value but preserves the array List.length. Derive the
   original spine from the left heap, leaving every old element arbitrary. *)
Ltac exit_overwrite :=
  match goal with
$written
  end;
  match goal with
  | H : Zlength (replace_Znth _ _ _) = ?n |- _ =>
     is_ground n; repeat rewrite Zlength_replace_Znth in H;
     let k := eval vm_compute in (Z.to_nat n) in
     lazymatch type of H with
     | Zlength ?xs = _ =>
       let rec expand ys i :=
         lazymatch i with
         | O => destruct ys; [|rewrite Zlength_correct in H; cbn [List.length] in H; lia]
         | S ?j => let tail := fresh in destruct ys as [|? tail]; [discriminate H | expand tail j]
         end in
       is_var xs; expand xs k
     end
  end.


(* A disjunctive call contract can have a symbolic result. Refute every
   alternative independently. A bounded existential is impossible if a
   necessary conjunct fails everywhere, even when later conjuncts mention
   unconstrained outputs. A universal needs one checked counterexample. *)
Ltac exit_refute H :=
  let p := type of H in let q := eval hnf in p in
  lazymatch q with
  | _ \/ _ => destruct H as [H|H]; exit_refute H
  | _ /\ _ =>
    let K := fresh in destruct H as [H K]; first [exit_refute H | exit_refute K]
  | exists i : Z, ?lo <= i < ?hi /\ @?P i /\ _ =>
    let k := fresh in let B := fresh in let V := fresh in
    destruct H as [k [B [V H]]];
    first [exit_refute H |
      let E := fresh in
      assert (E : forall i : Z, lo <= i < hi -> ~ P i) by (clear; exit_closed);
      exact (E k B V)]
  | forall i : Z, ?lo <= i < ?hi -> _ =>
    small_width lo hi;
    try_numbers lo (hi-1) ltac:(fun k =>
      let bad := fresh in
      assert (bad : lo <= k < hi) by exit_closed;
      let F := fresh in pose proof (H k bad) as F; exit_refute F)
  | _ = _ => first [discriminate H | contradiction]
  | _ -> False => apply H; reflexivity
  | False => exact H
  end.

(* Decide the polarity of a closed bounded guard before looking at its
   heap. The same constructive decision procedure handles either sign. *)
Ltac exit_bounded_conflict H q :=
  let finite p :=
    lazymatch p with context [forall i : Z, _ <= i < _ -> _] =>
      exit_constant p
    end in
  lazymatch q with
  | ?r -> False =>
    let w := eval hnf in r in finite w;
    exfalso; apply H; change w; clear; exit_reflect_formula
  | _ =>
    finite q; exfalso; refine ((_ : ~q) H); clear; exit_reflect_formula
  end.

(* Calls can leave guards for several return choices. Check a closed
   guard for contradiction before reading its heap. Never use agreement
   with the current trace to discard an alternative path. *)
Ltac exit_impossible :=
  first [match goal with H : ?P |- _ =>
           let q := eval hnf in P in
           lazymatch q with
           | _ \/ _ => lazymatch q with context [@ex Z _] => exfalso; exit_refute H end
           | _ => exit_bounded_conflict H q
           end
         end |
  match goal with
  | H : ?P |- _ =>
    let t := type of P in constr_eq t Prop;
    lazymatch P with
    | Z.le _ _ => fail
    | Z.ge _ _ => fail
    | Z.lt _ _ => fail
    | Z.gt _ _ => fail
    | forall _ : Z, _ => fail
    | _ => idtac
    end;
    tryif match goal with x : Z |- _ => lazymatch P with context [x] => idtac end end then fail else
    let q := eval vm_compute in P in
    lazymatch q with
    | ?x = ?y => tryif constr_eq x y then fail else discriminate H
    | ?x = ?x -> False => exfalso; apply H; reflexivity
    | _ \/ _ => exfalso; refine ((_ : ~q) H); clear; exit_no
    | (_ \/ _) -> False => exfalso; apply H; clear; vm_compute; relation_closure
    (* Keep the guard syntax for the cover proof. The computed form is
       used only to distinguish the two polarities. *)
    | @ex Z _ =>
      exit_constant P; let r := eval hnf in P in
      exfalso; refine ((_ : ~r) H); clear; exit_reflect_bounded
    | @ex Z _ -> False => exit_constant P; exfalso; apply H; clear; hnf; exit_reflect_bounded
    | False => exfalso; exact H
    end
  end].
Ltac guided_return :=
  lazymatch goal with
  | |- _ \/ _ => first [solve [right; guided_return] | left; guided_return]
  | |- naive_C_Rules.derivable1 ?src (naive_C_Rules.orp ?a ?b) =>
      let H := fresh in let m := fresh "state" in let h := fresh "held" in
      first [assert (H : src |-- b) by guided_return; intros m h; right; exact (H m h)
            |assert (H : src |-- a) by guided_return; intros m h; left; exact (H m h)]
  | |- naive_C_Rules.derivable1 _ _ =>
      normalize_context; exit_subst;
      try solve [timeout 1 exit_impossible]; exit_definitions; try exit_overwrite;
      try exit_restrict; exit_project;
      (* Unrestricted application converts a pure existential into a heap
         witness and separates it from the guard that determines its range. *)
      repeat lazymatch goal with
      | |- _ |-- @naive_C_Rules.exp _ _ => apply naive_C_Rules.exp_exp_right; eexists
      end;
      try lazymatch goal with |- _ |-- ?rhs => has_evar rhs; exit_offsets end;
      first [solve [exit_read_block;
                    repeat lazymatch goal with
                    | |- _ |-- ?rhs => has_evar rhs; exit_binding
                    end; exit_ranges]
            | repeat exit_binding; exit_ranges]
  | |- forall _, _ => intros; guided_return
  end.
""")
