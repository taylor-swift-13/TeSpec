struct Entry {
    unsigned char mark;
    int key;
};

struct Entry advance(struct Entry e);

int main(void) {
    struct Entry e = {3, 17};
    e.key += 5;
    struct Entry next = advance(e);
    return next.key != 23 || next.mark != 3 || e.key != 22;
}
