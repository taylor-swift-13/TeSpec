From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope Z_scope.
Local Open Scope sac.

Fixpoint trail (p : Z) (xs : list Z) : Assertion :=
  match xs with
  | nil => emp
  | v :: tail => p # Int |-> v ** trail (p + 4) tail
  end.
