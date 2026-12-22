#include <assert.h>

int main(void) {
    struct list c = {3, 0}, b = {2, 0}, a = {1, &c};
    struct list *out = TARGET(&a, &b);
    assert(out == &a && a.next == &b && b.next == &c && !c.next);
    assert(a.data == 1 && b.data == 2 && c.data == 3);
}
