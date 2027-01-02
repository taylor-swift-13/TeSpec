(* Append to AccessReplay.v and AccessSplit.v in the original QCP unit.
   The front end supplies the syntax, not a successful trace or an address
   of a failing access. Words are signed (false) or unsigned (true). *)
Import AccessReplay AccessSplit.
Module AccessPrefix.

Definition ty (u : bool) := if u then FET_uint else FET_int.
Lemma width u : word (ty u).
Proof. destruct u; unfold word; simpl; auto. Qed.

(* A closed scalar context can contain one hole, the load of the sole pointer
   parameter. An operand on the other side must terminate without a request.
   Thus reordering the operands cannot pick a different first access. *)
Inductive bin := Add | Sub | Mul.
Inductive expr := Lit (u : bool) (n : Z) | Deref | Neg (x : expr)
                | Bin (op : bin) (x y : expr).
Inductive outcome := Num (u : bool) (n : Z) | Load | Reject.

Definition range (u : bool) n :=
  if u then andb (Z.leb 0 n) (Z.ltb n 4294967296)
  else andb (Z.leb (-2147483648) n) (Z.ltb n 2147483648).
Definition literal u n := if range u n then Num u n else Reject.
Definition arithmetic u n :=
  if u : bool then Num true (n mod 4294967296) else literal false n.
Definition combine_result op a b :=
  match a,b with
  | Load, Num _ _ | Num _ _, Load => Load
  | Num u x, Num v y =>
    if Bool.eqb u v then
      arithmetic u (match op with Add => x+y | Sub => x-y | Mul => x*y end)
    else Reject
  | _,_ => Reject
  end.
Fixpoint run (e : expr) : outcome :=
  match e with
  | Lit u n => literal u n
  | Deref => Load
  | Neg x => match run x with Num u n => arithmetic u (-n) | b => b end
  | Bin op x y => combine_result op (run x) (run y)
  end.

Inductive pure : expr -> Prop :=
| constant u n : range u n = true -> pure (Lit u n)
| negative x u n : pure x -> run (Neg x) = Num u n -> pure (Neg x)
| binary op x y u n : pure x -> pure y ->
    combine_result op (run x) (run y) = Num u n -> pure (Bin op x y).
Inductive needs : expr -> Prop :=
| access : needs Deref
| under_neg x : needs x -> needs (Neg x)
| under_left op x y : needs x -> pure y -> needs (Bin op x y)
| under_right op x y : pure x -> needs y -> needs (Bin op x y).

Lemma pure_total e : pure e -> exists u n, run e = Num u n.
Proof.
  intro H. destruct H.
  - exists u,n. cbn [run]. unfold literal. now rewrite H.
  - exists u,n. assumption.
  - exists u,n. assumption.
Qed.

Lemma analyze e :
  match run e with Num _ _ => pure e | Load => needs e | Reject => True end.
Proof.
  induction e as [u n| |x IH|op x IH y J]; cbn [run].
  - unfold literal. destruct (range u n) eqn:E; [constructor; exact E|exact I].
  - constructor.
  - destruct (run x) as [u n| |] eqn:X; [|constructor; assumption|exact I].
    destruct (arithmetic u (-n)) as [v m| |] eqn:Y.
    + eapply negative; [exact IH|cbn [run]; rewrite X; exact Y].
    + unfold arithmetic, literal in Y. destruct u; [discriminate|].
      destruct (range _ _); discriminate.
    + exact I.
  - destruct (run x) as [u n| |] eqn:X; destruct (run y) as [v m| |] eqn:Y;
      try exact I; try solve [apply under_left; assumption | apply under_right; assumption].
    destruct (combine_result op (Num u n) (Num v m)) as [w z| |] eqn:E.
    + eapply binary; [exact IH|exact J|rewrite X,Y; exact E].
    + unfold combine_result in E. destruct (Bool.eqb u v); [|discriminate].
      unfold arithmetic, literal in E. destruct u; [discriminate|].
      destruct (range _ _); discriminate.
    + exact I.
Qed.

(* A prefix ends at the first statement whose evaluation can touch memory.
   Local variable lookups use the argument register; the corresponding stack
   slot is required by [certifies] below. A store evaluates its RHS before
   requesting write permission. The LHS must be a non-null pointer. *)
Inductive stmt := Ret (e : expr) | Init (u : bool) (e : expr) | Put (e : expr).
Definition rhs s := match s with Ret e | Init _ e | Put e => e end.
Definition first (u : bool) (p : Z) s : option bool :=
  match s with
  | Put e =>
    if Z.eqb p 0 then None else
    match run e with
    | Num v _ => if Bool.eqb u v then Some false else None
    | Load => Some true
    | Reject => None
    end
  | _ => match run (rhs s) with Load => Some true | _ => None end
  end.
Inductive demand (u : bool) (p : Z) : stmt -> bool -> Prop :=
| returned e : needs e -> demand u p (Ret e) true
| initialized v e : needs e -> demand u p (Init v e) true
| rhs_read e : p <> 0 -> needs e -> demand u p (Put e) true
| committed e n : p <> 0 -> pure e -> run e = Num u n -> demand u p (Put e) false.
Lemma first_sound u p s load : first u p s = Some load -> demand u p s load.
Proof.
  destruct s as [e|v e|e]; pose proof (analyze e) as H; cbn [first rhs].
  1,2: destruct (run e); intro E; inversion E; constructor; assumption.
  destruct (Z.eqb p 0) eqn:N; [discriminate|]. apply Z.eqb_neq in N.
  destruct (run e) as [v n| |] eqn:E; [|intro D; inversion D; constructor; assumption|discriminate].
  destruct (Bool.eqb u v) eqn:B; [|discriminate]. apply Bool.eqb_prop in B.
  subst v. intro D. inversion D. eapply committed; eassumption.
Qed.

Lemma needs_run e : needs e -> run e = Load.
Proof.
  intro N. induction N; cbn [run].
  - reflexivity.
  - now rewrite IHN.
  - destruct (pure_total _ H) as [u [n E]]. now rewrite IHN,E.
  - destruct (pure_total _ H) as [u [n E]]. now rewrite IHN,E.
Qed.
Lemma first_complete u p s load : demand u p s load -> first u p s = Some load.
Proof.
  intro A. destruct A; cbn [first rhs].
  - now rewrite (needs_run _ H).
  - now rewrite (needs_run _ H).
  - rewrite (proj2 (Z.eqb_neq _ _) H). now rewrite (needs_run _ H0).
  - rewrite (proj2 (Z.eqb_neq _ _) H), H1. destruct u; reflexivity.
Qed.
Lemma unique_request u p s load :
  first u p s = Some load -> forall other, demand u p s other -> other = load.
Proof.
  intros A other H. pose proof (first_complete _ _ _ _ H). congruence.
Qed.

(* C main declares a scalar or array and passes the address of one word,
   or passes a null pointer. The allocator supplies a base, never the result
   of indexing. A missing initializer is distinguished from an unknown value. *)
Inductive driver := Null | Object (count index : nat) (initializer : option expr).
Definition cell := (Z * option Z)%type.
Fixpoint cells (n : nat) (base : Z) (v : option Z) : list cell :=
  match n with O => nil | S k => cons (base,v) (cells k (base+4) v) end.
Definition call (u : bool) (base : Z) d : option (Z * list cell) :=
  match d with
  | Null => Some (0,nil)
  | Object n i init =>
    if andb (Nat.ltb i n)
        (andb (Z.ltb 0 base) (andb (Z.eqb (base mod 4) 0)
          (Z.leb (base + 4*Z.of_nat n) 4294967296))) then
      let address := base + 4*Z.of_nat i in
      match init with
      | None => Some (address,cells n base None)
      | Some e =>
        match run e with
        | Num v z => if andb (Nat.eqb n 1) (Bool.eqb v u)
                     then Some (address,cells n base (Some z)) else None
        | _ => None
        end
      end
    else None
  end.
Definition at_word (u : bool) (c : cell) : model -> Prop :=
  match snd c with
  | None => (if u then undef_store_uint else undef_store_int) (fst c)
  | Some z => (if u then store_uint else store_int) (fst c) z
  end.
Fixpoint image u (xs : list cell) : model -> Prop :=
  match xs with
  | nil => emp
  | cons x rest => match rest with nil => at_word u x
                      | _ => at_word u x ** image u rest end
  end.

Lemma present u a v h : at_word u (a,v) h -> byte_at h a <> Noperm.
Proof.
  intro A. destruct (unit_join h) as [f [_ J]]. destruct v as [v|].
  - assert (R : (request true (ty u) a ** TT) h).
    { exists h,f. split; [exact J|]. split; [|exact I].
      destruct u; exists v; exact A. }
    destruct (first_byte _ _ _ _ (width u) R) as [z E]; congruence.
  - apply (first_byte false (ty u) a h (width u)).
    exists h,f. split; [exact J|]. split; [destruct u; exact A|exact I].
Qed.
Lemma inside u p v f xs :
  List.In (p,v) xs -> image u xs f -> byte_at f p <> Noperm.
Proof.
  revert f. induction xs as [|x xs IH]; intros f E F; [contradiction|].
  destruct xs as [|y ys].
  - destruct E as [->|[]]. exact (present _ _ _ _ F).
  - destruct F as (a & b & J & A & B). destruct E as [->|E].
    + eapply (project_byte false p a b f J). exact (present _ _ _ _ A).
    + eapply (project_byte false p b a f (join_comm _ _ _ J)). exact (IH b E B).
Qed.

(* A caller-owned cell can be perfectly adequate in the whole C image.
   Distinguish absence of local permission from an absent or raw byte. *)
Lemma lift_frame (P : model -> Prop) h f w :
  join h f w -> (P ** TT) h -> (P ** TT) w.
Proof.
  intros J (x & y & K & H & _).
  destruct K as [K [[U V] W]], J as [J [[A B] C]].
  destruct (Mem.mem_join_assoc2 K J) as [m [_ M]].
  exists x, (@ConAssertion.mk_Lstate naive_C_Rules.sts m
     (fun t => ConAssertion.s_STS y t /\ ConAssertion.s_STS f t)
     (fun t => ConAssertion.s_token y t \/ ConAssertion.s_token f t)).
  split; [|exact (conj H I)]. split; [exact M|]. split.
  - clear - U V A B. cbv. cbv in U,V,A,B. firstorder.
  - clear - W C. cbv. cbv in W,C. firstorder.
Qed.

Lemma word_forget a z h : store_4byte a z h -> store_4byte_noninit a h.
Proof.
  intros (a1 & a2 & a3 & a4 & _ &
    b1 & h1 & J & A & b2 & h2 & K & B & b3 & b4 & L & C & D).
  exists b1,h1. split; [assumption|]. split.
  - exact (mstore_mstore_noninit _ _ _ A).
  - exists b2,h2. split; [assumption|]. split.
    + exact (mstore_mstore_noninit _ _ _ B).
    + exists b3,b4. exact (conj L (conj (mstore_mstore_noninit _ _ _ C)
                                      (mstore_mstore_noninit _ _ _ D))).
Qed.

Lemma access_one u p v f load : (load = true -> v <> None) ->
  at_word u (p,v) f -> (request load (ty u) p ** TT) f.
Proof.
  intros N F. destruct (unit_join f) as [e [_ J]].
  exists f,e. split; [assumption|]. split; [|exact I].
  destruct load; destruct v as [z|].
  - destruct u; exists z; exact F.
  - exfalso; exact (N eq_refl eq_refl).
  - destruct u; destruct F as [[V _] H]; exact (conj V (word_forget _ _ _ H)).
  - destruct u; exact F.
Qed.

Lemma accessible u p v f xs load :
  List.In (p,v) xs -> (load = true -> v <> None) ->
  image u xs f -> (request load (ty u) p ** TT) f.
Proof.
  revert f. induction xs as [|x xs IH]; intros f E N F; [contradiction|].
  destruct xs as [|y ys].
  - destruct E as [->|[]]. exact (access_one _ _ _ _ _ N F).
  - destruct F as (a & b & J & A & B). destruct E as [->|E].
    + eapply (lift_frame _ _ _ _ J). exact (access_one _ _ _ _ _ N A).
    + eapply (lift_frame _ _ _ _ (join_comm _ _ _ J)). exact (IH b E N B).
Qed.

(* A frame conflict is invariant under every compatible allocation of
   locals. Initialisation is an observation of the actual input. Absence
   at zero is an allocation discipline, not an axiom of QCP word stores. *)
Definition side why (p : Z) (o l : model) :=
  match why with
  | Foreign => True
  | Uninitialized => byte_at o p = Noninit
  | Missing => byte_at l p = Noperm
  end.
Definition origin why (read : bool) p (owned rest : list cell) (R : model -> Prop) :=
  match why with
  | Foreign => exists v, List.In (p,v) rest /\ (read = true -> v <> None)
  | Uninitialized => read = true /\ List.In (p,None) owned
  | Missing => p = 0 /\ (R |-- emp)
  end.
Definition blocked_at u p s load active :=
  demand u p s load /\ (forall other, demand u p s other -> other = load) /\
  ~ (request load (ty u) p ** TT) active.

Theorem uniform u p s load why own rest R :
   first u p s = Some load -> origin why load p own rest R ->
   forall o l a f w, R o -> image u rest f ->
     join o l a -> join a f w -> side why p o l -> blocked_at u p s load a.
Proof.
  intros A B o l a f w O F J K E.
  split; [now apply first_sound|]. split; [exact (unique_request _ _ _ _ A)|].
  eapply (denied _ _ _ _ _ _ _ _ (width u) J K).
  destruct why; unfold origin, side in *; unfold conflict.
  - destruct B as [v [H _]]. left. exact (inside _ _ _ _ _ H F).
  - right; left. exact (conj (proj1 B) E).
  - right; right. split; [|exact E].
    destruct (proj2 B o O) as [V _]. unfold byte_at. rewrite V. reflexivity.
Qed.
Theorem whole_request u p load own rest R :
   origin Foreign load p own rest R ->
   forall f a w, image u rest f -> join a f w -> (request load (ty u) p ** TT) w.
Proof.
  intros [v [E N]] f a w F K. apply (lift_frame _ _ _ _ (join_comm _ _ _ K)).
  exact (accessible _ _ _ _ _ _ E N F).
Qed.

(* The concrete witness realizes the initializer mask on all four bytes.
   The universal statement below needs only its first byte on a failed read. *)
Definition raw4 h p := byte_at h p = Noninit /\ byte_at h (p+1) = Noninit /\
  byte_at h (p+2) = Noninit /\ byte_at h (p+3) = Noninit.
Fixpoint mask (xs : list cell) h : Prop :=
  match xs with
  | nil => True
  | cons (p,None) rest => raw4 h p /\ mask rest h
  | cons (_,Some _) rest => mask rest h
  end.
Definition captured u xs h := image u xs h /\ mask xs h.

Lemma marked xs p h : List.In (p,None) xs -> mask xs h -> byte_at h p = Noninit.
Proof.
  induction xs as [|[a [v|]] rest IH]; cbn; intros E H; [contradiction| |].
  - destruct E as [E|E]; [discriminate|exact (IH E H)].
  - destruct E as [E|E].
    + injection E as ->. exact (proj1 (proj1 H)).
    + exact (IH E (proj2 H)).
Qed.

Definition allocator why l :=
  match why with Missing => byte_at l 0 = Noperm | _ => True end.

Lemma observed_side why load p own rest R o l :
  origin why load p own rest R -> mask own o -> allocator why l -> side why p o l.
Proof.
  intros B M A. destruct why.
  - exact I.
  - exact (marked _ _ _ (proj2 B) M).
  - rewrite (proj1 B). exact A.
Qed.

Definition certifies u base d s p load why own rest (R S : model -> Prop) :=
  call u base d = Some (p, List.app own rest) /\
  first u p s = Some load /\ origin why load p own rest R /\
  (exists o l a f w b, R o /\ captured u own o /\ S l /\
    (store_ptr b p ** TT) l /\ captured u rest f /\
    join o l a /\ join a f w /\ side why p o l /\ blocked_at u p s load a) /\
  (forall o l a f w, R o -> image u rest f -> join o l a -> join a f w ->
    side why p o l -> blocked_at u p s load a) /\
  (forall o l a f w, R o -> mask own o -> image u rest f ->
    join o l a -> join a f w -> allocator why l -> blocked_at u p s load a) /\
  (why = Foreign -> forall f a w, image u rest f -> join a f w ->
    (request load (ty u) p ** TT) w).

Theorem certify u base d s p load why own rest R S b :
  call u base d = Some (p, List.app own rest) ->
  first u p s = Some load -> origin why load p own rest R ->
  (image u own |-- R) -> (S |-- (store_ptr b p ** TT)) ->
  (exists w, ((captured u own ** local why p S) ** captured u rest) w) ->
  certifies u base d s p load why own rest R S.
Proof.
  intros D A B Req Arg (w & a & f & K & (o & l & J & O & [L T]) & F).
  pose proof (uniform _ _ _ _ _ _ _ _ A B) as U.
  pose proof (Req o (proj1 O)) as R0.
  assert (H : side why p o l).
  { destruct why; [exact I | exact (marked _ _ _ (proj2 B) (proj2 O)) | exact T]. }
  split; [exact D|]. split; [exact A|]. split; [exact B|]. split.
  2: { split; [exact U|]. split.
       - intros x y z g t Q M G V W Y. exact (U x y z g t Q G V W (observed_side _ _ _ _ _ _ _ _ B M Y)).
       - intros ->. exact (whole_request _ _ _ _ _ _ B). }
  exists o,l,a,f,w,b. exact (conj R0 (conj O (conj L (conj (Arg l L) (conj F
    (conj J (conj K (conj H (U o l a f w R0 (proj1 F) J K H))))))))).
Qed.
(* Descend through the finite support of one operand. Each leaf performs
   a ground lookup on the other operand. No fresh-address search or case
   split on an arbitrary memory address is needed at the call site. *)
Lemma split_support m n z :
    Mem.disjoint m z -> Mem.disjoint n z -> Mem.disjoint (Mem.merge m n) z.
Proof.
  intros M N i. specialize (M i). specialize (N i).
  unfold Mem.merge. destruct (m i), (n i), (z i); exact I || contradiction.
Qed.
Lemma raw_support p z :
    z p = Mem.Noperm -> Mem.disjoint (Mem.single_Noninit_mem p) z.
Proof.
  intros H i. unfold Mem.single_Noninit_mem.
  destruct (Mem.addr_eqb i p) eqn:E.
  - apply Mem.addr_eqb_eq in E. subst i. rewrite H. exact I.
  - destruct (z i); exact I.
Qed.
Lemma byte_support p v z :
    z p = Mem.Noperm -> Mem.disjoint (Mem.single_byte_mem p v) z.
Proof.
  intros H i. unfold Mem.single_byte_mem.
  destruct (Mem.addr_eqb i p) eqn:E.
  - apply Mem.addr_eqb_eq in E. subst i. rewrite H. exact I.
  - destruct (z i); exact I.
Qed.
Lemma empty_support z : Mem.disjoint Mem.empty_mem z.
Proof. intro i. unfold Mem.empty_mem. destruct (z i); exact I. Qed.

End AccessPrefix.
