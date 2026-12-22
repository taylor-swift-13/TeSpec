#include <assert.h>

static int calls;
static void callback(void) { ++calls; }

int main(void) {
    TARGET(callback);
    assert(calls == 1);
}
