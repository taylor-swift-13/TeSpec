(* Evaluation-order independent first events for finite, pure prefixes.
   A binding uses the value of its two operands. Either operand may run
   first. The continuation runs only after two successful evaluations. *)
From Coq Require Import ZArith Bool List.

Module PrefixOrder.
Local Open Scope Z_scope.

Record word := W { u : bool; number : Z }.
Inductive op := Plus | Minus | Times | Neg | Lt | Le | Eq | Ne | Gt | Ge.
Inductive reason := Uninitialized | Missing | Foreign.
Inductive event :=
| Denied (why : reason) (load unsigned : bool) (address : Z)
| Overflow (operator : op) (x y : Z)
| Refused.
Inductive answer := Value (w : word) | Stop (f : event).
Inductive tree :=
| Done (r : answer)
| Both (left right : tree) (next : word -> word -> tree).

Inductive runs : tree -> answer -> Prop :=
| leaf r : runs (Done r) r
| first l r k f : runs l (Stop f) -> runs (Both l r k) (Stop f)
| second l r k f : runs r (Stop f) -> runs (Both l r k) (Stop f)
| enter l r k x y a :
    runs l (Value x) -> runs r (Value y) -> runs (k x y) a ->
    runs (Both l r k) a.

Definition same (x y : event) : {x = y} + {x <> y}.
Proof. decide equality; try apply Z.eq_dec; decide equality. Defined.

Fixpoint summary (t : tree) : option answer :=
  match t with
  | Done r => Some r
  | Both l r k =>
    match summary l, summary r with
    | None, _ | _, None => None
    | Some (Value x), Some (Value y) => summary (k x y)
    | Some (Stop a), Some (Stop b) =>
        if same a b then Some (Stop a) else None
    | Some (Stop a), _ | _, Some (Stop a) => Some (Stop a)
    end
  end.

Definition unique (t : tree) (a : answer) :=
  runs t a /\ forall b, runs t b -> a = b.
Definition conflict (t : tree) :=
  exists a b, a <> b /\ runs t (Stop a) /\ runs t (Stop b).
Definition reflects (t : tree) (s : option answer) :=
  match s with Some a => unique t a | None => conflict t end.

Lemma lift_conflict t v :
    (forall f, runs t (Stop f) -> runs v (Stop f)) ->
    conflict t -> conflict v.
Proof.
  intros H [a [b [N [A B]]]]. exists a, b. auto.
Qed.

Local Ltac impossible_run E F :=
  match goal with
  | D : runs _ _ |- _ => first [discriminate (E _ D) | discriminate (F _ D)]
  end.

Theorem reflects_summary t : reflects t (summary t).
Proof.
  induction t as [a|l L r R k K].
  - cbn. split. constructor. intros b H. now inversion H.
  - cbn [summary].
    destruct (summary l) as [[x|a]|], (summary r) as [[y|b]|];
      cbn [reflects] in L, R.
    all: try solve [eapply lift_conflict; [intros; apply first; eassumption|exact L]].
    all: try solve [eapply lift_conflict; [intros; apply second; eassumption|exact R]].
    all: destruct L as [L E], R as [R F].
    + specialize (K x y). destruct (summary (k x y)) as [v|].
      * destruct K as [V G]. split. eapply enter; eauto.
        intros c H. inversion H; subst.
        -- match goal with D : runs l _ |- _ => discriminate (E _ D) end.
        -- match goal with D : runs r _ |- _ => discriminate (F _ D) end.
        -- match goal with A : runs l (Value ?p), B : runs r (Value ?q),
                          C : runs (k ?p ?q) _ |- _ =>
             pose proof (E _ A) as U; pose proof (F _ B) as V';
             inversion U; inversion V'; subst; auto end.
      * eapply (lift_conflict (k x y)); [intros; eapply enter; eauto|exact K].
    + split. apply second; exact R.
      intros c H. inversion H; subst; eauto.
      all: impossible_run E F.
    + split. apply first; exact L.
      intros c H. inversion H; subst; eauto; impossible_run E F.
    + destruct (same a b) as [->|N].
      * split. apply first; exact L.
        intros c H. inversion H; subst; eauto; impossible_run E F.
      * exists a, b. split; auto. split; [apply first|apply second]; assumption.
Qed.

Theorem complete t a : summary t = Some a <-> unique t a.
Proof.
  pose proof (reflects_summary t) as H.
  destruct (summary t) as [v|].
  - split. intros E. injection E as E. now subst.
    intros [R _]. destruct H as [_ D]. now rewrite (D _ R).
  - split. discriminate. intros [_ D].
    destruct H as [x [y [N [X Y]]]]. specialize (D _ X) as P.
    specialize (D _ Y) as Q. congruence.
Qed.

Definition must_stop t f := unique t (Stop f) /\ f <> Refused.
Lemma certify t f : summary t = Some (Stop f) -> f <> Refused -> must_stop t f.
Proof. unfold must_stop. rewrite complete. auto. Qed.

(* Concrete instantiation. All successful reads are pure. Writing a cell
   successfully ends this fragment before the new state can be observed. *)
Definition refuse := Done (Stop Refused).
Definition literal (unsigned : bool) n :=
  let min := if unsigned then 0 else -2147483648 in
  if (min <=? n) && (n <? min + 4294967296)
  then Done (Value (W unsigned n)) else refuse.
Definition test (b : bool) := literal false (if b then 1 else 0).
Definition compute (o : op) (a b : word) :=
  let unsigned := u a || u b in
  let convert := fun w => if unsigned then number w mod 4294967296 else number w in
  let x := convert a in let y := convert b in
  let arith := fun z =>
    if unsigned then literal true (z mod 4294967296)
    else if (-2147483648 <=? z) && (z <? 2147483648)
         then literal false z else Done (Stop (Overflow o x y)) in
  match o with
    | Plus => arith (x + y) | Minus => arith (x - y)
    | Times => arith (x * y) | Neg => arith (-x)
    | Lt => test (x <? y) | Le => test (x <=? y)
    | Gt => test (y <? x) | Ge => test (y <=? x)
    | Eq => test (x =? y) | Ne => test (negb (x =? y))
  end.
Definition seq t (k : word -> tree) := Both t (literal false 0) (fun x _ => k x).
Definition branch t yes no := seq t (fun w => if number w =? 0 then no else yes).

Record cell := Cell { addr : Z; uns : bool; content : option Z }.
Definition access (own frame : list cell) (load unsigned : bool) (p : Z) :=
  let denied := fun r => Done (Stop (Denied r load unsigned p)) in
  let points := fun c => addr c =? p in
  match find points own with
  | Some c =>
    if load && Bool.eqb (uns c) unsigned then
      match content c with Some n => literal unsigned n | None => denied Uninitialized end
    else refuse
  | None =>
    match find points frame with
    | Some c => if Bool.eqb (uns c) unsigned then denied Foreign else refuse
    | None => denied Missing
    end
  end.
End PrefixOrder.
