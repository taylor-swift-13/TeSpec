(* QCP semantics of the first typed memory access on a frozen entry. *)
From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Module AccessReplay.

Definition byte_at := @ConAssertion.s_mem naive_C_Rules.sts.
Definition word t := t = FET_int \/ t = FET_uint.

Definition request (load : bool) t p : model -> Prop :=
  if load then fun h => exists v, typed_poly_store t p v h
  else poly_undef_store t p.

Definition enough (load : bool) (b : mem_var) :=
  if load then exists z, b = value z else b <> Noperm.

Lemma project_byte load p h f m :
    join h f m -> enough load (byte_at h p) -> enough load (byte_at m p).
Proof.
  intros [J _] E. unfold byte_at in *. rewrite (@Mem.mem_join_incl_l _ _ _ J p); [exact E|].
  destruct load; cbn in E; [destruct E as [z E]; congruence|exact E].
Qed.

Lemma first_byte load t p h :
    word t -> (request load t p ** TT) h -> enough load (byte_at h p).
Proof.
  intros [-> | ->] (m & f & J & R & _); apply (project_byte _ _ _ _ _ J); destruct load.
  all: first
    [ destruct R as (v & _ & a & b & c & d & _ & x & y & K & (n & _ & E & _) & _);
      eapply project_byte; [exact K|]; exists n; unfold byte_at; rewrite E;
      unfold single_byte_mem; now rewrite addr_eqb_refl
    | destruct R as (_ & x & y & K & (_ & _ & E) & _);
      eapply project_byte; [exact K|]; cbn [enough]; unfold byte_at;
      destruct E as [E|[n E]]; rewrite E; unfold single_Noninit_mem, single_byte_mem;
      rewrite addr_eqb_refl; discriminate ].
Qed.

(* The caller's frame cannot be part of the access. Locals may extend the
   owned heap, subject to fresh allocation at the first requested byte. *)
Definition blocked load t p (owned : model) :=
  forall locals active, join owned locals active -> byte_at locals p = Noperm ->
    ~ (request load t p ** TT) active.

Lemma deny load t p owned :
    word t -> ~ enough load (byte_at owned p) -> blocked load t p owned.
Proof.
  intros W E l h [J _] L R. apply E.
  unfold byte_at. rewrite <- (@Mem.mem_join_None2 _ _ _ p J L).
  exact (first_byte _ _ _ _ W R).
Qed.

(* The entry and the frame are satisfiable together. A genuine noninitialized
   byte is extra evidence: undef_store alone also admits initialized bytes. *)
Definition replay load t p (pre frame : model -> Prop) (uninit : bool) :=
  (exists own caller whole, pre own /\ frame caller /\ join own caller whole /\
      (if uninit then byte_at own p = Noninit
       else p <> 0 -> byte_at caller p <> Noperm)) /\
  forall own, pre own -> (uninit = true -> byte_at own p = Noninit) ->
    blocked load t p own.

Theorem empty_entry load t p (frame : model -> Prop) :
    word t -> (exists f, frame f /\ (p <> 0 -> byte_at f p <> Noperm)) ->
    replay load t p emp frame false.
Proof.
  intros W [f [F E]]. split.
  - destruct (unit_join f) as [o [U J]]. exists o, f, f.
    exact (conj U (conj F (conj (join_comm _ _ _ J) E))).
  - intros o [O _] _. apply deny; [assumption|].
    unfold byte_at. rewrite O. destruct load; cbn; [intros [z H]|intros H]; congruence.
Qed.

Theorem uninitialized_entry t p :
    word t -> (exists h, poly_undef_store t p h /\ byte_at h p = Noninit) ->
    replay true t p (poly_undef_store t p) emp true.
Proof.
  intros W [o [O E]]. split.
  - destruct (unit_join o) as [f [U J]]. exists o, f, o.
    exact (conj O (conj U (conj J E))).
  - intros h _ H. apply deny; [assumption|]. rewrite (H eq_refl).
    intros [z E']. discriminate.
Qed.

End AccessReplay.
