#include <assert.h>

static struct tree *released;
void free_tree_node(struct tree *node) {
    assert(node && !released);
    released = node;
}

int main(void) {
    struct tree leaf = {.key = 4, .value = 9};
    struct tree *root = &leaf;
    TARGET(&root, 4);
    assert(!root && released == &leaf);
}
