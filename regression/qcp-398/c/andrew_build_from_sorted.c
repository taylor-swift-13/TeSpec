#include <assert.h>

int main(void) {
    struct Point pts[] = {{0, 0}, {0, 2}, {2, 0}}, hull[6];
    int n = TARGET(pts, 3, hull);
    assert(n == 3);
    assert(hull[0].x == 0 && hull[0].y == 0);
    assert(hull[1].x == 2 && hull[1].y == 0);
    assert(hull[2].x == 0 && hull[2].y == 2);
}
