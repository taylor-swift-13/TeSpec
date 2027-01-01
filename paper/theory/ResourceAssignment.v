(* One alternative, after resolving addresses and splitting the heap into
   disjoint slots. K records the predicate and all known arguments. X is
   the set of local existential names, V the payload sort. A repeated
   name means the same value, even at two different keys. *)
From Coq Require Import List PeanoNat Sorting.Permutation.
Import ListNotations.

Section ResourceAssignment.
  Context {K X V : Type}.
  Variables (key_eq : forall a b : K, {a = b} + {a <> b})
            (var_eq : forall a b : X, {a = b} + {a <> b})
            (val_eq : forall a b : V, {a = b} + {a <> b}).
  Variable seed : X -> V.

  Definition slot_functional (h : list (K * V)) :=
    forall k v w, In (k,v) h -> In (k,w) h -> v = w.

  Lemma distinct_slots_functional h :
    NoDup (map fst h) -> slot_functional h.
  Proof.
    induction h as [|[k v] h IH]; intros H a x y P Q; [contradiction|].
    inversion H as [|? ? N D]; subst.
    destruct P as [P|P], Q as [Q|Q].
    - congruence.
    - inversion P; subst. exfalso. apply N. exact (in_map fst _ _ Q).
    - inversion Q; subst. exfalso. apply N. exact (in_map fst _ _ P).
    - exact (IH D a x y P Q).
  Qed.

  Fixpoint pull_slot k (h : list (K * V)) : option (V * list (K * V)) :=
    match h with
    | [] => None
    | (j,v) :: t =>
        if key_eq k j then Some (v,t) else
        match pull_slot k t with
        | Some (w,u) => Some (w,(j,v)::u)
        | None => None
        end
    end.

  Lemma pull_slot_spec k h :
    match pull_slot k h with
    | Some (v,u) => Permutation h ((k,v)::u)
    | None => forall v, ~ In (k,v) h
    end.
  Proof.
    induction h as [|[j v] t IH]; simpl; [tauto|].
    destruct (key_eq k j) as [->|N]; [reflexivity|].
    destruct (pull_slot k t) as [[w u]|].
    - eapply Permutation_trans; [apply perm_skip; exact IH|apply perm_swap].
    - intros w [E|I]; [congruence|exact (IH w I)].
  Qed.

  Definition slot_values (d : list (K * X)) (r : X -> V) :=
    map (fun a => (fst a, r (snd a))) d.
  Definition slot_agreement (d : list (K * X)) (s r : X -> V) :=
    forall x, In x (map snd d) -> s x = r x.

  (* Read each slot once. On the way back, check each value against all
     later uses of the name. Seed values survive only outside this branch. *)
  Fixpoint assign_slots (d : list (K * X)) h : option ((X -> V) * list (K * V)) :=
    match d with
    | [] => Some (seed,h)
    | (k,x)::t =>
        match pull_slot k h with
        | None => None
        | Some (v,u) =>
            match assign_slots t u with
            | None => None
            | Some (s,f) =>
                if in_dec var_eq x (map snd t) then
                  if val_eq (s x) v then Some (s,f) else None
                else Some ((fun y => if var_eq y x then v else s y),f)
            end
        end
    end.

  (* A permutation counts occurrences. The same occurrence cannot satisfy
     two demands or appear in both the matched part and the frame. *)
  Theorem assign_slots_sound d h r f :
    assign_slots d h = Some (r,f) -> Permutation h (slot_values d r ++ f).
  Proof.
    revert h r f. induction d as [|[k x] t IH]; intros h r f E; simpl in E.
    - inversion E; subst. reflexivity.
    - pose proof (pull_slot_spec k h) as P.
      destruct (pull_slot k h) as [[v u]|]; [|discriminate].
      destruct (assign_slots t u) as [[s g]|] eqn:A; [|discriminate].
      specialize (IH u s g A). eapply Permutation_trans; [exact P|].
      destruct (in_dec var_eq x (map snd t)) as [I|N].
      + destruct (val_eq (s x) v) as [<-|]; [|discriminate].
        inversion E; subst. now apply perm_skip.
      + inversion E; subst. simpl. destruct (var_eq x x); [|contradiction].
        apply perm_skip. unfold slot_values in *. erewrite map_ext_in; [exact IH|].
        intros [j y] J. simpl. destruct (var_eq y x) as [->|]; [|reflexivity].
        exfalso. apply N. exact (in_map snd _ _ J).
  Qed.

  Theorem assign_slots_complete d h r f :
    slot_functional h -> Permutation h (slot_values d r ++ f) ->
    exists s g, assign_slots d h = Some (s,g) /\
                slot_agreement d s r /\ Permutation g f.
  Proof.
    revert h. induction d as [|[k x] t IH]; intros h F P.
    - exists seed, h. split; [reflexivity|]. split; [intros y Y; contradiction|exact P].
    - simpl in P |- *. pose proof (pull_slot_spec k h) as A.
      destruct (pull_slot k h) as [[v u]|].
      2: { exfalso. apply (A (r x)). eapply Permutation_in; [symmetry; exact P|now left]. }
      assert (Veq : v = r x).
      { eapply F; eapply Permutation_in; [symmetry; exact A|now left|symmetry; exact P|now left]. }
      subst v.
      assert (Fu : slot_functional u).
      { intros j a b L R. apply (F j); eapply Permutation_in;
          [symmetry; exact A|now right|symmetry; exact A|now right]. }
      assert (U : Permutation u (slot_values t r ++ f)).
      { apply (Permutation_cons_inv (a := (k,r x))). now transitivity h. }
      destruct (IH u Fu U) as (s & g & E & B & G). rewrite E.
      destruct (in_dec var_eq x (map snd t)) as [I|N].
      + destruct (val_eq (s x) (r x)); [|contradiction (B _ I)].
        exists s, g. split; [reflexivity|]. split; [|exact G].
        intros y [<-|Y]; auto.
      + eexists _, g. split; [reflexivity|]. split; [|exact G].
        intros y Y. simpl in Y. destruct (var_eq y x) as [->|Ne]; [reflexivity|].
        destruct Y as [E'|Y]; [congruence|exact (B y Y)].
  Qed.

  (* Keep all guards and remaining spatial obligations in the check.
     An exact entailment can require an empty frame. *)
  Theorem assign_slots_exact d h (valid : (X -> V) -> list (K * V) -> Prop) :
    slot_functional h ->
    (forall s r g f, slot_agreement d s r -> Permutation g f ->
                     valid r f -> valid s g) ->
    (match assign_slots d h with
     | Some (s,g) => valid s g
     | None => False
     end) <->
    exists r f, Permutation h (slot_values d r ++ f) /\ valid r f.
  Proof.
    intros F Stable. split.
    - destruct (assign_slots d h) as [[s g]|] eqn:A; [|contradiction].
      intro H. exists s, g. split; [now apply assign_slots_sound|exact H].
    - intros (r & f & P & H).
      destruct (assign_slots_complete d h r f F P) as (s & g & A & B & G).
      rewrite A. exact (Stable s r g f B G H).
  Qed.
End ResourceAssignment.

(* Each request succeeds alone, yet they cannot share a binding. *)
Example conflicting_slot_values :
  let choose := assign_slots Nat.eq_dec Nat.eq_dec Nat.eq_dec (fun _ => 0) in
  let h := [(1,3); (2,4)] in
  choose [(1,0)] h <> None /\ choose [(2,0)] h <> None /\
  choose [(1,0);(2,0)] h = None.
Proof. cbv. repeat split; discriminate. Qed.
