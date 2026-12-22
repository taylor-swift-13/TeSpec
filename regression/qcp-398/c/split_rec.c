#include <assert.h>

int main(void) {
    struct list c = {3, 0}, b = {2, &c}, a = {1, &b};
    struct list *p = 0, *q = 0;
    TARGET(&a, &p, &q);
    assert(p == &c && c.next == &a && !a.next && q == &b && !b.next);
    assert(a.data == 1 && b.data == 2 && c.data == 3);
}
