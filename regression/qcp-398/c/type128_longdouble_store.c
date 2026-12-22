#include <assert.h>

int main(void) {
    _BitInt(128) p = -1;
    unsigned _BitInt(128) q = 0;
    __int128 r = -1;
    long double x = 1.0L;
    TARGET(&p, &q, &r, &x);
    assert(p == 1 && q == 2 && r == 3 && x == 0.0L);
}
