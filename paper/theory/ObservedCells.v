(* Recovering arguments of a spatial predicate from a finite caller heap.

   A clause exposes a list of initialized typed cells and at most one
   residual goal. A goal may represent an entire conjunction of predicates.
   Clauses and their guards come from a fixed interpretation. The search
   policy chooses only an index. Logical coordinates include fresh names for
   local witnesses, so sharing an index always denotes equality. *)
From Coq Require Import List ZArith Lia Sorting.Permutation.
Require Import CallEffects.
Import ListNotations.
Set Implicit Arguments.

(* A rigid coordinate that was unknown stays unknown. It is impermissible
   to solve a universally quantified variable by inspecting one memory. *)
Definition refines_binding {X : Type} (writable : X -> bool)
    (s t : X -> option Z) :=
  (forall x z, s x = Some z -> t x = Some z) /\
  (forall x, writable x = false -> t x = s x).

Lemma refine_refl X w (s : X -> option Z) : refines_binding w s s.
Proof. split; auto. Qed.

Lemma refine_trans X w (s t u : X -> option Z) :
  refines_binding w s t -> refines_binding w t u -> refines_binding w s u.
Proof.
  intros [E R] [F S]. split.
  - intros x z I. now apply F, E.
  - intros x I. now rewrite S, R.
Qed.

Lemma agree_before X w (s t : X -> option Z) r :
  refines_binding w s t -> agrees t r -> agrees s r.
Proof. intros [E _] A x z I. apply A. now apply E. Qed.

(* Only closed addresses and closed expressions may be evaluated. A bare
   payload variable is the one position in which we introduce a binding. *)
Definition known {X} (s : X -> option Z) (e : term X) :=
  match specialize_term s e with Lit v => Some v | _ => None end.

Lemma known_sound X (s : X -> option Z) e v :
  known s e = Some v -> forall r, agrees s r -> eval r e = v.
Proof.
  intros H r A. unfold known in H.
  assert (E : eval (fill s r) e = eval r e).
  { clear H. induction e; simpl; [reflexivity| |congruence].
    unfold fill. destruct (s x) eqn:I; [symmetry; now apply A|reflexivity]. }
  rewrite <- E, <- term_exact.
  destruct (specialize_term s e); inversion H; reflexivity.
Qed.

Section Observing.
  Context {X : Type} (dec : forall a b : X, {a = b} + {a <> b}).

  Variable writable : X -> bool.

  Definition bind_value (s : X -> option Z) (e : term X) (z : Z) :=
    match known s e with
    | Some y => if Z.eq_dec z y then Some s else None
    | None =>
        match e with
        | Var x => if writable x
                   then Some (fun y => if dec y x then Some z else s y)
                   else None
        | _ => None
        end
    end.

  Lemma bind_value_sound s e z t : bind_value s e z = Some t ->
    refines_binding writable s t /\ forall r, agrees t r -> eval r e = z.
  Proof.
    unfold bind_value. destruct (known s e) as [v|] eqn:H.
    - destruct (Z.eq_dec z v) as [->|]; [|discriminate].
      intros [= <-]. split; [apply refine_refl|now apply known_sound].
    - destruct e as [|x|]; try discriminate.
      destruct (writable x) eqn:W; [|discriminate]. intros [= <-].
      unfold known in H. simpl in H. destruct (s x) eqn:U; [discriminate|].
      split.
      + split.
        * intros y v I. destruct (dec y x) as [->|]; congruence.
        * intros y F. destruct (dec y x) as [->|]; congruence.
      + intros r A. simpl. apply A. destruct (dec x x); congruence.
  Qed.

  Record observation := Observe {
    ctype : layout;
    address : term X;
    payload : term X
  }.

  Definition denotes (r : X -> Z) a :=
    Cell (Slot (eval r (address a)) (ctype a)) (Some (eval r (payload a))).

  (* Reading and removing the occurrence is one operation. An uninitialized
     cell cannot supply an existential value, even at the requested slot. *)
  Fixpoint extract (l : slot) (h : heap) : option (Z * heap) :=
    match h with
    | [] => None
    | c :: k =>
        if slot_dec l (loc c)
        then option_map (fun v => (v,k)) (data c)
        else option_map (fun p => (fst p, c :: snd p)) (extract l k)
    end.

  Lemma extract_sound l h z k :
    extract l h = Some (z,k) -> Permutation h (Cell l (Some z) :: k).
  Proof.
    revert k. induction h as [|[p v] h IH]; simpl; intros k H; [discriminate|].
    destruct (slot_dec l p) as [->|].
    - destruct v; inversion H; subst. apply Permutation_refl.
    - destruct (extract l h) as [[a b]|] eqn:E; [|discriminate].
      inversion H; subst. eapply Permutation_trans; [apply perm_skip, IH; reflexivity|].
      apply perm_swap.
  Qed.

  Record fragment := Fragment {
    updated : X -> option Z;
    observed : heap;
    remainder : heap
  }.

  Fixpoint consume (xs : list observation) (s : X -> option Z) (h : heap) :
      option fragment :=
    match xs with
    | [] => Some (Fragment s [] h)
    | a :: rest =>
        match known s (address a) with
        | None => None
        | Some p =>
          let l := Slot p (ctype a) in
          match extract l h with
          | None => None
          | Some (v,k) =>
            match bind_value s (payload a) v with
            | None => None
            | Some t =>
              option_map (fun b => Fragment (updated b)
                (Cell l (Some v) :: observed b) (remainder b)) (consume rest t k)
            end
          end
        end
    end.

  Theorem consume_sound xs s h b :
    consume xs s h = Some b ->
    refines_binding writable s (updated b) /\
    Permutation h (observed b ++ remainder b) /\
    length (observed b) = length xs /\
    forall r, agrees (updated b) r -> observed b = map (denotes r) xs.
  Proof.
    revert s h b. induction xs as [|a xs IH]; simpl; intros s h b H.
    - inversion H; subst. simpl. split; [apply refine_refl|]. split; auto using Permutation_refl.
    - destruct (known s (address a)) as [p|] eqn:P; [|discriminate].
      destruct (extract (Slot p (ctype a)) h) as [[v k]|] eqn:K; [|discriminate].
      destruct (bind_value s (payload a) v) as [t|] eqn:T; [|discriminate].
      destruct (consume xs t k) as [u|] eqn:U; [|discriminate].
      inversion H; subst. simpl.
      destruct (IH t k u U) as [E [J [L M]]].
      destruct (bind_value_sound _ _ _ T) as [B V].
      split; [exact (refine_trans B E)|]. split.
      + eapply Permutation_trans; [apply extract_sound; exact K|].
        now apply perm_skip.
      + split; [now rewrite L|]. intros r A.
        pose proof (agree_before E A) as R.
        unfold denotes at 1. rewrite (@known_sound X s (address a) p P r (agree_before B R)), (V r R).
        now rewrite (M r A).
  Qed.
End Observing.

Lemma legal_decompose n d f :
  legal n (d ++ f) -> legal n d /\ legal n f.
Proof.
  induction d as [|c d IH]; simpl; [tauto|].
  intros [A [B L]]. destruct (IH L) as [D F].
  split; [|assumption]. split; [assumption|]. split; [|assumption].
  intros x I. apply B, in_or_app. now left.
Qed.

Section Layers.
  Context {X A : Type}.
  Variable n : Z.
  Variable dec : forall a b : X, {a = b} + {a <> b}.

  Variable writable : X -> bool.

  Record clause := Clause {
    condition : vc X;
    reads : list (@observation X);
    residual : option A
  }.
  Variable rules : A -> list clause.
  Variable select : A -> (X -> option Z) -> heap -> nat.

  (* The source semantics is independent of the selector and fuel. It even
     admits clauses exposing no cells before a recursive call. *)
  Inductive derives (r : X -> Z) : option A -> heap -> Prop :=
  | EndGoal : derives r None []
  | FoldGoal : forall a c d,
      In c (rules a) ->
      holds n (condition c) r [] ->
      derives r (residual c) d ->
      legal n (map (denotes r) (reads c) ++ d) ->
      derives r (Some a) (map (denotes r) (reads c) ++ d).

  Record receipt := Receipt {
    solution : X -> option Z;
    consumed : heap;
    untouched : heap;
    pending : list (vc X)
  }.

  Definition prepend (b : @fragment X) c u :=
    Receipt (solution u) (observed b ++ consumed u) (untouched u)
            (condition c :: pending u).

  Definition progress c :=
    match residual c, reads c with Some _, [] => false | _, _ => true end.

  Fixpoint replay (fuel : nat) (q : option A) (s : X -> option Z) (h : heap)
      {struct fuel} : option receipt :=
    match q, fuel with
    | None, _ => Some (Receipt s [] h [])
    | Some _, O => None
    | Some a, S k =>
      match nth_error (rules a) (select a s h) with
      | None => None
      | Some c =>
        if progress c then
          match consume dec writable (reads c) s h with
          | None => None
          | Some b =>
            option_map (prepend b c)
              (replay k (residual c) (updated b) (remainder b))
          end
        else None
      end
    end.

  (* A last, purely logical clause costs one step. Every other call consumes
     a nonempty footprint, even if its residual refers to the original goal. *)
  Theorem replay_bound k extra q s h : (length h < k)%nat ->
    replay k q s h = replay (k + extra) q s h.
  Proof.
    revert q s h. induction k as [|k IH]; intros [a|] s h L; try lia; simpl; auto.
    destruct (nth_error _ _) as [c|]; [|reflexivity].
    destruct (progress c) eqn:P; [|reflexivity].
    destruct (consume _ _ _ _ _) as [b|] eqn:C; [|reflexivity].
    f_equal. destruct (residual c) as [t|] eqn:R.
    - apply IH. destruct (consume_sound _ _ _ _ _ C) as [_ [H [E _]]].
      apply Permutation_length in H. rewrite length_app, E in H.
      unfold progress in P. rewrite R in P.
      destruct (reads c); simpl in *; [discriminate|lia].
    - destruct k, extra; reflexivity.
  Qed.

  Definition recover a s h := replay (S (length h)) (Some a) s h.

  (* Conditions are saved in their original contexts. Every coordinate not
     assigned by a successful observation still ranges over all values. *)
  Definition guards (s : X -> option Z) ps :=
    Forall (fun p => forall r, holds n (instantiate p s) r []) ps.

  Theorem replay_sound k q s h u :
    replay k q s h = Some u -> legal n h ->
    refines_binding writable s (solution u) /\
    Permutation h (consumed u ++ untouched u) /\
    (guards (solution u) (pending u) ->
     forall r, agrees (solution u) r -> derives r q (consumed u)).
  Proof.
    revert q s h u. induction k as [|k IH]; intros [a|] s h u E L;
      simpl in E; try discriminate.
    1,3: inversion E; subst; simpl; split; [apply refine_refl|];
         split; [apply Permutation_refl|intros; constructor].
    destruct (nth_error (rules a) (select a s h)) as [c|] eqn:I;
      [|discriminate].
    destruct (progress c); [|discriminate].
    destruct (consume _ _ _ _ _) as [b|] eqn:C; [|discriminate].
    destruct (replay _ _ _ _) as [v|] eqn:V; [|discriminate].
    inversion E; subst u. simpl.
    destruct (consume_sound _ _ _ _ _ C) as [B [P [_ M]]].
    pose proof (legal_perm n P L) as H.
    destruct (legal_decompose _ _ _ H) as [_ K].
    destruct (IH _ _ _ _ V K) as [J [Q D]].
    assert (F : Permutation h ((observed b ++ consumed v) ++ untouched v)).
    { rewrite <- app_assoc. eapply Permutation_trans; [exact P|].
      now apply Permutation_app_head. }
    split; [exact (refine_trans B J)|]. split; [exact F|].
    unfold guards. rewrite Forall_cons_iff. intros [G T] r A0.
    rewrite residual_exact in G.
    rewrite (M r (agree_before J A0)).
    apply FoldGoal with (c := c).
    - now apply nth_error_In in I.
    - now apply G.
    - now apply D.
    - rewrite <- (M r (agree_before J A0)).
      exact (proj1 (legal_decompose _ _ _ (legal_perm n F L))).
  Qed.
End Layers.

Section Interpretation.
  Context {X A : Type}.
  Variable n : Z.
  Variable dec : forall a b : X, {a = b} + {a <> b}.
  Variable writable : X -> bool.
  Variable rules : A -> list (@clause X A).
  Variable select : A -> (X -> option Z) -> heap -> nat.

  (* The interpretation of opaque predicates is a parameter. Its sole
     proof obligation is a local introduction rule for each source clause.
     It need not be decidable, functional, precise or uniquely unfoldable. *)
  Variable meaning : (X -> Z) -> A -> heap -> Prop.
  Definition remaining r q d :=
    match q with
    | None => d = []
    | Some a => meaning r a d
    end.
  Definition closed_under_rules :=
    forall r a c d, In c (rules a) ->
      holds n (condition c) r [] -> remaining r (residual c) d ->
      legal n (map (denotes r) (reads c) ++ d) ->
      meaning r a (map (denotes r) (reads c) ++ d).

  Theorem fold_derivation : closed_under_rules ->
    forall r q d, derives n rules r q d -> remaining r q d.
  Proof.
    intros H r q d D. induction D as [|a c d I G _ IH L].
    - reflexivity.
    - simpl. exact (H r a c d I G IH L).
  Qed.

  (* Instantiate only witnesses, preserving the caller's arbitrary choice
     for every rigid coordinate. The same split works for all completions. *)
  Definition agrees_on_inputs (s : X -> option Z) (input r : X -> Z) :=
    agrees s r /\ forall x, writable x = false -> r x = input x.

  Theorem recover_sound a s h u :
    closed_under_rules ->
    recover dec writable rules select a s h = Some u ->
    legal n h -> guards n (solution u) (pending u) ->
    refines_binding writable s (solution u) /\
    Permutation h (consumed u ++ untouched u) /\
    (forall c b, In c (consumed u) -> In b (untouched u) -> apart c b) /\
    forall input, agrees s input ->
      let r := fill (solution u) input in
      agrees_on_inputs s input r /\ meaning r a (consumed u).
  Proof.
    intros H E L G.
    destruct (replay_sound n dec writable rules select (S (length h))
                          (Some a) s h E L) as [J [P D]].
    split; [exact J|]. split; [exact P|]. split.
    - exact (legal_parts _ _ _ (legal_perm n P L)).
    - intros input F.
      assert (C : agrees (solution u) (fill (solution u) input)).
      { intros x z I. unfold fill. now rewrite I. }
      split.
      + split; [exact (agree_before J C)|].
        intros x W. unfold fill. rewrite (proj2 J x W).
        destruct (s x) eqn:I; [symmetry; now apply F|reflexivity].
      + exact (fold_derivation H (D G _ C)).
  Qed.

  (* Connect the recovered fragment to the ordinary call contract. The
     frame assertion and the precondition's separate pure part still need
     their own proofs. *)
  Definition required_region a s input d :=
    exists r, agrees_on_inputs s input r /\ meaning r a d.

  Theorem recovered_match {B} (c : contract X B) a s input h u :
    closed_under_rules -> region c = required_region a s input ->
    agrees s input -> legal n h ->
    recover dec writable rules select a s h = Some u ->
    guards n (solution u) (pending u) -> frame c (untouched u) ->
    matches n c h (consumed u) (untouched u).
  Proof.
    intros H R I L E G F.
    destruct (recover_sound _ _ _ H E L G) as [_ [P [_ M]]].
    split; [exact L|]. split; [exact P|]. split; [|exact F].
    rewrite R. eexists. exact (M input I).
  Qed.
End Interpretation.

(* Recovering a witness incrementally leaves precisely the frame obtained
   by the independently defined ground splitter, up to order. *)
Theorem recovered_frame {X A} n dec writable (rules : A -> list (@clause X A))
    select a s h u :
  recover dec writable rules select a s h = Some u -> legal n h ->
  exists f, split_heap (consumed u) h = Some f /\ Permutation (untouched u) f.
Proof.
  intros E L.
  destruct (replay_sound n dec writable rules select (S (length h))
                        (Some a) s h E L) as [_ [P _]].
  exact (split_complete _ _ P).
Qed.

Theorem returned_frame {X B} n (c : contract X B) h d f b v k :
  matches n c h d f -> returns n c d f b v k ->
  exists p, resources c b v p /\ Permutation k (p ++ f) /\
    forall x, In x f -> In x h /\ In x k /\
      (forall y, In y d -> apart y x) /\ (forall y, In y p -> apart y x).
Proof.
  intros [L [H _]] [p [T [K [_ R]]]].
  exists p. split; [exact R|]. split; [exact K|].
  intros x I. repeat split.
  - eapply Permutation_in; [apply Permutation_sym; exact H|].
    apply in_or_app. now right.
  - eapply Permutation_in; [apply Permutation_sym; exact K|].
    apply in_or_app. now right.
  - intros y J. exact (legal_parts _ _ _ (legal_perm n H L) y x J I).
  - intros y J. exact (legal_parts _ _ _ (legal_perm n K T) y x J I).
Qed.

(* Relative completeness. The caller must already own the demanded cells.
   The static dependency test below mentions only variables and source
   expressions, never the order of the caller's cells or the matching code. *)
Lemma extract_complete n l v h : legal n h -> In (Cell l (Some v)) h ->
  exists k, extract l h = Some (v,k).
Proof.
  induction h as [|[p w] h IH]; simpl; [tauto|].
  intros [A [B L]] I. destruct (slot_dec l p) as [->|N].
  - destruct I as [E|I].
    + inversion E; subst. now exists h.
    + specialize (B _ I). unfold address_ok, apart, stop, start in *.
      simpl in *. lia.
  - destruct I as [E|I]; [congruence|].
    destruct (IH L I) as [k ->]. now exists ({| loc := p; data := w |} :: k).
Qed.

Section Readable.
  Context {X : Type}.
  Variable dec : forall a b : X, {a = b} + {a <> b}.
  Variable writable : X -> bool.
  Variable r : X -> Z.

  Definition available (K : X -> Prop) (e : term X) :=
    forall x, In x (inputs e) -> K x.
  Definition reveals (K : X -> Prop) e (x : X) := K x \/ e = Var x.
  Definition can_read K e :=
    available K e \/ exists x, e = Var x /\ writable x = true.

  Inductive readable : (X -> Prop) -> list (@observation X) -> (X -> Prop) -> Prop :=
  | NoReads : forall K, readable K [] K
  | ReadNext : forall K F a xs,
      available K (address a) -> can_read K (payload a) ->
      readable (reveals K (payload a)) xs F -> readable K (a :: xs) F.

  Definition binds_all (s : X -> option Z) (K : X -> Prop) :=
    agrees s r /\ forall x, K x -> s x = Some (r x).

  Lemma available_exact K s e :
    binds_all s K -> available K e -> known s e = Some (eval r e).
  Proof.
    intros [_ B] D. unfold known.
    rewrite (term_reuse e s (fun x => Some (r x)) (fun x I => B x (D x I))).
    assert (E : specialize_term (fun x => Some (r x)) e = Lit (eval r e)).
    { clear D. induction e; simpl; [reflexivity|reflexivity|now rewrite IHe1,IHe2]. }
    now rewrite E.
  Qed.

  Lemma bind_complete K s e : binds_all s K -> can_read K e ->
    exists t, bind_value dec writable s e (eval r e) = Some t /\
              binds_all t (reveals K e).
  Proof.
    intros H [A|[x [-> W]]].
    - exists s. split.
      + unfold bind_value. rewrite (available_exact H A). destruct (Z.eq_dec _ _); congruence.
      + destruct H as [R B]. split; [exact R|]. intros x [I| ->]; apply B; auto.
        apply A. now left.
    - destruct H as [R B]. unfold bind_value, known. simpl.
      destruct (s x) as [v|] eqn:E.
      + rewrite (R _ _ E). destruct (Z.eq_dec v v); [|contradiction].
        exists s. split; [reflexivity|]. split; [exact R|].
        intros y [I|I]; [apply B, I|]. inversion I; subst. now rewrite (R _ _ E).
      + rewrite W. eexists. split; [reflexivity|]. split.
        * intros y z I. destruct (dec y x) as [->|]; [congruence|eauto].
        * intros y I. destruct (dec y x) as [->|N]; [reflexivity|].
          destruct I as [I|I]; [apply B, I|congruence].
  Qed.

  Theorem consume_complete n K xs F : readable K xs F ->
    forall s h f, binds_all s K -> legal n h ->
    Permutation h (map (denotes r) xs ++ f) ->
    exists b, consume dec writable xs s h = Some b /\
              binds_all (updated b) F /\ observed b = map (denotes r) xs /\
              Permutation (remainder b) f.
  Proof.
    induction 1 as [K|K F a xs A B _ IH]; simpl; intros s h f S L P.
    - exists (Fragment s [] h). auto.
    - rewrite (available_exact S A).
      assert (I : In (denotes r a) h).
      { eapply Permutation_in; [apply Permutation_sym; exact P|]. now left. }
      unfold denotes in I.
      destruct (extract_complete _ _ _ _ L I) as [k E]. rewrite E.
      destruct (bind_complete S B) as [t [T D]]. rewrite T.
      pose proof (extract_sound _ _ E) as J.
      assert (Q : Permutation k (map (denotes r) xs ++ f)).
      { apply Permutation_cons_inv with (denotes r a).
        eapply Permutation_trans; [apply Permutation_sym; exact J|exact P]. }
      destruct (IH t k f D (proj2 (proj2 (legal_perm n J L))) Q)
        as [b [U [H [M G]]]]. rewrite U. eexists. split; [reflexivity|].
      simpl. now rewrite M.
  Qed.
End Readable.

Section Coverage.
  Context {X A : Type}.
  Variable n : Z.
  Variable dec : forall a b : X, {a = b} + {a <> b}.
  Variable writable : X -> bool.
  Variable rules : A -> list (@clause X A).
  Variable r : X -> Z.

  (* The guard of an early clause may depend on a payload recovered later.
     K and F are the coordinates available initially and at the leaf. *)
  Inductive readable_path :
      option A -> (X -> Prop) -> (X -> Prop) -> heap -> Prop :=
  | ReadEnd : forall K, readable_path None K K []
  | ReadClause : forall a c d K M F,
      In c (rules a) -> progress c = true ->
      readable writable K (reads c) M ->
      holds n (condition c) r [] ->
      (forall x, In x (support (condition c)) -> F x) ->
      readable_path (residual c) M F d ->
      readable_path (Some a) K F (map (denotes r) (reads c) ++ d).

  Lemma guard_covered s F p :
    binds_all r s F -> (forall x, In x (support p) -> F x) ->
    holds n p r [] -> forall eta, holds n (instantiate p s) eta [].
  Proof.
    intros [_ H] K V. rewrite residual_exact.
    rewrite (proof_reuse n p s (fun x => Some (r x))
               (fun x I => H x (K x I)) (Permutation_refl [])).
    intros u J. rewrite (holds_ext n p u r []); [exact V|].
    intro x. apply J. reflexivity.
  Qed.

  (* Changing the selector on larger heaps cannot affect any continuation. *)
  Lemma smaller_heaps (choose other : A -> (X -> option Z) -> heap -> nat) k q s h :
    (forall a t g, (length g <= length h)%nat -> choose a t g = other a t g) ->
    replay dec writable rules choose k q s h =
    replay dec writable rules other k q s h.
  Proof.
    revert q s h. induction k as [|k IH]; intros [a|] s h D; simpl; auto.
    rewrite (D a s h (Nat.le_refl _)).
    destruct (nth_error _ _) as [c|]; [|reflexivity].
    destruct (progress c); [|reflexivity].
    destruct (consume _ _ _ _ _) as [b|] eqn:C; [|reflexivity].
    f_equal. apply IH. intros u t g G. apply D.
    destruct (consume_sound _ _ _ _ _ C) as [_ [P _]].
    apply Permutation_length in P. rewrite length_app in P. lia.
  Qed.

  (* Each residual with another decision has strictly fewer cells. We can
     therefore construct a selector by extending the continuation's policy
     at just one heap size, without comparing abstract goal identifiers. *)
  Theorem readable_replay q K F d : readable_path q K F d ->
    forall s h f k, binds_all r s K -> legal n h ->
    Permutation h (d ++ f) ->
    (forall a, q = Some a -> (length h < k)%nat) ->
    exists choose u, replay dec writable rules choose k q s h = Some u /\
      binds_all r (solution u) F /\ guards n (solution u) (pending u) /\
      consumed u = d /\ Permutation (untouched u) f.
  Proof.
    induction 1 as [K|a c d K M F I P R G V _ IH]; intros s h f k B L H T.
    - exists (fun _ _ _ => O), (Receipt s [] h []).
      split; [destruct k; reflexivity|]. simpl. split; [exact B|].
      split; [constructor|]. split; [reflexivity|exact H].
    - specialize (T a eq_refl). destruct k as [|k]; [lia|].
      rewrite <- app_assoc in H.
      destruct (consume_complete dec n R (d ++ f) B L H)
        as [b [C [U [J W]]]].
      destruct (consume_sound _ _ _ _ _ C) as [_ [Y [Z _]]].
      pose proof (proj2 (legal_decompose _ _ _ (legal_perm n Y L))) as A0.
      assert (D : forall t, residual c = Some t ->
                           (length (remainder b) < length h)%nat).
      { intros t E. unfold progress in P. rewrite E in P.
        apply Permutation_length in Y. rewrite length_app, Z in Y.
        destruct (reads c); simpl in *; [discriminate|lia]. }
      assert (Rank : forall t, residual c = Some t ->
                         (length (remainder b) < k)%nat).
      { intros t E. specialize (D t E). lia. }
      destruct (IH _ _ _ k U A0 W Rank)
        as [choose [v [O1 [U1 [G1 [J1 W1]]]]]].
      destruct (In_nth_error _ _ I) as [i Q].
      pose (at_root := fun t z (g : heap) =>
          if Nat.eq_dec (length g) (length h) then i else choose t z g).
      assert (A1 : replay dec writable rules at_root k (residual c)
                     (updated b) (remainder b) = Some v).
      { rewrite <- O1. destruct (residual c) as [t|] eqn:E.
        - apply smaller_heaps. intros x y g S. unfold at_root.
          destruct (Nat.eq_dec _ _); [specialize (D t eq_refl); lia|reflexivity].
        - destruct k; reflexivity. }
      exists at_root, (prepend b c v). split.
      + simpl. assert (At : at_root a s h = i).
        { unfold at_root. destruct (Nat.eq_dec _ _); congruence. }
        now rewrite At, Q, P, C, A1.
      + simpl. split; [exact U1|]. split.
        * constructor; [exact (guard_covered _ U1 V G)|exact G1].
        * now rewrite J, J1.
  Qed.

  Corollary readable_recovery a K F d s h f :
    readable_path (Some a) K F d -> binds_all r s K -> legal n h ->
    Permutation h (d ++ f) ->
    exists choose u, recover dec writable rules choose a s h = Some u /\
      binds_all r (solution u) F /\ guards n (solution u) (pending u) /\
      consumed u = d /\ Permutation (untouched u) f.
  Proof.
    intros D B L P. unfold recover.
    eapply readable_replay; eauto.
  Qed.
End Coverage.

(* A two-layer check. The first clause constrains a witness introduced by
   the second, whose address is itself read from the caller. *)
Section Examples.
  Import Checks.
  Definition pointer_layout := Layout 1 4 4.
  Definition target x := Cell (Slot 8 pointer_layout) (Some x).
  Definition example_rules z (q : bool) : list (@clause bool bool) :=
    if q then
      [Clause (Fact eq (Var true) (Lit z))
              [Observe pointer_layout (Lit 8) (Var false)] (Some false)]
    else
      [Clause Emp [Observe word (Var false) (Var true)] None].
  Definition example_read z :=
    recover Bool.bool_dec (fun _ => true) (example_rules z)
            (fun _ _ _ => O) true.
  Definition example_heap := [datum 20 7; datum 4 19; target 20].
  Definition example_start (_ : bool) : option Z := None.

  Example deferred_witness :
    legal 32 example_heap /\
    exists u, example_read 7 example_start example_heap = Some u /\
      solution u true = Some 7 /\ solution u false = Some 20 /\
      consumed u = [target 20; datum 20 7] /\ untouched u = [datum 4 19] /\
      guards 32 (solution u) (pending u).
  Proof.
    split; [apply valid_exact; reflexivity|].
    eexists. split; [reflexivity|]. split; [reflexivity|]. split; [reflexivity|].
    split; [reflexivity|]. split; [reflexivity|].
    constructor; [intros; reflexivity|].
    constructor; [intros; apply Permutation_refl|constructor].
  Qed.

  Example guard_refutes_match :
    exists u, example_read 9 example_start example_heap = Some u /\
              ~ guards 32 (solution u) (pending u).
  Proof.
    eexists. split; [reflexivity|].
    unfold guards. intros H. apply Forall_inv in H.
    specialize (H (fun _ => 0%Z)). discriminate.
  Qed.

  Example no_overwrite_or_reuse :
    example_read 7 (fun x => if x then Some 8 else None) example_heap = None /\
    example_read 7 example_start [datum 8 20; datum 20 7] = None /\
    example_read 7 example_start [target 8] = None /\
    consume Bool.bool_dec (fun _ => false)
      [Observe word (Lit 20) (Var true)] example_start example_heap = None /\
    consume Bool.bool_dec (fun _ => true)
      [Observe word (Lit 20) (Var true); Observe word (Lit 20) (Var true)]
      example_start example_heap = None.
  Proof. repeat split; reflexivity. Qed.
End Examples.
