#include <assert.h>

int main(void) {
    for (int i = 0; i < 100; ++i) a[i] = i;
    int result = TARGET();
    assert(result == 4950);
    for (int i = 0; i < 100; ++i) assert(a[i] == i);
}
