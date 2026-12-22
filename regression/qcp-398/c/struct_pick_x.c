#include <assert.h>

int main(void) {
    struct Point p = {.x = 7, .y = -3};
    int result = TARGET(p);
    assert(result == p.x && result >= 0);
}
