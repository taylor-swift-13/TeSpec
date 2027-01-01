From SimpleC.Verification Require Import VCPrelude.
Import naive_C_Rules.
Local Open Scope sac.
Local Open Scope Z_scope.

Definition saved (p value : Z) : Assertion := p # Int |-> value.
