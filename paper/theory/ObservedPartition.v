(* A finite tree describes the constructor trials actually attempted for a
   single assertion. The frontend resolves local slots and fresh coordinates.
   A rejected trial is inconclusive. It cannot supply the next trial's input. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects ObservedCells ObservationFrames.
Import ListNotations.
Set Implicit Arguments.

(* A permission demands only a typed slot. The original cell belongs to
   the split even when the demand forgets its payload. This is a sufficient
   check for such a demand. A stricter executor comparing initialization
   states can restrict permission matches to uninitialized cells. *)
Fixpoint partition_take (l : slot) (h : heap) : option (cell * heap) :=
  match h with
  | [] => None
  | x :: t =>
      if slot_dec l (loc x) then Some (x,t)
      else option_map (fun p => (fst p, x :: snd p)) (partition_take l t)
  end.

Lemma partition_take_sound l h x k :
    partition_take l h = Some (x,k) -> loc x = l /\ Permutation h (x :: k).
Proof.
  revert k. induction h as [|y h IH]; simpl; intros k H; [discriminate|].
  destruct (slot_dec l (loc y)).
  - inversion H; subst. split; [reflexivity|apply Permutation_refl].
  - destruct (partition_take l h) as [[z f]|] eqn:E; [|discriminate].
    inversion H; subst. destruct (IH f eq_refl) as [L P]. split; [exact L|].
    eapply Permutation_trans; [apply perm_skip, P|apply perm_swap].
Qed.

Fixpoint partition_permissions (ls : list slot) (h : heap) : option (heap * heap) :=
  match ls with
  | [] => Some ([],h)
  | l :: rest =>
      match partition_take l h with
      | None => None
      | Some (x,t) =>
          option_map (fun p => (x :: fst p, snd p)) (partition_permissions rest t)
      end
  end.

Lemma partition_permissions_sound ls h u k :
    partition_permissions ls h = Some (u,k) ->
    map loc u = ls /\ Permutation h (u ++ k).
Proof.
  revert h u. induction ls as [|l ls IH]; simpl; intros h u H.
  - inversion H; subst. split; [reflexivity|apply Permutation_refl].
  - destruct (partition_take l h) as [[x t]|] eqn:E; [|discriminate].
    destruct (partition_permissions ls t) as [[v f]|] eqn:D; [|discriminate].
    inversion H; subst. destruct (partition_take_sound _ _ E) as [L P].
    destruct (IH _ _ D) as [M Q]. simpl. split; [now rewrite L, M|].
    eapply Permutation_trans; [exact P|now apply perm_skip].
Qed.

(* A continuation cannot select a consumed slot again, even with a
   different claim about its value or initialization state. *)
Lemma partition_slot_removed n u k :
    legal n (u ++ k) -> forall l, In l (map loc u) -> ~ In l (map loc k).
Proof.
  induction u as [|x u IH]; simpl; [tauto|].
  intros [A [B L]] l [<-|I] J; [|exact (IH L l I J)].
  apply in_map_iff in J. destruct J as [y [E I]].
  specialize (B y (in_or_app _ _ _ (or_intror I))).
  unfold address_ok, apart, stop, start in *. rewrite E in B. lia.
Qed.

Section Partition.
  Context {X A : Type}.
  Variable dec : forall a b : X, {a = b} + {a <> b}.
  Variable writable : X -> bool.
  Variable accepts : A -> (X -> option Z) -> bool.

  (* A leaf identifies one alternative with all of its accumulated guards.
     A permission consumes a typed slot but never binds a payload. *)
  Inductive partition_tree :=
  | PartitionLeaf (a : A)
  | PartitionRead (xs : list (@observation X)) (ls : list slot) (q : partition_tree)
  | PartitionTry (p q : partition_tree).

  (* A call exports precisely the requested coordinates, in declaration
     order. The values are independent of how local witnesses are completed. *)
  Fixpoint partition_export (keys : list X) (s : X -> option Z) : option (list Z) :=
    match keys with
    | [] => Some []
    | x :: xs =>
        match s x with
        | Some v => option_map (cons v) (partition_export xs s)
        | None => None
        end
    end.

  Lemma partition_export_sound keys s vs :
      partition_export keys s = Some vs ->
      forall r, agrees s r -> map r keys = vs.
  Proof.
    revert vs. induction keys as [|x xs IH]; intros vs E r R; simpl in *.
    - now inversion E.
    - destruct (s x) as [v|] eqn:V; [|discriminate].
      destruct (partition_export xs s) as [tail|] eqn:T; [|discriminate].
      inversion E; subst. now rewrite (R x v V), (IH tail eq_refl r R).
  Qed.

  Variable keys : list X.
  Fixpoint partition_run (exact : bool) (p : partition_tree) s (h : heap)
      : option (A * list Z * @fragment X) :=
    match p with
    | PartitionLeaf a =>
        if accepts a s then
          match partition_export keys s with
          | None => None
          | Some vs =>
              match exact, h with
              | true, _ :: _ => None
              | _, _ => Some (a, vs, Fragment s [] h)
              end
          end
        else None
    | PartitionRead xs ls q =>
        match consume dec writable xs s h with
        | None => None
        | Some b =>
            match partition_permissions ls (remainder b) with
            | None => None
            | Some (u,k) =>
                match partition_run exact q (updated b) k with
                | None => None
                | Some (a,vs,c) => Some (a,vs, Fragment (updated c)
                    (observed b ++ u ++ observed c) (remainder c))
                end
            end
        end
    | PartitionTry left_branch right_branch =>
        match partition_run exact left_branch s h with
        | Some hit => Some hit
        | None => partition_run exact right_branch s h
        end
    end.

  (* Erasing a permission prefix leaves exactly the same export and
     bindings as running the suffix on the residual heap, starting from s.
     No payload of a permission is passed to that suffix. *)
  Theorem partition_permission_step n exact ls q s h a values b :
      legal n h ->
      partition_run exact (PartitionRead [] ls q) s h = Some (a,values,b) ->
      exists u k c, map loc u = ls /\ Permutation h (u ++ k) /\
        (forall l, In l ls -> ~ In l (map loc k)) /\
        partition_run exact q s k = Some (a,values,c) /\
        updated b = updated c /\ observed b = u ++ observed c /\ remainder b = remainder c.
  Proof.
    intros L H. cbn [partition_run consume updated observed remainder] in H.
    destruct (partition_permissions ls h) as [[u k]|] eqn:E; [|discriminate].
    destruct (partition_run exact q s k) as [[[t vs] c]|] eqn:R; [|discriminate].
    inversion H; subst. destruct (partition_permissions_sound _ _ E) as [M P].
    exists u, k, c. split; [exact M|]. split; [exact P|]. split.
    - rewrite <- M. exact (partition_slot_removed n u k (legal_perm n P L)).
    - split; [exact R|]. repeat split; reflexivity.
  Qed.

  Variable guard : A -> (X -> Z) -> Prop.
  Hypothesis accepted : forall a s, accepts a s = true ->
    forall r, agrees s r -> guard a r.

  (* All reads and the final guard use one valuation and one branch. *)
  Fixpoint partition_path p a r d : Prop :=
    match p with
    | PartitionLeaf b => a = b /\ d = [] /\ guard b r
    | PartitionRead xs ls q =>
        exists u k, d = map (denotes r) xs ++ u ++ k /\ map loc u = ls /\
          partition_path q a r k
    | PartitionTry l q => partition_path l a r d \/ partition_path q a r d
    end.

  Theorem partition_run_sound exact p s h a values b :
      partition_run exact p s h = Some (a,values,b) ->
      refines_binding writable s (updated b) /\
      partition_export keys (updated b) = Some values /\
      Permutation h (observed b ++ remainder b) /\
      (exact = true -> remainder b = []) /\
      forall r, agrees (updated b) r -> partition_path p a r (observed b).
  Proof.
    revert s h a values b. induction p as [t|xs ls q IH|l IL q IQ]; intros s h a values b H;
      cbn [partition_run] in H.
    - destruct (accepts t s) eqn:G; [|discriminate].
      destruct (partition_export keys s) as [vs|] eqn:V; [|discriminate].
      destruct exact, h; try discriminate; inversion H; subst; simpl.
      all: split; [apply refine_refl|]; split; [exact V|]; split; [apply Permutation_refl|];
        split; [congruence|]; intros r R; repeat split; exact (@accepted a s G r R).
    - destruct (consume dec writable xs s h) as [f|] eqn:C; [|discriminate].
      destruct (partition_permissions ls (remainder f)) as [[u k]|] eqn:S;
        [|discriminate].
      destruct (partition_run exact q (updated f) k) as [[[t vs] g]|] eqn:D; [|discriminate].
      inversion H; subst. cbn [updated observed remainder].
      destruct (consume_sound _ _ _ _ _ C) as (U & P & _ & M).
      destruct (partition_permissions_sound _ _ S) as [Slots Split].
      destruct (IH _ _ _ _ _ D) as (V & Ex & Q & E & Path).
      split; [exact (refine_trans U V)|]. split; [exact Ex|]. split.
      + rewrite <- !app_assoc. eapply Permutation_trans; [exact P|].
        apply Permutation_app_head. eapply Permutation_trans; [exact Split|].
        now apply Permutation_app_head.
      + split; [exact E|]. intros r R. exists u, (observed g).
        split; [now rewrite (M r (agree_before V R))|]. split; [exact Slots|exact (Path r R)].
    - destruct (partition_run exact l s h) as [[[t vs] g]|] eqn:L.
      + inversion H; subst. destruct (IL _ _ _ _ _ L) as (U & Ex & P & E & Path).
        split; [exact U|]. split; [exact Ex|]. split; [exact P|]. split; [exact E|].
        intros r R. left. now apply Path.
      + destruct (IQ _ _ _ _ _ H) as (U & Ex & P & E & Path).
        split; [exact U|]. split; [exact Ex|]. split; [exact P|]. split; [exact E|].
        intros r R. right. now apply Path.
  Qed.

  (* A successful observation hands the original state to its continuation.
     The valuation and frame describe the proof query only. *)
  Definition partition_observe {Y : Type} p s h (k : (X -> option Z) -> heap -> Y) :=
    match partition_run false p s h with
    | Some _ => Some (k s h)
    | None => None
    end.

  Section Uses.
    Variable n : Z.
    Variable p : partition_tree.
    Variable s : X -> option Z.
    Variable h : heap.
    Variable a : A.
    Variable values : list Z.
    Variable b : @fragment X.
    Variable input : X -> Z.
    Hypothesis rigid : agrees s input.
    Hypothesis legal_source : legal n h.
    Let d := observed b.
    Let f := remainder b.
    Let witness := fill (updated b) input.

    Theorem partition_joint exact :
        partition_run exact p s h = Some (a,values,b) ->
        agrees_on_inputs writable s input witness /\ partition_path p a witness d /\
        map witness keys = values /\
        Permutation h (d ++ f) /\ (forall x y, In x d -> In y f -> apart x y) /\
        (forall l, In l (map loc d) -> ~ In l (map loc f)) /\
        (exact = true -> Permutation h d).
    Proof.
      intro H. destruct (partition_run_sound _ _ _ _ H) as (U & Ex & P & E & Path).
      assert (R : agrees (updated b) witness).
      { intros x z T. unfold witness, fill. now rewrite T. }
      split.
      - split; [exact (agree_before U R)|]. intros x W.
        unfold witness, fill. rewrite (proj2 U x W).
        destruct (s x) eqn:T; [symmetry; now apply rigid|reflexivity].
      - split; [exact (Path witness R)|].
        split; [exact (@partition_export_sound keys (updated b) values Ex witness R)|].
        split; [exact P|]. split.
        + exact (legal_parts _ _ _ (legal_perm n P legal_source)).
        + split; [exact (partition_slot_removed n d f (legal_perm n P legal_source))|].
          intro T. now rewrite (E T), app_nil_r in P.
    Qed.

    Theorem partition_exact (P : heap -> Prop) :
        partition_run true p s h = Some (a,values,b) ->
        (forall r u, agrees_on_inputs writable s input r -> partition_path p a r u -> P u) ->
        (forall u, Permutation h u -> P u -> P h) -> P h.
    Proof.
      intros H Fold Stable. destruct (partition_joint true H) as (U & Q & _ & _ & _ & _ & E).
      exact (Stable d (E eq_refl) (Fold witness d U Q)).
    Qed.

    (* The fold premise connects this tree to its original assertion.
       Local names are resolved in e before the typed cell search. *)
    Theorem partition_read_only {G : Set -> Type} (e : observed_env G)
        (I : observed_formula G) :
        partition_run false p s h = Some (a,values,b) ->
        (forall r u, agrees_on_inputs writable s input r -> partition_path p a r u ->
          observed_holds n I e u) ->
        observed_holds n (ObservedStar I
          (ObservedAtom (fun (_ : unit) u => u = f) (ObservedLit tt))) e h /\
        forall (Y : Type) (k : (X -> option Z) -> heap -> Y),
          partition_observe p s h k = Some (k s h).
    Proof.
      intros H Fold. destruct (partition_joint false H) as (A0 & Q & T & P & _).
      split.
      - split; [exact legal_source|]. exists d, f. split; [exact P|].
        split; [exact (Fold witness d A0 Q)|reflexivity].
      - intros Y k. unfold partition_observe. now rewrite H.
    Qed.

    (* The same visible tuple instantiates the declaration on both sides.
       The postcondition may use this tuple but never a local witness. *)
    Theorem partition_call {Y B : Type} (decl : list Z -> contract Y B)
        (next : Z -> heap -> @tree Y B) :
        let c := decl values in
        partition_run false p s h = Some (a,values,b) ->
        (forall r u, agrees_on_inputs writable s input r -> partition_path p a r u ->
          region (decl (map r keys)) u) ->
        caller c h -> pre_fact c -> frame c f ->
        (exists z v k, permits n c d f z v k) ->
        (forall z v k, permits n c d f z v k -> incl f k -> winning n (next v k) k) ->
        winning n (Invoke c next) h.
    Proof.
      intros c H Fold C Pre F Live Continue.
      destruct (partition_joint false H) as (A0 & Q & T & P & _).
      assert (M : matches n c h d f).
      { split; [exact legal_source|]. split; [exact P|]. split; [|exact F].
        unfold c. rewrite <- T. exact (Fold witness d A0 Q). }
      cbn [winning]. split; [exact C|]. split; [exact Pre|].
      exists d, f. split; [exact M|]. split; [exact Live|].
      intros z v k R. apply (Continue z v k R).
      destruct (returned_frame M (proj1 R)) as (u & _ & _ & Keep).
      intros x Xf. exact (proj1 (proj2 (Keep x Xf))).
    Qed.
  End Uses.
End Partition.

Section PartitionExamples.
  Import Checks.
  Open Scope Z_scope.
  Definition trial_read (addr : Z) (branch : bool) : @partition_tree bool bool :=
    PartitionRead [Observe word (Lit addr) (Var true)] [] (PartitionLeaf branch).
  Definition trial_export := partition_run Bool.bool_dec (fun _ => true)
      (fun (a : bool) (_ : bool -> option Z) => a).
  Definition trial_run := trial_export [true].
  Definition trial_heap := [datum 4 5; datum 8 7].
  Definition trial_blank (_ : bool) : option Z := None.
  Definition trial_choice := PartitionTry (trial_read 4 false) (trial_read 8 true).

  (* A failed branch bound the same variable to 5. The successful branch
     must read 7 and leave the first cell in its frame. *)
  Example partition_rewinds_failed_binding :
      trial_run false (trial_read 4 false) trial_blank trial_heap = None /\
      (exists b, trial_run false trial_choice trial_blank trial_heap = Some (true,[7],b) /\
        updated b true = Some 7 /\ observed b = [datum 8 7] /\ remainder b = [datum 4 5]) /\
      ~ partition_path (fun a (_ : bool -> Z) => a = true)
           trial_choice true (fun _ => 5) [datum 8 7].
  Proof.
    split; [reflexivity|]. split; [eexists; repeat split; reflexivity|].
    intros [(u & d & E & _)|(u & d & E & _)]; discriminate E.
  Qed.

  (* If a later leaf never supplies the exported coordinate, its guard
     alone cannot authorize exporting the failed branch's value. *)
  Example partition_no_stale_export :
      trial_run false (PartitionTry (trial_read 4 false) (PartitionLeaf true))
        trial_blank trial_heap = None.
  Proof. reflexivity. Qed.

  Example partition_permission_not_reusable (v : option Z) :
    let l := Slot 12 word in
    let q := PartitionRead [Observe word (Lit 8) (Var true)] [l] (PartitionLeaf true) in
    let h := [datum 8 7; Cell l v] in
    (exists b, trial_run true q trial_blank h = Some (true,[7],b) /\
       observed b = h /\ remainder b = []) /\
    trial_run false (PartitionRead [] [l] q) trial_blank h = None /\
    trial_run true trial_choice trial_blank trial_heap = None.
  Proof. cbn zeta. split; [eexists; repeat split; reflexivity|split; reflexivity]. Qed.

  (* Even a known payload is unavailable to With. Its exact value survives
     only in the consumed fragment. A later read of that slot fails. *)
  Example partition_initialized_permission (v : Z) :
    let l := Slot 8 word in
    let q := PartitionRead [] [l] (PartitionLeaf true) in
    let h := [datum 4 5; datum 8 v] in
    trial_export [] false q trial_blank h =
      Some (true, [], Fragment trial_blank [datum 8 v] [datum 4 5]) /\
    trial_run false q trial_blank h = None /\
    trial_run false (PartitionRead [] [l] (trial_read 8 true)) trial_blank h = None /\
    partition_permissions [Slot 8 (Layout 1 4 4)] h = None.
  Proof. repeat split; reflexivity. Qed.
End PartitionExamples.
