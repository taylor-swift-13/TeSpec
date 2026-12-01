#include "verification_stdlib.h"
int abs(int x)
/*@ Require emp Ensure ((x >= 0 && __return == x) || (-2147483648 < x && x < 0 && __return == -x) || (x == -2147483648 && __return == x)) && emp */
{ if (x >= 0) { return x; } else { return -x; } }
