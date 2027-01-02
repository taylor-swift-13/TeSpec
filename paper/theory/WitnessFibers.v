(* At one symbolic cut, live w includes the path, branch and spatial match.
   Local guards observe two projections of w and a common key. *)
From Coq Require Import List Bool.
Import ListNotations.

Module SharedViews.
Section Join.
  Context {W K X Y : Type}.
  Variables (live : W -> Prop) (key : W -> K) (left : W -> X) (right : W -> Y).
  Variables (a b : W -> Prop).
  Hypothesis sub_a : forall w, a w -> live w.
  Hypothesis sub_b : forall w, b w -> live w.

  Definition joint (P : K -> X -> Prop) (Q : K -> Y -> Prop) :=
    exists w, live w /\ P (key w) (left w) /\ Q (key w) (right w).
  Definition separated (P : K -> X -> Prop) (Q : K -> Y -> Prop) :=
    exists u v, a u /\ b v /\ key u = key v /\
                P (key u) (left u) /\ Q (key v) (right v).

  Definition covers {T} (obs : W -> T) (rows : W -> Prop) :=
    forall w, live w -> exists u, rows u /\ key u = key w /\ obs u = obs w.
  Definition rectangular :=
    forall u v, live u -> live v -> key u = key v ->
      exists w, live w /\ key w = key u /\ left w = left u /\ right w = right v.

  (* Neither table needs all the bindings. Each must retain every observable
     pair on its own side, and joining such pairs must introduce no new row. *)
  Theorem split_exact :
    (forall P Q, joint P Q <-> separated P Q) <->
    covers left a /\ covers right b /\ rectangular.
  Proof.
    split.
    - intros H.
      assert (A : covers left a).
      { intros w Hw.
        destruct (proj1 (H (fun k x => k = key w /\ x = left w)
                            (fun _ _ => True))
                      (ex_intro _ w (conj Hw (conj (conj eq_refl eq_refl) I))))
          as (u & v & Hu & _ & _ & L & _).
        now exists u. }
      assert (B : covers right b).
      { intros w Hw.
        destruct (proj1 (H (fun _ _ => True)
                            (fun k y => k = key w /\ y = right w))
                      (ex_intro _ w (conj Hw (conj I (conj eq_refl eq_refl)))))
          as (u & v & _ & Hv & _ & _ & R).
        now exists v. }
      split; [exact A|]. split; [exact B|].
      intros u v Hu Hv E.
      destruct (A u Hu) as (i & Hi & Ki & Li).
      destruct (B v Hv) as (j & Hj & Kj & Rj).
      pose (P := fun k x => k = key u /\ x = left u).
      pose (Q := fun (_ : K) y => y = right v).
      assert (S : separated P Q).
      { exists i, j. unfold P, Q. repeat split; congruence. }
      destruct (proj2 (H P Q) S) as (w & Hw & [Kuw L] & R).
      exists w. auto.
    - intros (A & B & R) P Q. split.
      + intros (w & Hw & Lw & Rw).
        destruct (A w Hw) as (i & Hi & Ki & Li).
        destruct (B w Hw) as (j & Hj & Kj & Rj).
        exists i, j. rewrite Ki, Kj, Li, Rj. auto.
      + intros (u & v & Hu & Hv & E & Lu & Rv).
        destruct (R u v (sub_a _ Hu) (sub_b _ Hv) E) as (w & Hw & Kw & L & Rw).
        exists w. rewrite Kw, L, Rw. rewrite <- E in Rv. auto.
  Qed.

  (* When the spatial match determines one view at a fixed key, use the
     other witness unchanged. The hidden binding itself may be nonunique. *)
  Lemma determined_left :
    (forall u v, live u -> live v -> key u = key v -> left u = left v) ->
    rectangular.
  Proof.
    intros D u v Hu Hv E. exists v.
    specialize (D u v Hu Hv E). repeat split; congruence.
  Qed.

End Join.

(* A finite certificate checks the two inclusions of the observable join.
   A supplied live list must itself cover the intended spatial matches. *)
Section Finite.
  Context {W K X Y : Type}.
  Variables (ws a b : list W) (key : W -> K) (left : W -> X) (right : W -> Y).
  Variables (eqk : forall k l : K, {k = l} + {k <> l})
            (eqx : forall x y : X, {x = y} + {x <> y})
            (eqy : forall x y : Y, {x = y} + {x <> y}).

  Definition joined k x y :=
    existsb (fun u => if eqk (key u) k then
                if eqx (left u) x then true else false else false) a &&
    existsb (fun v => if eqk (key v) k then
                if eqy (right v) y then true else false else false) b.

  Definition row k x y :=
    existsb (fun w => if eqk (key w) k then
                if eqx (left w) x then
                if eqy (right w) y then true else false else false else false) ws.

  Definition check :=
    forallb (fun w => joined (key w) (left w) (right w)) ws &&
    forallb (fun u => forallb (fun v =>
      if eqk (key u) (key v) then row (key u) (left u) (right v)
      else true) b) a.

  Local Ltac eq_tests :=
    repeat match goal with
    | |- context[if ?d then _ else _] => destruct d
    | H : context[if ?d then _ else _] |- _ => destruct d
    end; try discriminate; try congruence.

  (* Directly comparing projections also works for candidate tables that
     include bindings outside ws, provided no spurious pair survives. *)
  Theorem check_exact :
    check = true <->
    forall P Q,
      joint (fun w => In w ws) key left right P Q <->
      separated key left right (fun w => In w a) (fun w => In w b) P Q.
  Proof.
    unfold check. rewrite andb_true_iff, !forallb_forall.
    split.
    - intros [A B] P Q. split.
      + intros (w & Hw & L & R).
        specialize (A w Hw). unfold joined in A.
        rewrite andb_true_iff, !existsb_exists in A.
        destruct A as [(u & Hu & E) (v & Hv & F)].
        exists u, v. eq_tests. repeat split; congruence.
      + intros (u & v & Hu & Hv & E & L & R).
        specialize (B u Hu). rewrite forallb_forall in B.
        specialize (B v Hv). destruct (eqk (key u) (key v)); [|congruence].
        unfold row in B. rewrite existsb_exists in B.
        destruct B as (w & Hw & F). exists w. eq_tests. repeat split; congruence.
    - intros H. split.
      + intros w Hw.
        pose (P := fun k x => k = key w /\ x = left w).
        pose (Q := fun k y => k = key w /\ y = right w).
        assert (J : joint (fun i => In i ws) key left right P Q).
        { exists w. unfold P, Q. auto. }
        destruct (proj1 (H P Q) J) as (u & v & Hu & Hv & E & [Ku Lu] & [Kv Rv]).
        unfold joined. rewrite andb_true_iff, !existsb_exists.
        split; [exists u|exists v]; split; auto; eq_tests.
      + intros u Hu. rewrite forallb_forall. intros v Hv.
        destruct (eqk (key u) (key v)) as [E|]; [|reflexivity].
        pose (P := fun k x => k = key u /\ x = left u).
        pose (Q := fun (_ : K) y => y = right v).
        assert (S : separated key left right (fun w => In w a) (fun w => In w b) P Q).
        { exists u, v. unfold P, Q. repeat split; congruence. }
        destruct (proj2 (H P Q) S) as (w & Hw & [Kw Lw] & Rw).
        unfold Q in Rw. unfold row. rewrite existsb_exists.
        exists w. split; auto. eq_tests.
  Qed.
End Finite.
End SharedViews.

(* The same footprint admits (false,false) and (true,true). A key
   consisting only of the footprint admits the spurious mixed pair. *)
Example footprint_alone :
  let ws := [false;true] in
  SharedViews.check ws ws ws (fun _ => false) (@id bool) (@id bool)
    Bool.bool_dec Bool.bool_dec Bool.bool_dec = false.
Proof. reflexivity. Qed.

Example retain_shared_bit :
  let ws := [false;true] in
  SharedViews.check ws ws ws (@id bool) (@id bool) (@id bool)
    Bool.bool_dec Bool.bool_dec Bool.bool_dec = true.
Proof. reflexivity. Qed.
