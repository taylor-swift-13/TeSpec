(* The comparison here is the one imported by the QCP proof obligations.
   No encoding of floating point as mathematical reals is involved. *)
From Coq Require Import ZArith.
From SimpleC.SL Require Import FloatLib.
From Flocq.IEEE754 Require Import Binary.

Section Domain.
  Variables prec emax : Z.
  Local Notation F := (binary_float prec emax).
  Local Notation eqF := (fun r x : F => Bcompare prec emax r x = Some Eq).

  Theorem comparison_domain (x : F) :
    (exists r, eqF r x) <-> is_nan prec emax x = false.
  Proof.
    split.
    - intros [r H]. destruct x; try reflexivity. destruct r; discriminate.
    - intros H. exists x.
      destruct x as [s|[]|s pl ok|[] m e ok]; try reflexivity; try discriminate;
        cbn; rewrite Z.compare_refl, Pos.compare_refl; reflexivity.
  Qed.

  (* Admitting both zeros is an independent fact about comparison. *)
  Theorem zero_pair :
    let p := B754_zero prec emax false in
    let n := B754_zero prec emax true in
    eqF p p /\ eqF n p /\ p <> n.
  Proof. repeat split; discriminate. Qed.
End Domain.

Theorem identity32_domain (x : fp32) :
  (exists r, fp32_eq r x) <-> ~ fp32_isNaN x.
Proof.
  unfold fp32_eq, fp32_compare, fp32_isNaN.
  etransitivity; [apply comparison_domain|].
  destruct (is_nan _ _ x); intuition discriminate.
Qed.

Theorem identity64_domain (x : fp64) :
  (exists r, fp64_eq r x) <-> ~ fp64_isNaN x.
Proof.
  unfold fp64_eq, fp64_compare, fp64_isNaN.
  etransitivity; [apply comparison_domain|].
  destruct (is_nan _ _ x); intuition discriminate.
Qed.

Corollary nan_counterexamples :
  (~ exists r, fp32_eq r fp32_nan) /\ (~ exists r, fp64_eq r fp64_nan).
Proof.
  rewrite identity32_domain, identity64_domain.
  split; intro H; apply H; reflexivity.
Qed.
