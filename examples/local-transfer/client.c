#include "verification_stdlib.h"

/*@ Extern Coq (saved : Z -> Z -> Assertion) */
/*@ Import Coq Require Import Saved */

void put(int *p, int value)
  /*@ Require data_at(p, int, 0)
      Ensure data_at(p, int, value) */;

void save(int *p, int value)
  /*@ Require data_at(p, int, 0)
      Ensure saved(p, value) */
{
    put(p, value);
}

int client(int *p, int *q)
  /*@ With n
      Require 0 <= n && n <= 100 && data_at(p, int, 0) * data_at(q, int, n)
      Ensure __return == 7 + n && data_at(p, int, 7) * data_at(q, int, n) */
{
    save(p, 7);
    /*@ saved(p, 7) which implies data_at(p, int, 7) */
    return *p + *q;
}
