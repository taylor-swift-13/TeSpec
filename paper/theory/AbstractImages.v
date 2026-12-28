From Coq Require Import List Arith ZArith Lia Sorting.Permutation SetoidList.
Require Import ContractBounds OutcomeCardinality EntrySynthesis Realizability.
Import ListNotations.
Set Implicit Arguments.

(* The decoder returns only information shared by all interpretations.
   The last premise can introduce different private existential witnesses
   when translating the very same concrete output back to each entry. *)
Section Factorization.
  Context {Args Logic Heap Raw X Y A D : Type}.
  Local Notation I := (entry Args Logic Heap).
  Variable B : I -> Prop.
  Variable C : @contract Args Logic Heap Raw.
  Variable see : I -> X.
  Variable project : I -> Raw -> Y -> Prop.
  Variable decode : X -> A -> Prop.
  Variable image : A -> D -> Prop.
  Variable place : X -> D -> Y -> Prop.

  Theorem visible_image :
    (forall i, legal B C i -> exists a, decode (see i) a) ->
    (forall x a, active B see C x -> decode x a -> exists d, image a d) ->
    (forall x a d, active B see C x -> decode x a ->
      image a d -> exists y, place x d y) ->
    (forall i a d y, legal B C i -> decode (see i) a -> image a d ->
      place (see i) d y -> admits_output C project i y) ->
    realizable B see project C.
  Proof.
    intros F R H T x L. destruct L as [i [K <-]].
    assert (E : active B see C (see i)) by (exists i; now split).
    destruct (F i K) as [a V]. destruct (R _ _ E V) as [d M].
    destruct (H _ _ _ E V M) as [y U]. exists y.
    intros j [J P]. apply (T j a d y J); congruence.
  Qed.
End Factorization.

(* Liberal universal postconditions are tests of membership in an image.
   The characteristic predicate of that image is itself an admissible
   test. In a restricted predicate universe only the forward implication
   from membership to acceptance is available without extra premises. *)
Section LiberalImage.
  Context {A D : Type}.
  Variable R : A -> D -> Prop.

  Definition liberal a (P : D -> Prop) := forall d, R a d -> P d.

  Theorem image_by_tests a d :
    R a d <-> forall P, liberal a P -> P d.
  Proof.
    split.
    - intros M P L. exact (L d M).
    - intro H. apply (H (R a)). now intros t.
  Qed.

  Theorem universal_normal a :
    (exists d, forall P, liberal a P -> P d) <-> exists d, R a d.
  Proof. now setoid_rewrite <- image_by_tests. Qed.

  Theorem image_on_storage {Y : Type} a (materialize : D -> Y -> Prop) y :
    (exists d, R a d /\ materialize d y) <->
    (forall P, liberal a P -> exists d, P d /\ materialize d y).
  Proof.
    split.
    - intros [d [M V]] P L. exists d. split; auto.
    - intro H. apply (H (R a)). now intros d.
  Qed.

  Theorem singleton_state
      (action : A -> unit -> D -> unit -> Prop)
      (actual : forall x y, R x y <-> action x tt y tt) a P :
    liberal a (fun d => P d tt) <->
    forall s d t, action a s d t -> P d t.
  Proof.
    split.
    - intros H [] d [] T. apply H, actual, T.
    - intros H d M. apply (H tt d tt), actual, M.
  Qed.
End LiberalImage.

(* Productive means that at least one branch succeeds with the entire
   relational invariant. The witness is chosen jointly for every component. *)
Definition productive {A D} (R Q : A -> D -> Prop) a :=
  exists d, R a d /\ Q a d.

Section Composition.
  Context {A D E : Type}.
  Variables R P : A -> D -> Prop.
  Variables S Q : D -> E -> Prop.
  Definition compose (r : A -> D -> Prop) (s : D -> E -> Prop) a e :=
    exists d, r a d /\ s d e.

  Lemma image_bind a :
    productive R P a ->
    (forall d, P a d -> productive S Q d) ->
    productive (compose R S) (compose P Q) a.
  Proof.
    intros [d [M H]] F. destruct (F d H) as [e [V W]].
    exists e. split; now exists d.
  Qed.

  Lemma image_choice (T : A -> D -> Prop) a :
    productive R P a \/ productive T P a ->
    productive (fun x y => R x y \/ T x y) P a.
  Proof. intros [[d [M V]]|[d [M V]]]; exists d; auto. Qed.

  Lemma image_guards {Tag : Type} (cases : list Tag)
      (guard : Tag -> A -> Prop) a :
    (exists k, In k cases /\ guard k a) ->
    (forall k, In k cases -> guard k a -> productive R P a) ->
    productive R P a.
  Proof. intros [k [V M]] H. now apply (H k). Qed.
End Composition.

Section Descent.
  Context {A D : Type}.
  Variable rank : A -> nat.
  Variable R Q : A -> D -> Prop.
  Variable valid : A -> Prop.

  Theorem ranked_image :
    (forall a, valid a ->
       (forall b, rank b < rank a -> valid b -> productive R Q b) ->
       productive R Q a) ->
    forall a, valid a -> productive R Q a.
  Proof.
    intros step a. remember (rank a) as n. revert a Heqn.
    induction n as [n IH] using lt_wf_ind. intros a -> V.
    apply step; auto. intros b L. exact (IH _ L b eq_refl).
  Qed.

  (* A break exposes a result. A continuation rewrites the input and
     transfers its relational invariant, including joint payload counts. *)
  Theorem break_or_descend :
    (forall a, valid a ->
       productive R Q a \/
       exists b, valid b /\ rank b < rank a /\
         forall d, R b d -> Q b d -> R a d /\ Q a d) ->
    forall a, valid a -> productive R Q a.
  Proof.
    intro split_step. apply ranked_image. intros a V IH.
    destruct (split_step a V) as [M|[b [W [L H]]]]; [exact M|].
    destruct (IH b L W) as [d [M K]]. exists d. now apply H.
  Qed.
End Descent.

(* An inductive proposition can have more than one introduction rule for
   a constructor. Each must justify the bound under its own guard. *)
Section GuardedFold.
  Context {A Env Tag : Type}.
  Variable size : A -> nat.
  Variable child : A -> A -> Prop.
  Variable rows : list Tag.
  Variable selects : Tag -> A -> Prop.
  Variable domain : A -> Env -> Prop.
  Variable eval : A -> Env -> Z.
  Variable fits : Z -> Prop.

  Theorem conditional_range :
    (forall x y, child x y -> size y < size x) ->
    (forall x e, domain x e -> exists tag, In tag rows /\ selects tag x) ->
    (forall tag x e, In tag rows -> selects tag x ->
       (forall y f, child x y -> domain y f -> fits (eval y f)) ->
       domain x e -> fits (eval x e)) ->
    forall x e, domain x e -> fits (eval x e).
  Proof.
    intros decrease cover step x. remember (size x) as n. revert x Heqn.
    induction n as [n IH] using lt_wf_ind. intros x -> e G.
    destruct (cover x e G) as [tag [V M]]. apply (step tag x e V M); [|exact G].
    intros y f C. exact (IH _ (decrease x y C) y eq_refl f).
  Qed.

  (* All recursive decoders read subgraphs of the same ambient storage.
     No uniqueness of the private decomposition is assumed. *)
  Theorem decoder_induction {Root : Type} (reads : Root -> A -> Prop) :
    (forall x y, child x y -> size y < size x) ->
    (forall p x, reads p x -> exists k, In k rows /\ selects k x) ->
    (forall p x y k, reads p x -> reads p y -> selects k x -> selects k y) ->
    (forall k x y p, In k rows -> selects k x -> selects k y ->
      reads p x -> reads p y ->
      (forall q u v, child x u -> reads q u -> reads q v -> u = v) -> x = y) ->
    forall p, functional (reads p).
  Proof.
    intros decrease cover tags step p x. remember (size x) as n. revert p x Heqn.
    induction n as [n IH] using lt_wf_ind. intros p x -> y L R.
    destruct (cover p x L) as [k [K M]].
    apply (step k x y p K M (tags p x y k L R M) L R).
    intros q u v C. exact (IH _ (decrease x u C) q u eq_refl v).
  Qed.
End GuardedFold.

Section Integers.
  Local Open Scope Z_scope.
  Lemma quotient_bound a b : b <> 0 ->
    (b = 1 /\ a ÷ b = a) \/ (b = -1 /\ a ÷ b = -a) \/
    2 * Z.abs (a ÷ b) <= Z.abs a.
  Proof.
    intros H. destruct (Z.eq_dec b 1) as [->|P]; [left; now rewrite Z.quot_1_r|].
    destruct (Z.eq_dec b (-1)) as [->|N].
    - right; left. split; [reflexivity|].
      pose proof (Z.quot_opp_r a 1 ltac:(lia)) as T.
      rewrite Z.quot_1_r in T. exact T.
    - right. rewrite <- Z.quot_abs by exact H.
      assert (0 <= Z.abs a ÷ Z.abs b) by (apply Z.quot_pos; lia).
      pose proof (Z.mul_quot_le (Z.abs a) (Z.abs b) ltac:(lia) ltac:(lia)).
      assert (2 <= Z.abs b) by lia. nia.
  Qed.

  Lemma remainder_bound a b :
    b <> 0 -> Z.abs (Z.rem a b) < Z.abs b.
  Proof. apply Z.rem_bound_abs. Qed.
End Integers.

(* A constructor accounts for its own block once. Bounds on components
   of the same returned product are kept joint, even through a sequence
   of transformations. *)
Definition allowance {A D} (r : A -> nat) (s : D -> nat)
    (k : nat) (R : A -> D -> Prop) :=
  forall a d, R a d -> s d <= r a + k.

Section Accounting.
  Context {A D E F : Type}.
  Variables r : A -> nat.
  Variables s : D -> nat.
  Variables t : E -> nat.
  Variables R : A -> D -> Prop.
  Variables S : D -> E -> Prop.

  Theorem allowance_bind k l :
    allowance r s k R -> allowance s t l S ->
    allowance r t (k+l) (compose R S).
  Proof.
    intros U V a e [d [H J]]. specialize (U _ _ H). specialize (V _ _ J). lia.
  Qed.

  Theorem allowance_frame (w : F -> nat) k :
    allowance r s k R ->
    allowance (fun x => r (fst x) + w (snd x))
              (fun y => s (fst y) + w (snd y)) k
              (fun x y => snd x = snd y /\ R (fst x) (fst y)).
  Proof.
    intros H [a f] [d g] [E' M]. cbn in *. subst g. specialize (H _ _ M). lia.
  Qed.

  Theorem split_slots (slots : list F) (d : D) (e : E) :
    s d + t e <= length slots ->
    exists left right rest,
      slots = left ++ right ++ rest /\
      length left = s d /\ length right = t e /\
      (NoDup slots -> forall b, In b left -> ~ In b right).
  Proof.
    intro K. exists (firstn (s d) slots).
    set (tail := skipn (s d) slots).
    exists (firstn (t e) tail), (skipn (t e) tail).
    rewrite firstn_skipn. unfold tail. rewrite firstn_skipn.
    rewrite !length_firstn, length_skipn. repeat split; try lia.
    intros D' b A' B'.
    assert (H : ~ In b (skipn (s d) slots)).
    { generalize (firstn_skipn (s d) slots).
      generalize (skipn (s d) slots). revert A'.
      generalize (firstn (s d) slots). intros xs L ys E'.
      rewrite <- E' in D'. clear E' K. induction xs as [|a xs IH]; [contradiction|].
      inversion D' as [|? ? N W]. destruct L as [<-|L].
      - intro M. apply N, in_or_app. now right.
      - now apply IH. }
    apply H. rewrite <- (firstn_skipn (t e) (skipn (s d) slots)).
    apply in_or_app. now left.
  Qed.
End Accounting.

(* A commuting update can preserve several distinct interpretations of
   one decoded term. Only that term must agree across bindings. *)
Section Simulation.
  Context {X Y A M : Type}.
  Variable valid : A -> Prop.
  Variable rep : A -> M -> Prop.
  Variable before : X -> A -> Prop.
  Variable after : Y -> A -> Prop.
  Variable op : A -> A.
  Variable abstract_op : M -> M.
  Variable rank : A -> nat.

  Definition denotation {H} (encode : H -> A -> Prop) h m :=
    exists t, encode h t /\ valid t /\ rep t m.

  Theorem commute_visible :
    (forall x, functional (before x)) ->
    (forall t, valid t -> valid (op t)) ->
    (forall t m, valid t -> rep t m -> rep (op t) (abstract_op m)) ->
    (forall t, valid t -> rank (op t) <= rank t) ->
    (forall x t u, before x t -> valid u -> rank u <= rank t ->
       exists y, after y u) ->
    forall x, (exists m, denotation before x m) ->
      exists y, forall m, denotation before x m -> denotation after y (abstract_op m).
  Proof.
    intros decode preserve square bound layout x [m [t [L [V _]]]].
    destruct (layout x t (op t) L (preserve t V) (bound t V)) as [y Y'].
    exists y. intros a [u [U [_ H]]]. rewrite <- (decode x t u L U) in H.
    exists (op t). repeat split; auto.
  Qed.
End Simulation.

(* Finite support is derived from a local labeling law on a finite
   derivation. Duplicates and different shapes implementing the same
   abstract object are allowed. *)
Section Support.
  Context {A K : Type}.
  Variable rank : A -> nat.
  Variable supports : A -> K -> Prop.

  Inductive labeled : A -> list K -> Prop :=
  | labeled_node t local children :
      Forall (fun a => labeled (fst a) (snd a)) children ->
      (forall k, supports t k ->
         In k local \/ exists a, In a children /\ supports (fst a) k) ->
      length local + list_sum (map (fun a => rank (fst a)) children) <= rank t ->
      labeled t (local ++ concat (map snd children)).

  Lemma labeled_bound t ks : labeled t ks ->
    length ks <= rank t /\ forall k, supports t k -> In k ks.
  Proof.
    revert t ks. fix IH 3. intros t ks E. destruct E as [t local cs D H W].
    assert (C : length (concat (map snd cs)) <= list_sum (map (fun a => rank (fst a)) cs) /\
        forall a, In a cs -> forall k, supports (fst a) k -> In k (concat (map snd cs))).
    { clear H W. induction D as [|[u us] tail F _ IHD]; cbn.
      - split; [lia|contradiction].
      - destruct (IH _ _ F) as [L U]. destruct IHD as [R V].
        cbn in *. rewrite length_app. split; [now apply Nat.add_le_mono|].
        intros a [<-|M] k K'; apply in_or_app; [left; now apply U|right; exact (V _ M _ K')]. }
    destruct C as [L U]. rewrite length_app. split; [lia|].
    intros k M. apply in_or_app. destruct (H _ M) as [A'|[a [B' C']]]; auto.
    right. exact (U a B' k C').
  Qed.

  Theorem support_rank t ks keys :
    labeled t ks -> NoDup keys -> (forall k, In k keys -> supports t k) ->
    length keys <= rank t.
  Proof.
    intros L N S. destruct (labeled_bound L) as [B C].
    assert (incl keys ks) by (intros k I; now apply C, S).
    apply Nat.le_trans with (length ks); [now apply NoDup_incl_length|exact B].
  Qed.
End Support.

(* An input is specified by an iteration count rather than a large graph.
   One-sided growth suffices to construct it. The support law supplies
   the reverse inequality and applies to every possible output. *)
Section FreshLabels.
  Context {A M : Type}.
  Variable valid : A -> Prop.
  Variable rank : A -> nat.
  Variable rep : A -> M -> Prop.
  Variable has : M -> nat -> Prop.
  Variable concrete : nat -> A -> A.
  Variable abstract_op : nat -> M -> M.
  Variables (base : A) (empty : M).
  Variable n : nat.

  Fixpoint accumulated (k : nat) :=
    match k with 0 => base | S j => concrete j (accumulated j) end.
  Fixpoint inserted (k : nat) :=
    match k with 0 => empty | S j => abstract_op j (inserted j) end.

  Hypothesis V0 : valid base.
  Hypothesis E0 : rep base empty.
  Hypothesis R0 : rank base = 0.
  Hypothesis step : forall j t m, j < n -> valid t -> rep t m ->
     valid (concrete j t) /\ rep (concrete j t) (abstract_op j m) /\
     rank (concrete j t) <= S (rank t).
  Hypothesis extend : forall j m k, j <= n ->
     k = j \/ has m k -> has (abstract_op j m) k.
  Hypothesis lower : forall t m keys,
     rep t m -> NoDup keys -> (forall k, In k keys -> has m k) ->
     length keys <= rank t.

  Lemma build_prefix j : j <= n ->
    valid (accumulated j) /\ rep (accumulated j) (inserted j) /\ rank (accumulated j) <= j.
  Proof.
    induction j as [|j IH]; intro H; cbn.
    { rewrite R0. now repeat split. }
    destruct (IH ltac:(lia)) as [V [Rel B]].
    destruct (@step j _ _ H V Rel) as [W [K U]]. repeat split; auto; lia.
  Qed.

  Lemma prefix_keys j k : j <= S n -> k < j -> has (inserted j) k.
  Proof.
    induction j as [|j IH]; intros H G; [lia|]. cbn. apply extend; [lia|].
    destruct (Nat.eq_dec k j); [now left|right; apply IH; lia].
  Qed.

  Lemma all_shapes_at_least j t :
    j <= S n -> rep t (inserted j) -> j <= rank t.
  Proof.
    intros H Rel. rewrite <- (length_seq j 0).
    apply (@lower t _ _ Rel (seq_NoDup j 0)).
    intros k I. apply in_seq in I. apply prefix_keys; lia.
  Qed.

  Theorem packed_input :
    valid (accumulated n) /\ rep (accumulated n) (inserted n) /\
    rank (accumulated n) = n.
  Proof.
    destruct (@build_prefix n (le_n n)) as [V [Rel B]].
    pose proof (@all_shapes_at_least n _ ltac:(lia) Rel). auto with arith.
  Qed.

  Theorem abstract_overflow (header stride usable : nat) :
    header + stride * n <= usable ->
    usable < header + stride * S n ->
    exists t m, valid t /\ rep t m /\ header + stride * rank t <= usable /\
      ~ exists u, rep u (abstract_op n m) /\ header + stride * rank u <= usable.
  Proof.
    intros fits full. destruct packed_input as [V [Rel E]].
    exists (accumulated n), (inserted n). repeat split; auto; [now rewrite E|].
    intros [u [H K]]. pose proof (@all_shapes_at_least (S n) u (le_n _) H). nia.
  Qed.
End FreshLabels.

(* A frame contains the off-path fields, including the other recursive
   arguments. The caller chooses whether the resource for a link belongs
   to the parent or to the child. The abstract frame carries exactly the
   remainder in either convention. *)
Section Focus.
  Context {T F P Cell : Type}.
  Variable plug : F -> T -> T.
  Variable segment : P -> P -> F -> list Cell -> Prop.

  Fixpoint fill (nearest : list F) (hole : T) :=
    match nearest with
    | [] => hole
    | f :: fs => fill fs (plug f hole)
    end.

  Inductive down : P -> P -> list F -> list Cell -> Prop :=
  | done_path p : down p p [] []
  | extend_path p q r f fs h k :
      segment p q f h -> down q r fs k -> down p r (f :: fs) (h ++ k).

  Inductive context : P -> P -> list F -> list Cell -> Prop :=
  | empty_context p : context p p [] []
  | push_context p q r f fs h k :
      segment q r f k -> context p q fs h -> context p r (f :: fs) (h ++ k).

  Lemma fill_equation fs hole :
    fill (rev fs) hole = fold_right plug hole fs.
  Proof.
    assert (forall xs ys v, fill (xs ++ ys) v = fill ys (fill xs v)).
    { induction xs as [|x xs IH]; cbn; auto. }
    induction fs as [|f fs IH]; cbn; [reflexivity|].
    now rewrite H, IH.
  Qed.

  Lemma context_chain p q r fs gs h k :
    context p q fs h -> down q r gs k ->
    context p r (rev gs ++ fs) (h ++ k).
  Proof.
    intros M G. revert p fs h M. induction G; intros w us u U.
    - now rewrite app_nil_r.
    - cbn. rewrite <- (app_assoc (rev fs) [f] us), (app_assoc u h k). cbn.
      apply IHG. econstructor; eauto.
  Qed.

  Theorem focus_path p r fs h :
    down p r fs h -> fs <> [] ->
    exists q ancestors last left block,
      segment q r last block /\ context p q ancestors left /\
      h = left ++ block /\
      (forall z, fold_right plug z fs = fill ancestors (plug last z)).
  Proof.
    intros H. induction H as [p|p q r f fs h k F' D IH]; intro N; [contradiction|].
    destruct fs as [|g gs].
    - inversion D; subst. exists p,[],f,[],h.
      rewrite app_nil_r. split; [exact F'|]. split; [constructor|]. auto.
    - destruct (IH ltac:(discriminate)) as [a [stack [b [u [v [S' [C [E K]]]]]]]].
      exists a,(stack ++ [f]),b,(h ++ u),v. split; [exact S'|].
      split.
      + clear S' K D E IH N.
        revert p f h F'. induction C; intros w label l L; cbn.
        * rewrite app_nil_r. replace l with ([] ++ l) by reflexivity.
          econstructor; [exact L|constructor].
        * rewrite app_assoc. econstructor; [eassumption|now apply IHC].
      + split; [now rewrite E, app_assoc|].
        intro z. change (plug f (fold_right plug z (g :: gs)) = fill (stack ++ [f]) (plug b z)). rewrite K.
        clear K C. generalize (plug b z). induction stack; cbn; auto.
  Qed.
End Focus.

Section StateIteration.
  Context {A : Type}.
  Variable finish : list A -> list A -> Prop.
  Variable more : list A -> list A -> Prop.

  Inductive loop : list A -> list A -> Prop :=
  | stopped s t : finish s t -> loop s t
  | continued s u t : more s u -> loop u t -> loop s t.

  Definition shrinks (s t : list A) :=
    incl t s /\ Nat.min 1 (length s) <= length t <= length s.

  Theorem terminating_choice :
    (forall s, (exists t, finish s t /\ shrinks s t) \/
               (exists u, more s u /\ shrinks s u /\ length u < length s)) ->
    forall s, exists t, loop s t /\ shrinks s t.
  Proof.
    intros step s. remember (length s) as n. revert s Heqn.
    induction n as [n IH] using lt_wf_ind. intros s ->.
    destruct (step s) as [[t [F S']]|[u [M [[I K] D]]]].
    - exists t. split; [now constructor|exact S'].
    - destruct (IH _ D u eq_refl) as [t [L [J E]]].
      exists t. split; [econstructor 2; eauto|].
      split; [eapply incl_tran; eauto|lia].
  Qed.

  Definition effect (a : A) (s t : list A) :=
    incl t (a :: s) /\ Nat.min 2 (S (length s)) <= length t <= S (length s).

  Lemma push_after_break a s u :
    shrinks s u -> effect a s (a :: u).
  Proof.
    intros [I K]. split.
    - intros x [<-|M]; [now left|right; now apply I].
    - cbn [length]. lia.
  Qed.

  Variable step : A -> list A -> list A -> Prop.

  Inductive iterate : list A -> list A -> list A -> Prop :=
  | no_steps s : iterate [] s s
  | one_more a xs s u t :
      step a s u -> iterate xs u t -> iterate (a :: xs) s t.

  Definition aggregate (xs s t : list A) :=
    incl t (xs ++ s) /\
    Nat.min 2 (length xs + length s) <= length t <= length xs + length s.

  Theorem productive_iteration :
    (forall a s, exists t, step a s t /\ effect a s t) ->
    forall xs s, exists t, iterate xs s t /\ aggregate xs s t.
  Proof.
    intros pick xs. induction xs as [|a xs IH]; intro s.
    - exists s. split; [constructor|]. split; [apply incl_refl|cbn [length]; lia].
    - destruct (pick a s) as [u [W [I B]]].
      destruct (IH u) as [t [T [J K]]]. exists t.
      split; [econstructor; eauto|]. split.
      + intros b F. apply J in F. destruct (in_app_or _ _ _ F) as [X|Y].
        * right. apply in_or_app. now left.
        * destruct (I _ Y) as [<-|M]; [now left|].
          right. apply in_or_app. now right.
      + cbn [length]. lia.
  Qed.

  Theorem fold_carrier (f : A -> list A -> list A) :
    (forall a s, effect a s (f a s)) ->
    forall xs, incl (fold_right f [] xs) xs /\
      Nat.min 2 (length xs) <= length (fold_right f [] xs) <= length xs.
  Proof.
    intros H xs. induction xs as [|a xs [I K]].
    - split; [apply incl_refl|cbn; lia].
    - destruct (H a (fold_right f [] xs)) as [J B].
      split.
      + intros b F. destruct (J b F) as [<-|M]; [now left|right; now apply I].
      + cbn [length fold_right]. lia.
  Qed.
End StateIteration.

(* A partition can expose its representatives as a prefix of the output
   without losing the multiplicities of the original elements.  Selection
   from that prefix uses an independent preorder, which can have ties. *)
Section Representatives.
  Context {A : Type}.
  Variable E : A -> A -> Prop.
  Hypothesis equiv : Equivalence E.
  Hypothesis compare : forall x y, E x y \/ ~ E x y.

  Lemma class_membership x xs : InA E x xs \/ ~ InA E x xs.
  Proof.
    induction xs as [|y xs IH].
    - right. intros H. inversion H.
    - rewrite InA_cons. destruct (compare x y), IH; tauto.
  Qed.

  Theorem class_partition xs :
    exists pre rest, Permutation xs (pre ++ rest) /\ NoDupA E pre /\
      forall x, InA E x xs <-> InA E x pre.
  Proof.
    induction xs as [|a xs [pre [rest [P [D C]]]]].
    - exists [], []. split; [constructor|]. split; [constructor|]. now intros x.
    - destruct (class_membership a pre) as [I|I].
      + exists pre, (a :: rest). split.
        * eapply Permutation_trans; [apply perm_skip; exact P|apply Permutation_middle].
        * split; [exact D|]. intros x. rewrite InA_cons, C.
          split; [intros [R|H]|now right].
          -- eapply InA_eqA; [exact equiv|symmetry; exact R|exact I].
          -- exact H.
      + exists (a :: pre), rest. split; [now apply perm_skip|].
        split; [now constructor|]. intros x. now rewrite !InA_cons, C.
  Qed.

  Lemma representative_indices pre :
    NoDupA E pre -> forall i j x y,
      nth_error pre i = Some x -> nth_error pre j = Some y -> E x y -> i = j.
  Proof.
    intros D. induction D as [|a pre F D IH].
    - intros [|i] j x y H; discriminate.
    - intros [|i] [|j] x y X Y R; cbn in X, Y.
      + reflexivity.
      + injection X as <-. exfalso. apply F, InA_alt.
        exists y. split; [exact R|eapply nth_error_In; eauto].
      + injection Y as <-. exfalso. apply F, InA_alt.
        exists x. split; [now symmetry|eapply nth_error_In; eauto].
      + f_equal. eauto.
  Qed.

  Variable le : A -> A -> Prop.
  Hypothesis total : forall x y, le x y \/ le y x.
  Hypothesis trans : Transitive le.

  Lemma minimum_member (xs : list A) :
    xs <> [] -> exists m, In m xs /\ forall x, In x xs -> le m x.
  Proof.
    induction xs as [|x xs IH]; [contradiction|]. intros _.
    assert (R : le x x) by (destruct (total x x); assumption).
    destruct xs as [|a xs].
    - exists x. split; [now left|]. intros y [<-|[]]. exact R.
    - destruct (IH ltac:(discriminate)) as [m [I L]].
      destruct (total x m) as [K|K].
      + exists x. split; [now left|]. intros y [<-|M]; [exact R|].
        eapply trans; [exact K|now apply L].
      + exists m. split; [now right|]. intros y [<-|M]; [exact K|now apply L].
  Qed.

  Theorem minimum_index (xs : list A) :
    xs <> [] -> exists i m, i < length xs /\ nth_error xs i = Some m /\
      forall j y, nth_error xs j = Some y -> le m y.
  Proof.
    intros N. destruct (minimum_member N) as [m [I L]].
    destruct (In_nth_error _ _ I) as [i K].
    exists i, m. split; [apply nth_error_Some; congruence|].
    split; [exact K|]. intros j y J. apply L. eapply nth_error_In; eauto.
  Qed.

  Theorem representative_prefix (xs : list A) :
    xs <> [] -> exists ys n i m,
      Permutation xs ys /\ 1 <= n <= length ys /\
      (forall j k x y, j < n -> k < n ->
         nth_error ys j = Some x -> nth_error ys k = Some y -> E x y -> j = k) /\
      (forall k x, nth_error ys k = Some x ->
         exists j y, j < n /\ nth_error ys j = Some y /\ E y x) /\
      i < n /\ nth_error ys i = Some m /\
      forall j y, j < n -> nth_error ys j = Some y -> le m y.
  Proof.
    intros N. destruct (class_partition xs) as [pre [rest [P [D C]]]].
    assert (cover : forall x, In x (pre ++ rest) -> InA E x pre).
    { intros x H. apply C, In_InA; [exact equiv|].
      eapply Permutation_in; [apply Permutation_sym; exact P|exact H]. }
    assert (nonempty : pre <> []).
    { destruct xs as [|x xs]; [contradiction|].
      assert (M : In x (pre ++ rest)) by (eapply Permutation_in; [exact P|now left]).
      pose proof (cover x M) as K. intros ->. inversion K. }
    destruct (minimum_index nonempty) as [i [m [B [J L]]]].
    exists (pre ++ rest), (length pre), i, m.
    split; [exact P|]. split; [rewrite length_app; lia|].
    split.
    - intros j k x y F G X Y R. rewrite nth_error_app1 in X, Y by assumption.
      eapply representative_indices; eauto.
    - split.
      + intros k x H. apply nth_error_In, cover, InA_alt in H.
        destruct H as [y [R Y]]. destruct (In_nth_error _ _ Y) as [j K].
        assert (M : j < length pre) by (apply nth_error_Some; congruence).
        exists j, y. rewrite nth_error_app1 by exact M. split; [exact M|]. split; [exact K|].
        now symmetry.
      + rewrite nth_error_app1 by exact B. split; [exact B|]. split; [exact J|].
        intros j y H. rewrite nth_error_app1 by exact H. apply L.
  Qed.
End Representatives.
