From Coq Require Import List Bool ZArith Lia.
Require Import DecisionCore.
Import ListNotations.
Local Open Scope Z_scope.

(* A payload contains integer coordinates for addresses, stored values,
   alignment quotients and byte witnesses. Slots start at zero. As for
   affine vectors, omitted coordinates have value zero. If requested,
   the result uses slot zero. The layout never changes between queries. *)
Record layout := Layout {
  width : nat;
  alignment : Z;
  limit : Z;
  lower : Z;
  upper : Z
}.

Record cell := Cell {
  ty : layout;
  base : nat;
  quotient : nat;
  scalar : option nat;
  octets : list nat
}.

Inductive spatial :=
| Emp
| Store (d : cell)
| Sep (l r : spatial).

Definition graph (A : Type) := list (A * A).
Inductive op :=
| Own (p : spatial)
| MatchHeap (p : spatial) (ret : option Z) (observed : option (graph Z))
| Different (returns memory : bool) (p q : spatial).

(* A byte is either uninitialized (-1) or initialized (0..255).
   A missing address is represented separately by None. *)
Definition heap := Z -> option Z.
Definition exact (h : heap) (g : graph Z) :=
  forall p v, h p = Some v <-> In (p,v) g.
Definition disjoint (h k : heap) :=
  forall p v w, h p = Some v -> k p = Some w -> False.
Definition union (h k w : heap) :=
  forall p v, w p = Some v <-> h p = Some v \/ k p = Some v.
Definition apart (h k : heap) := exists p, h p <> k p.

Definition get (a : list Z) i := nth i a 0.
Definition raw (d : cell) a := map (get a) (octets d).
Definition address d a := get a (base d).

Fixpoint block (p : Z) (bs : list Z) : graph Z :=
  match bs with [] => [] | b :: tl => (p,b) :: block (p+1) tl end.

Fixpoint image (p : spatial) (a : list Z) : graph Z :=
  match p with
  | Emp => []
  | Store d => block (address d a) (raw d a)
  | Sep l r => image l a ++ image r a
  end.

Definition radix (n : nat) := 256 ^ Z.of_nat n.
Fixpoint pack (bs : list Z) : Z :=
  match bs with [] => 0 | b :: tl => b * radix (length tl) + pack tl end.
Definition bytes_of (v : Z) (bs : list Z) :=
  Forall (fun z => 0 <= z < 256) bs /\ pack bs = v mod radix (length bs).

Definition valid (t : layout) (p : Z) :=
  (0 < width t)%nat /\ 0 < alignment t /\
  0 <= p /\ p + Z.of_nat (width t) <= limit t /\ p mod alignment t = 0.

Definition contents (t : layout) (v : option Z) (bs : list Z) :=
  length bs = width t /\
  match v with
  | None => Forall (fun z => -1 <= z < 256) bs
  | Some z =>
      lower t <= z <= upper t /\
      - radix (width t) <= z < radix (width t) /\ bytes_of z bs
  end.

Definition typed_store (t : layout) p v (h : heap) :=
  valid t p /\ exists bs, contents t v bs /\ exact h (block p bs).

Definition realized d a :=
  valid (ty d) (address d a) /\
  get a (quotient d) = address d a / alignment (ty d) /\
  contents (ty d) (option_map (get a) (scalar d)) (raw d a).

Fixpoint denotes (p : spatial) (a : list Z) (h : heap) : Prop :=
  match p with
  | Emp => forall i, h i = None
  | Store d => realized d a /\ exact h (block (address d a) (raw d a))
  | Sep l r => exists u v, disjoint u v /\ union u v h /\
                         denotes l a u /\ denotes r a v
  end.

Definition sem (o : op) (a b : list Z) : Prop :=
  match o with
  | Own p => exists h, denotes p a h
  | MatchHeap p result snapshot =>
      exists h, denotes p a h /\
        (match result with None => True | Some z => get a O = z end) /\
        (match snapshot with None => True | Some g => exact h g end)
  | Different ret mem p q =>
      exists h k, denotes p a h /\ denotes q b k /\
        ((ret = true /\ get a O <> get b O) \/ (mem = true /\ apart h k))
  end.

(* The quotient and bytes are witnesses. Existentially hiding them
   recovers alignment by divisibility and the source store. *)
Lemma radix_pos n : 0 < radix n.
Proof. unfold radix. apply Z.pow_pos_nonneg; lia. Qed.

Lemma radix_succ n : radix (S n) = 256 * radix n.
Proof.
  unfold radix. rewrite Nat2Z.inj_succ, Z.pow_succ_r by lia. reflexivity.
Qed.

Lemma alignment_spec t p q :
  valid t p /\ q = p / alignment t <->
  (0 < width t)%nat /\ 0 < alignment t /\ 0 <= p /\
  p + Z.of_nat (width t) <= limit t /\ p = alignment t * q.
Proof.
  unfold valid. split.
  - intros [[W [A [L [H R]]]] ->].
    pose proof (Z.div_mod p (alignment t) ltac:(lia)). intuition lia.
  - intros [W [A [L [H E]]]].
    replace (alignment t * q) with (q * alignment t) in E by ring.
    rewrite E, Z.mod_mul, Z.div_mul by lia. intuition lia.
Qed.

Theorem store_witness t p v h :
  typed_store t p v h <->
  exists q bs, (valid t p /\ q = p / alignment t) /\
               contents t v bs /\ exact h (block p bs).
Proof.
  unfold typed_store. split.
  - intros [V [bs [B H]]]. exists (p / alignment t), bs. auto.
  - intros [q [bs [[V _] H]]]. split; [exact V|now exists bs].
Qed.

Lemma pack_bound bs :
  Forall (fun z => 0 <= z < 256) bs -> 0 <= pack bs < radix (length bs).
Proof.
  induction 1 as [|b bs Hb _ IH].
  - change (0 <= 0 < 1). lia.
  - cbn [pack length]. rewrite radix_succ. nia.
Qed.

Lemma digit_split v n :
  v mod radix (S n) =
    (v / radix n mod 256) * radix n + v mod radix n.
Proof.
  rewrite radix_succ. pose proof (radix_pos n).
  pose proof (Z.div_mod v (radix n) ltac:(lia)).
  pose proof (Z.div_mod (v / radix n) 256 ltac:(lia)).
  pose proof (Z.mod_pos_bound v (radix n) ltac:(lia)).
  pose proof (Z.mod_pos_bound (v / radix n) 256 ltac:(lia)).
  symmetry. apply Z.mod_unique with (q := v / radix n / 256); [left; nia|nia].
Qed.

Fixpoint big_endian n v :=
  match n with
  | O => []
  | S k => v / radix k mod 256 :: big_endian k v
  end.

Lemma big_endian_size n v : length (big_endian n v) = n.
Proof. induction n; simpl; auto. Qed.

Theorem big_endian_spec v bs :
  bytes_of v bs <-> bs = big_endian (length bs) v.
Proof.
  split.
  - intros [B H]. induction B as [|b bs Hb B IH]; [reflexivity|].
    cbn [pack length] in H. rewrite digit_split in H.
    pose proof (pack_bound _ B).
    pose proof (Z.mod_pos_bound v (radix (length bs)) (radix_pos _)).
    assert (E : b = v / radix (length bs) mod 256) by nia.
    cbn [length big_endian]. rewrite E in H |- *. f_equal. apply IH. lia.
  - intro E. remember (length bs) as n. subst bs. clear Heqn.
    induction n as [|n IH].
    + split; [constructor|]. change (0 = v mod 1). now rewrite Z.mod_1_r.
    + destruct IH as [B H]. cbn [big_endian]. split.
      * constructor; [apply Z.mod_pos_bound; lia|exact B].
      * cbn [pack length]. rewrite digit_split, H, big_endian_size. reflexivity.
Qed.

(* Exactness lets us eliminate the existential split at a separating
   conjunction. In particular no additional frame bytes may be discarded. *)
Lemma block_min p bs i v : In (i,v) (block p bs) -> p <= i.
Proof.
  revert p. induction bs as [|b bs IH]; intros p H; [contradiction|].
  destruct H as [E|H]; [now inversion E|]. specialize (IH _ H). lia.
Qed.

Lemma block_exact p bs : exists h, exact h (block p bs).
Proof.
  revert p. induction bs as [|b bs IH]; intro p.
  - exists (fun _ => None). intros i v. split; [discriminate|contradiction].
  - destruct (IH (p+1)) as [h H].
    exists (fun i => if Z.eq_dec p i then Some b else h i).
    intros i v. cbn [block In]. destruct (Z.eq_dec p i) as [->|N].
    + split.
      * intro E. inversion E. auto.
      * intros [E|E]; [now inversion E|]. apply block_min in E. lia.
    + rewrite (H i v). split; [auto|]. intros [E|E]; [inversion E; contradiction|auto].
Qed.

Theorem denotes_exact p a h : denotes p a h -> exact h (image p a).
Proof.
  revert h. induction p as [|d|l L r R]; intros h H i v.
  - rewrite H. split; [discriminate|contradiction].
  - exact (proj2 H i v).
  - destruct H as [u [w [_ [J [U W]]]]].
    cbn [image]. now rewrite (J i v), (L _ U i v), (R _ W i v), in_app_iff.
Qed.

Definition separate (l r : graph Z) :=
  forall i v w, In (i,v) l -> In (i,w) r -> False.

Lemma separating_spec l r a :
  (exists h, denotes (Sep l r) a h) <->
  (exists h, denotes l a h) /\ (exists h, denotes r a h) /\
  separate (image l a) (image r a).
Proof.
  split.
  - intros [h [u [v [D [J [L R]]]]]]. split; [now exists u|].
    split; [now exists v|]. intros i x y X Y.
    apply (D i x y); [now apply (denotes_exact _ _ _ L)|now apply (denotes_exact _ _ _ R)].
  - intros [[u L] [[v R] S]].
    assert (D : disjoint u v).
    { intros i x y X Y. apply (S i x y);
      [now apply (denotes_exact _ _ _ L)|now apply (denotes_exact _ _ _ R)]. }
    exists (fun i => match u i with Some x => Some x | None => v i end).
    exists u,v. split; [exact D|]. split; [|auto].
    intros i x. destruct (u i) eqn:E.
    + split; [auto|]. intros [H|H]; [auto|]. exfalso. eapply D; eassumption.
    + split; [auto|]. intros [H|H]; [discriminate|auto].
Qed.

Definition agree (g h : graph Z) := incl g h /\ incl h g.
Lemma exact_agree g h k : exact k g -> (agree g h <-> exact k h).
Proof.
  intro H. split.
  - intros [A B] p v. rewrite (H p v). split; [apply A|apply B].
  - intro J. split; intros [p v] V.
    + apply J, H, V.
    + apply H, J, V.
Qed.

Definition missed (g h : graph Z) := exists e, In e g /\ ~ In e h.

Lemma observation_spec g f h k :
  exact h g -> exact k f ->
  (missed g f \/ missed f g <-> apart h k).
Proof.
  intros H K. split.
  - intros [[[i v] [A B]]|[[i v] [A B]]]; exists i; intro E; apply B.
    + apply K. rewrite <- E. now apply H.
    + apply H. rewrite E. now apply K.
  - intros [i E]. destruct (h i) as [v|] eqn:L.
    + left. exists (i,v). rewrite <- (H i v), <- (K i v). split; [exact L|congruence].
    + destruct (k i) as [w|] eqn:R; [|congruence].
      right. exists (i,w). rewrite <- (H i w), <- (K i w). split; [exact R|congruence].
Qed.

(* Eliminate byte witnesses with fixed coefficients. The symbolic terms
   remain affine because every layout is fixed before translation. *)
Definition read (x : list Z) (t : linear) := value t x.
Definition values x := map (read x).
Definition field (a : list linear) i := nth i a (literal 0).

Lemma field_spec x a i : value (field a i) x = get (values x a) i.
Proof. unfold values, get, field. exact (eq_sym (map_nth (read x) a (literal 0) i)). Qed.

Definition leq (u v : linear) := nonpositive (add u (scale (-1) v)).
Definition equal (u v : linear) := zero (add u (scale (-1) v)).
Definition between (l h : Z) t := And (leq (literal l) t) (leq t (literal h)).

Lemma eval_and rho x p q :
  eval rho x (And p q) = true <-> eval rho x p = true /\ eval rho x q = true.
Proof. apply andb_true_iff. Qed.
Lemma eval_or rho x p q :
  eval rho x (Or p q) = true <-> eval rho x p = true \/ eval rho x q = true.
Proof. apply orb_true_iff. Qed.
Lemma eval_not rho x p :
  eval rho x (Not p) = true <-> ~ eval rho x p = true.
Proof. change (negb (eval rho x p) = true <-> ~ eval rho x p = true). now rewrite negb_true_iff, not_true_iff_false. Qed.
Lemma eval_const rho x b : eval rho x (Constant b) = true <-> b = true.
Proof. reflexivity. Qed.
Lemma eval_leq rho x u v : eval rho x (leq u v) = true <-> value u x <= value v x.
Proof. unfold leq. rewrite nonpositive_spec, value_add, value_scale. lia. Qed.
Lemma eval_equal rho x u v : eval rho x (equal u v) = true <-> value u x = value v x.
Proof. unfold equal. rewrite zero_spec, value_add, value_scale. lia. Qed.
Lemma eval_lit x n : value (literal n) x = n.
Proof. reflexivity. Qed.
Lemma eval_between rho x l h t :
  eval rho x (between l h t) = true <-> l <= value t x <= h.
Proof. unfold between. now rewrite eval_and, !eval_leq, !eval_lit. Qed.

Fixpoint every {A} (xs : list A) (f : A -> formula) : formula :=
  match xs with [] => Constant true | a :: tl => And (f a) (every tl f) end.
Lemma eval_every {A} rho x (xs : list A) f :
  eval rho x (every xs f) = true <-> forall a, In a xs -> eval rho x (f a) = true.
Proof.
  induction xs as [|a xs IH].
  - split; [intros _ t E; contradiction|reflexivity].
  - cbn [every]. rewrite eval_and, IH. split.
    + intros [H T] t [<-|I]; [exact H|auto].
    + intro H. split; [apply H; now left|intros; apply H; now right].
Qed.
Lemma every_ok {A} (xs : list A) f :
  (forall a, admissible (f a) = true) -> admissible (every xs f) = true.
Proof.
  intro H. induction xs; [reflexivity|]. cbn [every admissible]. now rewrite H, IHxs.
Qed.

Definition check_address t p q :=
  And (Constant (Nat.ltb O (width t)))
    (And (Constant (0 <? alignment t))
      (And (between 0 (limit t - Z.of_nat (width t)) p)
           (equal p (scale (alignment t) q)))).

Lemma address_spec rho x t p q :
  eval rho x (check_address t p q) = true <->
  valid t (value p x) /\ value q x = value p x / alignment t.
Proof.
  unfold check_address. rewrite !eval_and, !eval_const, Nat.ltb_lt, Z.ltb_lt,
    eval_between, eval_equal, value_scale, alignment_spec. intuition lia.
Qed.

Fixpoint pack_term (bs : list linear) :=
  match bs with
  | [] => literal 0
  | b :: tl => add (scale (radix (length tl)) b) (pack_term tl)
  end.
Lemma pack_term_spec x bs : value (pack_term bs) x = pack (values x bs).
Proof.
  unfold values. induction bs as [|b bs IH]; [reflexivity|].
  cbn [pack_term map pack]. rewrite value_add, value_scale, IH, length_map.
  unfold read. ring.
Qed.

Definition check_bytes (lo : Z) (bs : list linear) :=
  every bs (between lo 255).
Lemma check_bytes_spec rho x lo bs :
  eval rho x (check_bytes lo bs) = true <->
  Forall (fun b => lo <= b < 256) (values x bs).
Proof.
  unfold check_bytes, values. rewrite eval_every, Forall_map, Forall_forall.
  unfold read. split; intros H t I; specialize (H t I).
  - rewrite eval_between in H. lia.
  - rewrite eval_between. lia.
Qed.

Definition check_pack m t bs :=
  And (between (-m) (m-1) t)
    (Or (And (leq (literal 0) t) (equal (pack_term bs) t))
        (And (leq t (literal (-1))) (equal (pack_term bs) (add t (literal m))))).

Lemma wrap_spec m v z : 0 < m ->
  (-m <= v <= m-1 /\ (0 <= v /\ z = v \/ v <= -1 /\ z = v + m) <->
   -m <= v < m /\ z = v mod m).
Proof.
  intro M. destruct (Z_lt_ge_dec v 0).
  - assert (H : -m <= v -> v + m = v mod m).
    { intro. apply Z.mod_unique with (q := -1); [left|]; lia. }
    intuition lia.
  - assert (H : v < m -> v mod m = v) by (intro; apply Z.mod_small; lia).
    intuition lia.
Qed.

Lemma check_pack_spec rho x m t bs : 0 < m ->
  (eval rho x (check_pack m t bs) = true <->
    -m <= value t x < m /\ pack (values x bs) = value t x mod m).
Proof.
  intro M. unfold check_pack. rewrite eval_and, eval_between, eval_or, !eval_and,
    !eval_leq, !eval_equal, value_add, !eval_lit, pack_term_spec. now apply wrap_spec.
Qed.

Definition check_contents t (v : option linear) bs :=
  And (Constant (Nat.eqb (length bs) (width t)))
      (match v with
       | None => check_bytes (-1) bs
       | Some z =>
           And (between (lower t) (upper t) z)
             (And (check_bytes 0 bs) (check_pack (radix (width t)) z bs))
       end).

Lemma contents_spec rho x t v bs :
  eval rho x (check_contents t v bs) = true <->
  contents t (option_map (read x) v) (values x bs).
Proof.
  unfold check_contents, contents. rewrite eval_and, eval_const, Nat.eqb_eq.
  assert (L : length (values x bs) = length bs) by apply length_map.
  rewrite L. destruct v as [z|]; [|now rewrite check_bytes_spec].
  cbn [option_map]. unfold bytes_of. rewrite !eval_and, eval_between, check_bytes_spec,
    check_pack_spec by apply radix_pos. rewrite L. unfold read.
  destruct (Nat.eq_dec (length bs) (width t)) as [E|E]; [rewrite E|]; tauto.
Qed.

Definition byte_terms d a := map (field a) (octets d).
Definition check_cell d a :=
  And (check_address (ty d) (field a (base d)) (field a (quotient d)))
    (check_contents (ty d) (option_map (field a) (scalar d)) (byte_terms d a)).

Lemma byte_terms_spec x d a :
  values x (byte_terms d a) = raw d (values x a).
Proof.
  unfold raw, byte_terms, values. rewrite map_map. apply map_ext.
  intro. apply field_spec.
Qed.

Lemma cell_spec rho x d a :
  eval rho x (check_cell d a) = true <-> realized d (values x a).
Proof.
  unfold check_cell, realized, address. rewrite eval_and, address_spec,
    contents_spec, byte_terms_spec, !field_spec.
  assert (E : option_map (read x) (option_map (field a) (scalar d)) =
              option_map (get (values x a)) (scalar d)).
  { destruct (scalar d); [cbn [option_map]; f_equal; exact (field_spec x a n)|reflexivity]. }
  rewrite E. tauto.
Qed.

Fixpoint terms_block p (bs : list linear) : graph linear :=
  match bs with
  | [] => []
  | b :: tl => (p,b) :: terms_block (add p (literal 1)) tl
  end.

Definition point x (e : linear * linear) := (value (fst e) x, value (snd e) x).
Definition points x (g : graph linear) := map (point x) g.

Lemma terms_block_spec x p bs :
  points x (terms_block p bs) = block (value p x) (values x bs).
Proof.
  unfold points, values. revert p. induction bs as [|b bs IH]; intro p; [reflexivity|].
  cbn [terms_block block map]. now rewrite IH, value_add, eval_lit.
Qed.

Fixpoint terms p a : graph linear :=
  match p with
  | Emp => []
  | Store d => terms_block (field a (base d)) (byte_terms d a)
  | Sep l r => terms l a ++ terms r a
  end.

Theorem terms_spec x p a :
  points x (terms p a) = image p (values x a).
Proof.
  induction p as [|d|l L r R]; cbn [terms image].
  - reflexivity.
  - now rewrite terms_block_spec, field_spec, byte_terms_spec.
  - unfold points in *. now rewrite map_app, L, R.
Qed.

Definition distinct (l r : graph linear) :=
  every l (fun e => every r (fun f => Not (equal (fst e) (fst f)))).

Lemma distinct_spec rho x l r :
  eval rho x (distinct l r) = true <-> separate (points x l) (points x r).
Proof.
  unfold distinct, separate, points. rewrite eval_every. split.
  - intros H i v w L R.
    apply in_map_iff in L as [e [E I]]. apply in_map_iff in R as [f [F J]].
    specialize (H e I). rewrite eval_every in H. specialize (H f J).
    rewrite eval_not, eval_equal in H. unfold point in E, F. congruence.
  - intros H e I. apply eval_every. intros f J.
    rewrite eval_not, eval_equal. intro E.
    apply (H (value (fst e) x) (value (snd e) x) (value (snd f) x)).
    + exact (in_map (point x) _ _ I).
    + rewrite E. exact (in_map (point x) _ _ J).
Qed.

Fixpoint check_heap p a :=
  match p with
  | Emp => Constant true
  | Store d => check_cell d a
  | Sep l r => And (check_heap l a)
      (And (check_heap r a) (distinct (terms l a) (terms r a)))
  end.

Theorem check_heap_spec rho x p a :
  eval rho x (check_heap p a) = true <-> exists h, denotes p (values x a) h.
Proof.
  induction p as [|d|l L r R]; cbn [check_heap].
  - split; [intro; exists (fun _ => None); intro; reflexivity|reflexivity].
  - rewrite cell_spec. split.
    + intro H. destruct (block_exact (address d (values x a)) (raw d (values x a)))
        as [h E]. exists h. now split.
    + intros [h [H _]]. exact H.
  - now rewrite !eval_and, L, R, distinct_spec, !terms_spec, separating_spec.
Qed.

Definition has_pair (g : graph linear) (e : linear * linear) :=
  choose g (fun f => And (equal (fst e) (fst f)) (equal (snd e) (snd f))).

Lemma has_pair_spec rho x g e :
  eval rho x (has_pair g e) = true <-> In (point x e) (points x g).
Proof.
  unfold has_pair, points. rewrite choose_eval, in_map_iff.
  split.
  - intros [f [I H]]. rewrite eval_and, !eval_equal in H.
    exists f. unfold point. destruct H. split; congruence.
  - intros [f [E I]]. exists f. split; [exact I|].
    rewrite eval_and, !eval_equal. unfold point in E. now inversion E.
Qed.

Definition subset (g f : graph linear) := every g (has_pair f).
Definition missing (g f : graph linear) := choose g (fun e => Not (has_pair f e)).

Lemma subset_spec rho x g f :
  eval rho x (subset g f) = true <-> incl (points x g) (points x f).
Proof.
  unfold subset. rewrite eval_every. split.
  - intros H e I. apply in_map_iff in I as [a [<- I]].
    apply has_pair_spec with rho. auto.
  - intros H e I. apply has_pair_spec, H, in_map, I.
Qed.

Lemma missing_spec rho x g f :
  eval rho x (missing g f) = true <-> missed (points x g) (points x f).
Proof.
  unfold missing. rewrite choose_eval. split.
  - intros [e [I H]]. exists (point x e). rewrite eval_not, has_pair_spec in H.
    split; [now apply in_map|exact H].
  - intros [e [I H]]. apply in_map_iff in I as [a [<- I]].
    exists a. now rewrite eval_not, has_pair_spec.
Qed.

Definition constants (g : graph Z) :=
  map (fun e => (literal (fst e), literal (snd e))) g.
Lemma constants_spec x g : points x (constants g) = g.
Proof.
  induction g as [|[p v] g IH]; [reflexivity|].
  change ((p,v) :: points x (constants g) = (p,v) :: g). now rewrite IH.
Qed.

Definition check_result a result :=
  match result with
  | None => Constant true
  | Some z => equal (field a O) (literal z)
  end.
Definition check_snapshot g snapshot :=
  match snapshot with
  | None => Constant true
  | Some k => And (subset g (constants k)) (subset (constants k) g)
  end.

Definition compare_exits ret mem p q a b :=
  Or (And (Constant ret) (Not (equal (field a O) (field b O))))
     (And (Constant mem)
       (Or (missing (terms p a) (terms q b)) (missing (terms q b) (terms p a)))).

Definition emit (o : op) (a b : list linear) : formula :=
  match o with
  | Own p => check_heap p a
  | MatchHeap p ret snapshot =>
      And (check_heap p a) (And (check_result a ret) (check_snapshot (terms p a) snapshot))
  | Different ret mem p q =>
      And (check_heap p a) (And (check_heap q b) (compare_exits ret mem p q a b))
  end.

Lemma result_spec rho x a result :
  eval rho x (check_result a result) = true <->
  match result with None => True | Some z => get (values x a) O = z end.
Proof.
  destruct result; cbn [check_result].
  - now rewrite eval_equal, field_spec, eval_lit.
  - split; auto.
Qed.

Lemma snapshot_spec rho x p a snapshot h :
  denotes p (values x a) h ->
  (eval rho x (check_snapshot (terms p a) snapshot) = true <->
    match snapshot with None => True | Some g => exact h g end).
Proof.
  intro H. destruct snapshot as [g|]; cbn [check_snapshot].
  - rewrite eval_and, !subset_spec, constants_spec, terms_spec.
    now apply exact_agree, denotes_exact.
  - split; auto.
Qed.

Theorem compare_exits_spec rho x ret mem p q a b h k :
  denotes p (values x a) h -> denotes q (values x b) k ->
  (eval rho x (compare_exits ret mem p q a b) = true <->
   (ret = true /\ get (values x a) O <> get (values x b) O) \/
   (mem = true /\ apart h k)).
Proof.
  intros H K. unfold compare_exits.
  rewrite eval_or, !eval_and, eval_not, eval_equal, !field_spec, !eval_const, eval_or,
    !missing_spec, !terms_spec.
  now rewrite (observation_spec _ _ _ _ (denotes_exact _ _ _ H) (denotes_exact _ _ _ K)).
Qed.

Lemma has_pair_ok g e : admissible (has_pair g e) = true.
Proof. unfold has_pair. apply choose_admissible. reflexivity. Qed.
Lemma subset_ok g h : admissible (subset g h) = true.
Proof. apply every_ok. apply has_pair_ok. Qed.
Lemma missing_ok g h : admissible (missing g h) = true.
Proof.
  unfold missing. apply choose_admissible. intros. apply has_pair_ok.
Qed.
Lemma cell_ok d a : admissible (check_cell d a) = true.
Proof.
  assert (B : forall lo bs, admissible (check_bytes lo bs) = true).
  { intros. apply every_ok. reflexivity. }
  unfold check_cell, check_contents. destruct (scalar d);
    cbn [option_map admissible]; rewrite B; reflexivity.
Qed.

Lemma heap_ok p a : admissible (check_heap p a) = true.
Proof.
  induction p as [|d|l L r R]; [reflexivity|apply cell_ok|].
  cbn [check_heap admissible]. rewrite L, R. unfold distinct.
  apply every_ok. intro. apply every_ok. reflexivity.
Qed.

Theorem emit_admissible o a b : admissible (emit o a b) = true.
Proof.
  destruct o as [p|p ret snapshot|ret mem p q]; cbn [emit admissible].
  - apply heap_ok.
  - destruct ret, snapshot; cbn [check_result check_snapshot admissible];
      rewrite heap_ok; try rewrite !subset_ok; reflexivity.
  - unfold compare_exits. cbn [admissible]. rewrite !heap_ok, !missing_ok. reflexivity.
Qed.

Theorem emit_spec o a b rho x :
  eval rho x (emit o a b) = true <->
  sem o (map (fun t => value t x) a) (map (fun t => value t x) b).
Proof.
  change (eval rho x (emit o a b) = true <-> sem o (values x a) (values x b)).
  destruct o as [p|p ret snapshot|ret mem p q]; cbn [emit sem].
  - apply check_heap_spec.
  - rewrite !eval_and, check_heap_spec, result_spec. split.
    + intros [[h H] [R S]]. exists h. rewrite <- (snapshot_spec rho _ _ _ snapshot _ H). auto.
    + intros [h [H [R S]]]. rewrite (snapshot_spec rho _ _ _ snapshot _ H).
      split; [now exists h|auto].
  - rewrite !eval_and, !check_heap_spec. split.
    + intros [[h H] [[k K] D]]. exists h,k.
      rewrite <- (compare_exits_spec rho _ ret mem _ _ _ _ _ _ H K). auto.
    + intros [h [k [H [K D]]]].
      rewrite (compare_exits_spec rho _ ret mem _ _ _ _ _ _ H K).
      split; [now exists h|]. split; [now exists k|exact D].
Qed.

(* Erasing implementation witnesses. The source assertion mentions only
   operand slots. Every store owns a whole fixed-width block. The compiler
   allocates one quotient and exactly width byte coordinates after the
   operands. The two sides of * receive nonoverlapping ranges. *)
Theorem initialized_store t p v h :
  typed_store t p (Some v) h <->
    valid t p /\ lower t <= v <= upper t /\
    - radix (width t) <= v < radix (width t) /\
    exact h (block p (big_endian (width t) v)).
Proof.
  unfold typed_store, contents. split.
  - intros [V [bs [[L [B [R D]]] E]]]. apply big_endian_spec in D.
    rewrite L in D. subst bs. auto.
  - intros [V [B [R E]]]. split; [exact V|].
    exists (big_endian (width t) v).
    rewrite big_endian_spec, big_endian_size. auto.
Qed.

Inductive assertion :=
| Empty
| Data (t : layout) (location : nat) (payload : option nat)
| Star (l r : assertion).

Fixpoint spatial_sat (p : assertion) (a : list Z) (h : heap) : Prop :=
  match p with
  | Empty => forall i, h i = None
  | Data t i v => typed_store t (get a i) (option_map (get a) v) h
  | Star l r =>
      exists u v, disjoint u v /\ union u v h /\ spatial_sat l a u /\ spatial_sat r a v
  end.

Fixpoint scoped (p : assertion) (n : nat) : Prop :=
  match p with
  | Empty => True
  | Data _ i v => (i < n)%nat /\ match v with None => True | Some j => (j < n)%nat end
  | Star l r => scoped l n /\ scoped r n
  end.

Fixpoint slots p : nat :=
  match p with
  | Empty => O
  | Data t _ _ => S (width t)
  | Star l r => (slots l + slots r)%nat
  end.

Fixpoint allocate p n : spatial :=
  match p with
  | Empty => Emp
  | Data t i v => Store (Cell t i n v (seq (S n) (width t)))
  | Star l r => Sep (allocate l n) (allocate r (n + slots l)%nat)
  end.

Lemma stable_operands a extra i v :
  (i < length a)%nat ->
  (match v with None => True | Some j => (j < length a)%nat end) ->
  get (a ++ extra) i = get a i /\
  option_map (get (a ++ extra)) v = option_map (get a) v.
Proof.
  unfold get. intros I V. split; [now rewrite app_nth1|].
  destruct v as [j|]; [cbn [option_map]; now rewrite app_nth1|reflexivity].
Qed.

Theorem erase_witnesses p a extra n h :
  scoped p (length a) ->
  denotes (allocate p n) (a ++ extra) h -> spatial_sat p a h.
Proof.
  revert n h. induction p as [|t i v|l L r R]; intros n h W H.
  - exact H.
  - destruct W as [I V].
    destruct (stable_operands a extra i v I V) as [Ei Ev].
    cbn [allocate denotes] in H. unfold realized, address in H.
    cbn [base ty scalar] in H. rewrite Ei, Ev in H.
    destruct H as [[P [_ B]] E]. split; [exact P|]. eexists. now split; eassumption.
  - destruct H as [u [w [D [U [A B]]]]]. exists u,w.
    split; [exact D|]. split; [exact U|]. split.
    + eapply L; [exact (proj1 W)|exact A].
    + eapply R; [exact (proj2 W)|exact B].
Qed.

Lemma read_segment (a bs tail : list Z) :
  map (get (a ++ bs ++ tail)) (seq (length a) (length bs)) = bs.
Proof.
  revert a. induction bs as [|b bs IH]; intro a; [reflexivity|].
  cbn [length seq map app]. f_equal.
  - apply nth_middle.
  - specialize (IH (a ++ [b])).
    rewrite length_app, <- app_assoc in IH. cbn [length app] in IH.
    rewrite Nat.add_1_r in IH. exact IH.
Qed.

Lemma read_octets a q bs tail :
  map (get (a ++ q :: bs ++ tail)) (seq (S (length a)) (length bs)) = bs.
Proof.
  pose proof (read_segment (a ++ [q]) bs tail) as H.
  rewrite length_app, <- app_assoc in H. cbn [length app] in H.
  rewrite Nat.add_1_r in H. exact H.
Qed.

Theorem allocate_witnesses p a h :
  scoped p (length a) -> spatial_sat p a h -> forall prefix : list Z,
  exists ws, length ws = slots p /\ forall suffix,
    denotes (allocate p (length (a ++ prefix))) ((a ++ prefix) ++ ws ++ suffix) h.
Proof.
  revert h. induction p as [|t i v|l L r R]; intros h W H prefix.
  - exists []. split; [reflexivity|intro; exact H].
  - destruct W as [I V].
    destruct H as [P [bs [B E]]]. pose proof (proj1 B) as Len.
    set (q := get a i / alignment t). exists (q :: bs).
    split; [cbn [length slots]; now rewrite Len|]. intro suffix.
    cbn [allocate denotes]. unfold realized, raw, address.
    cbn [ty quotient scalar base octets app].
    assert (Q : get ((a ++ prefix) ++ q :: bs ++ suffix) (length (a ++ prefix)) = q)
      by apply nth_middle.
    assert (T : map (get ((a ++ prefix) ++ q :: bs ++ suffix))
                    (seq (S (length (a ++ prefix))) (width t)) = bs).
    { rewrite <- Len. apply read_octets. }
    rewrite T, Q, <- app_assoc.
    destruct (stable_operands a (prefix ++ q :: bs ++ suffix) i v I V) as [Ei Ev].
    rewrite Ei, Ev. auto.
  - destruct W as [Wl Wr]. destruct H as [u [w [D [U [A B]]]]].
    destruct (L _ Wl A prefix) as [xs [X Lx]].
    destruct (R _ Wr B (prefix ++ xs)) as [ys [Y Ry]].
    exists (xs ++ ys). split; [cbn [slots]; now rewrite length_app, X, Y|].
    intro suffix. exists u,w. split; [exact D|]. split; [exact U|]. split.
    + rewrite <- (app_assoc xs ys suffix). apply Lx.
    + specialize (Ry suffix).
      rewrite (app_assoc a prefix xs), length_app, X in Ry.
      rewrite <- (app_assoc xs ys suffix), (app_assoc (a ++ prefix) xs). exact Ry.
Qed.

Theorem source_exact p a h :
  scoped p (length a) ->
  (spatial_sat p a h <->
   exists ws, length ws = slots p /\ denotes (allocate p (length a)) (a ++ ws) h).
Proof.
  intro S. split.
  - intro H. destruct (allocate_witnesses _ _ _ S H []) as [ws [L A]].
    exists ws. split; [exact L|]. specialize (A []). now rewrite !app_nil_r in A.
  - intros [ws [_ D]]. eapply erase_witnesses; eassumption.
Qed.

(* Compile the source observation at fixed operand values. The decision
   variables below quantify all auxiliary witnesses, including the contents
   of permissions. A pair always uses disjoint witness coordinates. *)
Definition coordinate (i : nat) :=
  Build_linear (repeat 0 i ++ [1]) 0.

Lemma coordinate_value i x : value (coordinate i) x = get x i.
Proof.
  unfold get, coordinate, value. cbn [coefficients offset].
  rewrite Z.add_0_r. revert x.
  induction i as [|i IH]; intros [|a x]; [reflexivity| |reflexivity|].
  - change (1 * a + 0 = a). ring.
  - change (0 * a + AffineDecision.dot (repeat 0 i ++ [1]) x = nth i x 0). rewrite Z.mul_0_l, Z.add_0_l. apply IH.
Qed.

Definition operands (a : list Z) first count :=
  map literal a ++ map coordinate (seq first count).

Lemma operands_spec a first count x :
  values x (operands a first count) =
    a ++ map (get x) (seq first count).
Proof.
  unfold values, operands. rewrite map_app, !map_map. f_equal.
  - induction a as [|v a IH]; [reflexivity|].
    cbn [map]. now rewrite IH.
  - apply map_ext. intro i. apply coordinate_value.
Qed.

Lemma operands_segment a prefix ws tail :
  values (prefix ++ ws ++ tail) (operands a (length prefix) (length ws)) = a ++ ws.
Proof. now rewrite operands_spec, read_segment. Qed.

Definition membership p a ret snapshot :=
  emit (MatchHeap (allocate p (length a)) ret snapshot)
       (operands a O (slots p)) [].

Definition comparison p q a b ret mem :=
  emit (Different ret mem (allocate p (length a)) (allocate q (length b)))
       (operands a O (slots p)) (operands b (slots p) (slots q)).

Lemma result_slot a extra : a <> [] -> get (a ++ extra) O = get a O.
Proof. destruct a; [contradiction|reflexivity]. Qed.

Lemma run_emit o a b :
  run (emit o a b) = Some true <->
  exists x, sem o (values x a) (values x b).
Proof.
  rewrite (run_yes _ (fun _ _ => false)), emit_admissible. split.
  - intros [_ [x H]]. exists x. now apply emit_spec in H.
  - intros [x H]. split; [reflexivity|]. exists x. now apply emit_spec.
Qed.

(* The operand list can be empty when the return is unobserved. *)
Lemma match_slot (ret : option Z) a extra :
  (ret <> None -> a <> []) ->
  ((match ret with None => True | Some z => get (a ++ extra) O = z end) <->
   (match ret with None => True | Some z => get a O = z end)).
Proof.
  destruct ret; intro A; [rewrite result_slot by (apply A; discriminate)|]; reflexivity.
Qed.

Lemma compare_slots ret a u b v :
  (ret = true -> a <> [] /\ b <> []) ->
  ((ret = true /\ get (a ++ u) O <> get (b ++ v) O) <->
   (ret = true /\ get a O <> get b O)).
Proof.
  destruct ret; intro A.
  - destruct (A eq_refl). now rewrite !result_slot by assumption.
  - intuition discriminate.
Qed.

Theorem membership_exact p a ret snapshot :
  scoped p (length a) -> (ret <> None -> a <> []) ->
  (run (membership p a ret snapshot) = Some true <->
    exists h, spatial_sat p a h /\
      (match ret with None => True | Some z => get a O = z end) /\
      (match snapshot with None => True | Some g => exact h g end)).
Proof.
  intros S A. unfold membership. rewrite run_emit. split.
  - intros [x [h [D [R H]]]]. rewrite operands_spec in D, R.
    rewrite (match_slot ret _ _ A) in R.
    exists h. split; [eapply erase_witnesses; eassumption|auto].
  - intros [h [D [R H]]]. apply source_exact in D as [ws [L E]]; [|exact S].
    exists ws. cbn [sem]. rewrite operands_spec, <- L.
    assert (K : map (get ws) (seq O (length ws)) = ws).
    { pose proof (read_segment [] ws []) as K. cbn [app length] in K.
      now rewrite app_nil_r in K. }
    rewrite K. exists h. split; [exact E|]. split; [|exact H].
    now apply (match_slot ret a ws A).
Qed.

Theorem membership_terminates p a ret snapshot :
  exists answer, run (membership p a ret snapshot) = Some answer.
Proof. apply run_total, emit_admissible. Qed.

Theorem comparison_exact p q a b ret mem :
  scoped p (length a) -> scoped q (length b) ->
  (ret = true -> a <> [] /\ b <> []) ->
  (run (comparison p q a b ret mem) = Some true <->
    exists h k, spatial_sat p a h /\ spatial_sat q b k /\
      ((ret = true /\ get a O <> get b O) \/ (mem = true /\ apart h k))).
Proof.
  intros P Q A. unfold comparison. rewrite run_emit. split.
  - intros [x [h [k [D [E C]]]]]. rewrite operands_spec in D, E. rewrite (operands_spec a), (operands_spec b) in C.
    rewrite (compare_slots ret _ _ _ _ A) in C. exists h,k.
    split; [eapply erase_witnesses; eassumption|].
    split; [eapply erase_witnesses; eassumption|exact C].
  - intros [h [k [D [E C]]]].
    apply source_exact in D as [u [U H]]; [|exact P].
    apply source_exact in E as [v [V K]]; [|exact Q].
    exists (u ++ v). cbn [sem]. rewrite <- U, <- V.
    pose proof (operands_segment a [] u v) as L. cbn [app length] in L.
    pose proof (operands_segment b u v []) as R. rewrite app_nil_r in R.
    rewrite L, R. exists h,k. split; [exact H|]. split; [exact K|].
    now rewrite (compare_slots ret a u b v A).
Qed.

Theorem comparison_terminates p q a b ret mem :
  exists answer, run (comparison p q a b ret mem) = Some answer.
Proof. apply run_total, emit_admissible. Qed.
