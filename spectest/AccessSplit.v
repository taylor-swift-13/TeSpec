(* Append after AccessReplay.v. These statements use only QCP's model,
   typed access predicate, and separation join. No assumptions on private
   addresses, entry satisfiability or the allocator are imported. *)
Import AccessReplay.
Module AccessSplit.
Definition conflict (load : bool) p (own slots caller : model) : Prop :=
  byte_at caller p <> Noperm \/
  (load = true /\ byte_at own p = Noninit) \/
  (byte_at own p = Noperm /\ byte_at slots p = Noperm).

Lemma denied load t p own slots active caller whole :
  word t -> join own slots active -> join active caller whole ->
  conflict load p own slots caller -> ~ (request load t p ** TT) active.
Proof.
  intros W [J _] [K _] B R.
  pose proof (first_byte _ _ _ _ W R) as E.
  unfold conflict, byte_at in *.
  assert (L : @ConAssertion.s_mem naive_C_Rules.sts active p <> Noperm).
  { destruct load; simpl in E; [destruct E as [z E]; congruence|exact E]. }
  destruct B as [F|[[-> U]|[O S]]].
  - destruct (K p) as [[? _]|[[? _]|[[_ [? _]]|[[? [? _]]|[? [_ [? _]]]]]]]; congruence.
  - destruct E as [z E]. pose proof (proj2 (Mem.mem_join_Some1 _ _ _ p J U)); congruence.
  - rewrite (@Mem.mem_join_None1 _ _ _ p J O) in L. congruence.
Qed.

(* Separated concrete heaps for all three regions and an impossible typed
   operation in this very active heap, even with an arbitrary remainder. *)
Definition interrupted load t p (P S F : model -> Prop) :=
  exists own slots active caller whole,
    P own /\ S slots /\ F caller /\ join own slots active /\
    join active caller whole /\ conflict load p own slots caller /\
    ~ (request load t p ** TT) active.

(* Instrument only the relevant component. For a missing byte the witness
   must compute absence in both the argument heap and the private slots. *)
Inductive cause := Foreign | Uninitialized | Missing.
Definition admitted (why : cause) p (P : model -> Prop) h :=
  P h /\ match why with
    | Foreign => True | Uninitialized => byte_at h p = Noninit
    | Missing => byte_at h p = Noperm end.
Definition local (why : cause) p (S : model -> Prop) h :=
  S h /\ match why with Missing => byte_at h p = Noperm | _ => True end.
Definition external (why : cause) p (F : model -> Prop) h :=
  F h /\ match why with Foreign => byte_at h p <> Noperm | _ => True end.

Theorem exhibit why load t p P S F :
  word t -> (why = Uninitialized -> load = true) ->
  (exists whole, ((admitted why p P ** local why p S) ** external why p F) whole) ->
  interrupted load t p P S F.
Proof.
  intros W R (whole & active & caller & K & (own & slots & J & [O B] & [L C]) & [H D]).
  assert (E : conflict load p own slots caller).
  { destruct why; simpl in *; unfold conflict; auto. }
  exists own, slots, active, caller, whole.
  exact (conj O (conj L (conj H (conj J (conj K (conj E
    (denied load t p own slots active caller whole W J K E))))))).
Qed.
End AccessSplit.
