#include <assert.h>

static int calls;
static void nested(void (*g)()) { ++calls; g(); }

int main(void) {
    TARGET(nested);
    assert(calls == 0);
}
