From Coq Require Import List.
Import ListNotations.
Set Implicit Arguments.

(* A declaration relates two descriptions of storage. A single entry is
   shared across the two copies of the exit relation. Its logical parameters
   include every With binding. Local existential witnesses belong inside each
   assertion, so different exits may use different witnesses. *)
Record entry (Args WithValues Before : Type) := {
  arguments : Args;
  logical : WithValues;
  initial : Before
}.

(* Guards describe regions of the entry space. Several guards can hold at
   once, and a recorded region can also contain retained witnesses. *)
Section Guards.
  Context {I : Type}.
  Definition gap (gs : list (I -> Prop)) i := exists g, In g gs /\ g i.
  Definition covered (P K : I -> Prop) gs := forall i, P i -> K i \/ gap gs i.

  Lemma gap_append gs hs i : gap (gs ++ hs) i <-> gap gs i \/ gap hs i.
  Proof.
    unfold gap. split.
    - intros [g [Hin Hg]]. apply in_app_or in Hin. firstorder.
    - intros [[g [Hin Hg]]|[g [Hin Hg]]]; exists g; rewrite in_app_iff; auto.
  Qed.

  Lemma cover_union P Q K L gs hs :
    covered P K gs -> covered Q L hs ->
    covered (fun i => P i \/ Q i) (fun i => K i \/ L i) (gs ++ hs).
  Proof.
    intros HP HQ i. rewrite gap_append. specialize (HP i). specialize (HQ i). tauto.
  Qed.

  Lemma failed_guard (g P : I -> Prop) :
    covered (fun i => g i /\ P i) (fun _ => False) [g].
  Proof. intros i [Hg _]. right. exists g. simpl. auto. Qed.

  (* A key may be a tuple of demanded integers. No assumptions about the
     procedure selecting the finite list of keys are needed. *)
  Context {Key : Type}.
  Variable eq_key : forall x y : Key, {x = y} + {x <> y}.
  Variable key : I -> Key.
  Variable g : I -> Prop.
  Definition slice v i := g i /\ key i = v.
  Definition residual vs i := g i /\ forall v, In v vs -> key i <> v.

  Lemma guard_partition vs i :
    g i <-> (exists v, In v vs /\ slice v i) \/ residual vs i.
  Proof.
    split.
    - intro Hg. destruct (in_dec eq_key (key i) vs) as [Hin|Hout].
      + left. exists (key i). unfold slice. auto.
      + right. split; [exact Hg|]. intros v Hin He. rewrite He in Hout. auto.
    - intros [[v [_ [Hg _]]]|[Hg _]]; exact Hg.
  Qed.

  (* Each child may itself have been partitioned or abandoned. Concatenating
     its outstanding guards with the parent residual preserves coverage. *)
  Theorem cover_slices (P : I -> Prop) vs (K : Key -> I -> Prop) gs :
    (forall v, In v vs ->
       covered (fun i => slice v i /\ P i) (K v) (gs v)) ->
    covered (fun i => g i /\ P i) (fun i => exists v, In v vs /\ K v i)
            (residual vs :: flat_map gs vs).
  Proof.
    intros H i [Hg HP]. apply (guard_partition vs i) in Hg.
    destruct Hg as [[v [Hin Hv]]|Hr].
    - destruct (H v Hin i (conj Hv HP)) as [Hk|[h [Hh Hi]]].
      + left. exists v. auto.
      + right. exists h. split; [right|exact Hi]. apply in_flat_map. exists v. auto.
    - right. exists (residual vs). simpl. auto.
  Qed.
End Guards.

(* Resuming a stopped enumeration on its residual is equivalent to
   enumerating both batches at once, including repeated keys. *)
Lemma residual_append {I Key : Type} (key : I -> Key) g vs ws i :
  residual key g (vs ++ ws) i <-> residual key (residual key g vs) ws i.
Proof.
  unfold residual. split.
  - intros [Hg H]. repeat split; auto; intros v Hin; apply H, in_app_iff; auto.
  - intros [[Hg Hv] Hw]. split; [exact Hg|].
    intros v Hin. apply in_app_or in Hin. destruct Hin; auto.
Qed.

Section Tests.
  Context {Args WithValues Before Out : Type}.
  Local Notation Input := (entry Args WithValues Before).
  Record contract := {
    requires : Input -> Prop;
    ensures : Input -> Out -> Prop
  }.

  (* Filters describe partial observations. The comparison concerns only
     observable exits, and can depend on the common input (e.g., a mask). *)
  Inductive query :=
  | Entry
  | Member (filter : Input -> Out -> Prop)
  | Two (apart : Input -> Out -> Out -> Prop).

  (* Keep the actual observations available to the necessary condition. *)
  Definition observation (q : query) : Type :=
    match q with Entry => unit | Member _ => Out | Two _ => Out * Out end.

  Definition observes (C : contract) i (q : query) : observation q -> Prop :=
    match q as t return observation t -> Prop with
    | Entry => fun _ => True
    | Member filter => fun o => ensures C i o /\ filter i o
    | Two apart => fun p => ensures C i (fst p) /\ ensures C i (snd p) /\
                             apart i (fst p) (snd p)
    end.

  Definition holds (B : Input -> Prop) (q : query) (C : contract) : Prop :=
    exists i, B i /\ requires C i /\ exists w, observes C i q w.

  (* Observable differences have their own refinement order, independent
     of the approximation of the contract. Forgetting payloads gives a
     sufficient test. Distinct constructor keys give a necessary test. *)
  Theorem compare_projection (B : Input -> Prop) C (small big : Input -> Out -> Out -> Prop) :
    (forall i x y, B i -> requires C i -> ensures C i x -> ensures C i y ->
       small i x y -> big i x y) ->
    holds B (Two small) C -> holds B (Two big) C.
  Proof.
    intros H [i [HB [HR [[x y] [Hx [Hy Ha]]]]]]. exists i.
    split; [exact HB|]. split; [exact HR|]. exists (x,y).
    simpl in *. repeat split; auto.
  Qed.

  (* A sufficient key need not identify observations injectively. If the
     entry fixes a key, congruence alone rules out an observable difference. *)
  Theorem fixed_key {Key : Type} (B : Input -> Prop) C (key : Input -> Out -> Key)
      (fixed : Input -> Key) (apart : Input -> Out -> Out -> Prop) :
    (forall i x, B i -> requires C i -> ensures C i x -> key i x = fixed i) ->
    (forall i x y, requires C i -> ensures C i x -> ensures C i y ->
       key i x = key i y -> ~ apart i x y) ->
    ~ holds B (Two apart) C.
  Proof.
    intros Hkey Hsound.
    assert (lift : holds B (Two apart) C ->
                   holds B (Two (fun i x y => key i x <> key i y)) C).
    { apply compare_projection. intros i x y _ HR Hx Hy Ha Heq.
      exact (Hsound i x y HR Hx Hy Heq Ha). }
    intro H. destruct (lift H) as [i [HB [HR [[x y] [Hx [Hy Hneq]]]]]].
    apply Hneq. simpl in *. rewrite (Hkey i x HB HR Hx), (Hkey i y HB HR Hy).
    reflexivity.
  Qed.

  (* In a pair, either missing exit suffices to invoke the residual. Each
     retained exit can select its own postcondition branch and witnesses. *)
  Definition missed (G : Out -> Prop) (q : query) : observation q -> Prop :=
    match q as t return observation t -> Prop with
    | Entry => fun _ => False
    | Member _ => G
    | Two _ => fun p => G (fst p) \/ G (snd p)
    end.

  Lemma observe_or_gap (C K : contract) i q w (G : Out -> Prop) :
    (forall o, ensures C i o -> ensures K i o \/ G o) ->
    observes C i q w -> observes K i q w \/ missed G q w.
  Proof.
    intros H. destruct q; simpl.
    - auto.
    - specialize (H w). tauto.
    - destruct w as [x y]. simpl. pose proof (H x). specialize (H y). tauto.
  Qed.

  (* K indexes retained entry specializations. The index is selected once
     before inspecting either exit. N may relate both observed outputs. *)
  Theorem guarded_upper {Tag : Type} (B : Input -> Prop) q C
      (K : Tag -> contract) ge gx (N : Input -> observation q -> Prop) :
    covered (fun i => B i /\ requires C i)
            (fun i => exists k, requires (K k) i) ge ->
    (forall k o,
       covered (fun i => B i /\ requires C i /\ requires (K k) i /\ ensures C i o)
               (fun i => ensures (K k) i o) gx) ->
    (forall i w, B i -> requires C i -> observes C i q w -> N i w) ->
    holds B q C ->
    (exists k, holds B q (K k)) \/
    (exists i w, B i /\ gap (ge ++ gx) i /\ N i w).
  Proof.
    intros HR HE HN [i [HB [Hi [w Hw]]]].
    assert (missing : gap ge i \/ gap gx i ->
            exists j v, B j /\ gap (ge ++ gx) j /\ N j v).
    { intro H. exists i,w. rewrite gap_append. auto. }
    destruct (HR i (conj HB Hi)) as [[k Hk]|Hg]; [|right; apply missing; auto].
    assert (exit_cover : forall o, ensures C i o -> ensures (K k) i o \/ gap gx i).
    { intros o Ho. apply (HE k o i). auto. }
    destruct (@observe_or_gap C (K k) i q w (fun _ => gap gx i) exit_cover Hw)
      as [H|Hg].
    - left. exists k,i. split; [exact HB|]. split; [exact Hk|]. now exists w.
    - right. apply missing. destruct q; simpl in Hg; tauto.
  Qed.

  (* The exit condition only matters on admissible entries. This weaker
     premise permits a specialization justified by the input assertion. *)
  Definition included (C D : contract) : Prop :=
    (forall i, requires C i -> requires D i) /\
    (forall i o, requires C i -> ensures C i o -> ensures D i o).

  Definition brackets (L C U : contract) := included L C /\ included C U.

  Lemma pointwise_bounds L C U :
    (forall i, requires L i -> requires C i) ->
    (forall i, requires C i -> requires U i) ->
    (forall i o, ensures L i o -> ensures C i o) ->
    (forall i o, ensures C i o -> ensures U i o) ->
    brackets L C U.
  Proof. unfold brackets, included. auto 6. Qed.

  Lemma monotone B q C D :
    included C D -> holds B q C -> holds B q D.
  Proof.
    intros [HR HE] [i [HB [Hi [w H]]]].
    exists i. split; [exact HB|]. split; [now apply HR|].
    exists w. destruct q; simpl in *; intuition.
  Qed.

  Lemma restrict_input (B B' : Input -> Prop) q C :
    (forall i, B' i -> B i) -> holds B' q C -> holds B q C.
  Proof.
    intros H [i [Hi Hrest]]. exists i. auto.
  Qed.

  Theorem lower_sat B q L C U :
    brackets L C U -> holds B q L -> holds B q C.
  Proof. intros [HL _]. exact (@monotone B q _ _ HL). Qed.

  Theorem upper_unsat B q L C U :
    brackets L C U -> ~ holds B q U -> ~ holds B q C.
  Proof. intros [_ HU] H x. exact (H (@monotone B q _ _ HU x)). Qed.

  Lemma needs_entry B q C : holds B q C -> holds B Entry C.
  Proof.
    intros [i [Hi [HR _]]]. exists i. split; [exact Hi|]. split; [exact HR|].
    exists tt. exact I.
  Qed.

  Theorem invalid_input B q L C U :
    brackets L C U -> ~ holds B Entry U -> ~ holds B q C.
  Proof.
    intros H Hbad Hq. apply (@upper_unsat B Entry _ _ _ H Hbad).
    exact (needs_entry Hq).
  Qed.

  (* Rejecting a proposed output additionally requires a valid input.
     Otherwise an unsatisfiable relation could just be vacuity. *)
  Theorem nonvacuous_rejection B filter L C U :
    brackets L C U ->
    holds B Entry L -> ~ holds B (Member filter) U ->
    holds B Entry C /\ ~ holds B (Member filter) C.
  Proof.
    intros H HL HU. split.
    - exact (@lower_sat B Entry _ _ _ H HL).
    - exact (@upper_unsat B (Member filter) _ _ _ H HU).
  Qed.

  (* Absence of observable disagreement gives no guarantee of termination or
     existence of an exit. The first premise below supplies a witness. *)
  Theorem single_observation B apart L C U :
    brackets L C U ->
    holds B (Member (fun _ _ => True)) L ->
    ~ holds B (Two apart) U ->
    holds B (Member (fun _ _ => True)) C /\
    (forall i x y, B i -> requires C i -> ensures C i x ->
                   ensures C i y -> ~ apart i x y).
  Proof.
    intros H Hex Hno. split.
    - exact (@lower_sat B _ _ _ _ H Hex).
    - intros i x y HB HR Hx Hy Hdiff.
      apply (@upper_unsat B (Two apart) _ _ _ H Hno).
      exists i. split; [exact HB|]. split; [exact HR|].
      exists (x,y). simpl. auto.
  Qed.

  (* SAT and UNSAT certificates persist independently of the exact contract. *)
  Theorem refinement B q L U L' U' :
    included L L' -> included U' U ->
    (holds B q L -> holds B q L') /\
    (~ holds B q U -> ~ holds B q U').
  Proof.
    intros HL HU. split.
    - exact (@monotone B q _ _ HL).
    - intros H x. exact (H (@monotone B q _ _ HU x)).
  Qed.

  (* Agreement can be local to a particular binding and query. *)
  Theorem exact_query B q L C U :
    brackets L C U -> (holds B q U -> holds B q L) ->
    (holds B q L <-> holds B q C) /\ (holds B q C <-> holds B q U).
  Proof.
    intros [HL HU] H.
    pose proof (@monotone B q _ _ HL). pose proof (@monotone B q _ _ HU). tauto.
  Qed.

  Theorem exact_bounds B q L C U :
    brackets L C U -> included U L ->
    (holds B q L <-> holds B q C) /\ (holds B q C <-> holds B q U).
  Proof. intros H HUL. exact (@exact_query B q _ _ _ H (@monotone B q _ _ HUL)). Qed.

  (* Dropping a conjunct enlarges the relation. Replacing an unsupported
     disjunct by False would have the opposite polarity. *)
  Definition guarded (C : contract) (G : Input -> Out -> Prop) : contract :=
    {| requires := requires C; ensures := fun i o => ensures C i o /\ G i o |}.

  Lemma forget_conjunct C G : included (guarded C G) C.
  Proof. unfold included. simpl. firstorder. Qed.

  (* A feasible input branch and an output branch share i. Forgetting each
     opaque tail only in the upper approximation leaves its known guards in
     place. The lower approximation can still use every retained exact arm. *)
  Definition alternatives (branches : list (Input -> Out -> Prop)) i o :=
    exists p, In p branches /\ p i o.

  Theorem partial_branches
      (R : Input -> Prop) (known : list (Input -> Out -> Prop))
      (opaque guard : Input -> Out -> Prop) :
    brackets
      {| requires := R; ensures := alternatives known |}
      {| requires := R;
         ensures := alternatives ((fun i o => guard i o /\ opaque i o) :: known) |}
      {| requires := R; ensures := alternatives (guard :: known) |}.
  Proof.
    split; split; simpl; try auto.
    - intros i o _ [p [Hin Hp]]. exists p. simpl. auto.
    - intros i o _ [p [[Heq|Hin] Hp]].
      + subst p. exists guard. simpl. tauto.
      + exists p. simpl. auto.
  Qed.

  Section Shapes.
    Context {Shape : Type}.
    Variable fits : Shape -> Input -> Out -> Prop.

    Definition instances (C : contract) (shapes : list Shape) : contract :=
      guarded C (fun i o => exists s, In s shapes /\ fits s i o).

    Lemma grow_shapes C ss ts :
      incl ss ts -> included (instances C ss) (instances C ts).
    Proof.
      intros H. split; [auto|].
      intros i o _ [HE [s [Hs Hfit]]]. split; [exact HE|].
      exists s. split; [now apply H|exact Hfit].
    Qed.

    Definition covers (C : contract) (ss : list Shape) : Prop :=
      forall i o, requires C i -> ensures C i o ->
                  exists s, In s ss /\ fits s i o.

    Theorem complete_shapes B q C ss :
      covers C ss -> (holds B q (instances C ss) <-> holds B q C).
    Proof.
      intros H. split.
      - apply monotone. apply forget_conjunct.
      - apply monotone. split; [auto|].
        intros i o HR HE. split; [exact HE|now apply H].
    Qed.

    (* Testing each shape against itself would miss two outcomes that fit
       distinct shapes. Even overlapping covers admit this factorization. *)
    Theorem two_shapes B apart C ss :
      holds B (Two apart) (instances C ss) <->
      exists s t, In s ss /\ In t ss /\
        exists i x y, B i /\ requires C i /\
          ensures C i x /\ fits s i x /\
          ensures C i y /\ fits t i y /\ apart i x y.
    Proof.
      split.
      - intros [i [HB [HR [[x y] [[Hx [s [Hs Hsx]]] [[Hy [t [Ht Hty]]] Hd]]]]]].
        exists s,t. split; [exact Hs|]. split; [exact Ht|].
        exists i,x,y. auto 8.
      - intros [s [t [Hs [Ht [i [x [y [HB [HR [Hx [Hsx [Hy [Hty Hd]]]]]]]]]]]]].
        exists i. split; [exact HB|]. split; [exact HR|].
        exists (x,y). simpl. split; [split; [exact Hx|exists s; auto]|].
        split; [split; [exact Hy|exists t; auto]|exact Hd].
    Qed.
  End Shapes.
End Tests.

(* The byte observation discards the payload of every uninitialized cell.
   In particular, an absent byte and an owned uninitialized byte differ. *)
Inductive byte (Value : Type) :=
| Absent
| Uninitialized
| Initialized (value : Value).
Arguments Absent {Value}.
Arguments Uninitialized {Value}.

Section VisibleFootprints.
  Context {Address Result Value : Type}.
  Record outcome := {
    result : Result;
    visible : Address -> byte Value
  }.

  Definition distinct (x y : outcome) :=
    result x <> result y \/ exists a, visible x a <> visible y a.

  Definition exact_footprint (x : outcome) (xs : list Address) :=
    forall a, In a xs <-> visible x a <> Absent.

  Variable addr_eq : forall a b : Address, {a = b} + {a <> b}.
  Variable result_eq : forall a b : Result, {a = b} + {a <> b}.
  Variable value_eq : forall a b : Value, {a = b} + {a <> b}.

  Definition byte_eq (a b : byte Value) : {a = b} + {a <> b}.
  Proof. decide equality. Defined.

  Lemma outside_footprint x xs a :
    exact_footprint x xs -> ~ In a xs -> visible x a = Absent.
  Proof.
    intros H Ha. destruct (byte_eq (visible x a) Absent) as [He|He]; [exact He|].
    exfalso. apply Ha. apply H. exact He.
  Qed.

  Definition compare_exits (x y : outcome) (xs ys : list Address) : bool :=
    if result_eq (result x) (result y) then
      existsb (fun a => if byte_eq (visible x a) (visible y a)
                        then false else true) (xs ++ ys)
    else true.

  (* Searching the union of the exact footprints detects changed values,
     ownership transfers, and initialization changes in either direction. *)
  Theorem finite_difference x y xs ys :
    exact_footprint x xs -> exact_footprint y ys ->
    (compare_exits x y xs ys = true <-> distinct x y).
  Proof.
    intros Hx Hy. unfold compare_exits, distinct.
    destruct (result_eq (result x) (result y)) as [Hr|Hr]; [|tauto].
    rewrite existsb_exists. split.
    - intros [a [_ Ha]]. right. exists a.
      destruct (byte_eq (visible x a) (visible y a)); [discriminate|assumption].
    - intros [H|[a Ha]]; [contradiction|]. exists a. split.
      + destruct (in_dec addr_eq a (xs ++ ys)) as [Hin|Hout]; [exact Hin|].
        exfalso. apply Ha.
        rewrite (outside_footprint a Hx), (outside_footprint a Hy).
        * reflexivity.
        * intro H. apply Hout. apply in_or_app. auto.
        * intro H. apply Hout. apply in_or_app. auto.
      + destruct (byte_eq (visible x a) (visible y a)); [contradiction|reflexivity].
  Qed.
  (* An unused model byte or a different hidden existential is never a
     second observation. False from the finite comparison characterizes
     pointwise equality without assuming functional extensionality. *)
  Theorem finite_agreement x y xs ys :
    exact_footprint x xs -> exact_footprint y ys ->
    (compare_exits x y xs ys = false <->
     result x = result y /\ forall a, visible x a = visible y a).
  Proof.
    intros Hx Hy. pose proof (finite_difference Hx Hy) as Hdiff. split.
    - intros Hfalse. rewrite Hfalse in Hdiff. split.
      + destruct (result_eq (result x) (result y)) as [He|He]; [exact He|].
        assert (false = true) by (apply Hdiff; left; exact He). discriminate.
      + intro a. destruct (byte_eq (visible x a) (visible y a)) as [He|He];
          [exact He|].
        assert (false = true) by (apply Hdiff; right; now exists a). discriminate.
    - intros [Hr Hsame]. destruct (compare_exits x y xs ys); [|reflexivity].
      destruct (proj1 Hdiff eq_refl) as [Hbad|[a Hbad]].
      + contradiction.
      + exfalso. exact (Hbad (Hsame a)).
  Qed.
End VisibleFootprints.

Print Assumptions gap_append.
Print Assumptions cover_union.
Print Assumptions failed_guard.
Print Assumptions guard_partition.
Print Assumptions cover_slices.
Print Assumptions residual_append.
Print Assumptions compare_projection.
Print Assumptions fixed_key.
Print Assumptions observe_or_gap.
Print Assumptions guarded_upper.
Print Assumptions pointwise_bounds.
Print Assumptions monotone.
Print Assumptions restrict_input.
Print Assumptions lower_sat.
Print Assumptions upper_unsat.
Print Assumptions needs_entry.
Print Assumptions invalid_input.
Print Assumptions nonvacuous_rejection.
Print Assumptions single_observation.
Print Assumptions refinement.
Print Assumptions exact_query.
Print Assumptions exact_bounds.
Print Assumptions forget_conjunct.
Print Assumptions partial_branches.
Print Assumptions grow_shapes.
Print Assumptions complete_shapes.
Print Assumptions two_shapes.
Print Assumptions outside_footprint.
Print Assumptions finite_difference.
Print Assumptions finite_agreement.
