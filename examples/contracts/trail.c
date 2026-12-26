/*@ Extern (trail : Z -> list Z -> Assertion) */
/*@ Import Coq Require Import Trail */
int size(int *p)
/*@ With (xs : list Z)
    Require trail(p, xs)
    Ensure __return == Zlength(xs) && trail(p, xs) */;
