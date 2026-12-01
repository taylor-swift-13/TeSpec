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

int main()
/*@ Require emp Ensure __return == 0 && emp */
{
    int a[3] = { 0, 1, 2 };
    int zero = array_load_read((int*)&a, 3, 0);
/*@ zero == 0 */
    int *first = a;
/*@ exists (xs: list Z), Znth(0,xs,0) == 0 && IntArray::full(a,3,xs) */
    int one = array_load_read((int*)&a, 3, 1);
/*@ one == 1 */
    int *second = a + 1;
/*@ exists (xs: list Z), Znth(1,xs,0) == 1 && IntArray::full(a,3,xs) */
    int two = array_load_read((int*)&a, 3, 2);
/*@ two == 2 */
    int *third = a + 2;
/*@ exists (xs: list Z), Znth(2,xs,0) == 2 && IntArray::full(a,3,xs) */
  return 0;
}
