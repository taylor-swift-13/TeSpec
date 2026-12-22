#include <assert.h>

int main(void) {
    gp = (struct Point){0, 0};
    struct Point pts[] = {{0, 2}, {-1, 0}, {1, 0}};
    TARGET(pts, 3);
    assert(!gp.x && !gp.y);
    assert(pts[0].x == 1 && !pts[0].y);
    assert(!pts[1].x && pts[1].y == 2);
    assert(pts[2].x == -1 && !pts[2].y);
}
