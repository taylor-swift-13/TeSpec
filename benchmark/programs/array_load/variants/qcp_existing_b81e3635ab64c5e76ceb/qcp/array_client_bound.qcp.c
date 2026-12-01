#include "verification_stdlib.h"
#include "verification_stdlib.h"



#include "int_array_def.h"

int read (int *p, int n, int i)
/*@ With (l: list Z) Require 0 <= i && i < n && IntArray::full(p,n,l) Ensure __return == Znth(i,l,0) && IntArray::full(p,n,l) */
{
  return p[i];
}

int array_load_read (int *p, int n, int i)
/*@ With (l: list Z) Require 0 <= i && i < n && IntArray::full(p,n,l) Ensure exists l2, IntArray::full(p,n,l2) */
{
  return p[i];
}
int verify_main(int *a)
/*@ With a0 Require a == a0 && IntArray::full(a,3,cons(0,cons(1,cons(2,nil)))) Ensure exists (out: list Z), __return == 0 && IntArray::full(a0,3,out) */
{
    
    int zero = array_load_read(a, 3, 0);
/*@ zero == 0 */
    int *first = a;
/*@ exists (xs: list Z), Znth(0,xs,0) == 0 && IntArray::full(a,3,xs) */
    int one = array_load_read(a, 3, 1);
/*@ one == 1 */
    int *second = a + 1;
/*@ exists (xs: list Z), Znth(1,xs,0) == 1 && IntArray::full(a,3,xs) */
    int two = array_load_read(a, 3, 2);
/*@ two == 2 */
    int *third = a + 2;
/*@ exists (xs: list Z), Znth(2,xs,0) == 2 && IntArray::full(a,3,xs) */
  return 0;
}
