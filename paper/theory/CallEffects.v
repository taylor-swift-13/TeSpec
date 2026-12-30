(* One normalized call boundary. A slot contains a resolved C type identity,
   a byte address, its extent and its alignment. Missing data denotes an
   uninitialized cell. Matching a permission first selects the actual cell
   that satisfies it. The normalization of QCP predicates is a separate premise. *)
From Coq Require Import List ZArith Lia Bool Sorting.Permutation.
Import ListNotations.
Open Scope Z_scope.
Set Implicit Arguments.

Record layout := Layout { tag : nat; width : Z; alignment : Z }.
Record slot := Slot { base : Z; kind : layout }.
Record cell := Cell { loc : slot; data : option Z }.
Definition heap := list cell.

Definition slot_dec (x y : slot) : {x = y} + {x <> y}.
Proof. decide equality; [decide equality; [apply Z.eq_dec | apply Z.eq_dec | apply Nat.eq_dec] | apply Z.eq_dec]. Defined.
Definition cell_dec (x y : cell) : {x = y} + {x <> y}.
Proof. decide equality; [decide equality; apply Z.eq_dec | apply slot_dec]. Defined.

Definition start c := base (loc c).
Definition stop c := start c + width (kind (loc c)).
Definition apart c d := stop c <= start d \/ stop d <= start c.
Definition apartb c d := (stop c <=? start d) || (stop d <=? start c).

Lemma apartb_spec c d : apartb c d = true <-> apart c d.
Proof. unfold apartb, apart. rewrite orb_true_iff, !Z.leb_le. tauto. Qed.

Lemma apart_sym c d : apart c d -> apart d c.
Proof. unfold apart. tauto. Qed.

(* 'limit' is the exclusive end of the address space. The call guard
   supplies the scalar type and value range checks for this ABI. *)
Definition address_ok limit c :=
  let a := alignment (kind (loc c)) in
  0 < start c /\ start c < stop c /\ stop c <= limit /\
  0 < a /\ start c mod a = 0.
Definition fits limit c :=
  let a := alignment (kind (loc c)) in
  (0 <? start c) && (start c <? stop c) && (stop c <=? limit) &&
  (0 <? a) && (start c mod a =? 0).

Fixpoint legal limit (h : heap) : Prop :=
  match h with
  | [] => True
  | c :: t => address_ok limit c /\ (forall d, In d t -> apart c d) /\ legal limit t
  end.

Fixpoint valid limit (h : heap) : bool :=
  match h with
  | [] => true
  | c :: t => fits limit c && forallb (apartb c) t && valid limit t
  end.

Lemma valid_exact limit h : valid limit h = true <-> legal limit h.
Proof.
  induction h as [|c h IH]; simpl; [tauto|].
  unfold fits, address_ok. rewrite !andb_true_iff, forallb_forall, IH.
  rewrite !Z.ltb_lt, Z.leb_le, Z.eqb_eq.
  assert (E : (forall x, In x h -> apartb c x = true) <->
              (forall x, In x h -> apart c x)).
  { split; intros H x I; apply apartb_spec, H; exact I. }
  rewrite E. tauto.
Qed.

Lemma legal_perm n h h' : Permutation h h' -> legal n h -> legal n h'.
Proof.
  induction 1 as [|c u v P IH|c d h|u v w P IH Q J]; simpl.
  - auto.
  - intros [H [D L]]. split; [assumption|]. split; [|now apply IH].
    intros d I. apply D. eapply Permutation_in; [apply Permutation_sym; exact P|exact I].
  - intros [A [D [B [E L]]]]. split; [assumption|]. split.
    + intros z [->|I]; [apply apart_sym, D; now left|auto].
    + split; [assumption|]. split; [intros z I; apply D; now right|assumption].
  - auto.
Qed.

Lemma legal_parts n h k : legal n (h ++ k) ->
    forall c d, In c h -> In d k -> apart c d.
Proof.
  induction h as [|x h IH]; simpl; [tauto|].
  intros [_ [D L]] c d [<-|I] J.
  - apply D, in_or_app. now right.
  - exact (IH L c d I J).
Qed.

(* The splitter removes exactly one occurrence for every demanded cell. *)
Fixpoint take (c : cell) (h : heap) : option heap :=
  match h with
  | [] => None
  | x :: t => if cell_dec c x then Some t else option_map (cons x) (take c t)
  end.
Fixpoint split_heap (d h : heap) : option heap :=
  match d with
  | [] => Some h
  | x :: t =>
      match take x h with None => None | Some k => split_heap t k end
  end.

Lemma take_sound c h f : take c h = Some f -> Permutation h (c :: f).
Proof.
  revert f. induction h as [|x h IH]; simpl; intros f H; [discriminate|].
  destruct (cell_dec c x) as [<-|_].
  - inversion H; subst. apply Permutation_refl.
  - destruct (take c h) as [k|] eqn:E; [|discriminate].
    inversion H; subst. eapply Permutation_trans; [apply perm_skip, IH; reflexivity|].
    apply perm_swap.
Qed.

Lemma take_exists c h : In c h -> exists f, take c h = Some f.
Proof.
  induction h as [|x h IH]; simpl; [tauto|].
  intros I. destruct (cell_dec c x) as [->|N]; [now eexists|].
  destruct I as [->|I]; [contradiction|].
  destruct (IH I) as [f ->]. exists (x :: f). reflexivity.
Qed.

Lemma split_sound d h f : split_heap d h = Some f -> Permutation h (d ++ f).
Proof.
  revert h. induction d as [|c d IH]; simpl; intros h H.
  - inversion H; subst. apply Permutation_refl.
  - destruct (take c h) as [k|] eqn:E; [|discriminate].
    eapply Permutation_trans; [apply take_sound; exact E|].
    apply perm_skip. exact (IH k H).
Qed.

Lemma split_complete d h f : Permutation h (d ++ f) ->
    exists g, split_heap d h = Some g /\ Permutation f g.
Proof.
  revert h. induction d as [|c d IH]; intros h P; simpl in *.
  - exists h. split; [reflexivity|now apply Permutation_sym].
  - assert (I : In c h).
    { eapply Permutation_in; [apply Permutation_sym; exact P|]. now left. }
    destruct (take_exists c h I) as [k E]. rewrite E. apply IH.
    apply Permutation_cons_inv with c.
    eapply Permutation_trans; [apply Permutation_sym, take_sound; exact E|exact P].
Qed.

Lemma fixed_frame (d h f g : heap) :
    Permutation h (d ++ f) -> Permutation h (d ++ g) -> Permutation f g.
Proof.
  intros P Q. apply Permutation_app_inv_l with d.
  eapply Permutation_trans; [apply Permutation_sym; exact P|exact Q].
Qed.

(* Overlap across a call is permitted only for an identical typed slot.
   Equality of the data is required by the contract for read-only calls.
   A slot may otherwise be updated, relinquished, or allocated. *)
Definition compatible (d p : heap) :=
  forall c b, In c d -> In b p -> loc c = loc b \/ apart c b.
Definition compatibleb (d p : heap) :=
  forallb (fun c =>
    forallb (fun b => if slot_dec (loc c) (loc b) then true else apartb c b) p) d.

Lemma compatible_exact d p : compatibleb d p = true <-> compatible d p.
Proof.
  unfold compatibleb, compatible. rewrite forallb_forall. split.
  - intros H c b I J. specialize (H c I). rewrite forallb_forall in H.
    specialize (H b J). destruct (slot_dec (loc c) (loc b)); [now left|].
    right. now apply apartb_spec.
  - intros H c I. rewrite forallb_forall. intros b J.
    specialize (H c b I J). destruct (slot_dec (loc c) (loc b)); [reflexivity|].
    apply apartb_spec. tauto.
Qed.

(* W records the argument and logical instantiation, any local witnesses
   and the return choice for the selected alternative. A successful guard
   certifies the pure constraints of that closed alternative. *)
Record summary (W R : Type) := Summary {
  demand : W -> heap;
  produce : W -> heap;
  result : W -> R;
  guard : W -> bool
}.

(* A branch which designates c as a new allocation adds this guard.
   The output separation test already checks the caller frame. *)
Definition new_slot (d : heap) c :=
  if in_dec slot_dec (loc c) (map loc d) then false else true.

Section Effects.
  Context {W R : Type} (n : Z) (s : summary W R) (h : heap).
  Definition resume w f := produce s w ++ f.
  Definition realizes w f :=
    guard s w = true /\
    legal n h /\
    Permutation h (demand s w ++ f) /\
    compatible (demand s w) (produce s w) /\
    legal n (resume w f).

  Definition probe w :=
    match split_heap (demand s w) h with
    | None => None
    | Some f =>
        if guard s w && valid n h && compatibleb (demand s w) (produce s w)
           && valid n (resume w f)
        then Some f else None
    end.

  Theorem probe_sound w f : probe w = Some f -> realizes w f.
  Proof.
    unfold probe. destruct (split_heap (demand s w) h) as [g|] eqn:P;
      [|discriminate].
    destruct (_ && _) eqn:A; [|discriminate].
    intro H. inversion H; subst.
    rewrite !andb_true_iff, !valid_exact, compatible_exact in A.
    unfold realizes. apply split_sound in P. tauto.
  Qed.

  Theorem probe_complete w f : realizes w f ->
      exists g, probe w = Some g /\ Permutation f g.
  Proof.
    intros [G [H [P [C L]]]]. destruct (split_complete _ _ P) as [g [E Q]].
    exists g. split; [|assumption]. unfold probe. rewrite E.
    apply valid_exact in H. apply compatible_exact in C.
    assert (A : valid n (resume w g) = true).
    { apply valid_exact. eapply legal_perm; [|exact L]. now apply Permutation_app_head. }
    now rewrite G, H, A, C.
  Qed.

  Theorem returned_cell w f x : realizes w f -> In x (produce s w) ->
      (exists old, In old (demand s w) /\ loc old = loc x) \/
      (forall old, In old h -> apart old x).
  Proof.
    intros [_ [_ [P [C L]]]] I.
    destruct (in_dec slot_dec (loc x) (map loc (demand s w))) as [J|N].
    - left. now apply in_map_iff in J as [a [A B]]; exists a.
    - right. intros old J. apply (Permutation_in _ P) in J. apply in_app_or in J.
      destruct J as [J|J].
      + destruct (C old x J I) as [E|E]; [|assumption].
        exfalso. apply N. rewrite <- E. now apply in_map.
      + apply apart_sym. eapply legal_parts; eauto.
  Qed.

  Corollary allocation_fresh w f x : realizes w f -> In x (produce s w) ->
      new_slot (demand s w) x = true -> forall old, In old h -> apart old x.
  Proof.
    intros H I N. destruct (returned_cell x H I) as [[c [J E]]|K]; [|exact K].
    unfold new_slot in N. destruct (in_dec _ _ _) as [|B]; [discriminate|].
    exfalso. apply B. rewrite <- E. now apply in_map.
  Qed.

  Theorem released_cell w f x : realizes w f -> In x (demand s w) ->
      ~ In (loc x) (map loc (produce s w)) ->
      forall y, In y (resume w f) -> apart x y.
  Proof.
    intros [_ [H [P [C _]]]] I N y J. apply in_app_or in J. destruct J as [J|J].
    - destruct (C x y I J) as [E|E]; [|assumption].
      exfalso. apply N. rewrite E. now apply in_map.
    - eapply legal_parts; [eapply legal_perm; eauto|exact I|exact J].
  Qed.

  Theorem frame_preserved w f c : realizes w f -> In c f ->
      In c h /\ In c (resume w f) /\
      (forall x, In x (demand s w) -> apart x c) /\
      (forall x, In x (produce s w) -> apart x c).
  Proof.
    intros [_ [H [P [_ L]]]] I. repeat split.
    - eapply Permutation_in; [apply Permutation_sym; exact P|].
      apply in_or_app. now right.
    - apply in_or_app. now right.
    - intros x J. eapply legal_parts; [eapply legal_perm; eauto|exact J|exact I].
    - intros x J. eapply legal_parts; [exact L|exact J|exact I].
  Qed.

  Theorem read_only w f : realizes w f ->
      Permutation (demand s w) (produce s w) -> Permutation h (resume w f).
  Proof.
    intros [_ [_ [P _]]] E. eapply Permutation_trans; [exact P|].
    now apply Permutation_app_tail.
  Qed.
End Effects.

(* Assertion variables are indexed by an arbitrary set X. An option X
   context has one new binder None. The operation and predicate parameters
   denote the already resolved total functions and relations. *)
Inductive term (X : Type) : Type :=
| Lit (z : Z)
| Var (x : X)
| Op (op : Z -> Z -> Z) (a b : term X).

Arguments Lit {X} _.
Arguments Var {X} _.
Arguments Op {X} _ _ _.

Inductive vc : Type -> Type :=
| Fact {X} (p : Z -> Z -> Prop) (a b : term X) : vc X
| Store {X} (k : layout) (a : term X) (v : option (term X)) : vc X
| Emp {X} : vc X
| Conj {X} (p q : vc X) : vc X
| Disj {X} (p q : vc X) : vc X
| Impl {X} (p q : vc X) : vc X
| Star {X} (p q : vc X) : vc X
| Ex {X} (p : vc (option X)) : vc X
| All {X} (p : vc (option X)) : vc X.

Definition extend {X Y : Type} (x : Y) (rho : X -> Y) (a : option X) :=
  match a with None => x | Some b => rho b end.

Fixpoint eval {X} (rho : X -> Z) (t : term X) : Z :=
  match t with
  | Lit z => z
  | Var x => rho x
  | Op f a b => f (eval rho a) (eval rho b)
  end.

Fixpoint holds (n : Z) {X} (p : vc X) : (X -> Z) -> heap -> Prop :=
  match p in vc Y return (Y -> Z) -> heap -> Prop with
  | Fact rel a b => fun rho _ => rel (eval rho a) (eval rho b)
  | Store k a v => fun rho h =>
      Permutation h [Cell (Slot (eval rho a) k) (option_map (eval rho) v)]
  | Emp => fun _ h => Permutation h []
  | Conj a b => fun rho h => holds n a rho h /\ holds n b rho h
  | Disj a b => fun rho h => holds n a rho h \/ holds n b rho h
  | Impl a b => fun rho h => holds n a rho h -> holds n b rho h
  | Star a b => fun rho h =>
      legal n h /\ exists u v, Permutation h (u ++ v) /\
        holds n a rho u /\ holds n b rho v
  | Ex a => fun rho h => exists z, holds n a (extend z rho) h
  | All a => fun rho h => forall z, holds n a (extend z rho) h
  end.

Fixpoint specialize_term {X} (sigma : X -> option Z) (t : term X) :=
  match t with
  | Lit z => Lit z
  | Var x => match sigma x with None => Var x | Some z => Lit z end
  | Op f a b =>
      match specialize_term sigma a, specialize_term sigma b with
      | Lit x, Lit y => Lit (f x y)
      | x, y => Op f x y
      end
  end.

Fixpoint instantiate {X} (p : vc X) : (X -> option Z) -> vc X :=
  match p in vc Y return (Y -> option Z) -> vc Y with
  | Fact rel a b => fun s => Fact rel (specialize_term s a) (specialize_term s b)
  | Store k a v => fun s =>
      Store k (specialize_term s a) (option_map (specialize_term s) v)
  | Emp => fun _ => Emp
  | Conj a b => fun s => Conj (instantiate a s) (instantiate b s)
  | Disj a b => fun s => Disj (instantiate a s) (instantiate b s)
  | Impl a b => fun s => Impl (instantiate a s) (instantiate b s)
  | Star a b => fun s => Star (instantiate a s) (instantiate b s)
  | Ex a => fun s => Ex (instantiate a (extend None s))
  | All a => fun s => All (instantiate a (extend None s))
  end.

Definition agrees {X} (sigma : X -> option Z) (rho : X -> Z) :=
  forall x z, sigma x = Some z -> rho x = z.
Definition fill {X} (sigma : X -> option Z) (rho : X -> Z) (x : X) :=
  match sigma x with None => rho x | Some z => z end.

Lemma term_exact X (t : term X) sigma rho :
    eval rho (specialize_term sigma t) = eval (fill sigma rho) t.
Proof.
  induction t as [z|x|f a A b B]; simpl; [reflexivity| |].
  - unfold fill. destruct (sigma x); reflexivity.
  - rewrite <- A, <- B. destruct (specialize_term sigma a), (specialize_term sigma b);
      reflexivity.
Qed.

Lemma holds_ext n X (p : vc X) :
    forall rho eta h, (forall x, rho x = eta x) ->
    (holds n p rho h <-> holds n p eta h).
Proof.
  assert (T : forall X (t : term X) rho eta,
      (forall x, rho x = eta x) -> eval rho t = eval eta t).
  { intros Y a r u E. induction a; simpl; congruence. }
  induction p; simpl; intros r u h E.
  - rewrite (T _ a _ _ E), (T _ b _ _ E). reflexivity.
  - rewrite (T _ a _ _ E). destruct v as [v|]; simpl; [rewrite (T _ v _ _ E)|]; tauto.
  - tauto.
  - rewrite (IHp1 _ _ h E), (IHp2 _ _ h E). tauto.
  - rewrite (IHp1 _ _ h E), (IHp2 _ _ h E). tauto.
  - rewrite (IHp1 _ _ h E), (IHp2 _ _ h E). tauto.
  - split; intros [L [a [b [P [H J]]]]]; split; [exact L| |exact L|];
      exists a, b; rewrite (IHp1 _ _ a E) in *; rewrite (IHp2 _ _ b E) in *; tauto.
  - split; intros [z H]; exists z; [apply (IHp (extend z r) (extend z u))|apply (IHp (extend z r) (extend z u))];
      try assumption; intros [x|]; simpl; auto.
  - split; intros H z; [apply (IHp (extend z r) (extend z u))|apply (IHp (extend z r) (extend z u))];
      try apply H; intros [x|]; simpl; auto.
Qed.

Lemma fill_binder X s (rho : X -> Z) z x :
    fill (extend None s) (extend z rho) x = extend z (fill s rho) x.
Proof. destruct x; reflexivity. Qed.

Theorem instantiate_exact n X (p : vc X) :
    forall s rho h,
    holds n (instantiate p s) rho h <-> holds n p (fill s rho) h.
Proof.
  induction p; simpl; intros s r h.
  - rewrite !term_exact. tauto.
  - rewrite term_exact. destruct v; simpl; [rewrite term_exact|]; tauto.
  - tauto.
  - rewrite IHp1, IHp2. tauto.
  - rewrite IHp1, IHp2. tauto.
  - rewrite IHp1, IHp2. tauto.
  - split; intros [L [a [b [P [H J]]]]]; split; [exact L| |exact L|];
      exists a, b; rewrite (IHp1 s r a) in *; rewrite (IHp2 s r b) in *; tauto.
  - split; intros [z H]; exists z.
    + rewrite IHp in H. rewrite <- (holds_ext n p _ _ h (fill_binder s r z)). exact H.
    + rewrite IHp, (holds_ext n p _ _ h (fill_binder s r z)). exact H.
  - split; intros H z; specialize (H z).
    + rewrite IHp in H. rewrite <- (holds_ext n p _ _ h (fill_binder s r z)). exact H.
    + rewrite IHp, (holds_ext n p _ _ h (fill_binder s r z)). exact H.
Qed.

(* Every unknown coordinate stays universally quantified. When the VC is
   an implication the substitution applies to both premise and conclusion. *)
Theorem residual_exact n X (p : vc X) s h :
    (forall r, holds n (instantiate p s) r h) <->
    (forall r, agrees s r -> holds n p r h).
Proof.
  split; intros H r.
  - intros E. specialize (H r). rewrite instantiate_exact in H.
    rewrite <- (holds_ext n p (fill s r) r h); [assumption|].
    intro x. unfold fill. destruct (s x) eqn:I; [symmetry; now apply E|reflexivity].
  - rewrite instantiate_exact. apply H. intros x z I. unfold fill. now rewrite I.
Qed.

Lemma perm_rebase (h g k : heap) : Permutation h g ->
    (Permutation h k <-> Permutation g k).
Proof.
  intros P. split; intros J; eapply Permutation_trans; [now apply Permutation_sym, P |exact J|exact P|exact J].
Qed.

Lemma holds_perm n X (p : vc X) :
    forall r h g, Permutation h g -> (holds n p r h <-> holds n p r g).
Proof.
  induction p; simpl; intros r h g P.
  - tauto.
  - now apply perm_rebase.
  - now apply perm_rebase.
  - rewrite (IHp1 r h g P), (IHp2 r h g P). tauto.
  - rewrite (IHp1 r h g P), (IHp2 r h g P). tauto.
  - rewrite (IHp1 r h g P), (IHp2 r h g P). tauto.
  - split; intros [L [a [b [J K]]]].
    + split; [eapply legal_perm; eauto|]. exists a, b. rewrite <- (perm_rebase _ P). auto.
    + split; [eapply legal_perm; [apply Permutation_sym; exact P|assumption]|].
      exists a, b. rewrite (perm_rebase _ P). auto.
  - split; intros [z H]; exists z; rewrite (IHp (extend z r) h g P) in *; assumption.
  - split; intros H z; specialize (H z); rewrite (IHp (extend z r) h g P) in *; assumption.
Qed.

(* A reusable residual depends on the resolved formula, including its
   interpretation of operators, and the values read at free coordinates.
   A proof at a fixed heap additionally depends on that heap. *)
Fixpoint inputs {X} (e : term X) :=
  match e with
  | Lit _ => []
  | Var x => [x]
  | Op _ a b => inputs a ++ inputs b
  end.
Definition unbind {X : Type} (x : option X) :=
  match x with Some a => [a] | None => [] end.
Fixpoint support {X} (p : vc X) : list X :=
  match p in vc Y return list Y with
  | Fact _ a b => inputs a ++ inputs b
  | Store _ a v => inputs a ++ match v with None => [] | Some b => inputs b end
  | Emp => []
  | Conj a b | Disj a b | Impl a b | Star a b => support a ++ support b
  | Ex a | All a => flat_map unbind (support a)
  end.

Lemma term_reuse X (e : term X) a b :
    (forall x, In x (inputs e) -> a x = b x) ->
    specialize_term a e = specialize_term b e.
Proof.
  induction e; simpl; intros H.
  - reflexivity.
  - rewrite (H x); [reflexivity|auto].
  - rewrite IHe1, IHe2; [reflexivity| |];
      intros x I; apply H, in_or_app; auto.
Qed.

Lemma binder_reuse X (xs : list (option X)) (a b : X -> option Z) :
    (forall x, In x (flat_map unbind xs) -> a x = b x) ->
    forall x, In x xs -> extend None a x = extend None b x.
Proof.
  intros H [x|] I; [|reflexivity]. simpl. apply H, in_flat_map.
  exists (Some x). simpl. auto.
Qed.

Theorem instantiate_reuse X (p : vc X) :
    forall a b, (forall x, In x (support p) -> a x = b x) ->
    instantiate p a = instantiate p b.
Proof.
  induction p; simpl; intros r u H.
  - f_equal; apply term_reuse; intros x I; apply H, in_or_app; auto.
  - f_equal.
    + apply term_reuse. intros x I. apply H, in_or_app; auto.
    + destruct v; simpl; [|reflexivity]. f_equal. apply term_reuse.
      intros x I. apply H, in_or_app; auto.
  - reflexivity.
  - f_equal; [apply IHp1|apply IHp2]; intros x I; apply H, in_or_app; auto.
  - f_equal; [apply IHp1|apply IHp2]; intros x I; apply H, in_or_app; auto.
  - f_equal; [apply IHp1|apply IHp2]; intros x I; apply H, in_or_app; auto.
  - f_equal; [apply IHp1|apply IHp2]; intros x I; apply H, in_or_app; auto.
  - f_equal. now apply IHp, binder_reuse.
  - f_equal. now apply IHp, binder_reuse.
Qed.

Corollary proof_reuse n X (p : vc X) a b h g :
    (forall x, In x (support p) -> a x = b x) ->
    Permutation h g ->
    ((forall rho, agrees a rho -> holds n p rho h) <->
     (forall rho, agrees b rho -> holds n p rho g)).
Proof.
  intros D P. rewrite <- !residual_exact, (instantiate_reuse p a b D). split;
    intros H rho; specialize (H rho); now rewrite (holds_perm n (instantiate p b) rho P) in *.
Qed.

(* A caller obligation uses None for the returned scalar and Some x for
   a caller coordinate. A void return leaves None unused. Each internal
   binder adds a distinct level of option. *)
Section Boundary.
  Context {X W : Type} (n : Z) (s : summary W Z) (h : heap)
          (known : X -> option Z) (goal : vc (option X)).

  Definition source_check w f :=
    forall rho, agrees known rho ->
      holds n goal (extend (result s w) rho) (resume s w f).
  Definition residual w f :=
    forall eta, holds n (instantiate goal (extend (Some (result s w)) known))
                        eta (resume s w f).

  Lemma residual_source w f : residual w f <-> source_check w f.
  Proof.
    unfold residual, source_check. rewrite residual_exact. split.
    - intros H rho A. apply H. intros [x|] z E; simpl in *.
      + now apply A.
      + congruence.
    - intros H eta A. pose (r := fun x => eta (Some x)).
      assert (E : agrees known r) by (intros x; apply (A (Some x))).
      rewrite <- (holds_ext n goal (extend (result s w) r) eta).
      + now apply H.
      + intros [x|]; [reflexivity|]. symmetry. now apply (A None).
  Qed.

  Lemma transfer w f g : Permutation f g ->
      (source_check w f <-> source_check w g).
  Proof.
    intros P. unfold source_check.
    assert (Q : Permutation (resume s w f) (resume s w g)) by now apply Permutation_app_head.
    split; intros H r A; specialize (H r A);
      rewrite (holds_perm n goal (extend (result s w) r) Q) in *; assumption.
  Qed.

  Theorem selected_exact w f : probe n s h w = Some f ->
      (residual w f <->
       exists g, realizes n s h w g /\ source_check w g).
  Proof.
    intros P. rewrite residual_source. pose proof (probe_sound _ _ _ _ P) as L.
    split; [intro H; now exists f|].
    intros [g [A B]]. destruct L as [_ [_ [M _]]], A as [_ [_ [N _]]].
    assert (J : Permutation f g) by (eapply fixed_frame; eauto).
    rewrite (transfer w J).
    exact B.
  Qed.

  (* The first equivalence describes a check relative to one model.
     It does not authorize using that model to establish the second. *)
  Theorem inline_exact :
    (exists w f, probe n s h w = Some f /\ residual w f) <->
    (exists w f, realizes n s h w f /\ source_check w f).
  Proof.
    split; intros [w [f [P Q]]].
    - exists w, f. split; [now apply probe_sound|now apply residual_source].
    - destruct (probe_complete P) as [g [E J]].
      exists w, g. split; [assumption|].
      apply residual_source. now rewrite <- (transfer w J).
  Qed.

  Definition modular :=
    (exists w f, realizes n s h w f) /\
    (forall w f, realizes n s h w f -> source_check w f).

  Theorem modular_exact :
    (exists w f, probe n s h w = Some f) /\
    (forall w f, probe n s h w = Some f -> residual w f) <-> modular.
  Proof.
    unfold modular. split; intros [[w [f P]] H].
    - split; [exists w, f; now apply probe_sound|].
      intros u g A. destruct (probe_complete A) as [k [E J]].
      rewrite (transfer u J). apply residual_source. now apply H.
    - split.
      + destruct (probe_complete P) as [g [E _]]. now exists w, g.
      + intros u g E. apply residual_source, H. now apply probe_sound.
  Qed.

  (* Determinism must include ownership and storage on every feasible
     branch. This local condition implies equality of the resumed heaps
     even if the hidden witnesses and enumeration order differ. *)
  Definition functional :=
    forall w f u g, realizes n s h w f -> realizes n s h u g ->
      result s w = result s u /\
      Permutation (demand s w) (demand s u) /\
      Permutation (produce s w) (produce s u).

  Theorem one_suffices w f : functional -> probe n s h w = Some f ->
      (residual w f <-> modular).
  Proof.
    intros D P. pose proof (probe_sound _ _ _ _ P) as E. split.
    - intros H. apply residual_source in H. split; [now exists w, f|].
      intros u g A. destruct (D w f u g E A) as [V [I O]].
      destruct E as [_ [_ [P1 _]]], A as [_ [_ [P2 _]]].
      assert (J : Permutation f g).
      { eapply fixed_frame; [exact P1|]. eapply Permutation_trans; [exact P2|].
        apply Permutation_app_tail, Permutation_sym. exact I. }
      intros rho K. specialize (H rho K). rewrite <- V.
      unfold resume in *. rewrite <- (holds_perm n goal _ (Permutation_app O J)). exact H.
    - intros [_ M]. apply residual_source. now apply M.
  Qed.
End Boundary.

Section Search.
  Context {W R : Type} (n : Z) (s : summary W R) (h : heap).
  (* Choice precedes the inspection of caller goals. No continuation is
     available to steer the search towards a passing observation. *)
  Fixpoint choose (ws : list W) : option (W * heap) :=
    match ws with
    | [] => None
    | w :: rest =>
        match probe n s h w with
        | Some f => Some (w, f)
        | None => choose rest
        end
    end.

  Theorem choose_sound ws w f :
      choose ws = Some (w, f) -> In w ws /\ probe n s h w = Some f.
  Proof.
    induction ws as [|x xs IH]; simpl; [discriminate|].
    destruct (probe n s h x) as [g|] eqn:P.
    - intros H. inversion H; subst. auto.
    - intros H. destruct (IH H). auto.
  Qed.

  Theorem choose_none ws : choose ws = None <->
      forall w, In w ws -> forall f, ~ realizes n s h w f.
  Proof.
    split.
    - induction ws as [|x xs IH]; simpl; [tauto|].
      destruct (probe n s h x) as [g|] eqn:P; [discriminate|].
      intros H w [<-|I] f A.
      + destruct (probe_complete A) as [k [E _]]. congruence.
      + exact (IH H w I f A).
    - intros H. destruct (choose ws) as [[w f]|] eqn:E; [|reflexivity].
      destruct (choose_sound ws E) as [I P]. exfalso. apply (H w I f).
      now apply probe_sound.
  Qed.
End Search.

(* Connect the normalized model to an arbitrary relation for a fixed
   call-entry witness. A lower image justifies a model step. Covering
   all source successors is an additional premise for modular checking. *)
Section Transfer.
  Context {X W : Type} (n : Z) (s : summary W Z) (h : heap)
          (known : X -> option Z) (goal : vc (option X))
          (source : Z -> heap -> Prop).

  Definition included := forall w f, realizes n s h w f ->
    source (result s w) (resume s w f).
  Definition covers := forall v k, source v k ->
    exists w f, realizes n s h w f /\ v = result s w /\
                Permutation k (resume s w f).
  Definition source_goal v k :=
    forall rho, agrees known rho -> holds n goal (extend v rho) k.

  Theorem checked_choice ws w f :
      included -> choose n s h ws = Some (w, f) ->
      source (result s w) (resume s w f) /\
      (residual n s known goal w f <-> source_goal (result s w) (resume s w f)).
  Proof.
    intros L E. destruct (choose_sound _ _ _ _ E) as [_ A]. split.
    - apply L. now apply probe_sound.
    - apply residual_source.
  Qed.

  Theorem modular_transfer :
      included -> covers -> modular n s h known goal ->
      (exists v k, source v k) /\ (forall v k, source v k -> source_goal v k).
  Proof.
    intros L U [[w [f A]] M]. split.
    - exists (result s w), (resume s w f). now apply L.
    - intros v k E rho B. destruct (U v k E) as [b [g [Q [-> J]]]].
      rewrite (holds_perm n goal _ J). exact (M b g Q rho B).
  Qed.
End Transfer.

(* Examples are reductions of the executable semantics. *)
Module Checks.
  Definition word := Layout 0 4 4.
  Definition datum p v := Cell (Slot p word) (Some v).
  Definition blank p := Cell (Slot p word) None.
  Definition before := [datum 8 3; datum 12 5; datum 4 7].
  Definition edit := Summary
    (fun _ : Z => [datum 4 7; datum 12 5])
    (fun p => [datum 4 8; blank p]) (fun p => p)
    (fun p => (0 <? p) && new_slot [datum 4 7; datum 12 5] (blank p)).

  (* The old 4-byte cell at 4 is written, the cell at 12 is released,
     the cell at 8 is retained. A fresh result must avoid all three. *)
  Example edited : choose 32 edit before [8; 12; 28] = Some (28, [datum 8 3]).
  Proof. reflexivity. Qed.
  Example rejected_alignment : probe 32 edit before 17 = None.
  Proof. reflexivity. Qed.
  Example rejected_endpoint : probe 32 edit before 32 = None.
  Proof. reflexivity. Qed.
  Definition alias := Summary
    (fun _ : unit => [datum 4 7; datum 4 7])
    (fun _ => []) (fun _ => 0) (fun _ => true).
  Example rejected_double_consumption : probe 32 alias before tt = None.
  Proof. reflexivity. Qed.
  Definition partial_write := Summary
    (fun _ : unit => [datum 4 7])
    (fun _ => [Cell (Slot 6 (Layout 1 2 2)) (Some 3)])
    (fun _ => 0) (fun _ => true).
  Example rejected_partial_overlap : probe 32 partial_write before tt = None.
  Proof. reflexivity. Qed.

  Definition bit_write := Summary
    (fun _ : bool => [datum 4 7])
    (fun b => [datum 4 (if b then 1 else 0)])
    (fun _ => 0) (fun _ => true).
  Definition expects_zero : vc (option unit) :=
    Store word (Lit 4) (Some (Lit 0)).
  Definition empty_bind (_ : unit) : option Z := None.

  Example same_return_different_writes :
      (forall b, result bit_write b = 0) /\
      (exists b f, probe 32 bit_write [datum 4 7] b = Some f /\
                   residual 32 bit_write empty_bind expects_zero b f) /\
      ~ modular 32 bit_write [datum 4 7] empty_bind expects_zero.
  Proof.
    split; [reflexivity|]. split.
    - exists false, []. split; [reflexivity|]. intros rho. apply Permutation_refl.
    - intros [_ M].
      assert (P : probe 32 bit_write [datum 4 7] true = Some []) by reflexivity.
      specialize (M true [] (probe_sound _ _ _ _ P) (fun _ => 0)).
      assert (E : agrees empty_bind (fun _ => 0)) by (intros x z H; discriminate).
      specialize (M E). simpl in M. apply Permutation_length_1_inv in M. discriminate.
  Qed.
End Checks.

(* The second layer retains the original propositions. A pure assertion
   may use arbitrary relations, including opaque ones, and both binders. *)
Fixpoint pure {X} (p : vc X) : Prop :=
  match p with
  | Fact _ _ _ => True
  | Conj a b | Disj a b | Impl a b => pure a /\ pure b
  | All a | Ex a => pure a
  | Store _ _ _ | Emp | Star _ _ => False
  end.

Lemma pure_heap n X (p : vc X) : pure p ->
    forall rho h k, holds n p rho h <-> holds n p rho k.
Proof.
  induction p; simpl; intros A; try contradiction; intros r h k.
  - tauto.
  - rewrite (IHp1 (proj1 A) r h k), (IHp2 (proj2 A) r h k). tauto.
  - rewrite (IHp1 (proj1 A) r h k), (IHp2 (proj2 A) r h k). tauto.
  - rewrite (IHp1 (proj1 A) r h k), (IHp2 (proj2 A) r h k). tauto.
  - split; intros [z H]; exists z; now rewrite (IHp A (extend z r) h k) in *.
  - split; intros H z; specialize (H z); now rewrite (IHp A (extend z r) h k) in *.
Qed.

(* The proposition is fixed by the declaration. Search supplies values
   for its local existentials B and its return, never the proposition. *)
Record contract (X B : Type) := Contract {
  caller : heap -> Prop;
  pre_fact : Prop;
  region : heap -> Prop;
  frame : heap -> Prop;
  resources : B -> Z -> heap -> Prop;
  facts : B -> vc (option X);
  binding : X -> option Z
}.

Lemma self_compatible n h : legal n h -> compatible h h.
Proof.
  induction h as [|x h IH]; simpl; [intros _ c d I; contradiction|].
  intros [_ [D L]] c d [<-|I] [<-|J].
  - now left.
  - right. now apply D.
  - right. now apply apart_sym, D.
  - exact (IH L c d I J).
Qed.

Section Calls.
  Context {X B : Type} (n : Z) (c : contract X B).

  (* One fixed interpretation of the precondition, including its
     logical bindings. Neither part of this split need be precise. *)
  Definition matches h d f :=
    legal n h /\ Permutation h (d ++ f) /\ region c d /\ frame c f.
  Definition require_vc :=
    forall h, caller c h -> pre_fact c /\ exists d f, matches h d f.
  Definition returns d f b v k :=
    exists p, legal n k /\ Permutation k (p ++ f) /\
              compatible d p /\ resources c b v p.
  Definition permits d f b v k :=
    returns d f b v k /\ source_goal n (binding c) (facts c b) v k.

  (* No caller context or assumed post facts on the left. *)
  Definition post_vc b v :=
    forall rho, holds n (instantiate (facts c b)
                    (extend (Some v) (binding c))) rho [].

  Theorem empty_context b v k : pure (facts c b) ->
      (post_vc b v <-> source_goal n (binding c) (facts c b) v k).
  Proof.
    intro A. unfold post_vc, source_goal. rewrite residual_exact.
    split; intros H r E.
    - rewrite (pure_heap n _ A _ k []). apply H. intros [x|] z I; simpl in *.
      + eauto.
      + congruence.
    - pose (u := fun x => r (Some x)).
      assert (D : agrees (binding c) u) by (intros x z I; exact (E (Some x) z I)).
      rewrite (pure_heap n _ A _ [] k).
      rewrite <- (holds_ext n (facts c b) (extend v u) r k); [now apply H|].
      intros [x|]; [reflexivity|]. symmetry. now apply (E None).
  Qed.

  Corollary invalid_post b v : pure (facts c b) -> ~ post_vc b v ->
      forall d f k, ~ permits d f b v k.
  Proof.
    intros P G d f k [_ E]. apply G. now apply (empty_context b v k P).
  Qed.

  (* A spatial candidate cannot change the frame. In the opaque case,
     equality is of the two assertions with their bindings already fixed. *)
  Inductive spatial (h : heap) (b : B) (v : Z) : heap -> Prop :=
  | ByCells : forall d f k, matches h d f -> returns d f b v k -> spatial h b v k
  | ByReuse : resources c b v = region c -> spatial h b v h.

  Theorem from_probe (s : summary B Z) h b f :
      probe n s h b = Some f -> region c (demand s b) -> frame c f ->
      resources c b (result s b) (produce s b) ->
      spatial h b (result s b) (resume s b f).
  Proof.
    intros P D F R.
    destruct (probe_sound _ _ _ _ P) as [_ [L [E [C K]]]].
    eapply ByCells with (d := demand s b) (f := f); [unfold matches; tauto|].
    exists (produce s b). split; [assumption|].
    split; [apply Permutation_refl|tauto].
  Qed.

  Theorem reuse_split h d f b v :
      matches h d f -> resources c b v = region c ->
      returns d f b v h.
  Proof.
    intros [L [P [R _]]] E. exists d. rewrite E. split; [exact L|].
    split; [exact P|]. split; [|exact R].
    pose proof (self_compatible n (d ++ f) (legal_perm n P L)) as C.
    intros x y I J. apply C; apply in_or_app; now left.
  Qed.

  Theorem discharge h b v k :
      caller c h -> spatial h b v k -> pure (facts c b) ->
      require_vc -> post_vc b v ->
      pre_fact c /\ exists d f, matches h d f /\ permits d f b v k.
  Proof.
    intros A S P E G. destruct (E h A) as [F [u [t M]]].
    split; [exact F|]. destruct S as [d f k D O|I].
    - exists d, f. split; [exact D|]. split; [exact O|]. now apply empty_context.
    - exists u, t. split; [exact M|]. split.
      + now apply reuse_split.
      + now apply empty_context.
  Qed.
End Calls.

(* A continuation sees only the result and the resumed heap. Neither
   the existential choices B nor the list of pending guards is an input
   to the continuation. A leaf records a caller VC and its binding. *)
Section Traces.
  Context {X B : Type}.

  Inductive tree : Type :=
  | Done (q : vc X) (sigma : X -> option Z)
  | Invoke (c : contract X B) (next : Z -> heap -> tree).

  Record leaf := Leaf {
    formula : vc X;
    subst : X -> option Z;
    memory : heap
  }.

  Variable n : Z.
  Definition generator := contract X B -> heap -> list (B * Z * heap).
  Variable gen : generator.

  (* An untrusted generator only restricts search. Both propositions
     in each pair are reconstructed from the fixed call contract. *)
  Inductive draft : tree -> heap -> list (B * Z * heap) -> list Prop -> leaf -> Prop :=
  | DraftDone : forall q s h, draft (Done q s) h [] [] (Leaf q s h)
  | DraftCall : forall c next h b v k es gs a,
      In (b,v,k) (gen c h) -> caller c h ->
      spatial n c h b v k -> pure (facts c b) ->
      draft (next v k) k es gs a ->
      draft (Invoke c next) h ((b,v,k)::es)
            (require_vc n c :: post_vc n c b v :: gs) a.

  (* Denotation without a generator, guessed facts or pending guards. *)
  Inductive follows : tree -> heap -> list (B * Z * heap) -> leaf -> Prop :=
  | EndRun : forall q s h, follows (Done q s) h [] (Leaf q s h)
  | CallRun : forall c next h d f b v k es a,
      caller c h -> pre_fact c -> matches n c h d f ->
      permits n c d f b v k -> follows (next v k) k es a ->
      follows (Invoke c next) h ((b,v,k)::es) a.

  Definition discharged (gs : list Prop) := Forall (fun g => g) gs.

  Theorem trace_sound t h es gs a :
      draft t h es gs a -> discharged gs -> follows t h es a.
  Proof.
    induction 1 as [|c next h b v k es gs a I A S P _ IH].
    - intros _. constructor.
    - unfold discharged. rewrite !Forall_cons_iff. intros [R [G D]].
      destruct (discharge A S P R G) as [H [d [f [M K]]]].
      eapply CallRun; eauto.
  Qed.

  (* The caller assertion is checked in isolation. A negative report
     must exhibit an environment refuting it, even under partial bindings. *)
  Definition passes a := forall rho,
    holds n (instantiate (formula a) (subst a)) rho (memory a).
  Definition fails a := exists rho,
    ~ holds n (instantiate (formula a) (subst a)) rho (memory a).
  Definition satisfies a := forall rho, agrees (subst a) rho ->
    holds n (formula a) rho (memory a).
  Definition violates a := exists rho, agrees (subst a) rho /\
    ~ holds n (formula a) rho (memory a).

  Definition commit (report : leaf -> Prop) t h es gs a :=
    draft t h es gs a /\ discharged gs /\ report a.

  Theorem inline_pass t h es gs a :
      commit passes t h es gs a -> follows t h es a /\ satisfies a.
  Proof.
    intros [D [G A]]. split; [eapply trace_sound; eauto|].
    unfold passes in A. now rewrite residual_exact in A.
  Qed.

  Theorem inline_counterexample t h es gs a :
      commit fails t h es gs a -> follows t h es a /\ violates a.
  Proof.
    intros [D [G [r F]]]. split; [eapply trace_sound; eauto|].
    exists (fill (subst a) r). split.
    - intros x z E. unfold fill. now rewrite E.
    - now rewrite <- instantiate_exact.
  Qed.

  Theorem refuted_guard t h es gs a g :
      In g gs -> ~ g -> forall report, ~ commit report t h es gs a.
  Proof.
    intros I F report [_ [G _]]. apply F.
    unfold discharged in G. exact (proj1 (Forall_forall _ _) G g I).
  Qed.

  (* A modular strategy fixes the split once before quantifying over
     the declaration's outcomes. The candidate list is absent. *)
  Fixpoint winning t h : Prop :=
    match t with
    | Done q s => satisfies (Leaf q s h)
    | Invoke c next =>
        caller c h /\ pre_fact c /\ exists d f,
          matches n c h d f /\
          (exists b v k, permits n c d f b v k) /\
          (forall b v k, permits n c d f b v k -> winning (next v k) k)
    end.

  Theorem winning_has_run t :
      forall h, winning t h -> exists es a, follows t h es a /\ satisfies a.
  Proof.
    induction t as [q s|c next IH]; simpl; intros h W.
    - exists [], (Leaf q s h). split; [constructor|exact W].
    - destruct W as [A [P [d [f [M [[b [v [k K]]] U]]]]]].
      destruct (IH v k k (U b v k K)) as [es [a [R G]]].
      exists ((b,v,k)::es), a. split; [eapply CallRun; eauto|exact G].
  Qed.
End Traces.

Module TraceChecks.
  Import Checks.
  Definition bytes := [datum 4 7; datum 8 3].
  Definition nonempty (h : heap) := h <> [].
  Definition answer : vc (option unit) :=
    Conj (Fact Z.le (Lit 0) (Var None))
         (Fact (fun x y => x*x = x+y) (Var None) (Lit 0)).
  Definition borrow : contract unit unit :=
    Contract (fun h => h = bytes) True nonempty nonempty
      (fun _ _ => nonempty) (fun _ => answer) empty_bind.

  Example two_splits :
      matches 32 borrow bytes [datum 4 7] [datum 8 3] /\
      matches 32 borrow bytes [datum 8 3] [datum 4 7].
  Proof.
    assert (L : legal 32 bytes) by (apply valid_exact; reflexivity).
    split; split; try assumption; split.
    - apply Permutation_refl.
    - split; discriminate.
    - apply perm_swap.
    - split; discriminate.
  Qed.

  Lemma entry_ok : require_vc 32 borrow.
  Proof.
    intros h E. change (h = bytes) in E. subst. split; [exact I|].
    do 2 eexists. apply (proj1 two_splits).
  Qed.

  (* The generator also proposes 2, which passes the nonnegativity
     check but fails the second conjunct. *)
  Definition propose : @generator unit unit :=
    fun _ _ => [(tt,0,bytes); (tt,1,bytes); (tt,2,bytes)].
  Definition client := Invoke borrow (fun x _ =>
    Invoke borrow (fun y _ => Done (Fact eq (Lit (x+y)) (Lit 0)) empty_bind)).
  Definition events (y : Z) := [(tt,0,bytes); (tt,y,bytes)].
  Definition goals y := [require_vc 32 borrow; post_vc 32 borrow tt 0;
                          require_vc 32 borrow; post_vc 32 borrow tt y].
  Definition final y := Leaf (Fact eq (Lit y) (Lit 0)) empty_bind bytes.

  Lemma attempt y : In (tt,y,bytes) (propose borrow bytes) ->
      draft 32 propose client bytes (events y) (goals y) (final y).
  Proof.
    intros I. unfold client, events, goals, final.
    apply DraftCall; [now left|reflexivity|apply ByReuse; reflexivity|split; exact Logic.I|].
    apply DraftCall; [exact I|reflexivity|apply ByReuse; reflexivity|split; exact Logic.I|].
    apply DraftDone.
  Qed.

  Lemma valid_answer y : y = 0 \/ y = 1 -> post_vc 32 borrow tt y.
  Proof.
    intros [-> | ->] r; split; [apply Z.le_refl|reflexivity|discriminate|reflexivity].
  Qed.

  Lemma guards_ok y : y = 0 \/ y = 1 -> discharged (goals y).
  Proof.
    intro E. unfold discharged, goals. rewrite !Forall_cons_iff.
    split; [exact entry_ok|]. split; [apply valid_answer; now left|].
    split; [exact entry_ok|]. split; [now apply valid_answer|constructor].
  Qed.

  Example accepted : commit 32 propose (passes 32) client bytes
                            (events 0) (goals 0) (final 0).
  Proof.
    split; [apply attempt; now left|]. split.
    - apply guards_ok. now left.
    - intros r. reflexivity.
  Qed.

  Example genuine_counterexample :
      follows 32 client bytes (events 1) (final 1) /\ violates 32 (final 1).
  Proof.
    apply inline_counterexample with (gen := propose) (gs := goals 1).
    split; [apply attempt; now right; left|]. split.
    - apply guards_ok. now right.
    - exists (fun _ => 0). discriminate.
  Qed.

  Example rejected_candidate :
      draft 32 propose client bytes (events 2) (goals 2) (final 2) /\
      fails 32 (final 2) /\
      forall report, ~ commit 32 propose report client bytes
                         (events 2) (goals 2) (final 2).
  Proof.
    split; [apply attempt; now right; right; left|]. split.
    - exists (fun _ => 0). discriminate.
    - apply refuted_guard with (g := post_vc 32 borrow tt 2).
      + now right; right; right; left.
      + intros E. destruct (E (fun _ => 0)) as [_ H]. discriminate.
  Qed.

  Lemma allowed d f y : matches 32 borrow bytes d f -> y = 0 \/ y = 1 ->
      permits 32 borrow d f tt y bytes.
  Proof.
    intros M Y. split; [now apply reuse_split|].
    apply empty_context; [now split|now apply valid_answer].
  Qed.

  Example modular_rejects : ~ winning 32 client bytes.
  Proof.
    intros [_ [_ [d [f [M [_ U]]]]]].
    destruct (U tt 0 bytes (allowed M (or_introl eq_refl)))
      as [_ [_ [d' [f' [M' [_ V]]]]]].
    pose proof (V tt 1 bytes (allowed M' (or_intror eq_refl)) (fun _ => 0)) as H.
    assert (A : agrees empty_bind (fun _ => 0)) by (intros x z Y; discriminate).
    specialize (H A). discriminate.
  Qed.
End TraceChecks.
