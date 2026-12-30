(* Inversion of finite list equations at one verification condition.
   The seed records observations available at this program point. Scalar
   and sequence names have separate sorts. Repeated occurrences share a
   binding, including across different equations in the same branch. *)
From Coq Require Import List ZArith Bool.
Import ListNotations.
Set Implicit Arguments.

Module LocalInversion.

Definition partial (A : Type) := nat -> option A.
Definition state := (partial Z * partial (list Z))%type.
Definition valuation := ((nat -> Z) * (nat -> list Z))%type.

Definition agrees {A} (s : partial A) (r : nat -> A) :=
  forall i v, s i = Some v -> r i = v.

Definition extends (s : state) (r : valuation) :=
  agrees (fst s) (fst r) /\ agrees (snd s) (snd r).

Definition fill {A} (default : A) (s : partial A) (i : nat) :=
  match s i with Some x => x | None => default end.

Definition complete (s : state) : valuation :=
  (fill 0%Z (fst s), fill [] (snd s)).

Lemma complete_extends s : extends s (complete s).
Proof.
  split; intros i v E; cbn; unfold fill; now rewrite E.
Qed.

Section Binding.
  Context {A : Type} (eqd : forall a b : A, {a = b} + {a <> b}).

  Definition bind (s : partial A) (i : nat) (a : A) : list (partial A) :=
    match s i with
    | Some b => if eqd a b then [s] else []
    | None => [fun j => if Nat.eq_dec j i then Some a else s j]
    end.

  Lemma bind_exact s i a (r u : nat -> A) :
    (exists t, In t (bind s i a) /\ agrees t r /\ agrees t u) <->
    agrees s r /\ agrees s u /\ r i = a /\ u i = a.
  Proof.
    unfold bind. destruct (s i) as [b|] eqn:E.
    - destruct (eqd a b) as [->|N].
      + split.
        * intros [t [[<-|[]] [R U]]]. repeat split; auto.
        * intros [R [U _]]. exists s. simpl. auto.
      + split.
        * intros [t [[] _]].
        * intros [R [_ [H _]]]. specialize (R i b E). congruence.
    - set (t := fun j => if Nat.eq_dec j i then Some a else s j).
      assert (M : forall v, agrees t v <-> agrees s v /\ v i = a).
      { intros v. split.
        - intro H. split.
          + intros j x J. apply H. unfold t.
            destruct (Nat.eq_dec j i) as [->|]; congruence.
          + apply H. unfold t. destruct (Nat.eq_dec i i); congruence.
        - intros [V W] j x J. unfold t in J.
          destruct (Nat.eq_dec j i) as [->|]; [congruence|now apply V]. }
      split.
      + intros [q [[<-|[]] [R U]]]. apply M in R. apply M in U. tauto.
      + intros H. exists t. simpl. rewrite !M. tauto.
  Qed.
End Binding.

Inductive atom := Literal (z : Z) | Scalar (i : nat).

Inductive pattern :=
| Empty
| Slice (i : nat)
| Cons (head : atom) (tail : pattern)
| Append (left right : pattern)
| Reverse (body : pattern).

Definition scalar (a : atom) (r : valuation) :=
  match a with Literal z => z | Scalar i => fst r i end.

Fixpoint denote (p : pattern) (r : valuation) : list Z :=
  match p with
  | Empty => []
  | Slice i => snd r i
  | Cons a t => scalar a r :: denote t r
  | Append p q => denote p r ++ denote q r
  | Reverse q => rev (denote q r)
  end.

(* Agreement on names is stronger than equality of the resulting word.
   The same word can have several different cuts. *)
Fixpoint same_names (p : pattern) (r u : valuation) : Prop :=
  match p with
  | Empty => True
  | Slice i => snd r i = snd u i
  | Cons a t => scalar a r = scalar a u /\ same_names t r u
  | Append p q => same_names p r u /\ same_names q r u
  | Reverse q => same_names q r u
  end.

Lemma same_names_refl p r : same_names p r r.
Proof. induction p; cbn; auto. Qed.

Fixpoint cuts (xs : list Z) : list (list Z * list Z) :=
  match xs with
  | [] => [([], [])]
  | x :: ys => ([], xs) :: map (fun p => (x :: fst p, snd p)) (cuts ys)
  end.

Lemma cut_count xs : length (cuts xs) = S (length xs).
Proof. induction xs; cbn; [reflexivity|now rewrite length_map, IHxs]. Qed.

Lemma cuts_exact xs l r : In (l, r) (cuts xs) <-> l ++ r = xs.
Proof.
  revert l r. induction xs as [|x xs IH]; intros [|a l] r; cbn.
  - intuition congruence.
  - intuition congruence.
  - rewrite in_map_iff. split.
    + intros [H|[[u v] [H _]]]; congruence.
    + intros ->. left. reflexivity.
  - rewrite in_map_iff. split.
    + intros [H|[[u v] [H K]]]; [discriminate|].
      cbn in H. inversion H; subst. now apply IH in K; subst.
    + intros H. inversion H; subst. right. exists (l,r).
      split; [reflexivity|now apply IH].
Qed.

Definition read_atom (a : atom) (x : Z) (s : state) : list state :=
  match a with
  | Literal z => if Z.eq_dec z x then [s] else []
  | Scalar i => map (fun t => (t, snd s)) (bind Z.eq_dec (fst s) i x)
  end.

Fixpoint recover (p : pattern) (xs : list Z) (s : state) : list state :=
  match p with
  | Empty => match xs with [] => [s] | _ => [] end
  | Slice i =>
      map (fun t => (fst s, t)) (bind (list_eq_dec Z.eq_dec) (snd s) i xs)
  | Cons a t =>
      match xs with
      | [] => []
      | x :: ys => flat_map (recover t ys) (read_atom a x s)
      end
  | Append l r =>
      flat_map (fun halves =>
        flat_map (recover r (snd halves)) (recover l (fst halves) s)) (cuts xs)
  | Reverse t => recover t (rev xs) s
  end.

Definition together (states : list state) (r u : valuation) :=
  exists s, In s states /\ extends s r /\ extends s u.

Lemma together_flat {A} (g : A -> list state) ys r u :
  together (flat_map g ys) r u <->
  exists x, In x ys /\ together (g x) r u.
Proof.
  split.
  - intros [s [I E]]. apply in_flat_map in I as [x [J K]].
    exists x. split; [exact J|]. now exists s.
  - intros [x [I [s [J E]]]]. exists s. split; [|exact E].
    apply in_flat_map. now exists x.
Qed.

Lemma read_atom_exact a x s r u :
  together (read_atom a x s) r u <->
  extends s r /\ extends s u /\ scalar a r = x /\ scalar a r = scalar a u.
Proof.
  destruct a as [z|i]; cbn.
  - destruct (Z.eq_dec z x) as [->|N].
    + split.
      * intros [t [[<-|[]] [R U]]]. auto.
      * intros H. exists s. simpl. tauto.
    + split; [intros [t [[] _]]|tauto].
  - split.
    + intros [t [I [[R B] [U C]]]].
      apply in_map_iff in I as [q [<- K]]. cbn in *.
      pose proof (proj1 (bind_exact Z.eq_dec (fst s) i x (fst r) (fst u))
                         (ex_intro _ q (conj K (conj R U)))) as [D [F [G H]]].
      unfold extends. intuition congruence.
    + intros [[R B] [[U C] [E F]]].
      assert (H : fst u i = x) by congruence.
      destruct (proj2 (bind_exact Z.eq_dec (fst s) i x (fst r) (fst u))
                      (conj R (conj U (conj E H)))) as [q [I [D G]]].
      exists (q, snd s). split.
      * apply in_map_iff. now exists q.
      * unfold extends. cbn. auto.
Qed.

(* Two valuations reach a common candidate exactly when they both extend
   the seed, the first produces the observed word, and they coincide on
   every captured name. This also characterizes ambiguous decompositions. *)
Theorem recover_shared p xs s r u :
  together (recover p xs s) r u <->
  extends s r /\ extends s u /\ denote p r = xs /\ same_names p r u.
Proof.
  revert xs s. induction p as [|i|a tail IH|l L q Q|body IH]; intros xs s.
  - destruct xs; cbn.
    + split.
      * intros [t [[<-|[]] E]]. tauto.
      * intros H. exists s. cbn. tauto.
    + split; [intros [t [[] _]]|intros [_ [_ [E _]]]; discriminate].
  - cbn. split.
    + intros [t [I [[B R] [C U]]]].
      apply in_map_iff in I as [w [<- K]]. cbn in *.
      pose proof (proj1 (bind_exact (list_eq_dec Z.eq_dec) (snd s) i xs (snd r) (snd u))
                        (ex_intro _ w (conj K (conj R U)))) as [D [F [G H]]].
      unfold extends. intuition congruence.
    + intros [[B R] [[C U] [E F]]].
      assert (H : snd u i = xs) by congruence.
      destruct (proj2 (bind_exact (list_eq_dec Z.eq_dec) (snd s) i xs (snd r) (snd u))
                      (conj R (conj U (conj E H)))) as [w [I [D G]]].
      exists (fst s, w). split.
      * apply in_map_iff. now exists w.
      * unfold extends. cbn. auto.
  - destruct xs as [|x ys]; cbn.
    + split; [intros [t [[] _]]|intros [_ [_ [E _]]]; discriminate].
    + rewrite together_flat. split.
      * intros [t [I T]]. apply IH in T as [R [U [E P]]].
        pose proof (proj1 (read_atom_exact a x s r u)
                          (ex_intro _ t (conj I (conj R U)))) as [B [C [F G]]].
        rewrite F, E. intuition congruence.
      * intros [R [U [E [F G]]]]. injection E as A B.
        destruct (proj2 (read_atom_exact a x s r u) (conj R (conj U (conj A F))))
          as [t [I [D K]]].
        exists t. split; [exact I|]. apply IH. tauto.
  - cbn. rewrite together_flat. split.
    + intros [[a b] [I T]]. cbn in T. apply together_flat in T as [t [J H]].
      apply Q in H as [R [U [E P]]].
      pose proof (proj1 (L a s) (ex_intro _ t (conj J (conj R U))))
        as [A [B [F G]]].
      apply cuts_exact in I. now rewrite F, E, I; tauto.
    + intros [R [U [E [F G]]]].
      exists (denote l r, denote q r). split; [now apply cuts_exact|].
      cbn. apply together_flat.
      destruct (proj2 (L (denote l r) s) (conj R (conj U (conj eq_refl F))))
        as [t [I [D K]]].
      exists t. split; [exact I|]. apply Q. auto.
  - cbn. rewrite IH. split.
    + intros [R [U [E P]]]. now rewrite E, rev_involutive; tauto.
    + intros [R [U [E P]]]. rewrite <- E, rev_involutive. auto.
Qed.

Corollary word_recovery_sound p xs s t :
  In t (recover p xs s) ->
  forall r, extends t r -> extends s r /\ denote p r = xs.
Proof.
  intros I r R.
  pose proof (proj1 (recover_shared p xs s r r)
                    (ex_intro _ t (conj I (conj R R)))). tauto.
Qed.

Corollary word_recovery_complete p xs s r :
  extends s r -> denote p r = xs ->
  exists t, In t (recover p xs s) /\ extends t r.
Proof.
  intros R H.
  destruct (proj2 (recover_shared p xs s r r)
                  (conj R (conj R (conj H (same_names_refl p r)))))
    as [t [I [E _]]]. now exists t.
Qed.

(* No candidate can assign two different words to a repeated name. *)
Corollary repeated_slice xs s i :
  recover (Append (Slice i) (Slice i)) xs s <> [] ->
  exists ys, xs = ys ++ ys.
Proof.
  intro H. destruct (recover (Append (Slice i) (Slice i)) xs s) as [|t rest] eqn:E;
    [contradiction|].
  assert (I : In t (recover (Append (Slice i) (Slice i)) xs s)).
  { rewrite E. now left. }
  destruct (@word_recovery_sound _ _ _ _ I _ (complete_extends t)) as [_ D].
  exists (snd (complete t) i). now symmetry.
Qed.

(* Each equation exposes a pattern and an observation. An observation may
   be a constant from a resource or a computation on earlier bindings. *)
Definition equation := (pattern * (valuation -> list Z))%type.

Fixpoint search (qs : list equation) (s : state) : list state :=
  match qs with
  | [] => [s]
  | (p, observe) :: rest =>
      flat_map (search rest) (recover p (observe (complete s)) s)
  end.

Fixpoint satisfies (qs : list equation) (r : valuation) : Prop :=
  match qs with
  | [] => True
  | (p, observe) :: rest =>
      denote p r = observe r /\ satisfies rest r
  end.

Fixpoint captured (qs : list equation) (r u : valuation) : Prop :=
  match qs with
  | [] => True
  | (p, _) :: rest =>
      same_names p r u /\ captured rest r u
  end.

(* R describes the pairs of valuations that cannot yet be distinguished.
   Each observation must be determined before its pattern is inverted.
   This condition refers to the order of the equations, not to a choice
   of cuts made while enumerating their solutions. *)
Definition compatible s r u := extends s r /\ extends s u.

Fixpoint readable (R : valuation -> valuation -> Prop) (qs : list equation) : Prop :=
  match qs with
  | [] => True
  | (p, observe) :: rest =>
      (forall r u, R r u -> observe r = observe u) /\
      readable (fun r u => R r u /\ same_names p r u) rest
  end.

Lemma search_preserves_seed qs s t :
  In t (search qs s) -> forall r, extends t r -> extends s r.
Proof.
  revert s. induction qs as [|[p read] qs IH]; intros s H r E.
  - destruct H as [<-|[]]. exact E.
  - cbn in H. apply in_flat_map in H as [a [A B]].
    exact (proj1 (@word_recovery_sound _ _ _ _ A _ (IH a B r E))).
Qed.

Theorem search_shared qs R s r u :
  readable R qs ->
  (forall v w, compatible s v w -> R v w) ->
  (together (search qs s) r u <->
   compatible s r u /\ satisfies qs r /\ captured qs r u).
Proof.
  revert R s. induction qs as [|[p read] qs IH]; intros R s H C.
  - cbn. split.
    + intros [t [[<-|[]] E]]. auto.
    + intros [E _]. exists s. split; [now left|exact E].
  - cbn in H. destruct H as [K T]. cbn. rewrite together_flat.
    set (xs := read (complete s)).
    assert (fixed : extends s r -> read r = xs).
    { intro E. apply K, C. now split; [|apply complete_extends]. }
    assert (next : forall t, In t (recover p xs s) ->
             (together (search qs t) r u <->
              compatible t r u /\ satisfies qs r /\ captured qs r u)).
    { intros t I. apply (IH _ t T). intros v w [V W].
      pose proof (proj1 (recover_shared p xs s v w)
                        (ex_intro _ t (conj I (conj V W)))) as [A [B [_ F]]].
      split; [apply C; now split|exact F]. }
    split.
    + intros [t [I D]]. apply (next t I) in D as [E [G J]].
      pose proof (proj1 (recover_shared p xs s r u) (ex_intro _ t (conj I E)))
        as [A [B [F M]]].
      unfold compatible. rewrite (fixed A). tauto.
    + intros [[A B] [[F G] [M J]]]. rewrite (fixed A) in F.
      destruct (proj2 (recover_shared p xs s r u) (conj A (conj B (conj F M))))
        as [t [I E]].
      exists t. split; [exact I|]. apply (next t I). auto.
Qed.

(* The validator recomputes every equation and checks the remaining
   condition on the same valuation. It never trusts a proposed split. *)
Definition verify (qs : list equation) (guard : valuation -> bool) (r : valuation) :=
  forallb (fun q => if list_eq_dec Z.eq_dec (denote (fst q) r) (snd q r)
                    then true else false) qs && guard r.

Lemma verify_exact qs guard r :
  verify qs guard r = true <-> satisfies qs r /\ guard r = true.
Proof.
  unfold verify. rewrite andb_true_iff.
  induction qs as [|[p read] qs IH]; cbn [forallb satisfies fst snd]; [tauto|].
  destruct (list_eq_dec Z.eq_dec (denote p r) (read r)) as [E|N]; cbn.
  - tauto.
  - intuition discriminate.
Qed.

Definition accepts qs guard candidates :=
  existsb (fun t => verify qs guard (complete t)) candidates.

(* Arbitrary ranking and pruning preserve this direction, even if an
   observation was evaluated prematurely using a default value. *)
Theorem pruned_sound qs s guard candidates :
  incl candidates (search qs s) ->
  accepts qs guard candidates = true ->
  exists r, extends s r /\ satisfies qs r /\ guard r = true.
Proof.
  intros I H. apply existsb_exists in H as [t [T G]].
  exists (complete t). split.
  - exact (@search_preserves_seed _ _ _ (I t T) _ (complete_extends t)).
  - now apply verify_exact.
Qed.

(* A guard can use all known names and the binders in the patterns.
   Other coordinates may remain unknown. The guard must give the same
   answer for all ways to complete those unused coordinates. *)
Definition determined s qs (guard : valuation -> bool) :=
  forall r u, compatible s r u -> captured qs r u -> guard r = guard u.

Theorem local_decision_exact qs s guard :
  readable (compatible s) qs -> determined s qs guard ->
  (accepts qs guard (search qs s) = true <->
   exists r, extends s r /\ satisfies qs r /\ guard r = true).
Proof.
  intros Read Stable. split.
  - apply pruned_sound. apply incl_refl.
  - intros [r [E [H G]]].
    assert (common : forall a b, together (search qs s) a b <->
             compatible s a b /\ satisfies qs a /\ captured qs a b).
    { intros. apply (@search_shared _ _ _ _ _ Read). auto. }
    assert (K : captured qs r r).
    { clear. induction qs as [|[p read] qs IH]; cbn; auto using same_names_refl. }
    destruct (proj2 (common r r) (conj (conj E E) (conj H K))) as [t [I [D _]]].
    unfold accepts. apply existsb_exists. exists t. split; [exact I|].
    set (u := complete t). assert (U : extends t u) by apply complete_extends.
    pose proof (proj1 (common r u) (ex_intro _ t (conj I (conj D U))))
      as [B [_ P]].
    pose proof (proj1 (common u u) (ex_intro _ t (conj I (conj U U))))
      as [_ [F _]].
    apply verify_exact. split; [exact F|]. fold u. now rewrite <- (Stable r u B P).
Qed.

(* Distinct candidates describe disjoint sets of valuations. The use of
   ordered pairs of occurrences rules out duplicates in the enumeration. *)
Definition apart {A} (P : A -> valuation -> Prop) (x y : A) :=
  forall r, P x r -> P y r -> False.
Definition separated {A} (P : A -> valuation -> Prop) :=
  ForallOrdPairs (apart P).

Lemma separated_app (l r : list state) :
  separated extends l -> separated extends r ->
  (forall x y, In x l -> In y r -> apart extends x y) ->
  separated extends (l ++ r).
Proof.
  intros L R. induction L as [|x l F H IH]; cbn; intro C; [exact R|].
  constructor.
  - apply Forall_forall. intros y Y. apply in_app_iff in Y as [Y|Y].
    + now apply (proj1 (Forall_forall _ _) F).
    + apply C; auto.
  - apply IH. auto.
Qed.

Lemma separated_flat {A} (P : A -> valuation -> Prop) (f : A -> list state) xs :
  separated P xs ->
  (forall x, separated extends (f x)) ->
  (forall x t r, In t (f x) -> extends t r -> P x r) ->
  separated extends (flat_map f xs).
Proof.
  intros H D E. induction H as [|x l F H IH]; cbn; [constructor|].
  apply separated_app; [apply D|exact IH|].
  intros t u T U r B C. apply in_flat_map in U as [y [Y J]].
  exact ((proj1 (Forall_forall _ _) F y Y) r (E x t r T B) (E y u r J C)).
Qed.

Lemma cuts_nodup xs : NoDup (cuts xs).
Proof.
  induction xs as [|x xs IH]; cbn.
  - constructor; [intro F; inversion F|constructor].
  - constructor.
    + intros [[a b] [E _]]%in_map_iff. discriminate.
    + apply NoDup_map_NoDup_ForallPairs; [|exact IH].
      intros [a b] [c d] _ _ E. cbn in E. congruence.
Qed.

Lemma cuts_separated xs (key : valuation -> list Z * list Z) :
  separated (fun halves r => halves = key r) (cuts xs).
Proof.
  pose proof (cuts_nodup xs) as D. induction D; constructor; [|assumption].
  apply Forall_forall. intros y Y r A B. apply H. congruence.
Qed.

Lemma atom_separated a x s : separated extends (read_atom a x s).
Proof.
  destruct a as [z|i]; unfold read_atom, bind.
  - destruct (Z.eq_dec z x); repeat constructor.
  - destruct (fst s i) as [z|]; [destruct (Z.eq_dec x z)|]; cbn; repeat constructor.
Qed.

Lemma recover_separated p xs s : separated extends (recover p xs s).
Proof.
  revert xs s. induction p as [|i|a t IH|l L q Q|p IH]; intros xs s.
  - destruct xs; cbn; repeat constructor.
  - cbn [recover]. unfold bind. destruct (snd s i) as [ys|];
      [destruct (list_eq_dec Z.eq_dec xs ys)|]; cbn; repeat constructor.
  - destruct xs as [|x xs]; cbn; [constructor|].
    apply (separated_flat (P:=extends)); [apply atom_separated|apply IH|].
    intros u v r I E. exact (proj1 (@word_recovery_sound _ _ _ _ I _ E)).
  - cbn. eapply separated_flat.
    + apply (cuts_separated xs (fun r => (denote l r, denote q r))).
    + intros [x y]. cbn. apply (separated_flat (P:=extends)); [apply L|apply Q|].
      intros u v r I E. exact (proj1 (@word_recovery_sound _ _ _ _ I _ E)).
    + intros [x y] t r I E. apply in_flat_map in I as [u [A B]]. cbn in *.
      destruct (@word_recovery_sound _ _ _ _ B _ E) as [D F].
      destruct (@word_recovery_sound _ _ _ _ A _ D) as [_ G]. now rewrite F, G.
  - apply IH.
Qed.

Theorem search_separated qs s : separated extends (search qs s).
Proof.
  revert s. induction qs as [|[p read] qs IH]; intro s; cbn; [repeat constructor|].
  apply (separated_flat (P:=extends)); [apply recover_separated|apply IH|].
  intros x t r I E. exact (@search_preserves_seed _ _ _ I _ E).
Qed.

Lemma unique_candidate qs s t u r :
  In t (search qs s) -> In u (search qs s) ->
  extends t r -> extends u r -> t = u.
Proof.
  intros I J A B.
  destruct (ForallOrdPairs_In (search_separated qs s) t u I J) as [E|[E|E]].
  - exact E.
  - contradiction (E r A B).
  - contradiction (E r B A).
Qed.

(* Equality of candidates is precisely equality on the captured names.
   Unused coordinates of a total valuation do not affect this partition. *)
Theorem candidate_identity qs s t v r u :
  readable (compatible s) qs ->
  In t (search qs s) -> In v (search qs s) ->
  extends t r -> extends v u ->
  (t = v <-> captured qs r u).
Proof.
  intros Read I J E F.
  assert (common : forall a b, together (search qs s) a b <->
           compatible s a b /\ satisfies qs a /\ captured qs a b).
  { intros. apply (@search_shared _ _ _ _ _ Read). auto. }
  split.
  - intro H. subst v.
    exact (proj2 (proj2 (proj1 (common r u) (ex_intro _ t (conj I (conj E F)))))).
  - intro H.
    destruct (proj1 (common r r) (ex_intro _ t (conj I (conj E E))))
      as [[A _] [B _]].
    pose proof (@search_preserves_seed _ _ _ J _ F) as C.
    destruct (proj2 (common r u) (conj (conj A C) (conj B H))) as [w [K [D G]]].
    transitivity w.
    + exact (@unique_candidate _ _ _ _ _ I K E D).
    + exact (@unique_candidate _ _ _ _ _ K J G F).
Qed.

(* A residual equality test can distinguish any one class from the rest. *)
Fixpoint sameb (p : pattern) (v r : valuation) : bool :=
  match p with
  | Empty => true
  | Slice i => if list_eq_dec Z.eq_dec (snd v i) (snd r i) then true else false
  | Cons a t => Z.eqb (scalar a v) (scalar a r) && sameb t v r
  | Append l q => sameb l v r && sameb q v r
  | Reverse q => sameb q v r
  end.

Lemma sameb_exact p v r : sameb p v r = true <-> same_names p v r.
Proof.
  induction p as [|i|a t IH|l L q Q|p IH]; cbn [sameb same_names].
  - tauto.
  - destruct (list_eq_dec Z.eq_dec (snd v i) (snd r i)); intuition discriminate.
  - now rewrite andb_true_iff, Z.eqb_eq, IH.
  - now rewrite andb_true_iff, L, Q.
  - apply IH.
Qed.

Lemma sameb_respects p v r u :
  same_names p r u -> sameb p v r = sameb p v u.
Proof.
  induction p as [|i|a t IH|l L q Q|p IH]; cbn [sameb same_names].
  - reflexivity.
  - intros E. now rewrite E.
  - intros [E F]. now rewrite E, IH.
  - intros [E F]. now rewrite L, Q.
  - apply IH.
Qed.

Definition identifies qs v r :=
  forallb (fun q : equation => sameb (fst q) v r) qs.

Lemma identifies_exact qs v r : identifies qs v r = true <-> captured qs v r.
Proof.
  unfold identifies. induction qs as [|[p read] qs IH]; cbn; [tauto|].
  now rewrite andb_true_iff, sameb_exact, IH.
Qed.

Lemma identifies_determined s qs v : determined s qs (identifies qs v).
Proof.
  unfold determined, identifies. intros r u _.
  induction qs as [|[p read] qs IH]; cbn; [reflexivity|].
  intros [E F]. now rewrite (sameb_respects p v r u E), IH.
Qed.

Theorem separating_guard qs s t :
  readable (compatible s) qs -> In t (search qs s) ->
  exists guard, determined s qs guard /\
    forall candidates, incl candidates (search qs s) ->
      (accepts qs guard candidates = true <-> In t candidates).
Proof.
  intros Read I. exists (identifies qs (complete t)).
  split; [apply identifies_determined|].
  intros candidates Included. unfold accepts. rewrite existsb_exists. split.
  - intros [v [J K]]. apply verify_exact in K as [_ G].
    apply identifies_exact in G.
    apply (proj2 (@candidate_identity _ _ _ _ _ _ Read I (Included _ J)
                   (complete_extends t) (complete_extends v))) in G.
    now rewrite G.
  - intro J. exists t. split; [exact J|]. apply verify_exact.
    pose proof (complete_extends t) as E.
    assert (H : together (search qs s) (complete t) (complete t)).
    { exists t. auto. }
    apply (@search_shared qs _ s _ _ Read (fun _ _ h => h)) in H as [_ [F G]].
    split; [exact F|now apply identifies_exact].
Qed.

(* Uniform completeness over all supported residual guards permits reordering
   the candidates, but cannot discard even one distinct assignment. *)
Theorem guard_basis_exact qs s candidates :
  readable (compatible s) qs ->
  incl candidates (search qs s) ->
  ((forall guard, determined s qs guard ->
      (accepts qs guard candidates = true <->
       exists r, extends s r /\ satisfies qs r /\ guard r = true)) <->
   incl (search qs s) candidates).
Proof.
  intros Read Subset. split.
  - intros All t I.
    destruct (@separating_guard _ _ _ Read I) as [guard [D K]].
    apply (proj1 (K candidates Subset)), (proj2 (All guard D)).
    apply (proj1 (@local_decision_exact _ _ _ Read D)).
    apply (proj2 (K _ (incl_refl _))). exact I.
  - intros Full guard D. split.
    + exact (@pruned_sound _ _ _ _ Subset).
    + intro H. apply (proj2 (@local_decision_exact _ _ _ Read D)) in H.
      unfold accepts in *. apply existsb_exists in H as [t [I G]].
      apply existsb_exists. exists t. split; [now apply Full|exact G].
Qed.

(* A restricted family of guards may inspect only a projection of the
   bindings. One representative per observed value then suffices. *)
Theorem projection_basis_exact {V : Type} (eqd : forall a b : V, {a = b} + {a <> b})
    (view : valuation -> V) qs s candidates :
  readable (compatible s) qs ->
  (forall r u, compatible s r u -> captured qs r u -> view r = view u) ->
  incl candidates (search qs s) ->
  ((forall test : V -> bool,
      (accepts qs (fun r => test (view r)) candidates = true <->
       exists r, extends s r /\ satisfies qs r /\ test (view r) = true)) <->
   forall t, In t (search qs s) ->
     exists v, In v candidates /\ view (complete v) = view (complete t)).
Proof.
  intros Read Stable Subset.
  assert (valid : forall t, In t (search qs s) ->
                   extends s (complete t) /\ satisfies qs (complete t)).
  { intros t I. pose proof (complete_extends t) as E.
    assert (H : together (search qs s) (complete t) (complete t)).
    { exists t. auto. }
    apply (@search_shared qs _ s _ _ Read (fun _ _ h => h)) in H.
    unfold compatible in H. tauto. }
  split.
  - intros All t I.
    set (test := fun a => if eqd a (view (complete t)) then true else false).
    assert (G : accepts qs (fun r => test (view r)) candidates = true).
    { apply (proj2 (All test)). exists (complete t).
      destruct (valid t I) as [A B]. split; [exact A|]. split; [exact B|].
      unfold test. destruct (eqd _ _); congruence. }
    apply existsb_exists in G as [v [J K]]. apply verify_exact in K as [_ E].
    exists v. split; [exact J|]. unfold test in E.
    destruct (eqd _ _) in E; congruence.
  - intros Cover test. split.
    + exact (@pruned_sound _ _ (fun r => test (view r)) _ Subset).
    + intro H.
      assert (D : determined s qs (fun r => test (view r))).
      { intros r u C P. now rewrite (Stable r u C P). }
      apply (proj2 (@local_decision_exact _ _ _ Read D)) in H.
      apply existsb_exists in H as [t [I K]]. apply verify_exact in K as [_ G].
      destruct (Cover t I) as [v [J E]].
      apply existsb_exists. exists v. split; [exact J|].
      apply verify_exact. split; [exact (proj2 (valid v (Subset _ J)))|].
      now rewrite E.
Qed.

End LocalInversion.
