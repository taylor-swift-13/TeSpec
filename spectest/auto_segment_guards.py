"""Check dependent bounded quantifiers after the spatial witness is fixed.

Each guard gets a proof-carrying Boolean. Failure, including an interval
above the work cap, leaves the unrestricted original goal available.
"""


def segment_guards(states, *, closed=False):
    attempts = []
    if states:
        attempts.append("solve [transition_seed]")
    if closed:
        attempts.append("solve [guard_closed]")
    return _GUARDS.replace("SEED sg_facts", " | ".join([*attempts, "sg_facts"]))


_GUARDS = r"""
(* The flag and the theorem travel together, also under binders. *)
Definition segment_check (P : Prop) := { b : bool | b = true -> P }.
Definition sg_flag P (d : segment_check P) := proj1_sig d.
Definition sg_dec P (d : {P}+{~P}) : segment_check P.
Proof.
  destruct d; [exists true | exists false]; [auto|discriminate].
Defined.
Definition sg_and P Q (a : segment_check P) (b : segment_check Q) : segment_check (P /\ Q).
Proof.
  destruct a as [x A], b as [y B]. exists (Coq.Init.Datatypes.andb x y).
  rewrite Bool.andb_true_iff. tauto.
Defined.
Definition sg_or P Q (a : segment_check P) (b : segment_check Q) : segment_check (P \/ Q).
Proof.
  destruct a as [x A], b as [y B]. exists (Coq.Init.Datatypes.orb x y).
  rewrite Bool.orb_true_iff. tauto.
Defined.
Definition sg_all (lo hi : Z) (P : Z -> Prop) (d : forall x, segment_check (P x)) :
  segment_check (forall x, lo <= x < hi -> P x).
Proof.
  destruct (Z_le_dec (hi-lo) 128) as [K|K]; [|exists false; discriminate].
  exists (Coq.Lists.List.forallb (fun i => sg_flag _ (d (lo + Z.of_nat i)))
                  (Coq.Lists.List.seq 0 (Z.to_nat (hi-lo)))).
  rewrite Coq.Lists.List.forallb_forall. intros W x B.
  specialize (W (Z.to_nat (x-lo)) ltac:(apply Coq.Lists.List.in_seq; lia)).
  replace (lo+Z.of_nat (Z.to_nat (x-lo))) with x in W by lia.
  exact (proj2_sig (d x) W).
Defined.
Definition sg_strict (lo hi : Z) (P : Z -> Prop) (d : forall x, segment_check (P x)) :
  segment_check (forall x, lo < x < hi -> P x).
Proof.
  destruct (sg_all (lo+1) hi P d) as [b h]. exists b; intros E x H; apply h; [exact E|lia].
Defined.
Definition sg_some (lo hi : Z) (P : Z -> Prop) (d : forall x, segment_check (P x)) :
  segment_check (exists x, lo <= x < hi /\ P x).
Proof.
  destruct (Z_le_dec (hi-lo) 128) as [K|K]; [|exists false; discriminate].
  exists (Coq.Lists.List.existsb (fun i => sg_flag _ (d (lo + Z.of_nat i)))
                  (Coq.Lists.List.seq 0 (Z.to_nat (hi-lo)))).
  rewrite Coq.Lists.List.existsb_exists. intros [i [W E]]; apply Coq.Lists.List.in_seq in W.
  exists (lo+Z.of_nat i); split; [lia|exact (proj2_sig (d _) E)].
Defined.
(* Move a bound to its own witness. The dependency check in the
   pattern rejects a guard that mentions the following binder. *)
Lemma sg_pull (A B : Type) (D : A -> Prop) (P : A -> B -> Prop) :
  (exists x, D x /\ exists y, P x y) -> exists x y, D x /\ P x y.
Proof. intros [x [d [y p]]]. exists x, y; split; assumption. Qed.
(* Reflect the positive fragment only. Each nested interval checks its
   own extent after instantiation, before allocating unary indices. A
   negative flag gives no evidence about the negation. *)
Ltac sg_build :=
 lazymatch goal with
 | |- segment_check (?p /\ ?q) => apply sg_and; sg_build
 | |- segment_check (?p \/ ?q) => apply sg_or; sg_build
 | |- segment_check (forall x, ?lo <= x < ?hi -> @?P x) =>
   apply (sg_all lo hi P); intro; sg_build
 | |- segment_check (forall x, ?lo < x < ?hi -> @?P x) =>
   apply (sg_strict lo hi P); intro; sg_build
 | |- segment_check (exists x, ?lo <= x < ?hi /\ @?P x) =>
   apply (sg_some lo hi P); intro; sg_build
 | |- segment_check ?p =>
   first [solve [apply sg_dec; first [apply Z.eq_dec | apply Z_le_dec | apply Z_lt_dec
          | apply Z_gt_dec | apply Z_ge_dec | apply Bool.bool_dec
          | apply decide_arrow; decide_guard | unfold not; apply decide_arrow; [decide_guard|right;tauto]]]
         | let q := eval hnf in p in progress change (segment_check q); sg_build]
 end.
Ltac segment_reflect :=
 lazymatch goal with |- ?P =>
    let d := constr:(ltac:(sg_build) : segment_check P) in
    apply (proj2_sig d); vm_compute; reflexivity
 end.
(* For n elements and k appends, ignoring mandatory cons cells leaves
   C(n+k,k) weak compositions. Each partial decomposition adds one
   impossible cons branch. Their sum is bounded by C(n+k+1,k).
   Check this incrementally before the first case split. *)
Ltac sg_cuts xs H :=
  small_extent (Zlength xs);
  let n := eval vm_compute in (Zlength xs) in
  let rec budget spine k cost :=
    lazymatch spine with
    | (?p ++ ?r)%list =>
      is_var p; let j := eval vm_compute in (k + 1)%Z in
      let next := eval vm_compute in (Z.div (cost * (n + j + 1)) j) in
      small_extent next; budget r j next
    | _ :: ?r => budget r k cost
    | _ => is_var spine
    end in
  lazymatch type of H with _ = ?rhs => budget rhs 0%Z 1%Z end;
  (* A nil prefix removes an append. A cons prefix consumes one
     observed element. Every possible decomposition must prove the goal. *)
  let rec visit H :=
    lazymatch type of H with
    | _ = (?p ++ _)%list =>
      is_var p; destruct p; cbn [List.app] in H; visit H
    | _ :: _ = ?x :: _ =>
      is_var x; let E := fresh in injection H as E H; subst x; visit H
    | _ = ?p =>
      first [discriminate H | is_var p; subst p;
             solve [segment_reflect | vm_compute; intuition discriminate]]
    end in
  let ys := eval vm_compute in xs in change xs with ys in H; visit H.
Ltac sg_facts :=
  first [assumption | reflexivity | solve [hnf; finite_permutation]
    | solve [segment_reflect] | solve [lia] |
    solve [hnf; lazymatch goal with
      | |- _ \/ _ => first [solve [left; sg_facts] | right; sg_facts]
      | |- exists x y, @?D x /\ @?P x y =>
        apply (sg_pull _ _ D P); segment_reflect
      | |- List.Forall _ _ => constructor; sg_facts
      | |- _ /\ _ => split; sg_facts
      | |- forall _, _ => intros; normalize_context;
        first [solve [match goal with H : ?xs = (_ ++ _)%list |- _ => sg_cuts xs H end]
          | repeat match goal with H : context [Zlength ?l] |- _ =>
              is_ground l; let k := eval vm_compute in (Zlength l) in
              lazymatch k with Z0 => idtac | Zpos _ => idtac end; progress change (Zlength l) with k in H end;
            repeat progress split_index; first [lia | vm_compute; easy | segment_reflect]]
      end]].
Ltac segment_assignment :=
 lazymatch goal with
 | |- _ \/ _ => first [solve [right; segment_assignment] | left; segment_assignment]
 | _ => assignment_arm_with ltac:(solve [
            assignment_check_using ltac:(repeat read_shape)
             ltac:(pack_segments) ltac:(first [SEED sg_facts])])
 end.
"""
