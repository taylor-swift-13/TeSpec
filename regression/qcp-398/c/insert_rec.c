#include <assert.h>

static struct tree storage;
static int allocations;
struct tree *malloc_tree_node(void) {
    assert(!allocations);
    ++allocations;
    return &storage;
}

int main(void) {
    struct tree *root = 0;
    root = TARGET(root, 4, 9);
    assert(allocations == 1 && root == &storage);
    assert(root->key == 4 && root->value == 9 && !root->left && !root->right);
}
