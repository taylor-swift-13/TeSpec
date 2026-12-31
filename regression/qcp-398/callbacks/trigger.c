#include <assert.h>

static void preserve(int *p) { (void)p; }
static int exposures;
void expose_spec(void (*f)(int *)) {
    assert(f == preserve);
    ++exposures;
}

int main(void) {
    int value = 7;
    TARGET(preserve, &value);
    assert(exposures == 1 && value == 7);
}
