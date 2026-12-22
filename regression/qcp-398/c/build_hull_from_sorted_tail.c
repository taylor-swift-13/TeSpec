#include <assert.h>

int main(void) {
    struct Point pivot = {0, 0}, tail[] = {{2, 0}, {0, 2}}, hull[3];
    int n = TARGET(&pivot, tail, 2, hull);
    assert(n == 3 && pivot.x == 0 && pivot.y == 0);
    assert(hull[0].x == 0 && hull[0].y == 0);
    assert(hull[1].x == 2 && hull[1].y == 0);
    assert(hull[2].x == 0 && hull[2].y == 2);
    assert(tail[0].x == 2 && tail[0].y == 0 && tail[1].x == 0 && tail[1].y == 2);
}
