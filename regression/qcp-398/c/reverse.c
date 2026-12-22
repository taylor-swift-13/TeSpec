#include <assert.h>

int main(void) {
    int x = 2, y = 5;
    struct list last = {.data = &y}, first = {.data = &x, .next = &last};
    struct list *result = TARGET(&first);
    assert(result == &last && last.next == &first && !first.next);
    assert(last.data == &y && first.data == &x && x == 2 && y == 5);
}
