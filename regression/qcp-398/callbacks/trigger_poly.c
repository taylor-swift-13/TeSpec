#include <assert.h>

static unsigned int constant(void *arg) { (void)arg; return 13; }
static hash_fn exposed;
void expose_poly_spec(hash_fn hash) { exposed = hash; }

int main(void) {
    TARGET(constant);
    assert(exposed == constant && exposed(0) == 13);
}
