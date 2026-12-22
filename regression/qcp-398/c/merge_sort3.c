#include <assert.h>
#include <stdlib.h>

// Only the short-list branch is exercised. Fail if the unavailable branch runs.
struct list *merge_sort2(struct list *x) { (void)x; abort(); }
int length(struct list *x) {
    int n = 0;
    for (; x; x = x->next) ++n;
    return n;
}
static int called;
struct list *insertion_sort(struct list *x) {
    ++called;
    struct list *out = 0;
    while (x) {
        struct list **at = &out, *next = x->next;
        while (*at && (*at)->data < x->data) at = &(*at)->next;
        x->next = *at;
        *at = x;
        x = next;
    }
    return out;
}

int main(void) {
    struct list b = {2, 0}, a = {1, &b}, c = {3, &a};
    struct list *out = TARGET(&c);
    assert(called == 1 && out == &a && a.next == &b && b.next == &c && !c.next);
    assert(a.data == 1 && b.data == 2 && c.data == 3);
}
