#include <assert.h>

static int calls;
int func_call_source_order(int tag) {
    assert(tag == 2);
    ++calls;
    return 2;
}

int main(void) {
    int result = TARGET(2);
    assert(calls == 1 && result == 0);
}
