#include "verification_stdlib.h"

/*@ Extern Coq (shifted: Z -> Z) (shift_result: Z -> Z -> Prop)
               (valid_input below reached: Z -> Prop) */
/*@ Import Coq Require Import Threshold */

int shift(int x)
  /*@ Require 0 <= x && x <= 20 && emp
      Ensure shift_result(x, __return) && emp */
{
    return x + 3;
}

int classify(int y)
  /*@ Require emp
      Ensure ((__return == 0 && below(y)) ||
              (__return != 0 && reached(y))) && emp */
{
    return y >= 10;
}

void record(int *slot, int v)
  /*@ Require undef_data_at(slot, int)
      Ensure data_at(slot, int, v) */;

int client(int n)
  /*@ Require valid_input(n) && emp
      Ensure ((n >= 7 && __return == 1) || (n < 7 && __return == 0)) && emp */
{
    int y = shift(n);
    int answer;
    record(&answer, classify(y) != 0);
    return answer;
}
