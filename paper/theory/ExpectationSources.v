From Coq Require Import List Bool ZArith Lia.
Require Import ContractBounds OutcomeCardinality EntrySynthesis Realizability BehavioralTests.
Import ListNotations.
Set Implicit Arguments.

(* A source may describe an example, a mathematical relation or another
   interface. Only the aligned input and the projected answer must have
   the same types as the client's observation. In particular, a model
   may have several representations of an input and private witnesses. *)
Section Alignment.
  Context {X I Y O : Type}.
  Variable align : X -> I -> Prop.
  Variable observe : X -> I -> Y -> O.

  Definition image (R : I -> Y -> Prop) x o :=
    exists i y, align x i /\ R i y /\ observe x i y = o.

  Theorem image_bounds L R U x :
    (forall i, align x i -> encloses (L i) (R i) (U i)) ->
    encloses (image L x) (image R x) (image U x).
  Proof.
    intro H. split; intros o [i [y [A [F E]]]]; exists i, y.
    - exact (conj A (conj (proj1 (H i A) y F) E)).
    - exact (conj A (conj (proj2 (H i A) y F) E)).
  Qed.

  (* Every explanation of x must be considered before excluding an
     answer. Finding one matching explanation suffices for admission. *)
  Theorem image_exclusion R x o :
    ~ image R x o <->
    forall i y, align x i -> R i y -> observe x i y <> o.
  Proof.
    split.
    - intros N i y A H E. apply N. now exists i, y.
    - intros N [i [y [A [H E]]]]. exact (N i y A H E).
  Qed.

  Theorem image_singleton R x i y :
    align x i -> R i y ->
    (forall j z, align x j -> R j z -> observe x j z = observe x i y) ->
    singleton (image R x).
  Proof.
    intros A H F. exists (observe x i y). split.
    - now exists i, y.
    - intros o [j [z [B [K <-]]]]. symmetry. exact (F j z B K).
  Qed.
End Alignment.

(* The provenance certificate covers every direct dependency, including
   dependencies of imported definitions. A source that imports the target
   through a chain of aliases cannot satisfy this check. It is the
   extractor's obligation to supply all edges read by evaluation. *)
Section Provenance.
  Context {K : Type}.
  Variable eq_dec : forall a b : K, {a = b} + {a <> b}.
  Definition member k (ks : list K) :=
    if in_dec eq_dec k ks then true else false.

  Lemma member_spec k ks : member k ks = true <-> In k ks.
  Proof. unfold member. destruct (in_dec eq_dec k ks); intuition discriminate. Qed.

  Variable uses : K -> list K.

  Inductive depends (root : K) : K -> Prop :=
  | here : depends root root
  | next : forall a b, depends root a -> In b (uses a) -> depends root b.

  Definition separate root target (support : list K) :=
    member root support && negb (member target support) &&
    forallb (fun k => forallb (fun d => member d support) (uses k)) support.

  Theorem separate_spec root target ks :
    separate root target ks = true <->
    In root ks /\ ~ In target ks /\
    forall a b, In a ks -> In b (uses a) -> In b ks.
  Proof.
    unfold separate. rewrite !andb_true_iff, negb_true_iff,
      <- not_true_iff_false, !member_spec, forallb_forall.
    split.
    - intros [[A B] H]. split; [exact A|]. split; [exact B|].
      intros a b I J. apply member_spec. exact (proj1 (forallb_forall _ _) (H a I) b J).
    - intros [A [B H]]. split; [auto|]. intros a I.
      apply forallb_forall. intros b J. apply member_spec. exact (H a b I J).
  Qed.

  Theorem separate_sound root target ks :
    separate root target ks = true -> ~ depends root target.
  Proof.
    intro E. apply separate_spec in E as [A [N H]].
    assert (covered : forall k, depends root k -> In k ks).
    { intros k D. induction D; eauto. }
    exact (fun D => N (covered _ D)).
  Qed.

  (* Noninterference is relative to dependency-local evaluation. It is
     independent of whether the source is authoritative for this task. *)
  Theorem target_irrelevant {V W : Type} root target ks
      (evaluate : (K -> V) -> W) (a b : K -> V) :
    separate root target ks = true ->
    (forall u v, (forall k, depends root k -> u k = v k) -> evaluate u = evaluate v) ->
    (forall k, k <> target -> a k = b k) ->
    evaluate a = evaluate b.
  Proof.
    intros S local change. apply local. intros k D. apply change.
    intros E. subst k. exact (separate_sound ks S D).
  Qed.
End Provenance.

(* An observed singleton violates the expected relation when the latter
   is inhabited and the two sets do not intersect. No uniqueness of the
   expected answer is assumed. *)
Section Evidence.
  Context {O : Type}.
  Implicit Types A B M : O -> Prop.

  Definition wrong A M :=
    singleton A /\ inhabited_by M /\ ~ some_observation A M.

  Theorem singleton_test A M o :
    singleton A -> A o -> inhabited_by M ->
    (wrong A M <-> ~ M o).
  Proof.
    intros S H I. split.
    - intros [_ [_ N]] F. apply N. now exists o.
    - intro N. split; [exact S|]. split; [exact I|].
      intros [y [Y K]]. apply N.
      now rewrite (proj2 (proj1 (singleton_iff A) S) o y H Y).
  Qed.

  Theorem wrong_refutes_both A M :
    wrong A M -> ~ all_observations A M /\ ~ some_observation A M.
  Proof.
    intros [[o [H _]] [_ N]]. split; [|exact N].
    intro F. apply N. exists o. auto.
  Qed.

  (* An approved extraction need only overapproximate the permitted
     observations of the task. A partial sample is not such a bound. *)
  Theorem transfer_exclusion A M (intent : O -> Prop) :
    wrong A M -> inhabited_by intent -> all_observations intent M ->
    wrong A intent.
  Proof.
    intros [S [_ N]] I F. split; [exact S|]. split; [exact I|].
    intros [o [H P]]. apply N. exists o. auto.
  Qed.

  Theorem permissive_source A M :
    all_observations A M -> ~ wrong A M.
  Proof. intros U W. exact (proj1 (wrong_refutes_both W) U). Qed.

  (* Even two disjoint singleton interfaces are symmetric in the absence
     of an external requirement. Either may be the intended answer. *)
  Theorem peer_ambiguity A B :
    singleton A -> singleton B -> ~ some_observation A B ->
    (exists intent, wrong A intent /\ all_observations B intent) /\
    (exists intent, wrong B intent /\ all_observations A intent) /\
    (exists intent, all_observations A intent /\ all_observations B intent).
  Proof.
    intros L R D. split.
    - exists B. split.
      + split; [exact L|]. split; [exact (proj1 (proj1 (singleton_iff B) R))|exact D].
      + intros x H. exact H.
    - split.
      + exists A. split.
        * split; [exact R|]. split; [exact (proj1 (proj1 (singleton_iff A) L))|].
          intros [o [Y X]]. apply D. now exists o.
        * intros x H. exact H.
      + exists (fun o => A o \/ B o). unfold all_observations. auto.
  Qed.
End Evidence.

(* A single logical row suffices when it determines the physical
   outcome and a common outcome is known to exist. This order matters:
   projecting each row separately may hide incompatible stores. *)
Section CommonOutput.
  Context {Args Logic Before Raw X Y O : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable visible : I -> X.
  Variable projects : I -> Raw -> Y -> Prop.
  Variable view : X -> Y -> O.
  Variable C : @contract Args Logic Before Raw.
  Local Notation read := (fun x y o => view x y = o).
  Local Notation observed := (observable B visible projects read C C).

  Theorem shared_observation x i y :
    binding B visible C x i ->
    functional (admits_output C projects i) ->
    admits_output C projects i y ->
    inhabited_by (common B visible projects C C x) ->
    observed x (view x y) /\ singleton (observed x).
  Proof.
    intros F H Hy [w W].
    assert (E : forall z, common B visible projects C C x z -> y = z).
    { intros z K. exact (H _ _ Hy (K _ F)). }
    assert (V : observed x (view x y)).
    { exists w. split; [exact W|]. now rewrite (E w W). }
    split; [exact V|]. exists (view x y). split; [exact V|].
    intros o [z [K <-]]. now rewrite (E z K).
  Qed.

  Theorem shared_conflict x i y (intent : X -> O -> Prop) :
    binding B visible C x i ->
    functional (admits_output C projects i) ->
    admits_output C projects i y ->
    inhabited_by (common B visible projects C C x) ->
    inhabited_by (intent x) -> ~ intent x (view x y) ->
    wrong (observed x) (intent x) /\
    fault (interface (fun z => inhabited_by (intent z)) (fun _ _ => False) intent)
          (surface B visible projects read C C C) (answer x (view x y)).
  Proof.
    intros F H Hy W Iok N.
    destruct (shared_observation F H Hy W) as [V S].
    split; [now apply (proj2 (singleton_test _ S V Iok))|].
    apply forbidden; [exact Iok|now exists i|exact V|exact N].
  Qed.
End CommonOutput.

(* For a finite source table, collect all labels after alignment. The
   exactness premise concerns the input being tested, not other inputs
   mentioned in the source. Duplicate rows do not affect the result. *)
Section Collect.
  Context {X I Y O : Type}.
  Variable alignb : X -> I -> bool.
  Variable view : X -> I -> Y -> O.
  Variable table : list (I * Y).

  Definition labels x :=
    map (fun p => view x (fst p) (snd p))
        (filter (fun p => alignb x (fst p)) table).

  Theorem labels_exact x (align : X -> I -> Prop) (R : I -> Y -> Prop) :
    (forall i, alignb x i = true <-> align x i) ->
    (forall i y, align x i -> (In (i,y) table <-> R i y)) ->
    forall o, In o (labels x) <-> image align view R x o.
  Proof.
    intros A T o. unfold labels. rewrite in_map_iff. split.
    - intros [[i y] [E H]]. apply filter_In in H as [K X'].
      cbn in *. apply A in X'. exists i, y. split; [exact X'|].
      split; [now apply (T i y X')|exact E].
    - intros [i [y [X' [H E]]]]. exists (i,y). split; [exact E|].
      apply filter_In. split; [now apply (T i y X')|now apply A].
  Qed.
End Collect.

(* The finite comparison is relative to a witnessed answer. Only an
   exhaustive table can establish exclusion. Authority and independence
   are separate premises. Neither can be inferred from disagreement. *)
Inductive assessment := Unlabelled | Compatible | Difference | Attributed.

Section FiniteEvidence.
  Context {K O : Type}.
  Variable same_key : forall a b : K, {a = b} + {a <> b}.
  Variable same_value : forall a b : O, {a = b} + {a <> b}.
  Variable uses : K -> list K.
  Variable root target : K.
  Variable support : list K.
  Variable authorized : bool.
  Variable answers : list O.
  Variable observed : O.

  Definition independent := separate same_key uses root target support.
  Definition assess :=
    match answers with
    | [] => Unlabelled
    | _ :: _ =>
        if member same_value observed answers then Compatible
        else if authorized && independent then Attributed else Difference
    end.

  Theorem attribution_iff (A M : O -> Prop) :
    singleton A -> A observed -> (forall o, In o answers <-> M o) ->
    (assess = Attributed <->
       authorized = true /\ independent = true /\ wrong A M).
  Proof.
    intros S H E. unfold assess. destruct answers as [|v vs].
    - split; [discriminate|]. intros [_ [_ [_ [[o P] _]]]].
      exact (False_rect _ (proj2 (E o) P)).
    - assert (V : M v) by (apply E; now left).
      rewrite (singleton_test observed S H (ex_intro _ v V)), <- (E observed),
        <- (member_spec same_value), not_true_iff_false.
      destruct (member same_value observed (v :: vs)), authorized, independent;
        cbn; intuition discriminate.
  Qed.

  (* The model may be weaker than the intended relation. Exclusion
     transfers to the task only in the indicated direction. *)
  Theorem attribution_sound (A M intent : O -> Prop) :
    singleton A -> A observed -> (forall o, In o answers <-> M o) ->
    (authorized = true -> inhabited_by intent /\ all_observations intent M) ->
    assess = Attributed -> ~ depends uses root target /\ wrong A intent.
  Proof.
    intros S H E authority G.
    apply (attribution_iff M S H E) in G as [approved [ind W]].
    destruct (authority approved) as [I T].
    split; [exact (separate_sound same_key support ind)|].
    exact (transfer_exclusion W I T).
  Qed.

  Theorem cycle_excluded :
    depends uses root target -> assess <> Attributed.
  Proof.
    intros D H. unfold assess in H. destruct answers as [|y ys]; [discriminate|].
    destruct (member same_value observed (y :: ys)); [discriminate|].
    destruct (authorized && independent) eqn:B; [|discriminate].
    apply andb_true_iff in B as [_ P]. exact (separate_sound same_key support P D).
  Qed.
End FiniteEvidence.

(* A mutation can change the raw witness type. Transport is imposed
   on observable outcomes, with one bijection shared by all bindings.
   An independent permutation for each hidden binding would preserve
   cardinalities but need not preserve intersections. *)
Section Transport.
  Context {Args Logic Before Raw Raw' X Y : Type}.
  Local Notation I := (entry Args Logic Before).
  Variable B : I -> Prop.
  Variable C : @contract Args Logic Before Raw.
  Variable D : @contract Args Logic Before Raw'.
  Variable view : I -> Raw -> Y.
  Variable view' : I -> Raw' -> Y.
  Variable f g : Y -> Y.
  Hypothesis undo : forall y, g (f y) = y.
  Hypothesis redo : forall y, f (g y) = y.
  Hypothesis domain : forall i, legal B C i <-> legal B D i.
  Hypothesis relabel : forall i, legal B C i ->
    forall y, fiber view C i y <-> fiber view' D i (f y).

  Theorem transport_total : total B view C <-> total B view' D.
  Proof.
    split; intros H i L.
    - apply domain in L. destruct (H i L) as [y E].
      exists (f y). now apply (relabel L).
    - destruct (H i (proj1 (domain i) L)) as [z E].
      exists (g z). apply (relabel L). now rewrite redo.
  Qed.

  Theorem transport_unique : deterministic B view C <-> deterministic B view' D.
  Proof.
    split; intros H i L y z A D'.
    - apply domain in L.
      assert (E : g y = g z).
      { apply (H i L); apply (relabel L); now rewrite redo. }
      now rewrite <- (redo y), <- (redo z), E.
    - assert (E : f y = f z).
      { apply (H i (proj1 (domain i) L)); now apply (relabel L). }
      now rewrite <- (undo y), <- (undo z), E.
  Qed.

  Theorem transport_exact : exactly_one B view C <-> exactly_one B view' D.
  Proof. now rewrite !exactly_one_iff, transport_total, transport_unique. Qed.

  Theorem moved_singleton i :
    legal B C i -> exactly_one B view C -> (forall y, f y <> y) ->
    wrong (fiber view' D i) (fiber view C i).
  Proof.
    intros L E moved. pose proof (proj1 transport_exact E i (proj1 (domain i) L)) as S.
    destruct (E i L) as [y [Hy F]].
    pose proof (proj1 (relabel L y) Hy) as Z.
    apply (proj2 (singleton_test (f y) S Z (ex_intro _ y Hy))).
    intro H. apply (moved y). symmetry. now apply F.
  Qed.

  Variable visible : I -> X.
  Local Notation read := (fun i w y => view i w = y).
  Local Notation read' := (fun i w y => view' i w = y).

  Theorem transport_common x y :
    common B visible read C C x y <-> common B visible read' D D x (f y).
  Proof.
    split; intros H i [L V].
    - apply domain in L. apply (relabel L). apply H. now split.
    - apply (relabel L). apply H. split; [now apply domain|exact V].
  Qed.

  Theorem transport_realizable :
    realizable B visible read C <-> realizable B visible read' D.
  Proof.
    split; intros R x [i [L V]].
    - apply domain in L.
      destruct (R x (ex_intro _ i (conj L V))) as [y H].
      exists (f y). now apply transport_common.
    - apply domain in L.
      destruct (R x (ex_intro _ i (conj L V))) as [y H].
      exists (g y). apply transport_common. now rewrite redo.
  Qed.
End Transport.

(* Integer reflection is evaluated in Z before checking the declared
   range. A signed two's-complement interval has endpoint sum -1.
   For an interval with even endpoint sum the midpoint is fixed. *)
Section Reflection.
  Variables L U : Z.
  Local Open Scope Z_scope.

  Definition reflect {T : Type} (p : Z * T) := (L + U - fst p, snd p).

  Theorem reflect_range {T : Type} (p : Z * T) :
    (L <= fst p <= U <-> L <= fst (reflect p) <= U) /\
    snd (reflect p) = snd p.
  Proof. unfold reflect. cbn. split; [lia|reflexivity]. Qed.

  Theorem involutive {T : Type} (p : Z * T) : reflect (reflect p) = p.
  Proof. destruct p as [r h]. unfold reflect. cbn. f_equal. lia. Qed.

  Theorem fixed_point {T : Type} (p : Z * T) :
    reflect p = p <-> L + U = 2 * fst p.
  Proof.
    destruct p as [r h]. unfold reflect. cbn [fst snd]. split.
    - intro H. injection H. lia.
    - intro H. f_equal. lia.
  Qed.

  Theorem no_fixed_point {T : Type} :
    Z.Odd (L + U) -> forall p : Z * T, reflect p <> p.
  Proof. intros [k H] p E. apply fixed_point in E. lia. Qed.

  (* Keep the store and private witnesses untouched. Pulling back the
     postcondition is equivalent to reflecting every admissible output. *)
  Context {Args Logic Before Heap Local X : Type}.
  Local Notation I := (entry Args Logic Before).
  Local Notation Raw := (Z * (Heap * Local))%type.
  Local Notation Ctr := (@contract Args Logic Before Raw).
  Definition physical_view (_ : I) (w : Raw) := (fst w, fst (snd w)).
  Definition mirror (C : Ctr) : Ctr :=
    {| requires := requires C; ensures := fun i w => ensures C i (reflect w) |}.

  Theorem double_mirror (C : Ctr) i :
    (requires (mirror (mirror C)) i <-> requires C i) /\
    forall w, ensures (mirror (mirror C)) i w <-> ensures C i w.
  Proof.
    split; [reflexivity|]. intro w.
    change (ensures C i (reflect (reflect w)) <-> ensures C i w).
    now rewrite involutive.
  Qed.

  Variable B : I -> Prop.
  Variable visible : I -> X.
  Variable C : Ctr.
  Local Notation read := (fun i w y => physical_view i w = y).

  Lemma mirror_domain i : legal B C i <-> legal B (mirror C) i.
  Proof. reflexivity. Qed.

  Lemma mirror_fiber i : legal B C i ->
    forall y, fiber physical_view C i y <->
              fiber physical_view (mirror C) i (reflect y).
  Proof.
    intros _ y. split.
    - intros [w [E <-]]. exists (reflect w). split; [|reflexivity].
      change (ensures C i (reflect (reflect w))). now rewrite involutive.
    - intros [w [E V]]. exists (reflect w). split; [exact E|].
      change (reflect (physical_view i w) = y). now rewrite V, involutive.
  Qed.

  Theorem mirror_controls :
    (total B physical_view C <-> total B physical_view (mirror C)) /\
    (deterministic B physical_view C <-> deterministic B physical_view (mirror C)) /\
    (realizable B visible read C <-> realizable B visible read (mirror C)).
  Proof.
    split.
    - exact (transport_total reflect reflect involutive mirror_domain mirror_fiber).
    - split.
      + exact (transport_unique reflect reflect involutive involutive mirror_domain mirror_fiber).
      + exact (transport_realizable reflect reflect involutive mirror_domain mirror_fiber visible).
  Qed.

  Theorem mirror_disagreement :
    Z.Odd (L + U) -> exactly_one B physical_view C ->
    forall i, legal B C i ->
    wrong (fiber physical_view (mirror C) i) (fiber physical_view C i).
  Proof.
    intros odd E i A.
    exact (moved_singleton reflect reflect involutive involutive mirror_domain
      mirror_fiber A E (no_fixed_point odd)).
  Qed.
End Reflection.

(* Half the number of machine values is h. Both signed and unsigned
   ranges satisfy the odd-sum condition at any positive width. *)
Theorem machine_endpoints (h : Z) :
  Z.Odd (-h + (h - 1)) /\ Z.Odd (0 + (2 * h - 1)).
Proof.
  split; [exists (-1)%Z | exists (h - 1)%Z]; lia.
Qed.

(* A query fixes some entry and outcome coordinates. A proof of a call
   can be reused only at those coordinates. A branch still owns its
   stores and chooses its private witnesses. *)
Section GroundConjuncts.
  Context {A V W : Type}.
  Variable holds : V -> A -> Prop.
  Variable known : A -> option bool.
  Variable query : V -> Prop.
  Hypothesis proved : forall v a b, query v -> known a = Some b ->
    (holds v a <-> b = true).

  Definition residual_atom v a :=
    match known a with
    | None => holds v a
    | Some b => b = true
    end.

  Lemma residual_ground_atom v a :
    query v -> (holds v a <-> residual_atom v a).
  Proof.
    intros Q. unfold residual_atom. destruct (known a) as [b|] eqn:E.
    - exact (@proved v a b Q E).
    - reflexivity.
  Qed.

  Lemma residual_ground_conjunction v xs :
    query v ->
    (Forall (holds v) xs <-> Forall (residual_atom v) xs).
  Proof.
    intros Q. rewrite !Forall_forall.
    split; intros H a M; apply (@residual_ground_atom v a Q); auto.
  Qed.

  Context {B : Type}.
  Variable selected : B -> list A.
  Variable rest : V -> B -> W -> Prop.
  Definition completion (eval : V -> A -> Prop) v :=
    exists (b : B) (w : W), Forall (eval v) (selected b) /\ rest v b w.

  Theorem residual_query_exact :
    (exists v, query v /\ completion holds v) <->
    (exists v, query v /\ completion residual_atom v).
  Proof.
    split; intros [v [Q [b [w [H R]]]]]; exists v; split; [exact Q| |exact Q|];
    exists b, w; split; try exact R;
    apply (@residual_ground_conjunction v (selected b) Q); exact H.
  Qed.

  Theorem excluded_by_common_atom v a :
    query v -> known a = Some false ->
    (forall b, In a (selected b)) -> ~ completion holds v.
  Proof.
    intros Q N M [b [w [H _]]]. rewrite Forall_forall in H.
    pose proof (proj1 (@proved v a false Q N) (H a (M b))). discriminate.
  Qed.
End GroundConjuncts.

Theorem missing_factor {A : Type} (a : A) (xs mid : list A) :
  In a mid -> ~ In a xs ->
  ~ exists l r, xs = l ++ mid ++ r.
Proof.
  intros I N [l [r E]]. apply N. rewrite E, !in_app_iff. auto.
Qed.
