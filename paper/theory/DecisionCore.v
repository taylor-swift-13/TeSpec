From Coq Require Import List Bool ZArith Lia.
Require Import AffineDecision.
Import ListNotations.
Local Open Scope Z_scope.

(* A coordinate denotes the same integer in every subformula. Residuals
   identify untranslated atoms. Their interpretation is arbitrary. *)
Inductive formula :=
| Constant (b : bool)
| Le (r : row)
| And (a b : formula)
| Or (a b : formula)
| Not (a : formula)
| Residual (id : nat).

Definition interpretation := nat -> list Z -> bool.

Fixpoint eval (rho : interpretation) (x : list Z) (f : formula) : bool :=
  match f with
  | Constant b => b
  | Le r => dot (fst r) x <=? snd r
  | And a b => eval rho x a && eval rho x b
  | Or a b => eval rho x a || eval rho x b
  | Not a => negb (eval rho x a)
  | Residual id => rho id x
  end.

Fixpoint admissible (f : formula) : bool :=
  match f with
  | Constant _ | Le _ => true
  | And a b | Or a b => admissible a && admissible b
  | Not a => admissible a
  | Residual _ => false
  end.

Fixpoint residuals (f : formula) : list nat :=
  match f with
  | Constant _ | Le _ => []
  | And a b | Or a b => residuals a ++ residuals b
  | Not a => residuals a
  | Residual id => [id]
  end.

Theorem admissible_spec f : admissible f = true <-> residuals f = [].
Proof.
  induction f; simpl; try tauto; try (split; discriminate).
  all: rewrite andb_true_iff, IHf1, IHf2; split.
  all: try apply app_eq_nil.
  all: intros [-> ->]; reflexivity.
Qed.

Theorem rejection_spec f :
  admissible f = false <-> exists i, In i (residuals f).
Proof.
  rewrite <- not_true_iff_false, admissible_spec.
  destruct (residuals f) as [|i ids]; simpl.
  - split; [intro H; now elim H|intros [? []]].
  - split; [intro; exists i; auto|intros; discriminate].
Qed.

Definition complement (r : row) : row :=
  (map Z.opp (fst r), -1 - snd r).

Lemma dot_opp a x : dot (map Z.opp a) x = - dot a x.
Proof.
  revert x. induction a; intros [|v x]; simpl; try reflexivity.
  rewrite IHa. ring.
Qed.

Lemma complement_spec r x : holds (complement r) x <-> ~ holds r x.
Proof.
  unfold holds, complement. cbn [fst snd]. rewrite dot_opp. lia.
Qed.

Definition dnf := list (list row).
Definition product (a b : dnf) : dnf :=
  flat_map (fun u => map (fun v => u ++ v) b) a.

(* The polarity is threaded down the tree. All recursive calls act on
   strict subterms, including under negation. Only accepted trees reach
   this pass through compile. *)
Fixpoint distribute (negative : bool) (f : formula) : dnf :=
  match f with
  | Constant b => if xorb negative b then [[]] else []
  | Le r => [[if negative then complement r else r]]
  | And a b =>
      if negative then distribute true a ++ distribute true b
      else product (distribute false a) (distribute false b)
  | Or a b =>
      if negative then product (distribute true a) (distribute true b)
      else distribute false a ++ distribute false b
  | Not a => distribute (negb negative) a
  | Residual _ => []
  end.

Definition compile f :=
  if admissible f then Some (distribute false f) else None.

Definition accepts (d : dnf) (x : list Z) :=
  exists rs, In rs d /\ Forall (fun r => holds r x) rs.

Lemma singleton_spec r x : accepts [[r]] x <-> holds r x.
Proof.
  split.
  - intros [rs [[<-|[]] H]]. inversion H. assumption.
  - intro H. exists [r]. simpl. split; auto.
Qed.

Lemma union_spec d e x :
  accepts (d ++ e) x <-> accepts d x \/ accepts e x.
Proof.
  unfold accepts. split.
  - intros [rs [H P]]. apply in_app_or in H. firstorder.
  - intros [[rs [H P]]|[rs [H P]]]; exists rs; rewrite in_app_iff; auto.
Qed.

Lemma product_spec d e x :
  accepts (product d e) x <-> accepts d x /\ accepts e x.
Proof.
  unfold accepts, product. split.
  - intros [rs [H P]]. apply in_flat_map in H. destruct H as [u [Hu H]].
    apply in_map_iff in H. destruct H as [v [<- Hv]].
    apply Forall_app in P. split; [exists u|exists v]; tauto.
  - intros [[u [Hu Pu]] [v [Hv Pv]]]. exists (u ++ v). split.
    + apply in_flat_map. exists u. split; [assumption|now apply in_map].
    + now apply Forall_app.
Qed.

Lemma constant_spec b x :
  accepts (if b : bool then [[]] else []) x <-> b = true.
Proof.
  destruct b; simpl.
  - split; [auto|intros; exists []; simpl; auto].
  - split; [intros [? [[] _]]|discriminate].
Qed.

Lemma distribute_spec rho x f :
  admissible f = true -> forall neg,
  accepts (distribute neg f) x <-> xorb neg (eval rho x f) = true.
Proof.
  induction f; intro H; intros [|]; cbn [admissible distribute eval negb] in H |- *.
  - apply constant_spec.
  - apply constant_spec.
  - rewrite singleton_spec, complement_spec. unfold holds.
    rewrite <- Z.leb_le. destruct (dot (fst r) x <=? snd r); simpl; intuition discriminate.
  - rewrite singleton_spec. unfold holds.
    rewrite <- Z.leb_le. now destruct (dot (fst r) x <=? snd r).
  - apply andb_true_iff in H as [A B].
    rewrite union_spec, (IHf1 A), (IHf2 B).
    destruct (eval rho x f1), (eval rho x f2); simpl; intuition discriminate.
  - apply andb_true_iff in H as [A B].
    rewrite product_spec, (IHf1 A), (IHf2 B).
    destruct (eval rho x f1), (eval rho x f2); simpl; intuition discriminate.
  - apply andb_true_iff in H as [A B].
    rewrite product_spec, (IHf1 A), (IHf2 B).
    destruct (eval rho x f1), (eval rho x f2); simpl; intuition discriminate.
  - apply andb_true_iff in H as [A B].
    rewrite union_spec, (IHf1 A), (IHf2 B).
    destruct (eval rho x f1), (eval rho x f2); simpl; intuition discriminate.
  - rewrite (IHf H). now destruct (eval rho x f).
  - rewrite (IHf H). now destruct (eval rho x f).
  - discriminate.
  - discriminate.
Qed.

Theorem compile_spec f d : compile f = Some d ->
  forall rho x, accepts d x <-> eval rho x f = true.
Proof.
  unfold compile. destruct (admissible f) eqn:H; [|discriminate].
  intros E rho x. inversion E; subst. rewrite (distribute_spec rho x f H).
  now destruct (eval rho x f).
Qed.

(* The bound concerns the number of conjunctions, independently of any
   bound on integer assignments. It applies to either polarity. *)
Fixpoint nodes (f : formula) : nat :=
  match f with
  | And a b | Or a b => S (nodes a + nodes b)
  | Not a => S (nodes a)
  | _ => 1%nat
  end.

Lemma product_size a b :
  length (product a b) = (length a * length b)%nat.
Proof.
  unfold product. induction a as [|r a IH]; simpl; [reflexivity|].
  now rewrite length_app, length_map, IH.
Qed.

Theorem finite_distribution f :
  forall neg, (length (distribute neg f) <= 2 ^ nodes f)%nat.
Proof.
  induction f; intros [|]; cbn [distribute nodes].
  - destruct b; simpl; lia.
  - destruct b; simpl; lia.
  - simpl; lia.
  - simpl; lia.
  - rewrite length_app, Nat.pow_succ_r', Nat.pow_add_r.
    pose proof (IHf1 true). pose proof (IHf2 true).
    pose proof (Nat.pow_nonzero 2 (nodes f1) ltac:(lia)).
    pose proof (Nat.pow_nonzero 2 (nodes f2) ltac:(lia)). nia.
  - rewrite product_size, Nat.pow_succ_r', Nat.pow_add_r.
    pose proof (IHf1 false). pose proof (IHf2 false). nia.
  - rewrite product_size, Nat.pow_succ_r', Nat.pow_add_r.
    pose proof (IHf1 true). pose proof (IHf2 true). nia.
  - rewrite length_app, Nat.pow_succ_r', Nat.pow_add_r.
    pose proof (IHf1 false). pose proof (IHf2 false).
    pose proof (Nat.pow_nonzero 2 (nodes f1) ltac:(lia)).
    pose proof (Nat.pow_nonzero 2 (nodes f2) ltac:(lia)). nia.
  - rewrite Nat.pow_succ_r'. pose proof (IHf (negb true)). lia.
  - rewrite Nat.pow_succ_r'. pose proof (IHf (negb false)). lia.
  - simpl; lia.
  - simpl; lia.
Qed.

Theorem compile_boundary f :
  admissible f = true <->
  exists d, compile f = Some d /\ (length d <= 2 ^ nodes f)%nat.
Proof.
  unfold compile. destruct (admissible f).
  - split; [intro; eexists; split; [reflexivity|apply finite_distribution]|auto].
  - split; [discriminate|intros [? [H _]]; discriminate].
Qed.

Definition solve_dnf (d : dnf) : bool := existsb AffineDecision.decide d.

Theorem solve_dnf_spec d : solve_dnf d = true <-> exists x, accepts d x.
Proof.
  unfold solve_dnf, accepts. rewrite existsb_exists. split.
  - intros [rs [H S]]. apply AffineDecision.decide_spec in S as [x P].
    exists x, rs. auto.
  - intros [x [rs [H P]]]. exists rs. split; [assumption|].
    apply AffineDecision.decide_spec. now exists x.
Qed.

Definition run f := option_map solve_dnf (compile f).

Theorem run_reject f : run f = None <-> exists i, In i (residuals f).
Proof.
  rewrite <- rejection_spec. unfold run, compile.
  destruct (admissible f); simpl; intuition discriminate.
Qed.

Theorem run_total f : admissible f = true <-> exists b, run f = Some b.
Proof.
  unfold run, compile. destruct (admissible f); simpl.
  - split; [intro; eexists; reflexivity|auto].
  - split; [discriminate|intros [? H]; discriminate].
Qed.

Theorem run_spec f b : run f = Some b ->
  forall rho, b = true <-> exists x, eval rho x f = true.
Proof.
  unfold run. destruct (compile f) as [d|] eqn:E; simpl; [|discriminate].
  intros H rho. inversion H; subst. rewrite solve_dnf_spec.
  split; intros [x P]; exists x; now apply (compile_spec _ _ E rho).
Qed.

Theorem run_yes f rho :
  run f = Some true <-> admissible f = true /\ exists x, eval rho x f = true.
Proof.
  split.
  - intro H. split; [apply run_total; now exists true|].
    apply (run_spec _ _ H rho). reflexivity.
  - intros [A H]. apply run_total in A as [b E].
    apply (run_spec _ _ E rho) in H. now subst.
Qed.

Theorem run_no f rho :
  run f = Some false <-> admissible f = true /\ ~ exists x, eval rho x f = true.
Proof.
  split.
  - intro H. split; [apply run_total; now exists false|].
    rewrite <- (run_spec _ _ H rho). discriminate.
  - intros [A H]. apply run_total in A as [b E].
    rewrite <- (run_spec _ _ E rho), not_true_iff_false in H. now subst.
Qed.

(* One path fixes one entry. The two copies of its exit alternatives
   already use separate coordinates for local witnesses. Both refer to
   the same entry coordinates. Filters and comparisons can depend on
   which alternatives supply the observations. *)
Record alternative := {
  (* A position in the observation table, distinct even when guards
     coincide. Its value never counts as an observable difference. *)
  observation_slot : nat;
  left_guard : formula;
  right_guard : formula
}.

Record path := {
  entry_guard : formula;
  exits : list alternative
}.

Inductive query :=
| Entry
| Member (filter : alternative -> formula)
| Two (apart : alternative -> alternative -> formula).

Definition choose {A : Type} (xs : list A) (f : A -> formula) :=
  fold_right (fun a rest => Or (f a) rest) (Constant false) xs.

Lemma choose_eval {A} (xs : list A) f rho x :
  eval rho x (choose xs f) = true <->
  exists a, In a xs /\ eval rho x (f a) = true.
Proof.
  induction xs as [|a xs IH].
  - simpl. split; [discriminate|intros [? [[] _]]].
  - unfold choose in *. cbn [fold_right eval].
    rewrite orb_true_iff, IH. simpl. split.
    + intros [H|[b [Hb H]]]; [exists a|exists b]; auto.
    + intros [b [[<-|Hb] H]]; [auto|right; now exists b].
Qed.

Lemma choose_admissible {A} (xs : list A) f :
  admissible (choose xs f) = true <->
  forall a, In a xs -> admissible (f a) = true.
Proof.
  induction xs as [|a xs IH].
  - simpl. tauto.
  - unfold choose in *. cbn [fold_right admissible].
    rewrite andb_true_iff, IH. simpl. split.
    + intros [H K] b [<-|Hb]; auto.
    + intro H. split; [apply H; now left|intros; apply H; now right].
Qed.

Definition selection (p : path) (q : query) :=
  match q with
  | Entry => Constant true
  | Member filter =>
      choose (exits p) (fun a => And (left_guard a) (filter a))
  | Two apart =>
      choose (exits p) (fun a =>
        choose (exits p) (fun b =>
          And (left_guard a) (And (right_guard b) (apart a b))))
  end.

Definition query_formula ps q :=
  choose ps (fun p => And (entry_guard p) (selection p q)).

Definition selected rho x p q : Prop :=
  match q with
  | Entry => True
  | Member filter => exists a, In a (exits p) /\
      eval rho x (left_guard a) = true /\ eval rho x (filter a) = true
  | Two apart => exists a b, In a (exits p) /\ In b (exits p) /\
      eval rho x (left_guard a) = true /\ eval rho x (right_guard b) = true /\
      eval rho x (apart a b) = true
  end.

Definition feasible rho ps q :=
  exists x p, In p ps /\ eval rho x (entry_guard p) = true /\ selected rho x p q.

Definition supported ps q :=
  forall p, In p ps -> admissible (entry_guard p) = true /\
  match q with
  | Entry => True
  | Member filter => forall a, In a (exits p) ->
      admissible (left_guard a) = true /\ admissible (filter a) = true
  | Two apart => forall a b, In a (exits p) -> In b (exits p) ->
      admissible (left_guard a) = true /\ admissible (right_guard b) = true /\
      admissible (apart a b) = true
  end.

Theorem query_admission ps q :
  admissible (query_formula ps q) = true <-> supported ps q.
Proof.
  unfold supported, query_formula. rewrite choose_admissible.
  destruct q; cbn [admissible selection].
  - setoid_rewrite andb_true_iff. firstorder.
  - setoid_rewrite andb_true_iff. setoid_rewrite choose_admissible.
    cbn [admissible]. now setoid_rewrite andb_true_iff.
  - setoid_rewrite andb_true_iff. repeat setoid_rewrite choose_admissible.
    cbn [admissible]. repeat setoid_rewrite andb_true_iff. firstorder.
Qed.

(* A separate admission test for the entry can be shared by every query.
   This remains true for paths without any exit alternative. *)
Theorem joint_admission ps q :
  admissible (query_formula ps Entry) && admissible (query_formula ps q) =
  admissible (query_formula ps q).
Proof.
  destruct (admissible (query_formula ps q)) eqn:E; [|apply andb_false_r].
  rewrite andb_true_r. apply query_admission in E. apply query_admission.
  intros p Hp. split; [exact (proj1 (E p Hp))|exact I].
Qed.

Theorem query_semantics rho ps q :
  (exists x, eval rho x (query_formula ps q) = true) <-> feasible rho ps q.
Proof.
  unfold feasible, query_formula. setoid_rewrite choose_eval.
  destruct q; cbn [eval selected selection].
  - setoid_rewrite andb_true_iff. firstorder.
  - setoid_rewrite andb_true_iff. setoid_rewrite choose_eval.
    cbn [eval]. now setoid_rewrite andb_true_iff.
  - setoid_rewrite andb_true_iff. repeat setoid_rewrite choose_eval.
    cbn [eval]. repeat setoid_rewrite andb_true_iff.
    split.
    + intros [x [p [Hp [E [a [Ha [b [Hb P]]]]]]]].
      exists x,p. repeat split; auto. exists a,b. auto.
    + intros [x [p [Hp [E [a [b [Ha [Hb P]]]]]]]].
      exists x,p. repeat split; auto. exists a. split; [auto|now exists b].
Qed.

Definition answer ps q := run (query_formula ps q).

Theorem decision_total ps q :
  supported ps q <-> exists b, answer ps q = Some b.
Proof. unfold answer. now rewrite <- query_admission, run_total. Qed.

Theorem decision_rejected ps q : answer ps q = None <-> ~ supported ps q.
Proof.
  rewrite decision_total. destruct (answer ps q) as [b|].
  - split; [discriminate|intro H; exfalso; apply H; now exists b].
  - split; [intros _ [? H]; discriminate|auto].
Qed.

Theorem decision_positive rho ps q :
  answer ps q = Some true <-> supported ps q /\ feasible rho ps q.
Proof.
  unfold answer. now rewrite (run_yes _ rho), query_admission, query_semantics.
Qed.

Theorem decision_negative rho ps q :
  answer ps q = Some false <-> supported ps q /\ ~ feasible rho ps q.
Proof.
  unfold answer. now rewrite (run_no _ rho), query_admission, query_semantics.
Qed.

(* A negative membership or pair test requires a feasible entry. The
   syntax test is done before asking either satisfiability question. *)
Inductive verdict := Outside | Invalid | Found | Excluded.

Definition classify ps q :=
  if admissible (query_formula ps q) then
    match answer ps Entry with
    | None => Outside
    | Some false => Invalid
    | Some true =>
        match answer ps q with
        | None => Outside
        | Some true => Found
        | Some false => Excluded
        end
    end
  else Outside.

Theorem classify_spec rho ps q :
  (classify ps q = Outside <-> ~ supported ps q) /\
  (classify ps q = Invalid <-> supported ps q /\ ~ feasible rho ps Entry) /\
  (classify ps q = Found <-> supported ps q /\ feasible rho ps q) /\
  (classify ps q = Excluded <-> supported ps q /\
     feasible rho ps Entry /\ ~ feasible rho ps q).
Proof.
  assert (requires : feasible rho ps q -> feasible rho ps Entry).
  { intros [x [p [H [E _]]]]. exists x, p. repeat split; assumption. }
  unfold classify. destruct (admissible (query_formula ps q)) eqn:A.
  - apply query_admission in A.
    assert (B : supported ps Entry).
    { intros p Hp. split; [exact (proj1 (A p Hp)) | exact I]. }
    destruct (proj1 (decision_total _ _) B) as [[|] E]; rewrite E.
    + apply (decision_positive rho) in E.
      destruct (proj1 (decision_total _ _) A) as [[|] R]; rewrite R.
      * apply (decision_positive rho) in R. intuition discriminate.
      * apply (decision_negative rho) in R. intuition discriminate.
    + apply (decision_negative rho) in E. intuition discriminate.
  - assert (~ supported ps q) by (rewrite <- query_admission, A; discriminate).
    intuition discriminate.
Qed.

(* Integer terms in the eliminators are affine forms over the same
   coordinates as rows. Different coefficient lengths use zero padding. *)
Record linear := { coefficients : list Z; offset : Z }.
Definition value (a : linear) x := dot (coefficients a) x + offset a.

Fixpoint plus_vec (a b : list Z) : list Z :=
  match a, b with
  | [], _ => b
  | _, [] => a
  | v :: vs, w :: ws => v + w :: plus_vec vs ws
  end.

Definition add a b := Build_linear
  (plus_vec (coefficients a) (coefficients b)) (offset a + offset b).
Definition scale k a := Build_linear
  (map (Z.mul k) (coefficients a)) (k * offset a).
Definition literal k := Build_linear [] k.
Definition nonpositive a := Le (coefficients a, -offset a).
Definition zero a := And (nonpositive a) (nonpositive (scale (-1) a)).

Lemma dot_plus a b x : dot (plus_vec a b) x = dot a x + dot b x.
Proof.
  revert b x. induction a; intros [|w ws] [|v vs]; simpl; try ring.
  rewrite IHa. ring.
Qed.

Lemma value_add a b x : value (add a b) x = value a x + value b x.
Proof. unfold value, add. simpl. rewrite dot_plus. ring. Qed.

Lemma value_scale k a x : value (scale k a) x = k * value a x.
Proof.
  assert (H : forall u v, dot (map (Z.mul k) u) v = k * dot u v).
  { intro u. induction u; intros [|w ws]; simpl; try ring. rewrite IHu. ring. }
  unfold value, scale. simpl. rewrite H. ring.
Qed.

Lemma nonpositive_spec rho x a :
  eval rho x (nonpositive a) = true <-> value a x <= 0.
Proof. simpl. unfold value. rewrite Z.leb_le. lia. Qed.

Lemma zero_spec rho x a : eval rho x (zero a) = true <-> value a x = 0.
Proof.
  unfold zero. cbn [eval]. rewrite andb_true_iff.
  change (eval rho x (nonpositive a) = true /\
          eval rho x (nonpositive (scale (-1) a)) = true <-> value a x = 0).
  rewrite !nonpositive_spec, value_scale. lia.
Qed.

Definition ite guard a b :=
  Or (And guard a) (And (Not guard) b).

Lemma ite_spec rho x guard a b :
  eval rho x (ite guard a b) =
  (if eval rho x guard then eval rho x a else eval rho x b).
Proof. simpl. destruct (eval rho x guard), (eval rho x a); reflexivity. Qed.

Definition if_graph guard a b out :=
  ite guard (zero (add out (scale (-1) a))) (zero (add out (scale (-1) b))).

Theorem if_graph_spec rho x guard a b out :
  eval rho x (if_graph guard a b out) = true <->
  value out x = (if eval rho x guard then value a x else value b x).
Proof.
  unfold if_graph. rewrite ite_spec. destruct (eval rho x guard);
    rewrite zero_spec, value_add, value_scale; lia.
Qed.

Theorem if_graph_admission guard a b out :
  admissible (if_graph guard a b out) = admissible guard.
Proof. simpl. now destruct (admissible guard). Qed.

(* Euclidean division, including negative dividends. The constant divisor
   must be positive. The inequalities force a unique quotient and remainder. *)
Definition divmod_graph a d q r :=
  And (zero (add a (add (scale (-d) q) (scale (-1) r))))
    (And (nonpositive (scale (-1) r))
         (nonpositive (add r (literal (1-d))))).

Theorem divmod_graph_admission a d q r :
  admissible (divmod_graph a d q r) = true.
Proof. reflexivity. Qed.

Theorem divmod_graph_spec rho x a d q r : 0 < d ->
  (eval rho x (divmod_graph a d q r) = true <->
    value q x = value a x / d /\ value r x = value a x mod d).
Proof.
  intro Hd. unfold divmod_graph. cbn [eval]. rewrite !andb_true_iff.
  rewrite zero_spec, !nonpositive_spec, !value_add, !value_scale.
  replace (value (literal (1-d)) x) with (1-d) by reflexivity.
  split.
  - intros [E [L U]]. split.
    + apply Z.div_unique with (r := value r x); [left|]; lia.
    + apply Z.mod_unique with (q := value q x); [left|]; lia.
  - intros [-> ->].
    pose proof (Z.div_mod (value a x) d ltac:(lia)).
    pose proof (Z.mod_pos_bound (value a x) d Hd). lia.
Qed.

Theorem eliminate_divmod (a d : Z) (P : Z -> Z -> Prop) : 0 < d ->
  (P (a / d) (a mod d) <->
    exists q r, a = d*q + r /\ 0 <= r < d /\ P q r).
Proof.
  intro Hd. split.
  - intro H. exists (a/d), (a mod d). split.
    + apply Z.div_mod. lia.
    + split; [now apply Z.mod_pos_bound|exact H].
  - intros [q [r [E [R H]]]].
    now rewrite <- (Z.div_unique a d q r (or_introl R) E),
                <- (Z.mod_unique a d q r (or_introl R) E).
Qed.
