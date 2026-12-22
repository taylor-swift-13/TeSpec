#include <assert.h>

int main(void) {
    const int original[] = {7, 2, 5, 10, 8};
    int values[] = {7, 2, 5, 10, 8};
    int result = TARGET(values, 5, 2);
    assert(result == 18);
    for (int i = 0; i < 5; ++i) assert(values[i] == original[i]);
}
