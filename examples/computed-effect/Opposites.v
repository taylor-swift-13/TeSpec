From Coq Require Import List ZArith.
Import ListNotations.
Local Open Scope Z_scope.

Definition opposites (n : Z) : list Z := [n; -n].
