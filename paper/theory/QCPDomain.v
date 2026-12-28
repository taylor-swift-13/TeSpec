From Coq Require Import List Bool ZArith Lia.
Require Import AffineDecision DecisionCore QCPTranslation.
Import ListNotations.
Local Open Scope Z_scope.

(* Specializing a row consumes exactly the fixed input coordinates.
   Coordinates beyond a short coefficient vector contribute zero. *)
Definition specialize_row (xs : list Z) (r : row) : row :=
  (skipn (length xs) (fst r), snd r - dot (fst r) xs).

Lemma split_dot a xs ys :
  dot a (xs ++ ys) = dot a xs + dot (skipn (length xs) a) ys.
Proof.
  revert a. induction xs as [|x xs IH]; intros [|z a]; simpl; try reflexivity.
  rewrite IH. ring.
Qed.

Lemma specialize_row_spec xs r ys :
  holds (specialize_row xs r) ys <-> holds r (xs ++ ys).
Proof.
  unfold holds, specialize_row. cbn [fst snd]. rewrite split_dot. lia.
Qed.

Fixpoint specialize (xs : list Z) (f : formula) : formula :=
  match f with
  | Constant b => Constant b
  | Le r => Le (specialize_row xs r)
  | And a b => And (specialize xs a) (specialize xs b)
  | Or a b => Or (specialize xs a) (specialize xs b)
  | Not a => Not (specialize xs a)
  | Residual i => Residual i
  end.

Lemma specialize_closed xs f : admissible (specialize xs f) = admissible f.
Proof. induction f; simpl; congruence. Qed.

Theorem specialize_spec rho xs ys f : admissible f = true ->
  eval rho ys (specialize xs f) = eval rho (xs ++ ys) f.
Proof.
  induction f; cbn [admissible specialize eval]; intro H.
  - reflexivity.
  - apply Bool.eq_true_iff_eq. rewrite !Z.leb_le. apply specialize_row_spec.
  - apply andb_true_iff in H as [A B]. now rewrite IHf1, IHf2.
  - apply andb_true_iff in H as [A B]. now rewrite IHf1, IHf2.
  - now rewrite IHf.
  - discriminate.
Qed.

(* The two directions of fixed-prefix elimination use the same row
   solver. A false answer excludes every completion, not just one model. *)
Theorem specialized_decision rho xs f : admissible f = true ->
  (run (specialize xs f) = Some true <->
    exists ys, eval rho (xs ++ ys) f = true) /\
  (run (specialize xs f) = Some false <->
    ~ exists ys, eval rho (xs ++ ys) f = true).
Proof.
  intro H. rewrite (run_yes _ rho), (run_no _ rho), specialize_closed.
  assert (E : (exists ys, eval rho ys (specialize xs f) = true) <->
              exists ys, eval rho (xs ++ ys) f = true).
  { split; intros [y Y]; exists y; now rewrite (specialize_spec rho xs y f H) in *. }
  tauto.
Qed.

Lemma push_append {n} (v : values n) xs ys :
  push v (xs ++ ys) = push v xs ++ ys.
Proof.
  revert v. induction n; intro v; simpl; [reflexivity|]. now rewrite IHn.
Qed.

Lemma push_length {n} (v : values n) xs :
  length (push v xs) = (n + length xs)%nat.
Proof. revert v. induction n; intro v; simpl; [reflexivity|now rewrite IHn]. Qed.

Lemma recover_slots {n} (v : values n) xs :
  (n <= length xs)%nat ->
  (forall i, v i = nth (index i) xs 0) ->
  push v (skipn n xs) = xs.
Proof.
  revert v xs. induction n; intros v xs N R; [reflexivity|].
  destruct xs as [|x xs]; [simpl in N; lia|].
  cbn [push skipn]. f_equal.
  - exact (R First).
  - apply IHn; [simpl in N; lia|]. intro i. exact (R (Next i)).
Qed.

Section Domain.
  Context {Op : Type} (ops : operations Op).
  Context {na nw np nq : nat}.
  Variable bs : list (binding na nw).
  Variable c : @contract Op na nw np nq.

  (* No output field belongs to an input. The before telescope contains
     all witnesses of the chosen Require alternative. *)
  Record input := Input {
    args : values na;
    with_values : values nw;
    initial : values np
  }.

  Definition world i := Build_state na nw np nq (args i) (with_values i) (initial i).
  Definition base i := world i (fun _ => 0) (fun _ => 0).
  Definition enabled i :=
    Forall (matches na nw np nq (base i)) bs /\
    exists a, In a (requires na nw np nq c) /\
      models ops na nw np nq (base i) (initial i) a.
  Definition returns i (out : values (S nq)) :=
    exists b, In b (ensures na nw np nq c) /\
      models ops na nw np nq (base i) out b.
  Definition empty_fiber i := enabled i /\ ~ exists out, returns i out.
  Definition defect := exists i, empty_fiber i.

  Definition prefix i := push (args i) (push (with_values i) (push (initial i) [])).
  Definition width := (na + nw + np)%nat.
  Definition read_input xs := Input
    (fun i => nth (arg_at na i) xs 0)
    (fun i => nth (with_at na nw i) xs 0)
    (fun i => nth (pre_at na nw np i) xs 0).

  Lemma prefix_size i : length (prefix i) = width.
  Proof. unfold prefix, width. rewrite !push_length. simpl. lia. Qed.

  Lemma prefix_read xs : length xs = width -> prefix (read_input xs) = xs.
  Proof.
    intro Len. unfold width in Len.
    assert (H : skipn np (skipn nw (skipn na xs)) = []).
    { apply length_zero_iff_nil. rewrite !length_skipn. lia. }
    unfold prefix. rewrite <- H.
    rewrite recover_slots; [|rewrite !length_skipn; lia|].
    2: { intro i. rewrite !nth_skipn. reflexivity. }
    rewrite recover_slots; [|rewrite length_skipn; lia|].
    2: { intro i. rewrite nth_skipn. reflexivity. }
    apply recover_slots; [lia|reflexivity].
  Qed.

  Definition agrees i xs :=
    (forall j, nth (arg_at na j) xs 0 = args i j) /\
    (forall j, nth (with_at na nw j) xs 0 = with_values i j) /\
    (forall j, nth (pre_at na nw np j) xs 0 = initial i j).

  Lemma read_agrees xs : agrees (read_input xs) xs.
  Proof. repeat split; intros; reflexivity. Qed.

  Lemma prefix_append i ys :
    prefix i ++ ys = push (args i) (push (with_values i) (push (initial i) ys)).
  Proof. unfold prefix. now rewrite <- !push_append. Qed.

  Lemma prefix_agrees i ys : agrees i (prefix i ++ ys).
  Proof.
    rewrite prefix_append. unfold agrees, arg_at, with_at, pre_at.
    repeat split; intro j; repeat rewrite skip_push; apply read_push.
  Qed.

  Lemma prefix_alone i : agrees i (prefix i).
  Proof. rewrite <- (app_nil_r (prefix i)); apply prefix_agrees. Qed.

  Definition remaining xs (j : slot (S nq)) := nth (right_at na nw np nq j) xs 0.

  Lemma extension i xs out : agrees i xs ->
    (forall j, nth (left_at na nw np nq j) xs 0 = out j) ->
    represents na nw np nq (world i out (remaining xs)) xs.
  Proof. intros [A [W P]] O. repeat split; auto. Qed.

  (* A source assertion depends on the common input and its explicit local
     telescope. Other copies of output coordinates cannot affect it. *)
  Lemma models_world i l r {n} (v : values n) (a : @assertion Op na nw n) :
    models ops na nw np nq (world i l r) v a <->
    models ops na nw np nq (base i) v a.
  Proof.
    assert (T : forall t, denote na nw np nq (world i l r) v t =
                          denote na nw np nq (base i) v t).
    { induction t; cbn [denote base world arguments logical]; congruence. }
    assert (P : forall p, satisfies na nw np nq (world i l r) v p <->
                          satisfies na nw np nq (base i) v p).
    { induction p; cbn [satisfies]; try rewrite !T; tauto. }
    unfold models, payload. rewrite P, (map_ext _ _ T). reflexivity.
  Qed.

  Definition entry_formula := query_formula (paths ops na nw np nq bs c) Entry.

  (* One disjunction over the entire postcondition. Negating an individual
     alternative instead would permit another alternative to supply an exit. *)
  Definition exit_formula :=
    choose (ensures na nw np nq c) (lower_assertion ops na nw (left_at na nw np nq)).

  Lemma entry_admissible : admissible entry_formula = true.
  Proof.
    apply query_admission. exact (translation_closed ops na nw np nq bs c CheckEntry).
  Qed.

  Lemma exit_admissible : admissible exit_formula = true.
  Proof. apply choose_admissible. intros. apply lower_assertion_closed. Qed.

  Lemma entry_guard_spec i xs rho a : agrees i xs ->
    eval rho xs (entry_guard (lower_path ops na nw np nq bs c a)) = true <->
    Forall (matches na nw np nq (base i)) bs /\
    models ops na nw np nq (base i) (initial i) a.
  Proof.
    intro A.
    pose (l := fun j => nth (left_at na nw np nq j) xs 0).
    pose proof (extension i xs l A (fun _ => eq_refl)) as R.
    pose proof (proj2 (proj2 A)) as P.
    cbn [entry_guard lower_path eval].
    rewrite andb_true_iff, (lower_bindings_correct na nw np nq _ xs R),
      (lower_assertion_correct ops na nw np nq _ xs R rho _ _ P), models_world.
    rewrite !Forall_forall. split; intros [B M]; split; try exact M;
      intros b Hb; specialize (B b Hb); destruct b; exact B.
  Qed.

  Theorem entry_spec i xs rho : agrees i xs ->
    (eval rho xs entry_formula = true <-> enabled i).
  Proof.
    intro A. unfold entry_formula, query_formula, paths. rewrite choose_eval.
    split.
    - intros [p [Hp H]]. apply in_map_iff in Hp as [a [<- Ha]].
      cbn [eval selection] in H. rewrite andb_true_r, (entry_guard_spec i xs rho a A) in H.
      split; [apply H|exists a; tauto].
    - intros [B [a [Ha M]]]. exists (lower_path ops na nw np nq bs c a).
      split; [now apply in_map|]. cbn [eval selection].
      rewrite andb_true_r, (entry_guard_spec i xs rho a A). tauto.
  Qed.

  Theorem exit_spec i (out : values (S nq)) ys rho :
    (forall j, nth (index j) ys 0 = out j) ->
    (eval rho (prefix i ++ ys) exit_formula = true <-> returns i out).
  Proof.
    intro O.
    assert (L : forall j, nth (left_at na nw np nq j) (prefix i ++ ys) 0 = out j).
    { intro j. rewrite prefix_append. unfold left_at.
      repeat rewrite skip_push. apply O. }
    pose proof (extension i _ out (prefix_agrees i ys) L) as R.
    unfold exit_formula, returns. rewrite choose_eval.
    split; intros [b [B M]]; exists b; split; [exact B| |exact B|].
    - rewrite (lower_assertion_correct ops na nw np nq _ _ R rho _ _ L),
        models_world in M. exact M.
    - rewrite (lower_assertion_correct ops na nw np nq _ _ R rho _ _ L),
        models_world. exact M.
  Qed.

  (* The affine decision procedure ranges over arbitrary integer vectors.
     Every satisfying suffix has a representative with exactly one result
     and nq local witnesses. There is no second output or second input. *)
  Theorem exits_iff i rho :
    (exists ys, eval rho (prefix i ++ ys) exit_formula = true) <->
    exists out, returns i out.
  Proof.
    split.
    - intros [ys H]. exists (fun j => nth (index j) ys 0).
      apply (exit_spec i _ ys rho (fun _ => eq_refl)). exact H.
    - intros [out H]. exists (push out []).
      apply (exit_spec i out _ rho (fun j => read_push j out [])). exact H.
  Qed.

  Theorem exact_exits_iff i rho :
    (exists ys, length ys = S nq /\ eval rho (prefix i ++ ys) exit_formula = true) <->
    exists out, returns i out.
  Proof.
    split.
    - intros [ys [_ H]]. apply (exits_iff i rho). now exists ys.
    - intros [out H]. exists (push out []). split.
      + rewrite push_length. simpl. lia.
      + apply (exit_spec i out _ rho (fun j => read_push j out [])). exact H.
  Qed.

  Definition quantified_defect rho :=
    exists xs, length xs = width /\ eval rho xs entry_formula = true /\
      ~ exists ys, length ys = S nq /\ eval rho (xs ++ ys) exit_formula = true.

  Theorem quantified_correct rho : quantified_defect rho <-> defect.
  Proof.
    split.
    - intros [xs [N [D F]]]. exists (read_input xs). unfold empty_fiber.
      rewrite <- (entry_spec _ xs rho (read_agrees xs)),
        <- (exact_exits_iff _ rho), (prefix_read _ N). tauto.
    - intros [i [D F]]. exists (prefix i). split; [apply prefix_size|].
      rewrite (entry_spec _ _ rho (prefix_alone i)), exact_exits_iff. tauto.
  Qed.

  (* Recheck a concrete assignment independently of any projected formula.
     Outside rejects malformed input lengths. Invalid means the input fails
     the precondition. Only Excluded certifies a domain defect. *)
  Definition recheck xs :=
    if Nat.eqb (length xs) width then
      if eval (fun _ _ => false) xs entry_formula then
        match run (specialize xs exit_formula) with
        | Some true => Found
        | Some false => Excluded
        | None => Outside
        end
      else Invalid
    else Outside.

  Theorem recheck_spec i :
    recheck (prefix i) <> Outside /\
    (recheck (prefix i) = Invalid <-> ~ enabled i) /\
    (recheck (prefix i) = Found <-> enabled i /\ exists out, returns i out) /\
    (recheck (prefix i) = Excluded <-> empty_fiber i).
  Proof.
    pose (rho := (fun _ _ => false) : interpretation).
    pose proof (entry_spec _ _ rho (prefix_alone i)) as D.
    pose proof (specialized_decision rho (prefix i) _ exit_admissible) as E.
    rewrite exits_iff in E.
    assert (C : admissible (specialize (prefix i) exit_formula) = true).
    { rewrite specialize_closed. exact exit_admissible. }
    apply run_total in C as [b S].
    unfold recheck, empty_fiber. rewrite prefix_size, Nat.eqb_refl, S.
    rewrite S in E. fold rho. destruct b, (eval rho (prefix i) entry_formula);
      intuition discriminate.
  Qed.

  Theorem recheck_excluded xs :
    recheck xs = Excluded <-> length xs = width /\ empty_fiber (read_input xs).
  Proof.
    destruct (Nat.eq_dec (length xs) width) as [N|N].
    - pose proof (proj2 (proj2 (proj2 (recheck_spec (read_input xs))))) as H.
      rewrite (prefix_read _ N) in H. tauto.
    - unfold recheck. rewrite (proj2 (Nat.eqb_neq _ _) N).
      split; [discriminate|tauto].
  Qed.

  Theorem defect_recheck : defect <-> exists xs, recheck xs = Excluded.
  Proof.
    split.
    - intros [i H]. exists (prefix i). apply recheck_spec. exact H.
    - intros [xs H]. apply recheck_excluded in H. exists (read_input xs). tauto.
  Qed.

  (* The solver may pad an assignment with zeros or return extra columns.
     Projection compares just the common prefix, even for such assignments.
     Precision on infeasible entries is unnecessary. *)
  Definition projects rho p :=
    forall xs, eval rho xs entry_formula = true ->
      (eval rho xs p = true <->
       exists ys, length ys = S nq /\
         eval rho (prefix (read_input xs) ++ ys) exit_formula = true).

  Theorem projection_criterion rho p :
    projects rho p <->
    forall xs, eval rho xs entry_formula = true ->
      (eval rho xs p = true <-> recheck (prefix (read_input xs)) = Found).
  Proof.
    unfold projects. split; intros H xs D; specialize (H xs D).
    all: pose proof (proj1 (entry_spec _ _ rho (read_agrees xs)) D) as A;
      pose proof (recheck_spec (read_input xs)) as R;
      rewrite exact_exits_iff in *; tauto.
  Qed.

  Definition projected p := And entry_formula (Not p).

  Theorem projected_witness rho p : projects rho p ->
    forall xs, eval rho xs (projected p) = true <->
               recheck (prefix (read_input xs)) = Excluded.
  Proof.
    intros H xs. unfold projected. cbn [eval].
    rewrite andb_true_iff, negb_true_iff, <- not_true_iff_false.
    rewrite (proj2 (proj2 (proj2 (recheck_spec _)))). unfold empty_fiber.
    rewrite <- (entry_spec _ _ rho (read_agrees xs)).
    destruct (eval rho xs entry_formula) eqn:D; [|intuition discriminate].
    specialize (H xs D). rewrite exact_exits_iff in H. tauto.
  Qed.

  Theorem projection_decision rho p : admissible p = true -> projects rho p ->
    (run (projected p) = Some true <-> defect) /\
    (run (projected p) = Some false <-> ~ defect).
  Proof.
    intros C H.
    assert (E : (exists xs, eval rho xs (projected p) = true) <-> defect).
    { rewrite defect_recheck. split.
      - intros [xs D]. apply (projected_witness rho p H) in D. eauto.
      - intros [xs X]. exists xs. rewrite (projected_witness rho p H).
        pose proof (proj1 (recheck_excluded _) X) as [N _].
        now rewrite (prefix_read _ N). }
    rewrite (run_yes _ rho), (run_no _ rho), E.
    unfold projected. cbn [admissible]. rewrite entry_admissible, C. simpl. tauto.
  Qed.

  (* Finite search bounds only the inputs. The postcondition in each
     recheck still ranges over all integers, including local witnesses. *)
  Definition excluded xs :=
    match recheck xs with Excluded => true | _ => false end.

  Definition scan (candidates : list (list Z)) :=
    existsb excluded candidates.

  Theorem scan_correct candidates : scan candidates = true <->
    exists i, In (prefix i) candidates /\ empty_fiber i.
  Proof.
    unfold scan. rewrite existsb_exists.
    assert (E : forall xs, excluded xs = true <-> recheck xs = Excluded).
    { intro xs. unfold excluded. destruct (recheck xs); intuition discriminate. }
    split.
    - intros [xs [H X]]. rewrite E, recheck_excluded in X.
      destruct X as [N F]. exists (read_input xs). now rewrite (prefix_read _ N).
    - intros [i [H F]]. exists (prefix i). rewrite E. split; [exact H|].
      apply recheck_spec. exact F.
  Qed.

  Fixpoint vectors (alphabet : list Z) (n : nat) : list (list Z) :=
    match n with
    | O => [[]]
    | S k => flat_map (fun x => map (cons x) (vectors alphabet k)) alphabet
    end.

  Lemma vectors_spec alphabet n xs :
    In xs (vectors alphabet n) <->
    length xs = n /\ Forall (fun x => In x alphabet) xs.
  Proof.
    revert xs. induction n as [|n IH]; intros xs.
    - destruct xs; simpl.
      + split; [split; constructor|auto].
      + intuition discriminate.
    - cbn [vectors]. rewrite in_flat_map. split.
      + intros [x [H M]]. apply in_map_iff in M as [ys [<- V]].
        apply IH in V as [N F]. simpl. split; [congruence|now constructor].
      + destruct xs as [|x xs]; [intros [N _]; discriminate|].
        rewrite Forall_cons_iff. intros [N [H F]]. exists x. split; [exact H|].
        apply in_map, IH. split; [now injection N|exact F].
  Qed.

  Definition bounded_search alphabet := scan (vectors alphabet width).

  Theorem bounded_search_correct alphabet : bounded_search alphabet = true <->
    exists i, Forall (fun x => In x alphabet) (prefix i) /\ empty_fiber i.
  Proof.
    unfold bounded_search. rewrite scan_correct.
    split; intros [i H]; exists i; rewrite vectors_spec, prefix_size in *; tauto.
  Qed.

  Corollary bounded_decision alphabet :
    (forall i, enabled i -> Forall (fun x => In x alphabet) (prefix i)) ->
    (bounded_search alphabet = true <-> defect).
  Proof.
    intro Cover. rewrite bounded_search_correct. split.
    - intros [i [_ F]]. now exists i.
    - intros [i F]. exists i. split; [apply Cover; apply F|exact F].
  Qed.

  (* To check completeness of any proposed finite input set, ask the same
     quantifier-free solver for an enabled input outside the set. Each row
     in the set fixes shared coordinates only. *)
  Lemma index_slot n k : (k < n)%nat -> exists i : slot n, index i = k.
  Proof.
    revert k. induction n; intro k; [lia|].
    destruct k; intro L; [now exists First|].
    destruct (IHn k ltac:(lia)) as [i E]. exists (Next i). now simpl; f_equal.
  Qed.

  Lemma prefix_coordinate i xs : agrees i xs ->
    forall k, (k < width)%nat -> nth k xs 0 = nth k (prefix i) 0.
  Proof.
    intros [A [W P]] k K. unfold width in K.
    destruct (prefix_alone i) as [A' [W' P']].
    destruct (Nat.lt_ge_cases k na) as [L|L].
    - destruct (index_slot na k L) as [j E]. rewrite <- E.
      exact (eq_trans (A j) (eq_sym (A' j))).
    - destruct (Nat.lt_ge_cases k (na + nw)) as [T|T].
      + destruct (index_slot nw (k - na) ltac:(lia)) as [j E].
        replace k with (na + index j)%nat by lia.
        exact (eq_trans (W j) (eq_sym (W' j))).
      + destruct (index_slot np (k - na - nw) ltac:(lia)) as [j E].
        replace k with (na + (nw + index j))%nat by lia.
        exact (eq_trans (P j) (eq_sym (P' j))).
  Qed.

  Fixpoint vector_eq (k : nat) (ys : list Z) : formula :=
    match ys with
    | [] => Constant true
    | y :: tail => And (zero (difference (column k) (literal y))) (vector_eq (S k) tail)
    end.

  Lemma vector_eq_closed k ys : admissible (vector_eq k ys) = true.
  Proof. revert k. induction ys; intro k; simpl; auto. Qed.

  Lemma vector_eq_spec k ys xs rho : eval rho xs (vector_eq k ys) = true <->
    forall j, (j < length ys)%nat -> nth (k + j) xs 0 = nth j ys 0.
  Proof.
    revert k. induction ys as [|y ys IH]; intro k.
    - simpl. split; [intros; lia|reflexivity].
    - cbn [vector_eq eval]. rewrite andb_true_iff, IH, zero_spec.
      unfold difference. rewrite value_add, value_scale, column_correct.
      replace (value (literal y) xs) with y by reflexivity.
      split.
      + intros [Y T] [|j] L.
        * rewrite Nat.add_0_r. simpl. lia.
        * rewrite Nat.add_succ_r. apply T. simpl in L. lia.
      + intro H. split.
        * specialize (H O ltac:(simpl; lia)). rewrite Nat.add_0_r in H. simpl in H. lia.
        * intros j L. specialize (H (S j) ltac:(simpl; lia)).
          rewrite Nat.add_succ_r in H. exact H.
  Qed.

  Definition listed candidates :=
    choose candidates (fun ys =>
      And (Constant (Nat.eqb (length ys) width)) (vector_eq O ys)).

  Lemma listed_closed candidates : admissible (listed candidates) = true.
  Proof.
    apply choose_admissible. intros. cbn [admissible]. now rewrite vector_eq_closed.
  Qed.

  Lemma listed_spec candidates xs rho i : agrees i xs ->
    (eval rho xs (listed candidates) = true <-> In (prefix i) candidates).
  Proof.
    intro A. unfold listed. rewrite choose_eval. split.
    - intros [ys [H E]]. cbn [eval] in E.
      rewrite andb_true_iff, Nat.eqb_eq, vector_eq_spec in E.
      destruct E as [N C]. replace (prefix i) with ys; [exact H|].
      apply (nth_ext _ _ 0 0); [now rewrite prefix_size|].
      intros k K. rewrite <- (prefix_coordinate _ _ A k ltac:(lia)).
      symmetry. apply C. exact K.
    - intro H. exists (prefix i). split; [exact H|]. cbn [eval].
      rewrite andb_true_iff, Nat.eqb_eq, vector_eq_spec, prefix_size.
      split; [reflexivity|apply prefix_coordinate; exact A].
  Qed.

  Definition uncovered candidates := And entry_formula (Not (listed candidates)).
  Definition covers candidates := forall i, enabled i -> In (prefix i) candidates.

  Theorem coverage_decision candidates :
    run (uncovered candidates) = Some false <-> covers candidates.
  Proof.
    pose (rho := (fun _ _ => false) : interpretation).
    rewrite (run_no _ rho). unfold uncovered, covers. cbn [admissible eval].
    rewrite entry_admissible, listed_closed. split.
    - intros [_ H] i D. apply (listed_spec _ _ rho _ (prefix_alone i)).
      destruct (eval rho (prefix i) (listed candidates)) eqn:E; [reflexivity|].
      exfalso. apply H. exists (prefix i). rewrite E, andb_true_r.
      apply (entry_spec _ _ _ (prefix_alone i)). exact D.
    - intro C. split; [reflexivity|]. intros [xs H].
      rewrite andb_true_iff, negb_true_iff in H. destruct H as [D N].
      apply (entry_spec _ _ _ (read_agrees xs)) in D.
      specialize (C _ D). apply (listed_spec _ _ rho _ (read_agrees xs)) in C.
      congruence.
  Qed.

  Definition check_domain candidates : option bool :=
    if scan candidates then Some true
    else match run (uncovered candidates) with
         | Some false => Some false
         | _ => None
         end.

  Theorem check_domain_spec candidates :
    (check_domain candidates = Some true <->
      exists i, In (prefix i) candidates /\ empty_fiber i) /\
    (check_domain candidates = Some false <-> covers candidates /\ ~ defect) /\
    (check_domain candidates = None <-> scan candidates = false /\ ~ covers candidates).
  Proof.
    assert (S : scan candidates = true -> defect).
    { rewrite scan_correct. intros [i [_ F]]. now exists i. }
    assert (C : covers candidates -> defect -> scan candidates = true).
    { intros H [i F]. apply scan_correct. exists i. split; [apply H; apply F|exact F]. }
    unfold check_domain. rewrite <- scan_correct.
    pose proof (coverage_decision candidates) as D.
    destruct (scan candidates), (run (uncovered candidates)) as [[|]|];
      intuition discriminate.
  Qed.

  (* Identity observation reuses the original source-level Member
     semantics. Its extra spatial check is already a conjunct of models.
     The first output varies, while the input is fixed outside the negation. *)
  Definition any_output := @CheckMember Op (fun o => o).

  Theorem source_output i l r :
    requested ops na nw np nq (world i l r) c any_output <-> returns i l.
  Proof.
    cbn [any_output requested world after1]. unfold returns.
    split.
    - intros [b [B [M _]]]. exists b. split; [exact B|].
      apply (models_world i l r). exact M.
    - intros [b [B M]]. exists b. split; [exact B|].
      apply (models_world i l r) in M. split; [exact M|apply M].
  Qed.

  Definition source_defect :=
    exists i a, In a (requires na nw np nq c) /\
      Forall (matches na nw np nq (base i)) bs /\
      models ops na nw np nq (base i) (initial i) a /\
      ~ exists out, requested ops na nw np nq (world i out (fun _ => 0)) c any_output.

  Theorem source_equivalence rho : quantified_defect rho <-> source_defect.
  Proof.
    rewrite quantified_correct. split.
    - intros [i [[B [a [A M]]] F]]. exists i,a.
      split; [exact A|]. split; [exact B|]. split; [exact M|].
      intros [out E]. apply F. exists out. now apply source_output in E.
    - intros [i [a [A [B [M F]]]]]. exists i. split.
      + split; [exact B|]. now exists a.
      + intros [out E]. apply F. exists out. now apply source_output.
  Qed.
End Domain.

Module DomainExamples.
  Definition trivial : operations unit :=
    Build_operations unit (fun _ _ _ => True) (fun _ _ _ => Constant true)
      (fun _ _ _ => eq_refl) (fun _ _ _ _ _ => conj (fun _ => I) (fun _ => eq_refl)).

  (* A precondition witness must be zero. A postcondition witness
     must be three. Only the shared With value selects a valid branch. *)
  Definition branch z :=
    @Build_assertion unit 0 1 2
      (@Both 0 1 2
        (@Equal 0 1 2 (@WithVar 0 1 2 First) (@Numeral 0 1 2 z))
        (@Equal 0 1 2 (@Local 0 1 2 (Next First)) (@Numeral 0 1 2 3))) tt [].

  Definition example :=
    @Build_contract unit 0 1 1 1
      [@Build_assertion unit 0 1 1
        (@Equal 0 1 1 (@Local 0 1 1 First) (@Numeral 0 1 1 0)) tt []]
      [branch 1; branch 2].

  Example fixed_input : recheck trivial [] example [0; 0] = Excluded.
  Proof. vm_compute. reflexivity. Qed.

  Example second_branch : recheck trivial [] example [2; 0] = Found.
  Proof. vm_compute. reflexivity. Qed.

  Example failed_pre : recheck trivial [] example [2; 1] = Invalid.
  Proof. vm_compute. reflexivity. Qed.

  Example incomplete_input : recheck trivial [] example [0] = Outside.
  Proof. vm_compute. reflexivity. Qed.

  Example incomplete_coverage : check_domain trivial [] example [[2; 0]] = None.
  Proof. vm_compute. reflexivity. Qed.

  Example complete_coverage :
    check_domain trivial [BindWith 0 1 First 2] example [[2; 0]] = Some false.
  Proof. vm_compute. reflexivity. Qed.

  Example domain_gap : check_domain trivial [] example [[2; 0]; [0; 0]] = Some true.
  Proof. vm_compute. reflexivity. Qed.
End DomainExamples.
