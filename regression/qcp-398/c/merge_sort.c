#include <assert.h>

int main(void) {
    struct list b = {2, 0}, a = {1, &b}, c = {3, &a};
    struct list *out = TARGET(&c);
    assert(out == &a && a.next == &b && b.next == &c && !c.next);
    assert(a.data == 1 && b.data == 2 && c.data == 3);
}
