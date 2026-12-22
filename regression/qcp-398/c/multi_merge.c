#include <assert.h>

// The source declares merge. Supply its operation on the two singleton tails.
struct list *merge(struct list *x, struct list *y) {
    assert(x && y && !x->next && !y->next && !x->prev && !y->prev);
    x->next = y;
    y->prev = x;
    return x;
}

int main(void) {
    struct list a = {.data = 1}, b = {.data = 2}, c = {.data = 3};
    struct list *result = TARGET(&a, &b, &c);
    assert(result == &a && !a.prev && a.next == &b && b.prev == &a);
    assert(b.next == &c && c.prev == &b && !c.next);
    assert(a.data == 1 && b.data == 2 && c.data == 3);
}
