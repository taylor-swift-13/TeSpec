From Coq Require Import ZArith.
Local Open Scope Z_scope.

Definition shifted (x : Z) : Z := x + 3.
Definition shift_result (x r : Z) : Prop := 0 <= x /\ r = shifted x.
Definition below (x : Z) : Prop := x < 10.
Definition reached (x : Z) : Prop := ~ below x.
Definition valid_input (x : Z) : Prop := 0 <= x <= 20.
