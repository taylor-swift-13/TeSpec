#include "verification_stdlib.h"
#include "verification_list.h"
#include "int_array_def.h"

/*@ Extern Coq (opposites : Z -> list Z) */
/*@ Import Coq Require Import Opposites */

int *make_pair(int x)
/*@ Require 0 <= x && emp
    Ensure __return != 0 && IntArray::full(__return, 2, opposites(x)) */;

int *client(int x)
/*@ Require 0 <= x && emp
    Ensure __return != 0 && IntArray::full(__return, 2, cons(x, cons(-x, nil))) */
{
    return make_pair(x);
}
